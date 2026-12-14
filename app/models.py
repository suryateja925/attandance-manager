"""SQLAlchemy ORM models for the NEC Attendance system."""

from datetime import datetime, date, timezone
from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Date, Boolean,
    ForeignKey, Enum as SAEnum, Float, UniqueConstraint, func
)
from sqlalchemy.orm import DeclarativeBase, relationship
import enum


class Base(DeclarativeBase):
    """Base class for all models."""
    pass


class CallStatus(str, enum.Enum):
    """Call status enumeration."""
    PENDING = "pending"
    INITIATED = "initiated"
    RINGING = "ringing"
    ANSWERED = "answered"
    COMPLETED = "completed"
    NO_ANSWER = "no_answer"
    BUSY = "busy"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ConversationState(str, enum.Enum):
    """Conversation state machine states."""
    GREETING = "greeting"
    IDENTIFY_PARENT = "identify_parent"
    INFORM_ABSENCE = "inform_absence"
    ASK_REASON = "ask_reason"
    LISTEN = "listen"
    UNDERSTAND_REASON = "understand_reason"
    CONFIRM_REASON = "confirm_reason"
    END = "end"


class Student(Base):
    """Student information."""
    __tablename__ = "students"

    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(String(50), unique=True, nullable=False, index=True)
    student_name = Column(String(200), nullable=False)
    gender = Column(String(10), nullable=True)  # M, F, etc.
    department = Column(String(100), nullable=True)  # Maps from 'branch' in CSV
    year = Column(String(20), nullable=True)
    section = Column(String(10), nullable=True)
    attendance_percentage = Column(Float, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    # Relationships
    parents = relationship("Parent", back_populates="student", cascade="all, delete-orphan")
    attendance_records = relationship("Attendance", back_populates="student", cascade="all, delete-orphan")
    calls = relationship("Call", back_populates="student", cascade="all, delete-orphan")


class Parent(Base):
    """Parent/Guardian information linked to a student."""
    __tablename__ = "parents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    parent_name = Column(String(200), nullable=False)
    parent_phone = Column(String(20), nullable=False, index=True)
    created_at = Column(DateTime, server_default=func.now())

    # Relationships
    student = relationship("Student", back_populates="parents")


class Attendance(Base):
    """Daily attendance records."""
    __tablename__ = "attendance"

    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    date = Column(Date, nullable=False)
    status = Column(String(20), nullable=False, default="absent")  # absent, present, late
    created_at = Column(DateTime, server_default=func.now())

    # Relationships
    student = relationship("Student", back_populates="attendance_records")

    __table_args__ = (
        UniqueConstraint("student_id", "date", name="uq_student_date"),
    )


class Call(Base):
    """Phone call records."""
    __tablename__ = "calls"

    id = Column(Integer, primary_key=True, autoincrement=True)
    call_id = Column(String(100), unique=True, nullable=False, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    phone_number = Column(String(20), nullable=False)
    status = Column(String(20), nullable=False, default=CallStatus.PENDING.value)
    attempt = Column(Integer, nullable=False, default=1)
    zadarma_call_id = Column(String(100), nullable=True)
    started_at = Column(DateTime, nullable=True)
    answered_at = Column(DateTime, nullable=True)
    ended_at = Column(DateTime, nullable=True)
    duration_seconds = Column(Integer, nullable=True)
    absence_reason = Column(Text, nullable=True)
    action = Column(Text, nullable=True)
    reason_confirmed = Column(Boolean, default=False)
    call_direction = Column(String(10), nullable=False, default="OUTBOUND")  # OUTBOUND or INBOUND
    call_disposition = Column(String(30), nullable=True)  # completed, parent_confirmed, callback_requested, parent_busy, no_answer, rejected, failed, unclear_reason, wrong_person
    transcript = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

    # Relationships
    student = relationship("Student", back_populates="calls")
    messages = relationship("ConversationMessage", back_populates="call", cascade="all, delete-orphan")
    result = relationship("CallResult", back_populates="call", uselist=False, cascade="all, delete-orphan")


class ConversationMessage(Base):
    """Individual messages in a call conversation."""
    __tablename__ = "conversation_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    call_id = Column(Integer, ForeignKey("calls.id"), nullable=False)
    role = Column(String(20), nullable=False)  # "agent" or "parent"
    content = Column(Text, nullable=False)
    audio_url = Column(String(500), nullable=True)
    timestamp = Column(DateTime, server_default=func.now())
    state = Column(String(30), nullable=True)  # ConversationState value

    # Relationships
    call = relationship("Call", back_populates="messages")


class CallResult(Base):
    """Final result of a completed call."""
    __tablename__ = "call_results"

    id = Column(Integer, primary_key=True, autoincrement=True)
    call_id = Column(Integer, ForeignKey("calls.id"), nullable=False, unique=True)
    absence_reason = Column(Text, nullable=True)
    reason_confirmed = Column(Boolean, default=False)
    parent_name = Column(String(200), nullable=True)
    call_duration_seconds = Column(Integer, nullable=True)
    total_turns = Column(Integer, default=0)
    summary = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    # Relationships
    call = relationship("Call", back_populates="result")


class AttendanceEnquiry(Base):
    """Inbound call enquiry records — parent callbacks."""
    __tablename__ = "attendance_enquiries"

    id = Column(Integer, primary_key=True, autoincrement=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    call_id = Column(Integer, ForeignKey("calls.id"), nullable=True)
    enquiry_id = Column(String(100), unique=True, nullable=False, index=True)
    call_direction = Column(String(10), nullable=False, default="INBOUND")
    absent_reason_category = Column(String(50), nullable=True)  # HEALTH, FUNCTION, BUNKED, UNKNOWN
    parent_raw_transcript = Column(Text, nullable=True)
    call_timestamp = Column(DateTime, server_default=func.now())
    parent_phone = Column(String(20), nullable=True, index=True)
    student_name = Column(String(200), nullable=True)
    parent_name = Column(String(200), nullable=True)
    branch = Column(String(100), nullable=True)
    year = Column(String(20), nullable=True)
    section = Column(String(10), nullable=True)
    call_status = Column(String(20), nullable=True, default="completed")
    created_at = Column(DateTime, server_default=func.now())

    # Relationships
    student = relationship("Student")
    call = relationship("Call")
