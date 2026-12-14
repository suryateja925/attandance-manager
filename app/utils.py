"""Utility functions: phone validation, logging, and common helpers."""

import sys
import re
import structlog
from typing import Optional


def _safe_render(logger, method_name: str, event_dict: dict) -> str:
    """Unicode-safe final renderer that avoids Windows cp1252 encoding errors."""
    parts = []
    for key, value in event_dict.items():
        try:
            v = str(value)
        except (UnicodeEncodeError, UnicodeDecodeError):
            v = repr(value)
        parts.append(f"{key}={v}")
    return " ".join(parts)


def setup_logging():
    """Configure structured logging with structlog."""
    # Force stdout/stderr to UTF-8 on Windows
    if sys.platform == "win32":
        for s in ("stdout", "stderr"):
            stream = getattr(sys, s)
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="replace")

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            _safe_render,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(structlog.get_config().get("log_level", 20)),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


def mask_phone(phone: str) -> str:
    """Mask phone number for logging: +91987654****."""
    if not phone or len(phone) < 6:
        return phone
    return phone[:5] + "*" * (len(phone) - 5)


def mask_secret(value: str, visible: int = 4) -> str:
    """Mask a secret value, showing only first `visible` characters."""
    if not value or len(value) <= visible:
        return "****"
    return value[:visible] + "*" * (len(value) - visible)


def validate_phone_e164(phone: str) -> tuple[bool, Optional[str]]:
    """
    Validate phone number in E.164 format.
    
    Returns (is_valid, error_message).
    Accepts formats:
      - +919876543210
      - 919876543210
      - 09876543210
    Normalizes to +91XXXXXXXXXX for Indian numbers.
    """
    if not phone:
        return False, "Phone number is empty"

    # Strip spaces and dashes
    cleaned = phone.strip().replace(" ", "").replace("-", "")

    # If starts with +, it's already E.164-ish
    if cleaned.startswith("+"):
        if re.match(r"^\+\d{10,15}$", cleaned):
            return True, None
        return False, f"Invalid E.164 format: {phone}"

    # If starts with 91 and has 12 digits, add +
    if cleaned.startswith("91") and len(cleaned) == 12:
        return True, None

    # If 10 digits starting with 6-9, assume Indian mobile
    if re.match(r"^[6-9]\d{9}$", cleaned):
        return True, None

    # If starts with 0 and 11 digits, remove leading 0 and treat as Indian
    if cleaned.startswith("0") and len(cleaned) == 11:
        return True, None

    return False, f"Could not validate phone number: {phone}"


def normalize_phone(phone: str) -> str:
    """Normalize phone number to E.164 format."""
    cleaned = phone.strip().replace(" ", "").replace("-", "")

    if cleaned.startswith("+"):
        return cleaned

    if cleaned.startswith("91") and len(cleaned) == 12:
        return "+" + cleaned

    if re.match(r"^[6-9]\d{9}$", cleaned):
        return "+91" + cleaned

    if cleaned.startswith("0") and len(cleaned) == 11:
        return "+91" + cleaned[1:]

    return "+" + cleaned


def generate_call_id(student_id: str) -> str:
    """Generate a unique call ID."""
    import uuid
    from datetime import datetime, timezone
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    short_uuid = uuid.uuid4().hex[:8]
    return f"CALL_{student_id}_{timestamp}_{short_uuid}"
