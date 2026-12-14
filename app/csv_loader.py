"""CSV import: validate, parse, and import student attendance data.

Supports TWO CSV formats:

1. Original format (10 columns):
   student_id, name, gender, parent_name, parent_phone,
   branch, year, section, attendance_date, attendance_status

2. Simplified frontend format (5 columns):
   student_name, parent_name, parent_phone, attendance_percentage, today_absent

Export CSV adds (per-call result fields, no transcript):
  reason, call_status, call_disposition, call_id
"""

import csv
import io
from datetime import datetime, date
from typing import Optional

try:
    import openpyxl
except ImportError:
    openpyxl = None

import structlog
from sqlalchemy.orm import Session

from app.models import Student, Parent, Attendance
from app.utils import validate_phone_e164, normalize_phone

logger = structlog.get_logger(__name__)

# Original format columns (case-insensitive matching)
ORIGINAL_COLUMNS = [
    "student_id",
    "name",
    "parent_name",
    "parent_phone",
    "attendance_date",
    "attendance_status",
]

# Simplified frontend format columns
SIMPLIFIED_COLUMNS = [
    "student_name",
    "parent_name",
    "parent_phone",
    "attendance_percentage",
    "today_absent",
]

OPTIONAL_COLUMNS = [
    "gender",
    "branch",
    "year",
    "section",
]


class CSVImportResult:
    """Result of a CSV import operation."""

    def __init__(self):
        self.total_rows: int = 0
        self.absent_count: int = 0
        self.present_count: int = 0
        self.successful: int = 0
        self.failed: int = 0
        self.duplicates: int = 0
        self.errors: list[dict] = []
        self.students_imported: list[dict] = []

    def to_dict(self) -> dict:
        return {
            "total_rows": self.total_rows,
            "absent_count": self.absent_count,
            "present_count": self.present_count,
            "successful": self.successful,
            "failed": self.failed,
            "duplicates": self.duplicates,
            "errors": self.errors,
            "students_imported": self.students_imported,
        }


def normalize_header(header: str) -> str:
    return header.strip().lower().replace(" ", "_")


def detect_format(headers: list[str]) -> str:
    """Detect which CSV format is being used."""
    normalized = [normalize_header(h) for h in headers]
    if "student_name" in normalized and "today_absent" in normalized:
        return "simplified"
    if "student_id" in normalized and "name" in normalized:
        return "original"
    # Fallback: check what we have
    if "name" in normalized or "student_name" in normalized:
        return "simplified"  # Try simplified first
    return "unknown"


def validate_csv_columns(headers: list[str], include_format: bool = False):
    """Validate CSV columns and return a 2-tuple by default.

    Pass include_format=True to also include the detected csv format.
    """
    fmt = detect_format(headers)
    if fmt == "simplified":
        normalized = [normalize_header(h) for h in headers]
        missing = [col for col in SIMPLIFIED_COLUMNS if col not in normalized]
        if missing:
            msg = f"Missing columns for simplified format: {', '.join(missing)}"
            return (False, msg, fmt) if include_format else (False, msg)
        return (True, None, fmt) if include_format else (True, None)
    elif fmt == "original":
        normalized = [normalize_header(h) for h in headers]
        missing = [col for col in ORIGINAL_COLUMNS if col not in normalized]
        if missing:
            msg = f"Missing required columns: {', '.join(missing)}"
            return (False, msg, fmt) if include_format else (False, msg)
        return (True, None, fmt) if include_format else (True, None)
    else:
        msg = f"Unrecognized CSV format. Expected columns: {', '.join(ORIGINAL_COLUMNS)} or {', '.join(SIMPLIFIED_COLUMNS)}"
        return (False, msg, fmt) if include_format else (False, msg)


def parse_date(date_str: str) -> Optional[date]:
    formats = ["%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%m/%d/%Y"]
    for fmt in formats:
        try:
            return datetime.strptime(date_str.strip(), fmt).date()
        except (ValueError, AttributeError):
            continue
    return None


def is_absent(status_str: str) -> bool:
    return status_str.strip().lower() in ("absent", "a", "abs")


def is_today_absent(val: str) -> bool:
    """Check simplified format 'today_absent' field (Yes/No)."""
    return val.strip().lower() in ("yes", "y", "true", "1", "absent")


def import_csv(db: Session, csv_content: str) -> CSVImportResult:
    """
    Import student attendance data from CSV content.
    Supports both original and simplified formats.
    """
    result = CSVImportResult()

    try:
        reader = csv.DictReader(io.StringIO(csv_content))
    except csv.Error as e:
        logger.error("csv_parse_error", error=str(e))
        result.errors.append({"row": 0, "error": f"CSV parse error: {e}"})
        result.failed = 1
        return result

    if reader.fieldnames is None:
        result.errors.append({"row": 0, "error": "CSV has no headers"})
        result.failed = 1
        return result

    valid, error_msg, fmt = validate_csv_columns(reader.fieldnames, include_format=True)
    if not valid:
        logger.error("csv_column_error", error=error_msg)
        result.errors.append({"row": 0, "error": error_msg})
        result.failed = 1
        return result

    logger.info("csv_format_detected", format=fmt)
    header_map = {normalize_header(h): h for h in reader.fieldnames}

    # Auto-increment student ID for simplified format
    counter = 1
    today = date.today()

    for row_num, row in enumerate(reader, start=2):
        result.total_rows += 1

        try:
            def get_val(key: str, default: str = "") -> str:
                orig_key = header_map.get(key, key)
                return row.get(orig_key, row.get(key, default)).strip()

            if fmt == "simplified":
                # ── Simplified format ──
                student_id = f"S{str(counter).zfill(3)}"
                name = get_val("student_name")
                gender = get_val("gender", "")
                parent_name = get_val("parent_name")
                parent_phone = get_val("parent_phone")
                branch = get_val("branch", "")
                year = get_val("year", "")
                section = get_val("section", "")
                attendance_pct = get_val("attendance_percentage", "0")
                today_absent_str = get_val("today_absent", "Yes")

                # Parse attendance percentage
                try:
                    attendance_pct_num = float(attendance_pct)
                except (ValueError, TypeError):
                    attendance_pct_num = 0

                # Map today_absent to attendance_status
                absent_flag = is_today_absent(today_absent_str)
                att_status = "absent" if absent_flag else "present"
                parsed_date = today
            else:
                # ── Original format ──
                student_id = get_val("student_id")
                name = get_val("name")
                gender = get_val("gender", "")
                parent_name = get_val("parent_name")
                parent_phone = get_val("parent_phone")
                branch = get_val("branch", "")
                year = get_val("year", "")
                section = get_val("section", "")
                date_str = get_val("attendance_date")
                attendance_status = get_val("attendance_status")
                attendance_pct_num = 0
                absent_flag = is_absent(attendance_status)
                att_status = "absent" if absent_flag else "present"

                parsed_date = parse_date(date_str)
                if not parsed_date:
                    raise ValueError(f"Invalid attendance_date format: {date_str}")

            # Validate required fields
            if not name:
                raise ValueError("student name is empty")
            if not parent_name:
                raise ValueError("parent_name is empty")
            if not parent_phone:
                raise ValueError("parent_phone is empty")

            # Normalize phone
            phone_valid, phone_error = validate_phone_e164(parent_phone)
            if not phone_valid:
                raise ValueError(f"Invalid phone: {phone_error}")
            parent_phone = normalize_phone(parent_phone)

            if att_status == "absent":
                result.absent_count += 1
            else:
                result.present_count += 1

            # Find or create student
            existing_student = db.query(Student).filter(
                Student.student_id == student_id
            ).first()

            if existing_student:
                existing_student.student_name = name
                existing_student.gender = gender or existing_student.gender
                existing_student.department = branch or existing_student.department
                existing_student.year = year or existing_student.year
                existing_student.section = section or existing_student.section
                if attendance_pct_num > 0:
                    existing_student.attendance_percentage = attendance_pct_num
                student = existing_student

                existing_attendance = db.query(Attendance).filter(
                    Attendance.student_id == student.id,
                    Attendance.date == parsed_date,
                ).first()

                if existing_attendance:
                    existing_attendance.status = att_status
                    result.duplicates += 1
                    result.students_imported.append({
                        "student_id": student_id,
                        "name": name,
                        "gender": gender,
                        "parent_name": parent_name,
                        "parent_phone": parent_phone,
                        "branch": branch,
                        "year": year,
                        "section": section,
                        "attendance_date": str(parsed_date),
                        "attendance_status": att_status,
                        "attendance_percentage": attendance_pct_num,
                        "today_absent": "Yes" if absent_flag else "No",
                        "db_student_id": student.id,
                    })
                    counter += 1
                    continue
            else:
                student = Student(
                    student_id=student_id,
                    student_name=name,
                    gender=gender,
                    department=branch,
                    year=year,
                    section=section,
                    attendance_percentage=attendance_pct_num if attendance_pct_num > 0 else None,
                )
                db.add(student)
                db.flush()

            # Create parent record
            existing_parent = db.query(Parent).filter(
                Parent.student_id == student.id,
                Parent.parent_phone == parent_phone,
            ).first()

            if not existing_parent:
                parent = Parent(
                    student_id=student.id,
                    parent_name=parent_name,
                    parent_phone=parent_phone,
                )
                db.add(parent)

            # Create attendance record
            attendance = Attendance(
                student_id=student.id,
                date=parsed_date,
                status=att_status,
            )
            db.add(attendance)
            db.flush()

            result.successful += 1
            counter += 1

            result.students_imported.append({
                "student_id": student_id,
                "name": name,
                "gender": gender,
                "parent_name": parent_name,
                "parent_phone": parent_phone,
                "branch": branch,
                "year": year,
                "section": section,
                "attendance_date": str(parsed_date),
                "attendance_status": att_status,
                "attendance_percentage": attendance_pct_num,
                "today_absent": "Yes" if absent_flag else "No",
                "db_student_id": student.id,
            })

            logger.info(
                "csv_row_imported",
                student_id=student_id,
                name=name,
                status=att_status,
                row=row_num,
            )

        except Exception as e:
            result.failed += 1
            error_info = {"row": row_num, "error": str(e)}
            result.errors.append(error_info)
            logger.warning("csv_row_error", row=row_num, error=str(e))
            db.rollback()
            continue

    try:
        db.commit()
    except Exception as e:
        logger.error("csv_commit_error", error=str(e))
        db.rollback()
        result.errors.append({"row": 0, "error": f"Database commit failed: {e}"})

    logger.info(
        "csv_import_complete",
        format=fmt,
        total=result.total_rows,
        absent=result.absent_count,
        present=result.present_count,
        successful=result.successful,
        failed=result.failed,
        duplicates=result.duplicates,
    )
    return result


def import_xlsx(db: Session, xlsx_content: bytes) -> CSVImportResult:
    """
    Import student attendance data from an XLSX file.
    Reads the first sheet, converts to CSV, and delegates to import_csv.
    """
    if openpyxl is None:
        result = CSVImportResult()
        result.errors.append({"row": 0, "error": "openpyxl is not installed. Run: pip install openpyxl"})
        result.failed = 1
        return result

    try:
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_content), read_only=True, data_only=True)
        ws = wb.active
        if ws is None:
            result = CSVImportResult()
            result.errors.append({"row": 0, "error": "XLSX file has no sheets"})
            result.failed = 1
            return result

        # Convert XLSX to CSV text
        output = io.StringIO()
        writer = csv.writer(output)
        for row in ws.iter_rows(values_only=True):
            # Skip empty rows
            if all(cell is None or str(cell).strip() == "" for cell in row):
                continue
            writer.writerow([str(cell) if cell is not None else "" for cell in row])
        wb.close()

        csv_text = output.getvalue()
        if not csv_text.strip():
            result = CSVImportResult()
            result.errors.append({"row": 0, "error": "XLSX file is empty"})
            result.failed = 1
            return result

        logger.info("xlsx_to_csv_conversion", rows=len(csv_text.strip().splitlines()))
        return import_csv(db, csv_text)

    except Exception as e:
        logger.error("xlsx_import_error", error=str(e))
        result = CSVImportResult()
        result.errors.append({"row": 0, "error": f"XLSX parse error: {e}"})
        result.failed = 1
        return result
