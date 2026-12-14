"""Tests for API endpoints."""

import io
import pytest


class TestHealthEndpoint:
    """Test /api/health endpoint."""

    def test_health_check(self, client):
        response = client.get("/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert "timestamp" in data
        assert data["version"] == "1.0.0"


class TestStudentsEndpoint:
    """Test student-related endpoints."""

    def test_list_students_empty(self, client):
        response = client.get("/api/students")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 0
        assert data["students"] == []

    def test_student_not_found(self, client):
        response = client.get("/api/students/NONEXISTENT")
        assert response.status_code == 404

    def test_import_csv(self, client):
        csv_content = (
            "student_id,name,parent_name,parent_phone,attendance_date,"
            "attendance_status,gender,branch,year,section\n"
            "T001,Test Student,Test Parent,+919876543210,2024-01-15,"
            "absent,M,CS,2nd,A\n"
        )

        response = client.post(
            "/api/students/import",
            files={"file": ("test.csv", io.BytesIO(csv_content.encode()), "text/csv")},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["successful"] >= 1

    def test_import_non_csv_rejected(self, client):
        response = client.post(
            "/api/students/import",
            files={"file": ("test.txt", io.BytesIO(b"hello"), "text/plain")},
        )
        assert response.status_code == 400


class TestDashboardEndpoint:
    """Test dashboard endpoints."""

    def test_dashboard_stats(self, client):
        response = client.get("/api/dashboard/stats")
        assert response.status_code == 200
        data = response.json()
        assert "total_students" in data
        assert "calls_pending" in data
        assert "calls_completed" in data

    def test_dashboard_recent(self, client):
        response = client.get("/api/dashboard/recent")
        assert response.status_code == 200
        assert isinstance(response.json(), list)


class TestCallsEndpoint:
    """Test call-related endpoints."""

    def test_list_calls_empty(self, client):
        response = client.get("/api/calls")
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 0

    def test_call_not_found(self, client):
        response = client.get("/api/calls/NONEXISTENT")
        assert response.status_code == 404

    def test_start_all_calls(self, client):
        response = client.post("/api/calls/start-all")
        assert response.status_code == 200
        data = response.json()
        assert "total_pending" in data


class TestWebhookEndpoint:
    """Test Twilio webhook endpoints."""

    def test_status_webhook(self, client):
        """Test Twilio status callback."""
        response = client.post(
            "/api/webhooks/twilio/status",
            data={
                "CallSid": "CA_test123",
                "CallStatus": "completed",
                "CallDuration": "45",
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"

    def test_gather_webhook_no_call(self, client):
        """Test gather webhook with no call_id returns hangup."""
        response = client.post(
            "/api/webhooks/twilio/gather",
            data={"SpeechResult": "hello"},
        )
        assert response.status_code == 200
        assert b"Hangup" in response.content
