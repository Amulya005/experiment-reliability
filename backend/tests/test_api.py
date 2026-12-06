from fastapi.testclient import TestClient
import pytest

from backend.app.main import app

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_audit_csv_returns_inference_and_diagnostics():
    csv = (
        "assigned_treatment,exposed_treatment,converted\n"
        + "0,0,0\n" * 90
        + "0,0,1\n" * 10
        + "1,1,0\n" * 85
        + "1,1,1\n" * 15
    )
    response = client.post(
        "/api/audit?expected_allocation_ratio=0.5&alpha=0.05",
        files={"file": ("experiment.csv", csv, "text/csv")},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["rows_received"] == 200
    assert payload["inference"]["observed_effect"] == pytest.approx(0.05)
    assert payload["inference"]["estimate_type"] == "complete_case_by_assignment"
    assert payload["inference"]["missing_outcome_bounds"]["lower"] == pytest.approx(0.05)
    assert payload["inference"]["missing_outcome_bounds"]["upper"] == pytest.approx(0.05)
    assert payload["overall_status"] in {
        "review_required", "incomplete_checks", "no_major_issues_detected"
    }
    assert len(payload["findings"]) == 3
    assert "does not persist" in payload["privacy"]


def test_audit_rejects_missing_required_column():
    response = client.post(
        "/api/audit",
        files={"file": ("bad.csv", "converted\n0\n1\n", "text/csv")},
    )
    assert response.status_code == 422
    assert "assigned_treatment" in response.json()["detail"]


def test_audit_rejects_non_csv():
    response = client.post(
        "/api/audit",
        files={"file": ("experiment.xlsx", b"not a csv", "application/octet-stream")},
    )
    assert response.status_code == 415


def test_audit_without_exposure_marks_checks_incomplete():
    csv = (
        "assigned_treatment,converted\n"
        + "0,0\n" * 90
        + "0,1\n" * 10
        + "1,0\n" * 85
        + "1,1\n" * 15
    )
    response = client.post(
        "/api/audit",
        files={"file": ("no-exposure.csv", csv, "text/csv")},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["overall_status"] == "incomplete_checks"
    assert payload["not_run_finding_count"] == 1
