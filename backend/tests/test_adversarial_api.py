from __future__ import annotations

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.app import main
from backend.app.main import app

client = TestClient(app)


def upload_csv(text: str, filename: str = "scenario.csv"):
    return client.post(
        "/api/audit?expected_allocation_ratio=0.5&alpha=0.05",
        files={"file": (filename, text, "text/csv")},
    )


def balanced_frame(n_per_arm: int = 100) -> pd.DataFrame:
    control_conversions = max(1, n_per_arm // 10)
    treatment_conversions = max(1, (3 * n_per_arm) // 20)
    return pd.DataFrame({
        "assigned_treatment": [0] * n_per_arm + [1] * n_per_arm,
        "exposed_treatment": [0] * n_per_arm + [1] * n_per_arm,
        "converted": (
            [0] * (n_per_arm - control_conversions) + [1] * control_conversions
            + [0] * (n_per_arm - treatment_conversions) + [1] * treatment_conversions
        ),
    })


def test_srm_fault_is_detected_by_api():
    frame = pd.DataFrame({
        "assigned_treatment": [0] * 50 + [1] * 150,
        "exposed_treatment": [0] * 50 + [1] * 150,
        "converted": [0] * 180 + [1] * 20,
    })
    response = upload_csv(frame.to_csv(index=False))
    assert response.status_code == 200, response.text
    payload = response.json()
    srm = next(item for item in payload["findings"] if item["id"] == "SRM")
    assert srm["status"] == "detected"
    assert payload["overall_status"] == "review_required"


def test_exposure_mismatch_fault_is_detected_by_api():
    frame = balanced_frame(100)
    frame.loc[:19, "exposed_treatment"] = 1 - frame.loc[:19, "assigned_treatment"]
    response = upload_csv(frame.to_csv(index=False))
    assert response.status_code == 200, response.text
    payload = response.json()
    finding = next(item for item in payload["findings"] if item["id"] == "ASSIGNMENT_EXPOSURE_MISMATCH")
    assert finding["status"] == "detected"
    assert "20/200" in finding["evidence"]
    assert payload["overall_status"] == "review_required"


def test_differential_missingness_fault_is_detected_by_api():
    frame = balanced_frame(100)
    frame.loc[100:139, "converted"] = float("nan")
    response = upload_csv(frame.to_csv(index=False))
    assert response.status_code == 200, response.text
    payload = response.json()
    finding = next(item for item in payload["findings"] if item["id"] == "DIFFERENTIAL_MISSING_OUTCOMES")
    assert finding["status"] == "detected"
    assert payload["missing_outcomes"] == 40
    assert payload["overall_status"] == "review_required"


def test_clean_balanced_scenario_has_no_detected_findings():
    response = upload_csv(balanced_frame(100).to_csv(index=False))
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["overall_status"] == "no_major_issues_detected"
    assert payload["detected_finding_count"] == 0
    assert payload["not_run_finding_count"] == 0
    assert all(item["status"] == "not_detected" for item in payload["findings"])


def test_missing_exposure_is_reported_as_not_run_not_clean():
    frame = balanced_frame(100).drop(columns=["exposed_treatment"])
    response = upload_csv(frame.to_csv(index=False))
    assert response.status_code == 200, response.text
    payload = response.json()
    finding = next(item for item in payload["findings"] if item["id"] == "ASSIGNMENT_EXPOSURE_MISMATCH")
    assert finding["status"] == "not_run"
    assert payload["overall_status"] == "incomplete_checks"
    assert payload["not_run_finding_count"] == 1


@pytest.mark.parametrize("bad_value", ["2", "-1", "yes", "not-a-number"])
def test_invalid_assignment_values_are_rejected(bad_value):
    csv = f"assigned_treatment,converted\n0,0\n{bad_value},1\n1,0\n"
    response = upload_csv(csv)
    assert response.status_code == 422
    assert "assigned_treatment" in response.json()["detail"]


@pytest.mark.parametrize("bad_value", ["2", "-1", "yes", "not-a-number"])
def test_invalid_conversion_values_are_rejected(bad_value):
    csv = f"assigned_treatment,converted\n0,0\n1,{bad_value}\n"
    response = upload_csv(csv)
    assert response.status_code == 422
    assert "converted" in response.json()["detail"]


def test_all_missing_outcomes_in_one_arm_are_rejected():
    frame = balanced_frame(10)
    frame.loc[10:19, "converted"] = float("nan")
    response = upload_csv(frame.to_csv(index=False))
    assert response.status_code == 422
    assert "Each arm must contain at least one observed outcome" in response.json()["detail"]


def test_csv_with_extra_columns_is_rejected():
    frame = balanced_frame(10)
    frame["email"] = "person@example.com"
    response = upload_csv(frame.to_csv(index=False))
    assert response.status_code == 422
    assert "Unsupported columns" in response.json()["detail"]


def test_non_csv_extension_is_rejected():
    response = client.post(
        "/api/audit",
        files={"file": ("experiment.txt", "a,b\n1,2\n", "text/plain")},
    )
    assert response.status_code == 415


def test_empty_csv_is_rejected():
    response = client.post(
        "/api/audit",
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert response.status_code == 422


def test_row_limit_is_enforced(monkeypatch):
    monkeypatch.setattr(main, "MAX_ROWS", 3)
    csv = "assigned_treatment,converted\n0,0\n0,1\n1,0\n1,1\n"
    response = upload_csv(csv)
    assert response.status_code == 413
    assert "row limit" in response.json()["detail"]


def test_upload_size_limit_is_enforced(monkeypatch):
    monkeypatch.setattr(main, "MAX_UPLOAD_BYTES", 32)
    csv = "assigned_treatment,converted\n" + "0,0\n" * 20
    response = upload_csv(csv)
    assert response.status_code == 413
    assert "upload size" in response.json()["detail"]


def test_report_contains_aggregates_not_row_level_records():
    response = upload_csv(balanced_frame(10).to_csv(index=False))
    assert response.status_code == 200
    payload = response.json()
    assert "privacy" in payload
    assert "user_id" not in payload
    assert "records" not in payload


def test_api_returns_missing_outcome_bounds_and_assigned_counts():
    frame = balanced_frame(100)
    frame.loc[100:119, "converted"] = float("nan")
    response = upload_csv(frame.to_csv(index=False))
    assert response.status_code == 200, response.text
    inference = response.json()["inference"]
    assert inference["control_assigned_n"] == 100
    assert inference["treatment_assigned_n"] == 100
    assert inference["treatment_missing_n"] == 20
    assert inference["estimate_label"] == "Complete-case effect"
    assert inference["missing_outcome_bounds"]["lower"] <= inference["complete_case_effect"]
    assert inference["missing_outcome_bounds"]["upper"] >= inference["complete_case_effect"]
