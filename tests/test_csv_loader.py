"""Tests for CSV import and validation."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models import Base, Student, Parent, Attendance
from app.csv_loader import import_csv, validate_csv_columns, parse_date


# Test database setup
@pytest.fixture
def db_session():
    """Create an in-memory SQLite test database."""
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    yield session
    session.close()
    Base.metadata.drop_all(bind=engine)


class TestCSVColumnValidation:
    """Test CSV column validation."""

    def test_valid_columns(self):
        columns = [
            "student_id", "name", "parent_name", "parent_phone",
            "attendance_date", "attendance_status", "gender", "branch", "year", "section",
        ]
        valid, err = validate_csv_columns(columns)
        assert valid is True
        assert err is None

    def test_missing_column(self):
        columns = ["student_id", "name", "parent_name"]
        valid, err = validate_csv_columns(columns)
        assert valid is False
        assert "Missing" in err

    def test_extra_columns_ok(self):
        columns = [
            "student_id", "name", "parent_name", "parent_phone",
            "attendance_date", "attendance_status", "gender", "branch", "year", "section",
            "extra_column",
        ]
        valid, err = validate_csv_columns(columns)
        assert valid is True


class TestDateParsing:
    """Test date parsing."""

    def test_iso_format(self):
        result = parse_date("2024-01-15")
        assert result is not None
        assert result.year == 2024
        assert result.month == 1
        assert result.day == 15

    def test_dd_mm_yyyy(self):
        result = parse_date("15/01/2024")
        assert result is not None
        assert result.day == 15

    def test_dd_mm_yyyy_with_dash(self):
        result = parse_date("15-01-2024")
        assert result is not None
        assert result.day == 15

    def test_invalid_date(self):
        result = parse_date("not-a-date")
        assert result is None

    def test_empty_date(self):
        result = parse_date("")
        assert result is None


class TestCSVImport:
    """Test CSV import with database."""

    def test_successful_import(self, db_session):
        csv_content = """student_id,name,parent_name,parent_phone,attendance_date,attendance_status,gender,branch,year,section
CS001,Test Student,Test Parent,+919876543210,2024-01-15,absent,M,CS,2nd,A
"""
        result = import_csv(db_session, csv_content)

        assert result.total_rows == 1
        assert result.successful == 1
        assert result.failed == 0
        assert result.duplicates == 0

        # Verify database
        student = db_session.query(Student).filter(Student.student_id == "CS001").first()
        assert student is not None
        assert student.student_name == "Test Student"
        assert student.gender == "M"

    def test_multiple_rows(self, db_session):
        csv_content = """student_id,name,parent_name,parent_phone,attendance_date,attendance_status,gender,branch,year,section
CS001,Student A,Parent A,+919876543210,2024-01-15,absent,F,CS,2nd,A
CS002,Student B,Parent B,+919876543211,2024-01-15,absent,M,CS,2nd,A
CS003,Student C,Parent C,+919876543212,2024-01-15,absent,F,EE,3rd,B
"""
        result = import_csv(db_session, csv_content)

        assert result.total_rows == 3
        assert result.successful == 3

    def test_invalid_phone_fails(self, db_session):
        csv_content = """student_id,name,parent_name,parent_phone,attendance_date,attendance_status,gender,branch,year,section
CS001,Bad Phone,Parent,+123,2024-01-15,absent,M,CS,2nd,A
"""
        result = import_csv(db_session, csv_content)

        assert result.total_rows == 1
        assert result.failed == 1

    def test_duplicate_student_skips(self, db_session):
        csv_content = """student_id,name,parent_name,parent_phone,attendance_date,attendance_status,gender,branch,year,section
CS001,Dup Student,Dup Parent,+919876543210,2024-01-15,absent,M,CS,2nd,A
"""
        # Import first time
        result1 = import_csv(db_session, csv_content)
        assert result1.successful == 1

        # Import same student same date — should be duplicate
        result2 = import_csv(db_session, csv_content)
        assert result2.duplicates == 1

    def test_empty_csv(self, db_session):
        csv_content = ""
        result = import_csv(db_session, csv_content)
        assert result.failed > 0 or result.total_rows == 0

    def test_missing_columns(self, db_session):
        csv_content = """wrong_column,another_wrong
data1,data2
"""
        result = import_csv(db_session, csv_content)
        assert result.failed > 0

    def test_parents_created(self, db_session):
        csv_content = """student_id,name,parent_name,parent_phone,attendance_date,attendance_status,gender,branch,year,section
CS001,With Parent,Ravi Kumar,+919876543210,2024-01-15,absent,M,CS,2nd,A
"""
        import_csv(db_session, csv_content)

        parent = db_session.query(Parent).first()
        assert parent is not None
        assert parent.parent_name == "Ravi Kumar"

    def test_attendance_created(self, db_session):
        csv_content = """student_id,name,parent_name,parent_phone,attendance_date,attendance_status,gender,branch,year,section
CS001,Att Student,Att Parent,+919876543210,2024-01-15,absent,F,CS,2nd,A
"""
        import_csv(db_session, csv_content)

        attendance = db_session.query(Attendance).first()
        assert attendance is not None
        assert attendance.status == "absent"
