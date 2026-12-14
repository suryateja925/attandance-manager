"""Call manager: schedule, track, and manage real phone calls.

Uses Twilio for outbound calls. Conversation happens via TwiML webhooks
that loop back to our Gemini AI for each turn.
"""

import asyncio
from datetime import datetime, date, timezone
from typing import Optional

import structlog
from sqlalchemy.orm import Session, joinedload

from app.models import (
    Student, Parent, Attendance, Call, CallStatus, ConversationMessage
)
from app.sarvam_voice import trigger_outbound_call
from app.utils import generate_call_id, normalize_phone
from app.config import settings

logger = structlog.get_logger(__name__)

# In-memory tracking of active calls
_active_calls: dict[str, dict] = {}


def get_pending_students(db: Session, call_date: Optional[date] = None) -> list[dict]:
    """Get students with pending calls for a given date."""
    target_date = call_date or date.today()

    absent_students = (
        db.query(Student, Parent, Attendance)
        .join(Attendance, Attendance.student_id == Student.id)
        .join(Parent, Parent.student_id == Student.id)
        .filter(Attendance.date == target_date)
        .filter(Attendance.status == "absent")
        .options(joinedload(Student.parents))
        .all()
    )

    pending = []
    seen_students = set()

    for student, parent, attendance in absent_students:
        if student.id in seen_students:
            continue
        seen_students.add(student.id)

        existing_call = (
            db.query(Call)
            .filter(
                Call.student_id == student.id,
                Call.created_at >= datetime.combine(target_date, datetime.min.time()),
                Call.created_at < datetime.combine(target_date, datetime.max.time()),
            )
            .first()
        )

        if existing_call:
            if existing_call.status in (
                CallStatus.NO_ANSWER.value,
                CallStatus.BUSY.value,
                CallStatus.FAILED.value,
            ) and existing_call.attempt < settings.max_retries:
                pending.append({
                    "student": student,
                    "parent": parent,
                    "attendance": attendance,
                    "retry_of": existing_call,
                })
            continue

        pending.append({
            "student": student,
            "parent": parent,
            "attendance": attendance,
            "retry_of": None,
        })

    return pending


def create_call_record(
    db: Session,
    student: Student,
    parent: Parent,
    attempt: int = 1,
) -> Call:
    """Create a new call record in the database."""
    call_id = generate_call_id(student.student_id)
    phone = normalize_phone(parent.parent_phone)

    call = Call(
        call_id=call_id,
        student_id=student.id,
        phone_number=phone,
        status=CallStatus.PENDING.value,
        attempt=attempt,
    )
    db.add(call)
    db.commit()
    db.refresh(call)

    logger.info(
        "call_record_created",
        call_id=call_id,
        student_id=student.student_id,
        phone=phone,
        attempt=attempt,
    )
    return call


def update_call_status(
    db: Session,
    call_id: str,
    status: str,
    ended_at: Optional[datetime] = None,
    duration: Optional[int] = None,
):
    """Update call status from webhook or manual update."""
    call = db.query(Call).filter(Call.call_id == call_id).first()
    if not call:
        return

    old_status = call.status
    call.status = status

    if status == CallStatus.ANSWERED.value:
        call.answered_at = datetime.now(timezone.utc)
    elif status in (CallStatus.COMPLETED.value, CallStatus.NO_ANSWER.value,
                    CallStatus.BUSY.value, CallStatus.FAILED.value):
        call.ended_at = ended_at or datetime.now(timezone.utc)
        if call.started_at and call.ended_at:
            call.duration_seconds = int((call.ended_at - call.started_at).total_seconds())
        if duration:
            call.duration_seconds = duration

    db.commit()

    if old_status != status:
        logger.info(
            "call_status_updated",
            call_id=call_id,
            old_status=old_status,
            new_status=status,
        )


def get_active_call_count() -> int:
    """Get the number of currently active calls."""
    return len(_active_calls)


def is_duplicate_call(db: Session, student_id: int, call_date: date) -> bool:
    """Check if a call already exists for this student on this date."""
    existing = (
        db.query(Call)
        .filter(
            Call.student_id == student_id,
            Call.created_at >= datetime.combine(call_date, datetime.min.time()),
            Call.created_at < datetime.combine(call_date, datetime.max.time()),
            Call.status.in_([
                CallStatus.PENDING.value,
                CallStatus.INITIATED.value,
                CallStatus.RINGING.value,
                CallStatus.ANSWERED.value,
                CallStatus.COMPLETED.value,
            ]),
        )
        .first()
    )
    return existing is not None


async def start_single_call(
    db: Session,
    student: Student,
    parent: Parent,
    attendance: Attendance,
    retry_of: Optional[Call] = None,
) -> dict:
    """
    Start a real automated call for one student using Twilio.

    Twilio initiates the call, then our webhook serves TwiML for conversation.
    """
    attempt = 1 if not retry_of else retry_of.attempt + 1
    call = create_call_record(db, student, parent, attempt)

    try:
        phone = normalize_phone(parent.parent_phone)

        # Get attendance date for context
        from datetime import date as date_type
        att_date = str(attendance.date) if attendance and attendance.date else str(date.today())

        # Build webhook URL for Sarvam to call when the conversation ends
        webhook_url = f"{settings.public_base_url}/api/webhooks/sarvam-voice"
        metadata = {
            "call_id": call.call_id,
            "student_id": student.student_id,
            "student_name": student.student_name,
            "parent_name": parent.parent_name,
        }

        # Build a natural initial greeting for the Sarvam agent
        initial_message = (
            f"Namaskaram {parent.parent_name} garu, NEC college nunchi call chestunnanu. "
            f"{student.student_name} gurinchi kuncham matladalani vacchanu."
        )

        # Trigger outbound call via Sarvam Voice Agent
        result = trigger_outbound_call(
            to_number=phone,
            student_name=student.student_name,
            parent_name=parent.parent_name,
            student_id=student.student_id,
            branch=student.department or "",
            year=student.year or "",
            section=student.section or "",
            attendance_date=att_date,
            attendance_status="absent",
            call_id=call.call_id,
            initial_bot_message=initial_message,
            webhook_url=webhook_url,
            metadata=metadata,
        )

        if "error" in result:
            call.status = CallStatus.FAILED.value
            call.error_message = result["error"]
            db.commit()
            return {
                "call_id": call.call_id,
                "student_id": student.student_id,
                "status": "failed",
                "error": result["error"],
            }

        # Update call record with Sarvam attempt ID
        attempt_id = result.get("attempt_id", "")
        call.zadarma_call_id = attempt_id  # Store Sarvam attempt_id
        call.status = CallStatus.INITIATED.value
        call.started_at = datetime.now(timezone.utc)

        # Also save the greeting as an agent message for transcript
        agent_msg = ConversationMessage(
            call_id=call.id,
            role="agent",
            content=initial_message,
            state="greeting",
        )
        db.add(agent_msg)
        db.commit()

        logger.info(
            "single_call_initiated",
            call_id=call.call_id,
            sarvam_attempt_id=attempt_id,
            student_id=student.student_id,
            phone=phone,
        )

        return {
            "call_id": call.call_id,
            "sarvam_attempt_id": attempt_id,
            "student_id": student.student_id,
            "status": "initiated",
        }

    except Exception as e:
        logger.error("single_call_error", call_id=call.call_id, error=str(e))
        call.status = CallStatus.FAILED.value
        call.error_message = str(e)
        db.commit()

        return {
            "call_id": call.call_id,
            "student_id": student.student_id,
            "status": "failed",
            "error": str(e),
        }


async def start_batch_calls(
    db: Session,
    call_date: Optional[date] = None,
) -> dict:
    """
    Start calls for all pending students.

    Twilio handles concurrency, so we can fire multiple calls in parallel.
    """
    target_date = call_date or date.today()
    pending = get_pending_students(db, target_date)

    results = {
        "total_pending": len(pending),
        "initiated": 0,
        "completed": 0,
        "failed": 0,
        "skipped": 0,
        "calls": [],
    }

    for i, item in enumerate(pending):
        if i >= settings.max_calls_per_batch:
            logger.info("batch_limit_reached", limit=settings.max_calls_per_batch)
            break

        student = item["student"]
        parent = item["parent"]

        logger.info(
            "batch_call_progress",
            current=i + 1,
            total=len(pending),
            student=student.student_name,
        )

        result = await start_single_call(
            db, student, parent, item["attendance"], item["retry_of"]
        )

        results["calls"].append(result)

        if result["status"] == "completed":
            results["completed"] += 1
        elif result["status"] == "failed":
            results["failed"] += 1
        else:
            results["skipped"] += 1

        results["initiated"] += 1

        # Delay between calls to avoid rate limits
        if i < len(pending) - 1:
            logger.info(
                "waiting_between_calls",
                delay=settings.call_delay_seconds,
            )
            await asyncio.sleep(settings.call_delay_seconds)

    logger.info(
        "batch_calls_complete",
        initiated=results["initiated"],
        completed=results["completed"],
        failed=results["failed"],
    )
    return results
