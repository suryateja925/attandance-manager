"""FastAPI routes for the NEC Attendance Calling Agent.

Endpoints:
  GET  /health                                — Health check
  POST /students/import                       — Import CSV
  GET  /students                              — List students
  GET  /students/{student_id}                 — Student details
  POST /calls/test                            — Test call
  POST /calls/start/{student_id}              — Start single call
  POST /calls/start-all                       — Batch calls
  GET  /calls                                 — List calls
  GET  /calls/{call_id}                       — Call details
  POST /webhooks/twilio/voice                 — Twilio TwiML webhook (call connects)
  POST /webhooks/twilio/gather                — Twilio speech gather webhook
  POST /webhooks/twilio/status                — Twilio status callback
  GET  /dashboard/stats                       — Dashboard statistics
  GET  /dashboard/recent                      — Recent calls
"""

import asyncio
import json
from datetime import datetime, date, timezone
from typing import Optional

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, File
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func

from app.database import get_db
from app.models import Student, Parent, Attendance, Call, CallResult, ConversationMessage, AttendanceEnquiry
from app.utils import generate_call_id as _gen_call_id
from app.csv_loader import import_csv
from app.call_manager import (
    get_pending_students, create_call_record,
    start_batch_calls, update_call_status, is_duplicate_call,
    start_single_call,
)
from app.twilio_client import (
    make_call, generate_twiml_greeting, generate_twiml_say,
    generate_twiml_hangup, verify_twilio_signature,
)
from app.gemini_client import generate_response
from app.utils import normalize_phone, mask_phone
from app.config import settings
from app.sarvam_client import text_to_speech
from app.event_bus import publish, subscribe, event_stream
from app.sarvam_voice import fetch_call_status as _fetch_sarvam_status
import urllib.parse


logger = structlog.get_logger(__name__)

router = APIRouter()


# ── Pydantic Schemas ──────────────────────────────────────────────────────────

class HealthResponse(BaseModel):
    status: str = "ok"
    timestamp: str
    version: str = "1.0.0"


class TestCallRequest(BaseModel):
    phone_number: str = Field(..., description="Phone number in E.164 format")


class DashboardStats(BaseModel):
    total_students: int
    total_absent_today: int
    calls_pending: int
    calls_initiated: int
    calls_completed: int
    calls_failed: int
    calls_no_answer: int
    calls_busy: int
    confirmed_reasons: int


# ── Health ─────────────────────────────────────────────────────────────────────

@router.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint."""
    return HealthResponse(
        status="ok",
        timestamp=datetime.now(timezone.utc).isoformat(),
    )


# ── Audio Endpoints (Sarvam TTS for Twilio <Play>) ───────────────────────────

@router.get("/audio/greeting")
async def audio_greeting(call_id: str, student_name: str, parent_name: str, branch: str = ""):
    """Generate and serve greeting audio via Sarvam TTS."""
    # Generate a natural, human-like greeting via Sarvam LLM
    try:
        from app.gemini_client import generate_greeting
        greeting_result = await generate_greeting(
            f"student_name: {student_name}, parent_name: {parent_name}, branch: {branch}, attendance_date: today"
        )
        text = greeting_result.get("response_text", "")
        if not text:
            text = (
                f"Namaskaram {parent_name} garu, NEC college nunchi call chestunnanu. "
                f"{student_name} gurinchi kuncham matladalani vacchanu."
            )
    except Exception:
        text = (
            f"Namaskaram {parent_name} garu, NEC college nunchi call chestunnanu. "
            f"{student_name} gurinchi kuncham matladalani vacchanu."
        )
    try:
        result = await text_to_speech(text)
        audio = result.get("audio_bytes") if isinstance(result, dict) else result
        if not audio:
            raise ValueError("No audio bytes returned")
        return Response(content=audio, media_type="audio/wav")
    except Exception as e:
        logger.error("tts_greeting_error", error=str(e))
        # Fallback to Twilio Say
        from app.twilio_client import generate_twiml_say
        twiml = generate_twiml_say(text, call_id, gather=True)
        return PlainTextResponse(twiml, media_type="application/xml")


@router.get("/audio/tts")
async def audio_tts(text: str, call_id: str = "", h: str = ""):
    """Generate and serve TTS audio for any text via Sarvam."""
    decoded_text = urllib.parse.unquote(text)
    try:
        result = await text_to_speech(decoded_text)
        audio = result.get("audio_bytes") if isinstance(result, dict) else result
        if not audio:
            raise ValueError("No audio bytes returned")
        return Response(content=audio, media_type="audio/wav")
    except Exception as e:
        logger.error("tts_error", error=str(e), text=decoded_text[:50])
        # Fallback: return silence (1 second of silence)
        import io, struct, wave
        buf = io.BytesIO()
        with wave.open(buf, 'wb') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(8000)
            wf.writeframes(b'\x00\x00' * 8000)
        return Response(content=buf.getvalue(), media_type="audio/wav")


# ── Students ───────────────────────────────────────────────────────────────────

@router.post("/students/import")
async def import_students(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """Import absent students from a CSV or XLSX file."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")

    is_xlsx = file.filename.endswith((".xlsx", ".xls"))
    is_csv = file.filename.endswith(".csv")

    if not is_xlsx and not is_csv:
        raise HTTPException(status_code=400, detail="File must be a .csv or .xlsx file")

    content = await file.read()

    if is_xlsx:
        from app.csv_loader import import_xlsx
        result = import_xlsx(db, content)
    else:
        try:
            csv_text = content.decode("utf-8")
        except UnicodeDecodeError:
            try:
                csv_text = content.decode("latin-1")
            except UnicodeDecodeError:
                raise HTTPException(status_code=400, detail="Could not decode CSV file")
        result = import_csv(db, csv_text)

    return {
        "message": f"{'XLSX' if is_xlsx else 'CSV'} import completed",
        **result.to_dict(),
    }


@router.get("/students")
async def list_students(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    """List all students with pagination."""
    students = db.query(Student).offset(skip).limit(limit).all()
    total = db.query(Student).count()

    return {
        "total": total,
        "students": [
            {
                "id": s.id,
                "student_id": s.student_id,
                "name": s.student_name,
                "department": s.department,
                "year": s.year,
                "section": s.section,
                "parents": [
                    {"name": p.parent_name, "phone": mask_phone(p.parent_phone)}
                    for p in s.parents
                ],
            }
            for s in students
        ],
    }


@router.get("/students/{student_id}")
async def get_student(student_id: str, db: Session = Depends(get_db)):
    """Get student details by student_id."""
    student = db.query(Student).filter(Student.student_id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail=f"Student {student_id} not found")

    return {
        "id": student.id,
        "student_id": student.student_id,
        "name": student.student_name,
        "department": student.department,
        "year": student.year,
        "section": student.section,
        "parents": [
            {"name": p.parent_name, "phone": mask_phone(p.parent_phone)}
            for p in student.parents
        ],
        "attendance": [
            {"date": str(a.date), "status": a.status}
            for a in student.attendance_records
        ],
    }


# ── Create Student (Application Form) ─────────────────────────────────────────

class CreateStudentRequest(BaseModel):
    roll_number: str = Field(..., description="Unique roll number, e.g. 24471A1205")
    name: str = Field(..., description="Student full name")
    department: str = Field("", description="Branch, e.g. CSE")
    year: str = Field("", description="Year, e.g. 2nd")
    section: str = Field("", description="Section, e.g. A")
    gender: str = Field("", description="Optional gender")
    attendance_percentage: Optional[float] = Field(None, description="Overall attendance %")
    parent_name: str = Field(..., description="Parent/guardian name")
    parent_phone: str = Field(..., description="Parent phone (10-digit or +91 prefixed)")
    mark_absent_today: bool = Field(True, description="Mark absent for today so the student is callable")


@router.post("/students")
async def create_student(body: CreateStudentRequest, db: Session = Depends(get_db)):
    """Create a student from the application form and add them to the students list.

    Duplicate roll numbers are rejected; parent phone is normalized to E.164.
    When mark_absent_today is set, an attendance row for today is created so the
    student can be targeted by campaigns immediately.
    """
    roll = body.roll_number.strip()
    if not roll:
        raise HTTPException(status_code=400, detail="Roll number is required")

    existing = db.query(Student).filter(Student.student_id == roll).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"Roll number {roll} already exists")

    phone = normalize_phone(body.parent_phone.strip())
    digits = phone.lstrip("+")
    if not digits.isdigit() or not (10 <= len(digits) <= 13):
        raise HTTPException(status_code=400, detail="Parent phone must be a valid number (10 digits for India)")

    student = Student(
        student_id=roll,
        student_name=body.name.strip(),
        gender=(body.gender or "").strip() or None,
        department=(body.department or "").strip(),
        year=(body.year or "").strip(),
        section=(body.section or "").strip(),
        attendance_percentage=body.attendance_percentage,
    )
    db.add(student)
    db.flush()

    db.add(Parent(student_id=student.id, parent_name=body.parent_name.strip(), parent_phone=phone))

    if body.mark_absent_today:
        today = date.today()
        existing_att = db.query(Attendance).filter(
            Attendance.student_id == student.id, Attendance.date == today
        ).first()
        if not existing_att:
            db.add(Attendance(student_id=student.id, date=today, status="absent"))

    db.commit()
    db.refresh(student)

    return {
        "success": True,
        "message": f"Student {roll} added",
        "student": {
            "id": student.id,
            "student_id": student.student_id,
            "name": student.student_name,
            "department": student.department,
            "year": student.year,
            "section": student.section,
            "parent_name": body.parent_name.strip(),
            "parent_phone": mask_phone(phone),
            "marked_absent_today": body.mark_absent_today,
        },
    }


# ── Recall & Auto-Retry ────────────────────────────────────────────────────────

@router.post("/calls/recall/{student_id}")
async def recall_student(student_id: str, db: Session = Depends(get_db)):
    """Recall a student: start a fresh call even if a previous call exists.

    Works for completed calls (parent asked to recall), failed calls (busy /
    no answer), and never-called students. Attempt number increments based on
    today's existing calls for that student.
    """
    student = None
    try:
        db_id = int(student_id)
        student = db.query(Student).filter(Student.id == db_id).first()
    except ValueError:
        student = db.query(Student).filter(Student.student_id == student_id).first()

    if not student:
        raise HTTPException(status_code=404, detail=f"Student {student_id} not found")

    parent = student.parents[0] if student.parents else None
    if not parent:
        raise HTTPException(status_code=400, detail=f"No parent contact for {student.student_id}")

    attendance = (
        db.query(Attendance)
        .filter(Attendance.student_id == student.id)
        .order_by(Attendance.date.desc())
        .first()
    )
    if not attendance:
        raise HTTPException(status_code=400, detail=f"No attendance record for {student.student_id}")

    attempt = (
        db.query(func.max(Call.attempt))
        .filter(Call.student_id == student.id)
        .scalar()
    ) or 0

    result = await start_single_call(db, student, parent, attendance)
    if attempt > 0:
        # start_single_call always creates attempt 1; bump to the real attempt no.
        last_call = db.query(Call).filter(Call.call_id == result.get("call_id", "")).first()
        if last_call:
            last_call.attempt = attempt + 1
            db.commit()
            result["attempt"] = attempt + 1

    return {
        "success": True,
        "message": f"Recall initiated for {student.student_id} (attempt {result.get('attempt', 1)})",
        **result,
    }


# ── Test Data Reset ────────────────────────────────────────────────────────────

@router.post("/test-data/reset")
async def reset_test_data(request: Request, db: Session = Depends(get_db)):
    """Wipe test calls, transcripts, reasons, and test campaigns in one click.

    Scope (all optional, default: everything test-related):
      students: comma-separated roll numbers to treat as test students
                (default TEST_001..TEST_010)
      keep_students: if true, keep the student records — only clear their
                calls/messages/results and today's test campaigns.
    """
    body = {}
    try:
        body = await request.json()
    except Exception:
        pass

    test_rolls = body.get("students") or [f"TEST_{i:03d}" for i in range(1, 11)]
    keep_students = bool(body.get("keep_students", True))

    test_students = db.query(Student).filter(Student.student_id.in_(test_rolls)).all()
    test_ids = [s.id for s in test_students]

    deleted = {"calls": 0, "messages": 0, "results": 0, "campaigns": 0, "students": 0}

    if test_ids:
        call_ids = [c.id for c in db.query(Call.id).filter(Call.student_id.in_(test_ids)).all()]
        if call_ids:
            db.query(ConversationMessage).filter(ConversationMessage.call_id.in_(call_ids)).delete(synchronize_session=False)
            db.query(CallResult).filter(CallResult.call_id.in_(call_ids)).delete(synchronize_session=False)
            deleted["messages"] = db.query(ConversationMessage).filter(ConversationMessage.call_id.in_(call_ids)).count()
            deleted["calls"] = len(call_ids)
            db.query(Call).filter(Call.id.in_(call_ids)).delete(synchronize_session=False)

        # Also clear any orphaned results pointing at deleted calls
        db.query(CallResult).filter(
            ~CallResult.call_id.in_(db.query(Call.id))
        ).delete(synchronize_session=False)

        if not keep_students:
            deleted["students"] = len(test_ids)
            db.query(Attendance).filter(Attendance.student_id.in_(test_ids)).delete(synchronize_session=False)
            db.query(Parent).filter(Parent.student_id.in_(test_ids)).delete(synchronize_session=False)
            db.query(Student).filter(Student.id.in_(test_ids)).delete(synchronize_session=False)

    # Remove test campaigns (Test branch) from campaigns.json — dated today only
    import json as _json
    import os
    from datetime import date as _date
    campaigns_file = os.path.join(os.path.dirname(__file__), "..", "data", "campaigns.json")
    if os.path.exists(campaigns_file):
        with open(campaigns_file, "r", encoding="utf-8") as f:
            campaigns = _json.load(f)
        today = _date.today().isoformat()
        kept, removed = [], []
        for c in campaigns:
            is_test = (c.get("branch") or "").lower().startswith("test")
            is_today = (c.get("date") or "") == today or body.get("all_dates")
            if is_test and is_today:
                removed.append(c.get("id"))
            else:
                kept.append(c)
        if removed:
            with open(campaigns_file, "w", encoding="utf-8") as f:
                _json.dump(kept, f, indent=2, ensure_ascii=False)
            deleted["campaigns"] = len(removed)

    db.commit()

    await publish("test_data_reset", deleted)

    return {"success": True, "message": "Test data reset complete", "deleted": deleted}


# ── Master Data (Branch / Year / Students) ─────────────────────────────────────

@router.get("/master/branches")
async def get_master_branches(db: Session = Depends(get_db)):
    """Return distinct branches with student counts."""
    rows = (
        db.query(Student.department, func.count(Student.id))
        .filter(Student.department.isnot(None), Student.department != "")
        .group_by(Student.department)
        .all()
    )
    return [{"branch": r[0], "total": r[1]} for r in rows]


@router.get("/master/years")
async def get_master_years(branch: str, db: Session = Depends(get_db)):
    """Return distinct years for a given branch with student counts."""
    rows = (
        db.query(Student.year, func.count(Student.id))
        .filter(Student.department == branch, Student.year.isnot(None), Student.year != "")
        .group_by(Student.year)
        .all()
    )
    return [{"year": r[0], "total": r[1]} for r in rows]


@router.get("/master/students")
async def get_master_students(
    search: str = "",
    branch: str = "",
    year: str = "",
    db: Session = Depends(get_db),
):
    """Return students filtered by branch/year/search."""
    q = db.query(Student)
    if branch:
        q = q.filter(Student.department == branch)
    if year:
        q = q.filter(Student.year == year)
    if search:
        q = q.filter(
            Student.student_name.ilike(f"%{search}%")
            | Student.student_id.ilike(f"%{search}%")
        )
    students = q.all()
    result = []
    for s in students:
        parent = s.parents[0] if s.parents else None
        result.append({
            "id": str(s.id),
            "roll_number": s.student_id,
            "student_name": s.student_name,
            "department": s.department or "",
            "year": s.year or "",
            "section": s.section or "",
            "parent_name": parent.parent_name if parent else "",
            "parent_phone": parent.parent_phone if parent else "",
            "alt_phone": "",
            "attendance_percentage": s.attendance_percentage or 100,
            "branch": s.department or "",
            "email": "",
        })
    return result


@router.get("/absent/status")
async def get_absent_status(date: str = "", db: Session = Depends(get_db)):
    """Return absent student IDs for a given date."""
    from datetime import date as date_type
    if date:
        try:
            target = date_type.fromisoformat(date)
        except ValueError:
            target = date_type.today()
    else:
        target = date_type.today()
    records = db.query(Attendance.student_id).filter(
        Attendance.date == target, Attendance.status == "absent"
    ).all()
    student_ids = []
    for r in records:
        student = db.query(Student).filter(Student.id == r.student_id).first()
        if student:
            student_ids.append(str(student.id))
    return {"date": str(target), "absent_student_ids": student_ids}


@router.post("/absent/mark")
async def mark_absent_students(request: Request, db: Session = Depends(get_db)):
    """Mark students as absent for a given date."""
    body = await request.json()
    student_ids = body.get("student_ids", [])
    date_str = body.get("date", "")
    from datetime import date as date_type
    if date_str:
        try:
            target = date_type.fromisoformat(date_str)
        except ValueError:
            target = date_type.today()
    else:
        target = date_type.today()
    count = 0
    for sid in student_ids:
        try:
            db_id = int(sid)
        except (ValueError, TypeError):
            continue
        existing = db.query(Attendance).filter(
            Attendance.student_id == db_id, Attendance.date == target
        ).first()
        if existing:
            existing.status = "absent"
        else:
            att = Attendance(student_id=db_id, date=target, status="absent")
            db.add(att)
        count += 1
    db.commit()
    return {"success": True, "message": f"Marked {count} students absent", "count": count}


@router.post("/absent/unmark")
async def unmark_absent_students(request: Request, db: Session = Depends(get_db)):
    """Unmark students — change status from absent to present (unlist from absent)."""
    body = await request.json()
    student_ids = body.get("student_ids", [])
    date_str = body.get("date", "")
    from datetime import date as date_type
    if date_str:
        try:
            target = date_type.fromisoformat(date_str)
        except ValueError:
            target = date_type.today()
    else:
        target = date_type.today()
    count = 0
    for sid in student_ids:
        try:
            db_id = int(sid)
        except (ValueError, TypeError):
            continue
        existing = db.query(Attendance).filter(
            Attendance.student_id == db_id, Attendance.date == target
        ).first()
        if existing:
            existing.status = "present"
            count += 1
    db.commit()
    return {"success": True, "message": f"Unmarked {count} students (marked present)", "count": count}


# ── Campaigns (JSON file storage) ──────────────────────────────────────────────


@router.post("/campaigns")
async def create_campaign(request: Request, db: Session = Depends(get_db)):
    """Create a new call campaign."""
    body = await request.json()
    name = body.get("name", f"Campaign {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    student_ids = body.get("student_ids", [])
    branch = body.get("branch", "")
    year = body.get("year", "")
    date_str = body.get("date", "")

    # Create campaign record in a simple table
    campaign_data = {
        "name": name,
        "branch": branch,
        "year": year,
        "date": date_str,
        "status": "draft",
        "total_students": len(student_ids),
        "completed": 0,
        "pending": len(student_ids),
        "in_progress": 0,
        "retrying": 0,
        "failed": 0,
    }

    # Store in a JSON file for simplicity
    import json as _json
    import os
    campaigns_file = os.path.join(os.path.dirname(__file__), "..", "data", "campaigns.json")
    os.makedirs(os.path.dirname(campaigns_file), exist_ok=True)

    campaigns = []
    if os.path.exists(campaigns_file):
        with open(campaigns_file, "r", encoding="utf-8") as f:
            campaigns = _json.load(f)

    campaign_id = f"CMP_{len(campaigns)+1:04d}"
    campaign_data["id"] = campaign_id
    campaign_data["student_ids"] = student_ids
    campaigns.append(campaign_data)

    with open(campaigns_file, "w", encoding="utf-8") as f:
        _json.dump(campaigns, f, indent=2)

    return campaign_data


@router.get("/campaigns")
async def list_campaigns(db: Session = Depends(get_db)):
    """List all campaigns with LIVE counters derived from each student's actual
    latest call state — so progress bars update in real time on the campaigns page.
    """
    import json as _json
    import os
    campaigns_file = os.path.join(os.path.dirname(__file__), "..", "data", "campaigns.json")
    if not os.path.exists(campaigns_file):
        return []
    with open(campaigns_file, "r", encoding="utf-8") as f:
        campaigns = _json.load(f)

    for c in campaigns:
        student_ids = c.get("student_ids", []) or []
        completed = active = failed = not_called = 0
        for sid in student_ids:
            call = (
                db.query(Call)
                .filter(Call.student_id == sid)
                .order_by(Call.created_at.desc())
                .first()
            )
            status = call.status if call else "not_called"
            if status == "completed":
                completed += 1
            elif status in ("pending", "initiated", "ringing", "answered", "calling", "in_progress"):
                active += 1
            elif status in ("failed", "busy", "no_answer", "rejected", "cancelled"):
                failed += 1
            else:
                not_called += 1
        c["total_students"] = len(student_ids)
        c["completed"] = completed
        c["in_progress"] = active
        c["failed"] = failed
        c["pending"] = not_called
        c["retrying"] = failed
        c["reasons_collected"] = sum(
            1 for sid in student_ids
            if (
                db.query(Call)
                .filter(Call.student_id == sid, Call.absence_reason.isnot(None), Call.absence_reason != "")
                .order_by(Call.created_at.desc())
                .first()
            )
        )

    # Persist the live counters so any consumer reading the JSON sees fresh values
    try:
        with open(campaigns_file, "w", encoding="utf-8") as f:
            _json.dump(campaigns, f, indent=2, ensure_ascii=False)
    except Exception:
        pass

    return campaigns


@router.get("/campaigns/{campaign_id}")
async def get_campaign(campaign_id: str):
    """Get a specific campaign."""
    import json as _json
    import os
    campaigns_file = os.path.join(os.path.dirname(__file__), "..", "data", "campaigns.json")
    if not os.path.exists(campaigns_file):
        raise HTTPException(status_code=404, detail="Campaign not found")
    with open(campaigns_file, "r", encoding="utf-8") as f:
        campaigns = _json.load(f)
    for c in campaigns:
        if c.get("id") == campaign_id:
            return c
    raise HTTPException(status_code=404, detail="Campaign not found")


@router.post("/campaigns/{campaign_id}/start")
async def start_campaign(campaign_id: str, db: Session = Depends(get_db)):
    """Start a campaign - begin calling students."""
    import json as _json
    import os
    campaigns_file = os.path.join(os.path.dirname(__file__), "..", "data", "campaigns.json")
    if not os.path.exists(campaigns_file):
        raise HTTPException(status_code=404, detail="Campaign not found")
    with open(campaigns_file, "r", encoding="utf-8") as f:
        campaigns = _json.load(f)
    for c in campaigns:
        if c.get("id") == campaign_id:
            c["status"] = "running"
            with open(campaigns_file, "w", encoding="utf-8") as f:
                _json.dump(campaigns, f, indent=2)
            # Start calls for all students in the campaign
            student_ids = c.get("student_ids", [])
            for sid in student_ids:
                try:
                    await start_call_for_student(str(sid), db)
                except Exception as e:
                    logger.warning("campaign_call_failed", student_id=sid, error=str(e))
            return {"success": True, "message": f"Campaign {campaign_id} started", "campaign": c}
    raise HTTPException(status_code=404, detail="Campaign not found")


@router.post("/campaigns/{campaign_id}/stop")
async def stop_campaign(campaign_id: str):
    """Stop a campaign."""
    import json as _json
    import os
    campaigns_file = os.path.join(os.path.dirname(__file__), "..", "data", "campaigns.json")
    if not os.path.exists(campaigns_file):
        raise HTTPException(status_code=404, detail="Campaign not found")
    with open(campaigns_file, "r", encoding="utf-8") as f:
        campaigns = _json.load(f)
    for c in campaigns:
        if c.get("id") == campaign_id:
            c["status"] = "stopped"
            with open(campaigns_file, "w", encoding="utf-8") as f:
                _json.dump(campaigns, f, indent=2)
            return {"success": True, "message": f"Campaign {campaign_id} stopped"}
    raise HTTPException(status_code=404, detail="Campaign not found")


@router.get("/campaigns/{campaign_id}/report")
async def campaign_report(campaign_id: str, db: Session = Depends(get_db)):
    """Get campaign report with student details (includes transcript + reason from Call table)."""
    import json as _json
    import os
    campaigns_file = os.path.join(os.path.dirname(__file__), "..", "data", "campaigns.json")
    if not os.path.exists(campaigns_file):
        raise HTTPException(status_code=404, detail="Campaign not found")
    with open(campaigns_file, "r", encoding="utf-8") as f:
        campaigns = _json.load(f)
    campaign = None
    for c in campaigns:
        if c.get("id") == campaign_id:
            campaign = c
            break
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found")

    student_ids = campaign.get("student_ids", [])
    students_report = []
    for sid in student_ids:
        student = db.query(Student).filter(Student.id == sid).first()
        if not student:
            continue
        parent = student.parents[0] if student.parents else None
        call = db.query(Call).filter(Call.student_id == student.id).order_by(Call.created_at.desc()).first()
        latest_messages = []
        if call:
            latest_messages = [
                {"role": m.role, "content": m.content, "timestamp": m.timestamp.isoformat() if m.timestamp else None}
                for m in call.messages
            ]
        students_report.append({
            "id": str(student.id),
            "roll_number": student.student_id,
            "student_name": student.student_name,
            "parent_name": parent.parent_name if parent else "",
            "parent_phone": parent.parent_phone if parent else "",
            "department": student.department or "",
            "year": student.year or "",
            "attendance_percentage": student.attendance_percentage or 0,
            "call_status": call.status if call else "not_called",
            "attempt_count": call.attempt if call else 0,
            "call_duration": call.duration_seconds if call else 0,
            "call_time": call.created_at.isoformat() if call and call.created_at else "",
            "reason": call.absence_reason if call else "",
            "reason_category": _categorize_reason(call.absence_reason) if call and call.absence_reason else "",
            "reason_pending": bool(call and call.status == "completed" and not call.absence_reason),
            "transcript": call.transcript if call else "",
            "messages": latest_messages,
        })

    reasons_collected = sum(1 for s in students_report if s.get("reason"))

    # Live counters derived from actual per-student call states (not the stale
    # JSON counters) so the progress bar updates in real time.
    completed_n = sum(1 for s in students_report if s["call_status"] == "completed")
    failed_n = sum(1 for s in students_report if s["call_status"] in ("failed", "rejected", "cancelled"))
    busy_n = sum(1 for s in students_report if s["call_status"] == "busy")
    no_answer_n = sum(1 for s in students_report if s["call_status"] == "no_answer")
    active_n = sum(1 for s in students_report if s["call_status"] in ("pending", "initiated", "ringing", "answered", "calling", "in_progress"))
    awaiting_retry_n = sum(1 for s in students_report if s["call_status"] in ("failed", "busy", "no_answer", "rejected", "cancelled"))
    pending_reason_n = sum(1 for s in students_report if s["call_status"] == "completed" and not s.get("reason"))

    # Keep the JSON counters in sync so CampaignsPage progress stays live too.
    try:
        campaign["completed"] = completed_n
        campaign["failed"] = failed_n + busy_n + no_answer_n
        campaign["pending"] = sum(1 for s in students_report if s["call_status"] == "not_called")
        campaign["in_progress"] = active_n
        campaign["retrying"] = awaiting_retry_n
        with open(campaigns_file, "w", encoding="utf-8") as f:
            _json.dump(campaigns, f, indent=2, ensure_ascii=False)
    except Exception:
        pass

    return {
        "campaign": campaign,
        "total_students": len(students_report),
        "completed": completed_n,
        "failed": failed_n,
        "busy": busy_n,
        "no_answer": no_answer_n,
        "in_progress": active_n,
        "not_called": sum(1 for s in students_report if s["call_status"] == "not_called"),
        "retrying": awaiting_retry_n,
        "pending_reason": pending_reason_n,
        "reasons_collected": reasons_collected,
        "reason_breakdown": {},
        "total_duration": sum(s["call_duration"] or 0 for s in students_report),
        "avg_duration": 0,
        "students": students_report,
    }


def _categorize_reason(reason: str) -> str:
    """Map a free-text absence reason to a short category."""
    if not reason:
        return ""
    r = reason.lower()
    if any(k in r for k in ["fever", "hospital", "doctor", "health", "sick", "not feeling", "cold", "cough", "headache", "stomach", "medical", "illness", "జ్వరం", "అస్వస్థం"]):
        return "Health Problem"
    if any(k in r for k in ["wedding", "pelli", "పెళ్లి", "function", "సమారంభం", "festival", "పండుదోత", "family function", "family", "సత్తె"]):
        return "Family Function"
    if any(k in r for k in ["travel", "oota", "ప్రయాణం", "journey", "బయలుదేర"]):
        return "Travel"
    if any(k in r for k in ["tuition", "coaching", "ట్యూషన్", "కోచింగ్"]):
        return "Tuition"
    if any(k in r for k in ["personal", "వ్యక్తిగతం", "బయటకు", "bayata"]):
        return "Personal Reason"
    if any(k in r for k in ["emergency", "అత్యవసరం"]):
        return "Emergency"
    if any(k in r for k in ["dispute", "వాదం", "పంప", "sent the student", "చేతనై"]):
        return "Dispute"
    if any(k in r for k in ["lack of interest", "ఆసక్తి", "తిరుగుడు", "దుస్తు"]):
        return "Lack of Interest"
    if any(k in r for k in ["work", "పని", "ఉద్యోగం", "job"]):
        return "Personal Work"
    return "Other"


@router.post("/calls/test")
async def test_call(request: TestCallRequest, db: Session = Depends(get_db)):
    """Initiate a test call to a phone number via Twilio."""
    phone = normalize_phone(request.phone_number)

    # Find or create a temporary student for testing
    test_student = db.query(Student).filter(Student.student_id == "TEST_001").first()
    if not test_student:
        test_student = Student(
            student_id="TEST_001",
            student_name="Test Student",
            department="Test",
            year="1st",
            section="A",
        )
        db.add(test_student)
        db.flush()

    # Create a temporary parent
    test_parent = db.query(Parent).filter(
        Parent.student_id == test_student.id,
        Parent.parent_phone == phone,
    ).first()
    if not test_parent:
        test_parent = Parent(
            student_id=test_student.id,
            parent_name="Test Parent",
            parent_phone=phone,
        )
        db.add(test_parent)
        db.flush()

    # Create call record
    call = create_call_record(db, test_student, test_parent, attempt=1)

    # Make the actual Twilio call
    result = make_call(
        to_number=phone,
        custom_params={
            "call_id": call.call_id,
            "student_name": test_student.student_name,
            "parent_name": test_parent.parent_name,
            "student_id": test_student.student_id,
        },
    )

    if "error" in result:
        call.status = "failed"
        call.error_message = result["error"]
        db.commit()
        return {
            "message": f"Test call failed: {result['error']}",
            "call_id": call.call_id,
            "status": "failed",
            "error": result["error"],
        }

    call.zadarma_call_id = result.get("sid", "")
    call.status = "initiated"
    call.started_at = datetime.now(timezone.utc)
    db.commit()

    # Publish real-time event
    await publish("call_initiated", {
        "call_id": call.call_id,
        "student_name": test_student.student_name,
        "parent_name": test_parent.parent_name,
        "phone": mask_phone(phone),
    })

    return {
        "message": "Test call initiated via Twilio",
        "call_id": call.call_id,
        "twilio_sid": result.get("sid"),
        "phone": mask_phone(phone),
        "status": "initiated",
    }


@router.post("/calls/start-all")
async def start_all_calls(
    call_date: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Start calls for all pending absent students."""
    target_date = date.today()
    if call_date:
        try:
            target_date = datetime.strptime(call_date, "%Y-%m-%d").date()
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD")

    results = await start_batch_calls(db, target_date)

    return {
        "message": "Batch call operation completed",
        **results,
    }


@router.post("/calls/start")
async def start_call_by_body(request: Request, db: Session = Depends(get_db)):
    """Start an individual call — accepts JSON body { student_id, campaign_id?, date? }.
    This is the primary endpoint used by the frontend.
    """
    body = await request.json()
    student_id = body.get("student_id", "")
    campaign_id = body.get("campaign_id", "")
    call_date = body.get("date", "")

    # student_id might be a numeric DB id or a string like "S001"
    student = None
    try:
        db_id = int(student_id)
        student = db.query(Student).filter(Student.id == db_id).first()
    except ValueError:
        student = db.query(Student).filter(Student.student_id == student_id).first()

    if not student:
        raise HTTPException(status_code=404, detail=f"Student {student_id} not found")

    parent = student.parents[0] if student.parents else None
    if not parent:
        raise HTTPException(status_code=400, detail=f"No parent contact for {student.student_id}")

    # Get most recent attendance record
    attendance = (
        db.query(Attendance)
        .filter(Attendance.student_id == student.id)
        .order_by(Attendance.date.desc())
        .first()
    )
    if not attendance:
        raise HTTPException(status_code=400, detail=f"No attendance record for {student.student_id}")

    # Check for duplicate call
    att_date = attendance.date if attendance else date.today()
    if is_duplicate_call(db, student.id, att_date):
        # Allow retry — find the last failed call
        last_call = (
            db.query(Call)
            .filter(Call.student_id == student.id)
            .order_by(Call.created_at.desc())
            .first()
        )
        if last_call and last_call.status not in ("failed", "busy", "no_answer"):
            raise HTTPException(status_code=409, detail=f"Call already exists for {student.student_id}")

    result = await start_single_call(db, student, parent, attendance)

    return {
        "success": True,
        "message": f"Call initiated for {student.student_id}",
        **result,
    }


@router.post("/calls/start/{student_id}")
async def start_call_for_student(student_id: str, db: Session = Depends(get_db)):
    """Start an automated call for a specific student by ID (path param)."""
    student = None
    try:
        db_id = int(student_id)
        student = db.query(Student).filter(Student.id == db_id).first()
    except ValueError:
        student = db.query(Student).filter(Student.student_id == student_id).first()

    if not student:
        raise HTTPException(status_code=404, detail=f"Student {student_id} not found")

    parent = student.parents[0] if student.parents else None
    if not parent:
        raise HTTPException(status_code=400, detail=f"No parent contact for {student.student_id}")

    # Get most recent attendance record
    attendance = (
        db.query(Attendance)
        .filter(Attendance.student_id == student.id)
        .order_by(Attendance.date.desc())
        .first()
    )
    if not attendance:
        raise HTTPException(status_code=400, detail=f"No attendance record for {student.student_id}")

    att_date = attendance.date if attendance else date.today()
    if is_duplicate_call(db, student.id, att_date):
        last_call = (
            db.query(Call)
            .filter(Call.student_id == student.id)
            .order_by(Call.created_at.desc())
            .first()
        )
        if last_call and last_call.status not in ("failed", "busy", "no_answer"):
            raise HTTPException(status_code=409, detail=f"Call already exists for {student.student_id}")

    result = await start_single_call(db, student, parent, attendance)

    return {
        "success": True,
        "message": f"Call initiated for {student.student_id}",
        **result,
    }


@router.get("/calls")
async def list_calls(
    skip: int = 0,
    limit: int = 50,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """List all calls with optional filtering."""
    query = db.query(Call)

    if status:
        query = query.filter(Call.status == status)

    total = query.count()
    calls = (
        query
        .order_by(Call.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    return {
        "total": total,
        "calls": [
            {
                "call_id": c.call_id,
                "student_id": c.student.student_id if c.student else None,
                "student_name": c.student.student_name if c.student else None,
                "phone": mask_phone(c.phone_number),
                "status": c.status,
                "attempt": c.attempt,
                "absence_reason": c.absence_reason,
                "reason_confirmed": c.reason_confirmed,
                "started_at": c.started_at.isoformat() if c.started_at else None,
                "ended_at": c.ended_at.isoformat() if c.ended_at else None,
                "duration_seconds": c.duration_seconds,
                "created_at": c.created_at.isoformat() if c.created_at else None,
            }
            for c in calls
        ],
    }


@router.get("/calls/{call_id}")
async def get_call_details(call_id: str, db: Session = Depends(get_db)):
    """Get detailed call information including conversation messages."""
    call = (
        db.query(Call)
        .options(
            joinedload(Call.student),
            joinedload(Call.messages),
            joinedload(Call.result),
        )
        .filter(Call.call_id == call_id)
        .first()
    )

    if not call:
        raise HTTPException(status_code=404, detail=f"Call {call_id} not found")

    return {
        "call_id": call.call_id,
        "student": {
            "student_id": call.student.student_id,
            "name": call.student.student_name,
            "department": call.student.department,
        } if call.student else None,
        "phone": mask_phone(call.phone_number),
        "status": call.status,
        "attempt": call.attempt,
        "absence_reason": call.absence_reason,
        "action": call.action,
        "reason_confirmed": call.reason_confirmed,
        "transcript": call.transcript,
        "duration_seconds": call.duration_seconds,
        "started_at": call.started_at.isoformat() if call.started_at else None,
        "answered_at": call.answered_at.isoformat() if call.answered_at else None,
        "ended_at": call.ended_at.isoformat() if call.ended_at else None,
        "messages": [
            {
                "role": m.role,
                "content": m.content,
                "state": m.state,
                "timestamp": m.timestamp.isoformat() if m.timestamp else None,
            }
            for m in call.messages
        ],
        "result": {
            "absence_reason": call.result.absence_reason,
            "reason_confirmed": call.result.reason_confirmed,
            "total_turns": call.result.total_turns,
            "summary": call.result.summary,
        } if call.result else None,
        "error_message": call.error_message,
    }


# ── Student Transcript & Attempts ─────────────────────────────────────────────

@router.get("/students/{student_id}/transcript")
async def get_student_transcript(student_id: str, db: Session = Depends(get_db)):
    """Get the conversation transcript for a student's most recent call."""
    student = None
    try:
        db_id = int(student_id)
        student = db.query(Student).filter(Student.id == db_id).first()
    except ValueError:
        student = db.query(Student).filter(Student.student_id == student_id).first()

    if not student:
        raise HTTPException(status_code=404, detail=f"Student {student_id} not found")

    # Get the most recent call
    call = (
        db.query(Call)
        .filter(Call.student_id == student.id)
        .order_by(Call.created_at.desc())
        .first()
    )

    if not call:
        return {"student_id": student.student_id, "transcript": [], "messages": []}

    # Get conversation messages
    messages = (
        db.query(ConversationMessage)
        .filter(ConversationMessage.call_id == call.id)
        .order_by(ConversationMessage.timestamp)
        .all()
    )

    transcript = [
        {
            "speaker": m.role,
            "role": m.role,
            "text": m.content,
            "content": m.content,
            "timestamp": m.timestamp.isoformat() if m.timestamp else None,
            "state": m.state,
        }
        for m in messages
    ]

    return {
        "student_id": student.student_id,
        "call_id": call.call_id,
        "status": call.status,
        "absence_reason": call.absence_reason,
        "action": call.action,
        "duration_seconds": call.duration_seconds,
        "transcript": transcript,
        "messages": transcript,
    }


@router.get("/students/{student_id}/attempts")
async def get_student_attempts(student_id: str, db: Session = Depends(get_db)):
    """Get all call attempts for a student."""
    student = None
    try:
        db_id = int(student_id)
        student = db.query(Student).filter(Student.id == db_id).first()
    except ValueError:
        student = db.query(Student).filter(Student.student_id == student_id).first()

    if not student:
        raise HTTPException(status_code=404, detail=f"Student {student_id} not found")

    calls = (
        db.query(Call)
        .filter(Call.student_id == student.id)
        .order_by(Call.created_at)
        .all()
    )

    attempts = []
    for c in calls:
        # Get messages for this attempt
        msgs = (
            db.query(ConversationMessage)
            .filter(ConversationMessage.call_id == c.id)
            .order_by(ConversationMessage.timestamp)
            .all()
        )
        attempts.append({
            "call_id": c.call_id,
            "attempt_number": c.attempt,
            "status": c.status,
            "started_at": c.started_at.isoformat() if c.started_at else None,
            "ended_at": c.ended_at.isoformat() if c.ended_at else None,
            "duration_seconds": c.duration_seconds,
            "absence_reason": c.absence_reason,
            "error_message": c.error_message,
            "messages": [{"role": m.role, "content": m.content, "timestamp": m.timestamp.isoformat() if m.timestamp else None} for m in msgs],
        })

    return {"student_id": student.student_id, "attempts": attempts}


# ── Call Status Polling (Sarvam Voice Agent) ─────────────────────────────────

@router.get("/campaigns/{campaign_id}/events")
async def campaign_events(campaign_id: str):
    """SSE stream that emits student_updated events for a specific campaign.

    Clients (CampaignReportPage) connect here to watch for real-time transcript/reason
    updates after each call completes — without refreshing the page.
    """
    from fastapi.responses import StreamingResponse
    q = subscribe()
    return StreamingResponse(
        event_stream(q),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/campaigns/{campaign_id}/poll-student/{student_id}")
async def poll_campaign_student(campaign_id: str, student_id: str, db: Session = Depends(get_db)):
    """
    Force-poll a single student's latest call via Sarvam and return the updated row.

    Use this right after a call completes (or when the frontend sees status==completed but
    the row still shows empty reason/transcript) to pull the actual transcript + reason.
    """
    student = None
    try:
        db_id = int(student_id)
        student = db.query(Student).filter(Student.id == db_id).first()
    except ValueError:
        student = db.query(Student).filter(Student.student_id == student_id).first()

    if not student:
        raise HTTPException(status_code=404, detail=f"Student {student_id} not found")

    call = (
        db.query(Call)
        .filter(Call.student_id == student.id)
        .order_by(Call.created_at.desc())
        .first()
    )
    if not call:
        return {"student_id": student_id, "status": "not_called", "reason": "", "transcript": "", "messages": []}

    attempt_id = call.zadarma_call_id
    if attempt_id:
        sarvam = _fetch_sarvam_status(attempt_id)
        if "error" not in sarvam:
            sarvam_status = sarvam.get("call_status", "unknown")
            TERMINAL = {"completed", "failed", "busy", "no_answer", "rejected", "cancelled"}

            if sarvam_status != call.status or sarvam_status in TERMINAL:
                call.status = sarvam_status
                if sarvam_status == "answered" and not call.answered_at:
                    call.answered_at = datetime.now(timezone.utc)
                elif sarvam_status in TERMINAL:
                    call.ended_at = datetime.now(timezone.utc)
                    dur = sarvam.get("duration", 0)
                    if dur:
                        call.duration_seconds = int(dur)
                    elif call.started_at and call.ended_at:
                        try:
                            call.duration_seconds = int((call.ended_at - call.started_at).total_seconds())
                        except TypeError:
                            pass

                transcript = sarvam.get("transcript", "")
                if transcript and not call.transcript:
                    call.transcript = transcript
                reason = sarvam.get("absence_reason", "")
                if reason:
                    call.absence_reason = reason
                if sarvam_status == "completed" and reason:
                    call.reason_confirmed = True

                for msg in sarvam.get("messages", []):
                    role = msg.get("role", "")
                    content = msg.get("content", "")
                    if role and content:
                        existing = db.query(ConversationMessage).filter(
                            ConversationMessage.call_id == call.id,
                            ConversationMessage.role == role,
                            ConversationMessage.content == content,
                        ).first()
                        if not existing:
                            db.add(ConversationMessage(call_id=call.id, role=role, content=content, state="transcript"))

                if sarvam_status == "completed":
                    existing_result = db.query(CallResult).filter(CallResult.call_id == call.id).first()
                    if not existing_result:
                        msg_count = db.query(ConversationMessage).filter(ConversationMessage.call_id == call.id).count()
                        db.add(CallResult(
                            call_id=call.id,
                            absence_reason=call.absence_reason or reason,
                            reason_confirmed=bool(call.absence_reason or reason),
                            total_turns=msg_count,
                            summary=(transcript or "")[:500],
                        ))

                db.commit()

    messages = [{"role": m.role, "content": m.content, "timestamp": m.timestamp.isoformat() if m.timestamp else None}
                for m in call.messages]
    return {
        "student_id": student_id,
        "roll_number": student.student_id,
        "student_name": student.student_name,
        "status": call.status,
        "reason": call.absence_reason or "",
        "reason_category": _categorize_reason(call.absence_reason) if call.absence_reason else "",
        "transcript": call.transcript if call else "",
        "messages": messages,
        "duration_seconds": call.duration_seconds,
    }


# ── Twilio Voice Webhooks ─────────────────────────────────────────────────────

@router.post("/webhooks/twilio/voice")
async def twilio_voice_webhook(request: Request, db: Session = Depends(get_db)):
    """
    Twilio calls this when the call connects.
    Returns TwiML with greeting + Gather for parent's first response.
    """
    form = await request.form()
    params = dict(form)
    query = dict(request.query_params)
    all_params = {**query, **params}

    call_id = all_params.get("call_id", all_params.get("CallId", ""))
    student_name = all_params.get("student_name", "student")
    parent_name = all_params.get("parent_name", "parent")
    twilio_call_sid = all_params.get("CallSid", "")

    logger.info(
        "twilio_voice_connected",
        call_id=call_id,
        twilio_sid=twilio_call_sid,
        student=student_name,
    )

    call_record = None
    if call_id:
        call_record = db.query(Call).options(
            joinedload(Call.student).joinedload(Student.parents)
        ).filter(Call.call_id == call_id).first()
        if call_record:
            call_record.status = "answered"
            call_record.answered_at = datetime.now(timezone.utc)
            if twilio_call_sid:
                call_record.zadarma_call_id = twilio_call_sid

    student_obj = call_record.student if call_record else None
    parent_obj = student_obj.parents[0] if student_obj and student_obj.parents else None

    branch = student_obj.department if student_obj else ""
    twiml = generate_twiml_greeting(student_name, parent_name, call_id, branch=branch)

    if call_record:
        greeting_text = (
            f"Namaskaram {parent_name} garu, NEC college nunchi call chestunnanu. "
            f"{student_name} gurinchi kuncham matladalani vacchanu."
        )
        agent_msg = ConversationMessage(
            call_id=call_record.id,
            role="agent",
            content=greeting_text,
            state="greeting",
        )
        db.add(agent_msg)
    db.commit()

    await publish("call_answered", {
        "call_id": call_id,
        "student_name": student_name,
        "parent_name": parent_name,
        "twilio_sid": twilio_call_sid,
    })

    return PlainTextResponse(twiml, media_type="application/xml")


@router.post("/webhooks/twilio/gather")
async def twilio_gather_webhook(request: Request, db: Session = Depends(get_db)):
    """
    Twilio calls this after collecting parent's speech.
    We send the transcript to Sarvam LLM, get a response, and return TwiML.
    """
    try:
        form = await request.form()
        params = dict(form)
        query = dict(request.query_params)
        all_params = {**query, **params}
    except Exception as e:
        logger.error("gather_form_parse_error", error=str(e))
        return PlainTextResponse(
            generate_twiml_say("Sorry garu, malli cheppagalara?", "unknown", gather=True),
            media_type="application/xml",
        )

    call_id = all_params.get("call_id", "")
    speech_result = all_params.get("SpeechResult", "")
    confidence = all_params.get("Confidence", "0")

    # Sanitize for Windows encoding safety in logs
    try:
        safe_speech = speech_result.encode("ascii", errors="replace").decode("ascii")
    except Exception:
        safe_speech = repr(speech_result)

    logger.info(
        "twilio_gather_received",
        call_id=call_id,
        speech=safe_speech,
        confidence=confidence,
    )

    if not call_id:
        return PlainTextResponse(
            generate_twiml_hangup(),
            media_type="application/xml",
        )

    # Get call record
    call = db.query(Call).filter(Call.call_id == call_id).first()
    if not call:
        return PlainTextResponse(
            generate_twiml_hangup(),
            media_type="application/xml",
        )

    # If speech is empty, parent didn't say anything — repeat last agent message
    if not speech_result.strip():
        last_msg = (
            db.query(ConversationMessage)
            .filter(
                ConversationMessage.call_id == call.id,
                ConversationMessage.role == "agent",
            )
            .order_by(ConversationMessage.timestamp.desc())
            .first()
        )
        repeat_text = last_msg.content if last_msg else (
            "Me pillavadi college ki raledu garu. Emaina reason unda?"
        )
        twiml = generate_twiml_say(repeat_text, call_id, gather=True)
        return PlainTextResponse(twiml, media_type="application/xml")

    # Save the parent's message
    parent_msg = ConversationMessage(
        call_id=call.id,
        role="parent",
        content=speech_result,
        state="listened",
    )
    db.add(parent_msg)
    db.commit()

    # Publish real-time event
    await publish("conversation_turn", {
        "call_id": call_id,
        "role": "parent",
        "content": speech_result,
        "student_name": call.student.student_name if call.student else "",
    })

    # Build conversation history for Gemini
    student = call.student
    parent = student.parents[0] if student and student.parents else None

    messages = []
    for msg in (
        db.query(ConversationMessage)
        .filter(ConversationMessage.call_id == call.id)
        .order_by(ConversationMessage.timestamp)
        .all()
    ):
        messages.append({
            "role": msg.role,
            "content": msg.content,
        })

    # Determine current conversation state from the last agent message
    # The state field records what the agent WAS doing — advance to next step
    STATE_ADVANCE = {
        "greeting": "confirm_identity",
        "confirm_identity": "inform_absence",
        "inform_absence": "ask_reason",
        "ask_reason": "ask_reason",  # stay until reason received
        "listen": "ask_reason",
        "confirm_reason": "end",
        "end": "end",
    }
    current_conv_state = "confirm_identity"  # default after greeting
    last_agent_msg = (
        db.query(ConversationMessage)
        .filter(
            ConversationMessage.call_id == call.id,
            ConversationMessage.role == "agent",
        )
        .order_by(ConversationMessage.timestamp.desc())
        .first()
    )
    if last_agent_msg and last_agent_msg.state:
        current_conv_state = STATE_ADVANCE.get(last_agent_msg.state, "ask_reason")

    # Get Sarvam LLM response following NEC spec
    try:
        from datetime import date as date_type
        today_attendance = db.query(Attendance).filter(
            Attendance.student_id == student.id if student else False,
            Attendance.date == date_type.today(),
        ).first() if student else None

        # Build student context for the NEC spec
        student_context = (
            f"student_name: {student.student_name if student else 'student'}, "
            f"parent_name: {parent.parent_name if parent else 'parent'}, "
            f"branch: {student.department if student else ''}, "
            f"year: {student.year if student else ''}, "
            f"section: {student.section if student else ''}, "
            f"attendance_date: {str(today_attendance.date) if today_attendance and today_attendance.date else 'today'}, "
            f"attendance_status: absent"
        ) if student else "student_name: student, parent_name: parent"

        llm_result = await generate_response(
            conversation_history=messages,
            student_context=student_context,
            parent_transcript=speech_result,
            current_state=current_conv_state,
        )
    except Exception as e:
        logger.error("llm_error", call_id=call_id, error=str(e))
        twiml = generate_twiml_say(
            "Sorry garu, malli cheppagalara?",
            call_id,
            gather=True,
        )
        return PlainTextResponse(twiml, media_type="application/xml")

    response_text = llm_result.get("response_text", "సరే గారు, ధన్యవాదాలు.")
    absence_reason = llm_result.get("absence_reason")
    reason_confirmed = llm_result.get("reason_confirmed", False)
    conversation_complete = llm_result.get("conversation_complete", False)
    conv_state = llm_result.get("conversation_state", current_conv_state)
    call_disposition = llm_result.get("call_disposition")

    # Advance state — but NEVER override LLM's explicit 'end' signal
    if conv_state == current_conv_state and conv_state != "end":
        conv_state = STATE_ADVANCE.get(conv_state, "ask_reason")

    # Save the agent's response
    agent_msg = ConversationMessage(
        call_id=call.id,
        role="agent",
        content=response_text,
        state=conv_state,
    )
    db.add(agent_msg)

    # Update call with extracted info
    if absence_reason:
        call.absence_reason = absence_reason
    if reason_confirmed:
        call.reason_confirmed = True
    if call_disposition:
        call.call_disposition = call_disposition

    db.commit()

    # Publish real-time event for agent response
    await publish("conversation_turn", {
        "call_id": call_id,
        "role": "agent",
        "content": response_text,
        "absence_reason": absence_reason,
        "reason_confirmed": reason_confirmed,
        "student_name": student.student_name if student else "",
    })

    # Determine if conversation is over — either LLM says complete OR state is 'end'
    is_over = conversation_complete or conv_state == "end"

    # Generate TwiML response
    if is_over:
        # Conversation over — say goodbye and hang up
        twiml = generate_twiml_say(response_text, call_id, gather=False)
        # Mark call as completed directly on the loaded object
        call.status = "completed"
        call.ended_at = datetime.now(timezone.utc)
        if call.started_at and call.ended_at:
            call.duration_seconds = int((call.ended_at - call.started_at).total_seconds())
        db.commit()

        # Create CallResult record
        existing_result = db.query(CallResult).filter(CallResult.call_id == call.id).first()
        if not existing_result:
            msg_count = db.query(ConversationMessage).filter(ConversationMessage.call_id == call.id).count()
            result_record = CallResult(
                call_id=call.id,
                absence_reason=call.absence_reason,
                reason_confirmed=call.reason_confirmed,
                parent_name=parent.parent_name if parent else None,
                total_turns=msg_count,
                summary=response_text,
            )
            db.add(result_record)
            db.commit()

        await publish("call_completed", {
            "call_id": call_id,
            "student_db_id": str(call.student_id) if call.student_id else "",
            "absence_reason": absence_reason,
            "reason_confirmed": reason_confirmed,
            "transcript_ready": bool(call.transcript),
        })
    else:
        # Continue conversation — say response and listen for more
        twiml = generate_twiml_say(response_text, call_id, gather=True)

    return PlainTextResponse(twiml, media_type="application/xml")


@router.post("/webhooks/twilio/record")
async def twilio_record_webhook(request: Request, db: Session = Depends(get_db)):
    """
    Twilio calls this after a Recording completes.
    We download the audio, send to Sarvam STT, then Gemini, and respond.
    """
    form = await request.form()
    params = dict(form)
    query = dict(request.query_params)
    all_params = {**query, **params}

    call_id = all_params.get("call_id", "")
    recording_url = all_params.get("RecordingUrl", "")
    recording_sid = all_params.get("RecordingSid", "")
    recording_duration = all_params.get("RecordingDuration", "0")
    twilio_call_sid = all_params.get("CallSid", "")

    logger.info(
        "twilio_recording_received",
        call_id=call_id,
        recording_sid=recording_sid,
        duration=recording_duration,
    )

    if not call_id:
        return PlainTextResponse(
            generate_twiml_hangup(),
            media_type="application/xml",
        )

    # Get call record
    call = db.query(Call).filter(Call.call_id == call_id).first()
    if not call:
        return PlainTextResponse(
            generate_twiml_hangup(),
            media_type="application/xml",
        )

    # If no recording or too short, parent didn't speak
    if not recording_url or recording_duration == "0":
        twiml = generate_twiml_say(
            "Sare garu, mee pillavadi college ki raledu. Emiaini reason unda?",
            call_id,
            gather=True,
        )
        return PlainTextResponse(twiml, media_type="application/xml")

    # Download the recording audio
    transcript = ""
    try:
        import httpx
        audio_url = f"{recording_url}.wav"
        async with httpx.AsyncClient() as client:
            resp = await client.get(audio_url, auth=(
                settings.twilio_account_sid,
                settings.twilio_auth_token,
            ))
            if resp.status_code == 200:
                audio_bytes = resp.content
                logger.info("recording_downloaded", size=len(audio_bytes))

                # Send to Sarvam STT
                from app.sarvam_client import speech_to_text_bytes
                stt_result = await speech_to_text_bytes(audio_bytes)
                transcript = stt_result.get("transcript", "")
                logger.info(
                    "sarvam_stt_result",
                    transcript=transcript[:100],
                    language=stt_result.get("language", "unknown"),
                )
            else:
                logger.error("recording_download_failed", status=resp.status_code)
    except Exception as e:
        logger.error("recording_processing_error", error=str(e))

    # If no transcript, ask again warmly
    if not transcript.strip():
        twiml = generate_twiml_say(
            "Sorry garu, maa maata spastanga vinnipinchaledu. Malli cheppagalara?",
            call_id,
            gather=True,
        )
        return PlainTextResponse(twiml, media_type="application/xml")

    # Save the parent's message
    parent_msg = ConversationMessage(
        call_id=call.id,
        role="parent",
        content=transcript,
        state="listened",
    )
    db.add(parent_msg)
    db.commit()

    # Build conversation history for Gemini
    student = call.student
    parent = student.parents[0] if student and student.parents else None

    messages = []
    for msg in (
        db.query(ConversationMessage)
        .filter(ConversationMessage.call_id == call.id)
        .order_by(ConversationMessage.timestamp)
        .all()
    ):
        messages.append({
            "role": msg.role,
            "content": msg.content,
        })

    # Get Sarvam LLM response
    try:
        from datetime import date as date_type
        today_attendance = db.query(Attendance).filter(
            Attendance.student_id == student.id if student else False,
            Attendance.date == date_type.today(),
        ).first() if student else None

        student_context = (
            f"student_name: {student.student_name if student else 'student'}, "
            f"parent_name: {parent.parent_name if parent else 'parent'}, "
            f"branch: {student.department if student else ''}, "
            f"year: {student.year if student else ''}, "
            f"section: {student.section if student else ''}, "
            f"attendance_date: {str(today_attendance.date) if today_attendance and today_attendance.date else 'today'}"
        ) if student else "student_name: student, parent_name: parent"

        gemini_result = await generate_response(
            conversation_history=messages,
            student_context=student_context,
            parent_transcript=transcript,
            current_state="ask_reason",
        )
    except Exception as e:
        logger.error("gemini_error", call_id=call_id, error=str(e))
        twiml = generate_twiml_say(
            "Sorry garu, malli cheppagalara?",
            call_id,
            gather=True,
        )
        return PlainTextResponse(twiml, media_type="application/xml")

    response_text = gemini_result.get("response_text", "సరే గారు, థాంక్యూ.")
    absence_reason = gemini_result.get("absence_reason")
    reason_confirmed = gemini_result.get("reason_confirmed", False)
    conversation_complete = gemini_result.get("conversation_complete", False)

    # Save the agent's response
    agent_msg = ConversationMessage(
        call_id=call.id,
        role="agent",
        content=response_text,
        state="responded",
    )
    db.add(agent_msg)

    # Update call with extracted info
    if absence_reason:
        call.absence_reason = absence_reason
    if reason_confirmed:
        call.reason_confirmed = True
    db.commit()

    # Publish real-time event
    await publish("conversation_turn", {
        "call_id": call_id,
        "role": "agent",
        "content": response_text,
        "absence_reason": absence_reason,
        "reason_confirmed": reason_confirmed,
        "student_name": student.student_name if student else "",
    })

    # Determine if conversation is over
    is_over = conversation_complete or conv_state == "end"

    # Generate TwiML response
    if is_over:
        twiml = generate_twiml_say(response_text, call_id, gather=False)
        call.status = "completed"
        call.ended_at = datetime.now(timezone.utc)
        if call.started_at and call.ended_at:
            call.duration_seconds = int((call.ended_at - call.started_at).total_seconds())
        db.commit()
        # Create CallResult record
        existing_result = db.query(CallResult).filter(CallResult.call_id == call.id).first()
        if not existing_result:
            msg_count = db.query(ConversationMessage).filter(ConversationMessage.call_id == call.id).count()
            result_record = CallResult(
                call_id=call.id,
                absence_reason=call.absence_reason,
                reason_confirmed=call.reason_confirmed,
                parent_name=parent.parent_name if parent else None,
                total_turns=msg_count,
                summary=response_text,
            )
            db.add(result_record)
            db.commit()
        await publish("call_completed", {
            "call_id": call_id,
            "student_db_id": str(call.student_id) if call.student_id else "",
            "absence_reason": absence_reason,
            "reason_confirmed": reason_confirmed,
            "transcript_ready": bool(call.transcript),
        })
    else:
        twiml = generate_twiml_say(response_text, call_id, gather=True)

    return PlainTextResponse(twiml, media_type="application/xml")


@router.post("/webhooks/twilio/status")
async def twilio_status_webhook(request: Request, db: Session = Depends(get_db)):
    """
    Twilio calls this for call status updates:
    initiated, ringing, answered, completed.
    """
    try:
        form = await request.form()
        params = dict(form)
    except Exception as e:
        logger.error("twilio_status_form_error", error=str(e))
        return {"status": "ok"}

    call_sid = params.get("CallSid", "")
    call_status = params.get("CallStatus", "")
    duration = params.get("CallDuration", "0")
    call_id_from_params = params.get("CallId", "")

    logger.info(
        "twilio_status_update",
        twilio_sid=call_sid,
        status=call_status,
        duration=duration,
    )

    # Map Twilio status to our status
    status_map = {
        "initiated": "initiated",
        "ringing": "ringing",
        "in-progress": "answered",
        "completed": "completed",
        "busy": "busy",
        "no-answer": "no_answer",
        "failed": "failed",
        "canceled": "cancelled",
        "machine": "no_answer",
    }

    our_status = status_map.get(call_status, call_status)

    # Find the call by Twilio SID
    call = None
    if call_sid:
        call = db.query(Call).filter(Call.zadarma_call_id == call_sid).first()
    if not call and call_id_from_params:
        call = db.query(Call).filter(Call.call_id == call_id_from_params).first()

    if call:
        # Update directly on the loaded object
        old_status = call.status
        call.status = our_status

        if our_status == "answered":
            call.answered_at = datetime.now(timezone.utc)
        elif our_status in ("completed", "no_answer", "busy", "failed"):
            call.ended_at = datetime.now(timezone.utc)
            if call.started_at and call.ended_at:
                call.duration_seconds = int((call.ended_at - call.started_at).total_seconds())
            if duration:
                call.duration_seconds = int(duration)

        db.commit()

        logger.info(
            "call_status_updated",
            call_id=call.call_id,
            old_status=old_status,
            new_status=our_status,
        )

        # Publish real-time event
        await publish("call_status", {
            "call_id": call.call_id,
            "status": our_status,
            "twilio_status": call_status,
            "duration": int(duration) if duration else None,
            "student_name": call.student.student_name if call.student else "",
        })

    return {"status": "ok"}


# ── Dashboard ──────────────────────────────────────────────────────────────────

@router.get("/dashboard/stats")
async def dashboard_stats(db: Session = Depends(get_db)):
    """Get dashboard statistics."""
    total_students = db.query(Student).count()

    # Use the most recent attendance date in the DB, not hardcoded today
    latest_date = db.query(func.max(Attendance.date)).scalar()
    target_date = latest_date if latest_date else date.today()

    total_absent_today = (
        db.query(Attendance)
        .filter(Attendance.date == target_date, Attendance.status == "absent")
        .count()
    )

    # Count ALL calls (not just today's) — this is a campaign system
    all_calls = db.query(Call).all()

    stats = {
        "total_students": total_students,
        "total_absent_today": total_absent_today,
        "calls_pending": sum(1 for c in all_calls if c.status in ("pending", "initiated")),
        "calls_initiated": sum(1 for c in all_calls if c.status == "initiated"),
        "calls_completed": sum(1 for c in all_calls if c.status == "completed"),
        "calls_failed": sum(1 for c in all_calls if c.status == "failed"),
        "calls_no_answer": sum(1 for c in all_calls if c.status == "no_answer"),
        "calls_busy": sum(1 for c in all_calls if c.status == "busy"),
        "confirmed_reasons": sum(1 for c in all_calls if c.reason_confirmed),
    }

    return stats


@router.get("/dashboard/recent")
async def dashboard_recent(
    limit: int = 20,
    db: Session = Depends(get_db),
):
    """Get recent call activity for the dashboard."""
    calls = (
        db.query(Call)
        .options(joinedload(Call.student))
        .order_by(Call.created_at.desc())
        .limit(limit)
        .all()
    )

    return [
        {
            "call_id": c.call_id,
            "student_name": c.student.student_name if c.student else "Unknown",
            "student_id": c.student.student_id if c.student else "",
            "phone": mask_phone(c.phone_number),
            "status": c.status,
            "absence_reason": c.absence_reason,
            "reason_confirmed": c.reason_confirmed,
            "duration_seconds": c.duration_seconds,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        }
        for c in calls
    ]


@router.get("/reports")
async def get_reports(date: str = "", db: Session = Depends(get_db)):
    """Get reports data including reason breakdown."""
    all_calls = db.query(Call).all()
    reason_breakdown = {}
    for c in all_calls:
        if c.absence_reason:
            reason_breakdown[c.absence_reason] = reason_breakdown.get(c.absence_reason, 0) + 1

    return {
        "total_students": db.query(Student).count(),
        "absent_today": sum(1 for att in db.query(Attendance).all() if att.status == "absent"),
        "calls_completed": sum(1 for c in all_calls if c.status == "completed"),
        "calls_failed": sum(1 for c in all_calls if c.status == "failed"),
        "calls_busy": sum(1 for c in all_calls if c.status == "busy"),
        "calls_no_answer": sum(1 for c in all_calls if c.status == "no_answer"),
        "reasons_collected": sum(1 for c in all_calls if c.absence_reason),
        "reason_breakdown": reason_breakdown,
    }


@router.get("/dashboard/absent-students")
async def dashboard_absent_students(
    call_date: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Get absent students for a given date with their call status."""
    target_date = date.today()
    if call_date:
        try:
            target_date = datetime.strptime(call_date, "%Y-%m-%d").date()
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD")

    # Get all students with absent attendance for this date
    absent_records = (
        db.query(Attendance, Student, Parent)
        .join(Student, Attendance.student_id == Student.id)
        .outerjoin(Parent, Parent.student_id == Student.id)
        .filter(Attendance.date == target_date)
        .filter(Attendance.status == "absent")
        .all()
    )

    # Deduplicate by student
    seen = set()
    students = []
    for att, student, parent in absent_records:
        if student.id in seen:
            continue
        seen.add(student.id)

        # Find if a call was already made today
        existing_call = (
            db.query(Call)
            .filter(
                Call.student_id == student.id,
                Call.created_at >= datetime.combine(target_date, datetime.min.time()),
                Call.created_at < datetime.combine(target_date, datetime.max.time()),
            )
            .order_by(Call.created_at.desc())
            .first()
        )

        messages = []
        if existing_call:
            msgs = (
                db.query(ConversationMessage)
                .filter(ConversationMessage.call_id == existing_call.id)
                .order_by(ConversationMessage.timestamp)
                .all()
            )
            messages = [f"{m.role}: {m.content}" for m in msgs]

        students.append({
            "student_id": student.student_id,
            "name": student.student_name,
            "gender": student.gender or "",
            "parent_name": parent.parent_name if parent else "",
            "parent_phone": mask_phone(parent.parent_phone) if parent else "",
            "parent_phone_raw": parent.parent_phone if parent else "",
            "branch": student.department or "",
            "year": student.year or "",
            "section": student.section or "",
            "attendance_date": str(target_date),
            "attendance_status": "absent",
            "call_status": existing_call.status if existing_call else "not_called",
            "call_id": existing_call.call_id if existing_call else None,
            "reason": existing_call.absence_reason if existing_call else None,
            "call_disposition": existing_call.call_disposition if existing_call else None,
            "duration_seconds": existing_call.duration_seconds if existing_call else None,
            "started_at": existing_call.started_at.isoformat() if existing_call and existing_call.started_at else None,
            "ended_at": existing_call.ended_at.isoformat() if existing_call and existing_call.ended_at else None,
            "transcript": "\n".join(messages) if messages else None,
        })

    return {
        "date": str(target_date),
        "total_absent": len(students),
        "students": students,
    }


@router.get("/dashboard/all-students")
async def dashboard_all_students(
    call_date: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Get ALL students (absent + present) for a given date with their call status."""
    if call_date:
        try:
            target_date = datetime.strptime(call_date, "%Y-%m-%d").date()
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date format. Use YYYY-MM-DD")
    else:
        # Find the most recent attendance date in the DB
        latest = db.query(func.max(Attendance.date)).scalar()
        target_date = latest if latest else date.today()

    all_records = (
        db.query(Attendance, Student, Parent)
        .join(Student, Attendance.student_id == Student.id)
        .outerjoin(Parent, Parent.student_id == Student.id)
        .filter(Attendance.date == target_date)
        .all()
    )

    seen = set()
    students = []
    for att, student, parent in all_records:
        if student.id in seen:
            continue
        seen.add(student.id)

        existing_call = (
            db.query(Call)
            .filter(
                Call.student_id == student.id,
                Call.created_at >= datetime.combine(target_date, datetime.min.time()),
                Call.created_at < datetime.combine(target_date, datetime.max.time()),
            )
            .order_by(Call.created_at.desc())
            .first()
        )

        messages = []
        if existing_call:
            msgs = (
                db.query(ConversationMessage)
                .filter(ConversationMessage.call_id == existing_call.id)
                .order_by(ConversationMessage.timestamp)
                .all()
            )
            messages = [f"{m.role}: {m.content}" for m in msgs]

        students.append({
            "student_id": student.student_id,
            "name": student.student_name,
            "gender": student.gender or "",
            "parent_name": parent.parent_name if parent else "",
            "parent_phone": mask_phone(parent.parent_phone) if parent else "",
            "parent_phone_raw": parent.parent_phone if parent else "",
            "branch": student.department or "",
            "year": student.year or "",
            "section": student.section or "",
            "attendance_date": str(target_date),
            "attendance_status": att.status,
            "attendance_percentage": student.attendance_percentage or 0,
            "call_status": existing_call.status if existing_call else "not_called",
            "call_id": existing_call.call_id if existing_call else None,
            "reason": existing_call.absence_reason if existing_call else None,
            "call_disposition": existing_call.call_disposition if existing_call else None,
            "call_started_at": existing_call.started_at.isoformat() if existing_call and existing_call.started_at else None,
            "call_ended_at": existing_call.ended_at.isoformat() if existing_call and existing_call.ended_at else None,
            "call_duration": existing_call.duration_seconds if existing_call else None,
            "transcript": "\n".join(messages) if messages else None,
        })

    return {
        "date": str(target_date),
        "total": len(students),
        "absent": sum(1 for s in students if s["attendance_status"] == "absent"),
        "present": sum(1 for s in students if s["attendance_status"] == "present"),
        "students": students,
    }


@router.get("/export/csv")
async def export_csv(
    call_date: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Export all student data with call results as CSV."""
    if call_date:
        try:
            target_date = datetime.strptime(call_date, "%Y-%m-%d").date()
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid date format")
    else:
        latest = db.query(func.max(Attendance.date)).scalar()
        target_date = latest if latest else date.today()

    all_records = (
        db.query(Attendance, Student, Parent)
        .join(Student, Attendance.student_id == Student.id)
        .outerjoin(Parent, Parent.student_id == Student.id)
        .filter(Attendance.date == target_date)
        .all()
    )

    seen = set()
    rows = []
    for att, student, parent in all_records:
        if student.id in seen:
            continue
        seen.add(student.id)

        existing_call = (
            db.query(Call)
            .filter(
                Call.student_id == student.id,
                Call.created_at >= datetime.combine(target_date, datetime.min.time()),
                Call.created_at < datetime.combine(target_date, datetime.max.time()),
            )
            .order_by(Call.created_at.desc())
            .first()
        )

        rows.append({
            "student_id": student.student_id,
            "name": student.student_name,
            "gender": student.gender or "",
            "parent_name": parent.parent_name if parent else "",
            "parent_phone": parent.parent_phone if parent else "",
            "branch": student.department or "",
            "year": student.year or "",
            "section": student.section or "",
            "attendance_date": str(target_date),
            "attendance_status": att.status,
            "reason": existing_call.absence_reason if existing_call else "",
            "action": existing_call.action if existing_call else "",
            "call_status": existing_call.status if existing_call else "not_called",
            "call_disposition": existing_call.call_disposition if existing_call else "",
            "call_id": existing_call.call_id if existing_call else "",
            "call_duration": existing_call.duration_seconds if existing_call else "",
        })

    import csv as csv_mod
    import io
    output = io.StringIO()
    if rows:
        writer = csv_mod.DictWriter(output, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    csv_content = output.getvalue()
    filename = f"nec_attendance_{target_date}.csv"
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/dashboard/transcript/{call_id}")
async def dashboard_transcript(call_id: str, db: Session = Depends(get_db)):
    """Get conversation transcript for a specific call."""
    call = (
        db.query(Call)
        .options(
            joinedload(Call.student),
            joinedload(Call.messages),
        )
        .filter(Call.call_id == call_id)
        .first()
    )

    if not call:
        raise HTTPException(status_code=404, detail=f"Call {call_id} not found")

    return {
        "call_id": call.call_id,
        "student_name": call.student.student_name if call.student else "Unknown",
        "student_id": call.student.student_id if call.student else "",
        "phone": mask_phone(call.phone_number),
        "status": call.status,
        "absence_reason": call.absence_reason,
        "reason_confirmed": call.reason_confirmed,
        "call_disposition": call.call_disposition,
        "duration_seconds": call.duration_seconds,
        "started_at": call.started_at.isoformat() if call.started_at else None,
        "ended_at": call.ended_at.isoformat() if call.ended_at else None,
        "messages": [
            {
                "role": m.role,
                "content": m.content,
                "state": m.state,
                "timestamp": m.timestamp.isoformat() if m.timestamp else None,
            }
            for m in sorted(call.messages, key=lambda x: x.timestamp or datetime.min)
        ],
    }


@router.get("/settings")
async def get_settings():
    """Get application settings (with defaults if not configured)."""
    from pydantic import BaseModel
    class AppSettings(BaseModel):
        max_call_attempts: int = 3
        retry_delay_busy: int = 300
        retry_delay_no_answer: int = 600
        retry_delay_failed: int = 600
        call_delay_between: int = 5
        attendance_threshold: int = 75
        agent_language: str = "te-IN"
        calling_hours_start: str = "08:00"
        calling_hours_end: str = "20:00"
    
    return AppSettings().model_dump()


@router.put("/settings")
async def update_settings(request: Request):
    """Update application settings."""
    from pydantic import BaseModel
    class AppSettings(BaseModel):
        max_call_attempts: int | None = None
        retry_delay_busy: int | None = None
        retry_delay_no_answer: int | None = None
        retry_delay_failed: int | None = None
        call_delay_between: int | None = None
        attendance_threshold: int | None = None
        agent_language: str | None = None
        calling_hours_start: str | None = None
        calling_hours_end: str | None = None
    
    body = await request.json()
    settings = AppSettings(**body).model_dump(exclude_none=True)
    # In production, persist to config. For now, return success.
    return {**settings, "status": "saved"}


@router.post("/calls/start/{student_id}/direct")
async def start_call_direct(student_id: str, db: Session = Depends(get_db)):
    """Start a call directly for a student by student_id (used from dashboard)."""
    student = db.query(Student).filter(Student.student_id == student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail=f"Student {student_id} not found")

    parent = student.parents[0] if student.parents else None
    if not parent:
        raise HTTPException(status_code=400, detail=f"No parent contact for {student_id}")

    # Get today's attendance
    attendance = (
        db.query(Attendance)
        .filter(Attendance.student_id == student.id, Attendance.date == date.today())
        .first()
    )
    if not attendance:
        raise HTTPException(status_code=400, detail=f"No attendance record for {student_id} today")

    # Check for existing call today
    existing_call = is_duplicate_call(db, student.id, date.today())
    if existing_call:
        # Check if it was a failed/no-answer call that can be retried
        last_call = (
            db.query(Call)
            .filter(
                Call.student_id == student.id,
                Call.created_at >= datetime.combine(date.today(), datetime.min.time()),
            )
            .order_by(Call.created_at.desc())
            .first()
        )
        if last_call and last_call.status not in ("failed", "no_answer", "busy"):
            return {"message": f"Call already exists for {student_id} today", "status": "already_called"}

    result = await start_single_call(db, student, parent, attendance)
    return {"message": f"Call initiated for {student_id}", **result}


# ── Inbound Call Handling (Parent Callbacks) ──────────────────────────────────

@router.post("/webhooks/inbound-call")
async def handle_inbound_call(request: Request, db: Session = Depends(get_db)):
    """
    Inbound webhook: parent calls back on our Twilio number.
    Twilio sends this when an inbound call arrives.
    We look up the parent's phone in the DB, load context,
    and start a personalized Sarvam AI conversation.
    """
    try:
        form = await request.form()
        params = dict(form)
    except Exception as e:
        logger.error("inbound_form_parse_error", error=str(e))
        return PlainTextResponse(
            generate_twiml_say("Namaskaram, mee pillavadi peru emiti?", "inbound_unknown", gather=True),
            media_type="application/xml",
        )

    # Twilio inbound params: From, To, CallSid, Direction
    caller_phone = params.get("From", "") or params.get("caller_number", "")
    twilio_call_sid = params.get("CallSid", "")
    twilio_to = params.get("To", "")

    logger.info("inbound_call_received", caller=caller_phone, twilio_sid=twilio_call_sid)

    # Normalize phone for lookup
    normalized = normalize_phone(caller_phone)

    # Look up parent by phone number
    parent = db.query(Parent).filter(Parent.parent_phone == normalized).first()
    if not parent:
        # Try with the raw number too
        parent = db.query(Parent).filter(Parent.parent_phone == caller_phone).first()

    if parent:
        student = parent.student
        # Find today's absent attendance record
        today_att = (
            db.query(Attendance)
            .filter(Attendance.student_id == student.id, Attendance.date == date.today())
            .first()
        )

        student_context = (
            f"student_name: {student.student_name}, "
            f"parent_name: {parent.parent_name}, "
            f"branch: {student.department or ''}, "
            f"year: {student.year or ''}, "
            f"section: {student.section or ''}, "
            f"attendance_date: {str(today_att.date) if today_att and today_att.date else 'today'}, "
            f"attendance_status: absent"
        )

        # Create an inbound call record
        inbound_call_id = f"INBOUND_{student.student_id}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{_gen_call_id(student.student_id)[-8:]}"
        call = Call(
            call_id=inbound_call_id,
            student_id=student.id,
            phone_number=normalized,
            status="answered",
            attempt=1,
            call_direction="INBOUND",
        )
        db.add(call)
        db.flush()

        # Save greeting as agent message so LLM has context
        greeting_text = (
            f"Namaskaram {parent.parent_name} garu, NEC college nunchi call chestunnanu. "
            f"{student.student_name} gurinchi kuncham matladalani vacchanu."
        )
        agent_msg = ConversationMessage(
            call_id=call.id,
            role="agent",
            content=greeting_text,
            state="greeting",
        )
        db.add(agent_msg)
        db.commit()

        # Save the inbound enquiry record
        enquiry = AttendanceEnquiry(
            student_id=student.id,
            call_id=call.id,
            enquiry_id=f"ENQ_{inbound_call_id}",
            call_direction="INBOUND",
            parent_phone=normalized,
            student_name=student.student_name,
            parent_name=parent.parent_name,
            branch=student.department,
            year=student.year,
            section=student.section,
            call_status="in_progress",
        )
        db.add(enquiry)
        db.commit()

        # Build TwiML greeting for the parent calling back
        # Use personalized greeting from Sarvam TTS
        import urllib.parse
        sn = urllib.parse.quote(student.student_name)
        pn = urllib.parse.quote(parent.parent_name)
        bn = urllib.parse.quote(student.department or "")
        audio_url = (
            f"{settings.public_base_url}/api/audio/greeting"
            f"?call_id={inbound_call_id}&student_name={sn}&parent_name={pn}&branch={bn}"
        ).replace("&", "&amp;")
        action_url = (
            f"{settings.public_base_url}/api/webhooks/inbound-gather"
            f"?call_id={inbound_call_id}"
        ).replace("&", "&amp;")

        twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Play>{audio_url}</Play>
    <Gather input="speech" language="te-IN" speechTimeout="auto" timeout="15" action="{action_url}" method="POST">
    </Gather>
    <Redirect>{action_url}&amp;SpeechResult=</Redirect>
</Response>"""

        # Publish real-time event
        await publish("inbound_call", {
            "call_id": inbound_call_id,
            "student_name": student.student_name,
            "parent_name": parent.parent_name,
            "phone": mask_phone(normalized),
            "direction": "INBOUND",
        })

        return PlainTextResponse(twiml, media_type="application/xml")

    else:
        # Unknown caller — ask who they are
        logger.info("inbound_unknown_caller", phone=caller_phone)
        twiml = generate_twiml_say(
            "Namaskaram, mee pillavadi peru, class year, branch emiti?",
            "inbound_unknown",
            gather=True,
        )
        return PlainTextResponse(twiml, media_type="application/xml")


@router.post("/webhooks/inbound-gather")
async def inbound_gather_webhook(request: Request, db: Session = Depends(get_db)):
    """
    Inbound gather webhook: processes parent's speech during inbound call.
    Same flow as outbound gather but with inbound context.
    """
    try:
        form = await request.form()
        params = dict(form)
        query = dict(request.query_params)
        all_params = {**query, **params}
    except Exception as e:
        logger.error("inbound_gather_parse_error", error=str(e))
        return PlainTextResponse(
            generate_twiml_say("Sorry, please repeat.", "unknown", gather=True),
            media_type="application/xml",
        )

    call_id = all_params.get("call_id", "")
    speech_result = all_params.get("SpeechResult", "")
    confidence = all_params.get("Confidence", "0")

    try:
        safe_speech = speech_result.encode("ascii", errors="replace").decode("ascii")
    except Exception:
        safe_speech = repr(speech_result)

    logger.info("inbound_gather_received", call_id=call_id, speech=safe_speech, confidence=confidence)

    if not call_id:
        return PlainTextResponse(generate_twiml_hangup(), media_type="application/xml")

    # Get call record
    call = db.query(Call).filter(Call.call_id == call_id).first()
    if not call:
        return PlainTextResponse(generate_twiml_hangup(), media_type="application/xml")

    # Empty speech — repeat last agent message
    if not speech_result.strip():
        last_msg = (
            db.query(ConversationMessage)
            .filter(
                ConversationMessage.call_id == call.id,
                ConversationMessage.role == "agent",
            )
            .order_by(ConversationMessage.timestamp.desc())
            .first()
        )
        repeat_text = last_msg.content if last_msg else (
            "Garuvu, mee pillavadi peru emiti?"
        )
        twiml = generate_twiml_say(repeat_text, call_id, gather=True)
        return PlainTextResponse(twiml, media_type="application/xml")

    # Save parent message
    parent_msg = ConversationMessage(
        call_id=call.id,
        role="parent",
        content=speech_result,
        state="listened",
    )
    db.add(parent_msg)
    db.commit()

    # Publish real-time event
    await publish("conversation_turn", {
        "call_id": call_id,
        "role": "parent",
        "content": speech_result,
        "student_name": call.student.student_name if call.student else "",
        "direction": "INBOUND",
    })

    # Build conversation history
    student = call.student
    parent_obj = student.parents[0] if student and student.parents else None

    messages = []
    for msg in (
        db.query(ConversationMessage)
        .filter(ConversationMessage.call_id == call.id)
        .order_by(ConversationMessage.timestamp)
        .all()
    ):
        messages.append({"role": msg.role, "content": msg.content})

    # Determine conversation state
    STATE_ADVANCE = {
        "greeting": "confirm_identity",
        "confirm_identity": "inform_absence",
        "inform_absence": "ask_reason",
        "ask_reason": "ask_reason",
        "listen": "ask_reason",
        "confirm_reason": "end",
        "end": "end",
    }
    current_conv_state = "confirm_identity"
    last_agent_msg = (
        db.query(ConversationMessage)
        .filter(ConversationMessage.call_id == call.id, ConversationMessage.role == "agent")
        .order_by(ConversationMessage.timestamp.desc())
        .first()
    )
    if last_agent_msg and last_agent_msg.state:
        current_conv_state = STATE_ADVANCE.get(last_agent_msg.state, "ask_reason")

    # Get LLM response
    student_context = (
        f"student_name: {student.student_name if student else 'student'}, "
        f"parent_name: {parent_obj.parent_name if parent_obj else 'parent'}, "
        f"branch: {student.department if student else ''}, "
        f"year: {student.year if student else ''}, "
        f"section: {student.section if student else ''}, "
        f"attendance_date: today, attendance_status: absent"
    ) if student else "student_name: student, parent_name: parent"

    try:
        llm_result = await generate_response(
            conversation_history=messages,
            student_context=student_context,
            parent_transcript=speech_result,
            current_state=current_conv_state,
        )
    except Exception as e:
        logger.error("inbound_llm_error", call_id=call_id, error=str(e))
        twiml = generate_twiml_say("Sorry, please repeat.", call_id, gather=True)
        return PlainTextResponse(twiml, media_type="application/xml")

    response_text = llm_result.get("response_text", "Sare garu, dhanyavaadalu.")
    absence_reason = llm_result.get("absence_reason")
    reason_confirmed = llm_result.get("reason_confirmed", False)
    conversation_complete = llm_result.get("conversation_complete", False)
    conv_state = llm_result.get("conversation_state", current_conv_state)
    call_disposition = llm_result.get("call_disposition")

    # Advance state — but NEVER override LLM's explicit 'end' signal
    if conv_state == current_conv_state and conv_state != "end":
        conv_state = STATE_ADVANCE.get(conv_state, "ask_reason")

    # Save agent response
    agent_msg = ConversationMessage(
        call_id=call.id,
        role="agent",
        content=response_text,
        state=conv_state,
    )
    db.add(agent_msg)

    # Update call with extracted info
    if absence_reason:
        call.absence_reason = absence_reason
    if reason_confirmed:
        call.reason_confirmed = True
    if call_disposition:
        call.call_disposition = call_disposition
    db.commit()

    # Update the enquiry record
    enquiry = (
        db.query(AttendanceEnquiry)
        .filter(AttendanceEnquiry.call_id == call.id)
        .first()
    )
    if enquiry:
        enquiry.absent_reason_category = absence_reason
        enquiry.parent_raw_transcript = speech_result
        db.commit()

    # Publish event
    await publish("conversation_turn", {
        "call_id": call_id,
        "role": "agent",
        "content": response_text,
        "absence_reason": absence_reason,
        "student_name": student.student_name if student else "",
        "direction": "INBOUND",
    })

    # Determine if conversation is over
    is_over = conversation_complete or conv_state == "end"

    if is_over:
        twiml = generate_twiml_say(response_text, call_id, gather=False)
        call.status = "completed"
        call.ended_at = datetime.now(timezone.utc)
        if call.started_at and call.ended_at:
            call.duration_seconds = int((call.ended_at - call.started_at).total_seconds())
        db.commit()
        # Create CallResult record
        existing_result = db.query(CallResult).filter(CallResult.call_id == call.id).first()
        if not existing_result:
            msg_count = db.query(ConversationMessage).filter(ConversationMessage.call_id == call.id).count()
            result_record = CallResult(
                call_id=call.id,
                absence_reason=call.absence_reason,
                reason_confirmed=call.reason_confirmed,
                parent_name=parent_obj.parent_name if parent_obj else None,
                total_turns=msg_count,
                summary=response_text,
            )
            db.add(result_record)
            db.commit()
        if enquiry:
            enquiry.call_status = "completed"
            db.commit()
        await publish("call_completed", {
            "call_id": call_id,
            "student_db_id": str(call.student_id) if call.student_id else "",
            "absence_reason": absence_reason,
            "reason_confirmed": reason_confirmed,
            "direction": "INBOUND",
            "transcript_ready": bool(call.transcript),
        })
    else:
        twiml = generate_twiml_say(response_text, call_id, gather=True)

    return PlainTextResponse(twiml, media_type="application/xml")


@router.get("/dashboard/enquiries")
async def dashboard_enquiries(limit: int = 50, db: Session = Depends(get_db)):
    """Get all inbound call enquiries."""
    enquiries = (
        db.query(AttendanceEnquiry)
        .order_by(AttendanceEnquiry.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "enquiry_id": e.enquiry_id,
            "student_id": e.student_name,
            "student_name": e.student_name,
            "parent_name": e.parent_name,
            "phone": mask_phone(e.parent_phone) if e.parent_phone else "",
            "branch": e.branch or "",
            "year": e.year or "",
            "section": e.section or "",
            "reason_category": e.absent_reason_category or "",
            "transcript": e.parent_raw_transcript or "",
            "call_status": e.call_status or "",
            "timestamp": e.created_at.isoformat() if e.created_at else None,
            "call_id": e.call_id,
        }
        for e in enquiries
    ]


# ── Sarvam Voice Agent Webhook ──────────────────────────────────────────────

@router.post("/webhooks/sarvam-voice")
async def sarvam_voice_webhook(request: Request, db: Session = Depends(get_db)):
    """
    Sarvam Voice Agent webhook: called when a conversation ends.
    Receives transcript, call status, duration, and metadata.
    Updates the call record in our database.
    """
    try:
        payload = await request.json()
    except Exception as e:
        logger.error("sarvam_webhook_parse_error", error=str(e))
        return {"status": "error", "message": str(e)}

    logger.info("sarvam_voice_webhook_received", payload_keys=list(payload.keys()))

    # Parse the webhook event using our sarvam_voice client
    from app.sarvam_voice import parse_webhook_event
    event = parse_webhook_event(payload)

    attempt_id = event["attempt_id"]
    call_status = event["call_status"]
    transcript = event["transcript"]
    messages = event["messages"]
    duration = event["duration"]
    absence_reason = event["absence_reason"]
    metadata = event["metadata"]

    logger.info(
        "sarvam_webhook_parsed",
        attempt_id=attempt_id,
        call_status=call_status,
        metadata=metadata,
    )

    # Find the call record by call_id from metadata
    call_id = metadata.get("call_id", "")
    call = None
    if call_id:
        call = db.query(Call).filter(Call.call_id == call_id).first()

    # Fallback: try to find by attempt_id stored in zadarma_call_id
    if not call and attempt_id:
        call = db.query(Call).filter(Call.zadarma_call_id == attempt_id).first()

    if not call:
        logger.warning("sarvam_webhook_no_call_found", attempt_id=attempt_id, call_id=call_id)
        return {"status": "ok", "message": "No matching call found"}

    # Update call record
    old_status = call.status
    call.status = call_status

    if call_status == "answered" and not call.answered_at:
        call.answered_at = datetime.now(timezone.utc)
    elif call_status in ("completed", "no_answer", "busy", "failed", "rejected"):
        call.ended_at = datetime.now(timezone.utc)
        if duration:
            call.duration_seconds = int(duration)
        elif call.started_at and call.ended_at:
            call.duration_seconds = int((call.ended_at - call.started_at).total_seconds())

    if absence_reason:
        call.absence_reason = absence_reason
    action = event.get("action", "")
    if action:
        call.action = action
    if call_status == "completed":
        call.reason_confirmed = bool(absence_reason)

    # Save full transcript as a conversation message if we have one
    if transcript and not call.transcript:
        call.transcript = transcript

    # Save individual messages from the conversation
    if messages:
        existing_count = db.query(ConversationMessage).filter(ConversationMessage.call_id == call.id).count()
        for msg in messages:
            # Only save messages we don't already have
            role = msg["role"]
            content = msg["content"]
            # Skip if we already have this message (avoid duplicates)
            existing = (
                db.query(ConversationMessage)
                .filter(
                    ConversationMessage.call_id == call.id,
                    ConversationMessage.role == role,
                    ConversationMessage.content == content,
                )
                .first()
            )
            if not existing:
                db.add(ConversationMessage(
                    call_id=call.id,
                    role=role,
                    content=content,
                    state="transcript",
                ))

    db.commit()

    # Create CallResult if call completed
    if call_status == "completed":
        existing_result = db.query(CallResult).filter(CallResult.call_id == call.id).first()
        if not existing_result:
            msg_count = db.query(ConversationMessage).filter(ConversationMessage.call_id == call.id).count()
            result_record = CallResult(
                call_id=call.id,
                absence_reason=absence_reason,
                reason_confirmed=bool(absence_reason),
                total_turns=msg_count,
                summary=transcript[:500] if transcript else "",
            )
            db.add(result_record)
            db.commit()

    # Publish real-time events for dashboard updates
    student = call.student if call.student else None
    await publish("call_status", {
        "call_id": call.call_id,
        "status": call_status,
        "absence_reason": absence_reason,
        "duration": duration,
        "student_name": student.student_name if student else "",
        "student_id": student.student_id if student else "",
    })

    if call_status == "completed":
        await publish("call_completed", {
            "call_id": call.call_id,
            "student_id": student.student_id if student else "",
            "student_db_id": str(call.student_id) if call.student_id else "",
            "absence_reason": absence_reason,
            "reason_confirmed": bool(absence_reason),
            "transcript_ready": bool(call.transcript),
        })

    logger.info(
        "sarvam_webhook_processed",
        call_id=call.call_id,
        old_status=old_status,
        new_status=call_status,
        absence_reason=absence_reason,
    )

    return {"status": "ok"}


# ── SSE Real-time Events ──────────────────────────────────────────────────────

from fastapi.responses import StreamingResponse


@router.get("/events")
async def sse_events():
    """Server-Sent Events endpoint for real-time dashboard updates."""
    q = subscribe()
    return StreamingResponse(
        event_stream(q),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
