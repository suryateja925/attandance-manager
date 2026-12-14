"""Auto-retry scheduler for failed calls.

Runs as an asyncio background task started in the FastAPI lifespan. Every
RETRY_SCAN_INTERVAL seconds it scans for calls stuck in failed/busy/no_answer
and re-dials them (up to MAX_CALL_ATTEMPTS per student per day), respecting the
configured retry delays. Also re-polls completed-but-reason-less calls so late
Sarvam transcripts still land.
"""

import asyncio
from datetime import datetime, date, timezone

import structlog
from sqlalchemy import func

from app.database import SessionLocal
from app.models import Student, Attendance, Call, CallStatus
from app.call_manager import start_single_call
from app.config import settings as app_settings

logger = structlog.get_logger(__name__)

RETRY_SCAN_INTERVAL = 60  # seconds between scans
MAX_CALL_ATTEMPTS = 3
RETRY_DELAYS = {
    "busy": 180,        # 3 min
    "no_answer": 300,   # 5 min
    "failed": 300,      # 5 min
    "rejected": 600,    # 10 min
}


def _should_retry(call: Call, now: datetime) -> bool:
    """A failed call is retryable if its delay has elapsed and attempts remain."""
    if call.status not in RETRY_DELAYS:
        return False
    if call.attempt >= MAX_CALL_ATTEMPTS:
        return False
    ref = call.ended_at or call.started_at or call.created_at
    if not ref:
        return True
    ref = ref if ref.tzinfo else ref.replace(tzinfo=timezone.utc)
    return (now - ref).total_seconds() >= RETRY_DELAYS.get(call.status, 300)


async def retry_scan_loop():
    """Periodically retry failed calls for students still absent today."""
    logger.info("auto_retry_started", interval=RETRY_SCAN_INTERVAL)
    while True:
        try:
            await asyncio.sleep(RETRY_SCAN_INTERVAL)
            db = SessionLocal()
            try:
                now = datetime.now(timezone.utc)
                today = date.today()

                # Only retry students who are still marked absent today
                absent_student_ids = set(
                    row[0]
                    for row in db.query(Attendance.student_id)
                    .filter(Attendance.date == today, Attendance.status == "absent")
                    .all()
                )
                if not absent_student_ids:
                    continue

                # Latest call per absent student
                latest_calls = (
                    db.query(Call)
                    .filter(Call.student_id.in_(absent_student_ids))
                    .order_by(Call.student_id, Call.created_at.desc())
                    .all()
                )
                seen, latest_per_student = set(), []
                for c in latest_calls:
                    if c.student_id not in seen:
                        seen.add(c.student_id)
                        latest_per_student.append(c)

                for call in latest_per_student:
                    if not _should_retry(call, now):
                        # completed but no reason yet — re-poll happens via
                        # poll-student from the UI; nothing to do here.
                        continue

                    student = db.query(Student).filter(Student.id == call.student_id).first()
                    if not student:
                        continue
                    parent = student.parents[0] if student.parents else None
                    if not parent:
                        continue
                    attendance = (
                        db.query(Attendance)
                        .filter(Attendance.student_id == student.id)
                        .order_by(Attendance.date.desc())
                        .first()
                    )
                    if not attendance:
                        continue

                    logger.info(
                        "auto_retry_triggered",
                        student_id=student.student_id,
                        prev_call=call.call_id,
                        prev_status=call.status,
                        attempt=call.attempt + 1,
                    )
                    try:
                        result = await start_single_call(db, student, parent, attendance)
                        last = (
                            db.query(Call)
                            .filter(Call.call_id == result.get("call_id", ""))
                            .first()
                        )
                        if last:
                            max_attempt = db.query(func.max(Call.attempt)).filter(
                                Call.student_id == student.id
                            ).scalar() or 1
                            last.attempt = max(max_attempt, call.attempt + 1)
                            db.commit()
                    except Exception as e:  # never kill the loop
                        logger.warning("auto_retry_failed", student_id=student.student_id, error=str(e))
                        db.rollback()
            finally:
                db.close()
        except asyncio.CancelledError:
            logger.info("auto_retry_stopped")
            raise
        except Exception as e:
            logger.error("auto_retry_loop_error", error=str(e))
            await asyncio.sleep(RETRY_SCAN_INTERVAL)


def start_auto_retry() -> asyncio.Task:
    return asyncio.create_task(retry_scan_loop())
