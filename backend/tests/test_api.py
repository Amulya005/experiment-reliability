from fastapi.testclient import TestClient
import pytest

from backend.app.main import app

client = TestClient(app)


def test_health_endpoint():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def _sensitivity_csv() -> str:
    return (
        "assigned_treatment,exposed_treatment,converted\n"
        + "0,0,1\n" * 8
        + "0,0,0\n" * 72
        + "0,0,\n" * 20
        + "1,1,1\n" * 12
        + "1,1,0\n" * 68
        + "1,1,\n" * 20
    )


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
    assert "sensitivity_analysis" not in payload


def test_audit_can_include_mnar_scenario_tipping_point_and_grid():
    response = client.post(
        "/api/audit?control_missing_conversion_rate=0.25&treatment_missing_conversion_rate=0.5",
        files={"file": ("sensitivity.csv", _sensitivity_csv(), "text/csv")},
    )

    assert response.status_code == 200, response.text
    sensitivity = response.json()["sensitivity_analysis"]
    assert sensitivity["assumption_scenario"]["risk_difference"] == pytest.approx(0.09)
    assert sensitivity["assumption_scenario"]["assumptions"] == {
        "control_missing_conversion_rate": 0.25,
        "treatment_missing_conversion_rate": 0.5,
    }
    assert sensitivity["tipping_point"]["status"] == "tipping_point_exists"
    assert sensitivity["tipping_point"]["treatment_missing_conversion_rate_at_zero_effect"] == pytest.approx(0.05)
    assert sensitivity["grid"]["scenario_count"] == 121
    assert len(sensitivity["grid"]["scenarios"]) == 121


def test_sensitivity_requires_both_arm_assumptions():
    response = client.post(
        "/api/audit?control_missing_conversion_rate=0.25",
        files={"file": ("sensitivity.csv", _sensitivity_csv(), "text/csv")},
    )
    assert response.status_code == 422
    assert "Provide both" in response.json()["detail"]


def test_sensitivity_rejects_out_of_range_assumptions():
    response = client.post(
        "/api/audit?control_missing_conversion_rate=0.25&treatment_missing_conversion_rate=1.2",
        files={"file": ("sensitivity.csv", _sensitivity_csv(), "text/csv")},
    )
    assert response.status_code == 422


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
