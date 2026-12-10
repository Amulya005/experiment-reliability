from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

from backend.app.main import app

client = TestClient(app)


def test_audit_returns_privacy_preserving_unit_integrity_and_reproducibility_evidence():
    csv = (
        "participant_id,assigned_treatment,exposed_treatment,converted\n"
        "unit-1,0,0,0\n"
        "unit-1,1,1,1\n"
        "unit-2,0,0,0\n"
        "unit-3,1,1,1\n"
        "unit-4,0,0,0\n"
        "unit-5,1,1,0\n"
    )
    response = client.post(
        "/api/audit",
        files={"file": ("units.csv", csv, "text/csv")},
    )
    assert response.status_code == 200, response.text
    payload = response.json()

    unit_audit = payload["participant_unit_audit"]
    assert unit_audit["status"] == "detected"
    assert unit_audit["unique_units"] == 5
    assert unit_audit["duplicate_identifier_groups"] == 1
    assert unit_audit["conflicting_assignment_groups"] == 1
    assert unit_audit["conflicting_stratum_groups"] is None
    assert unit_audit["conflicting_observed_outcome_groups"] == 1
    assert "unit-1" not in str(unit_audit)

    manifest = payload["reproducibility_manifest"]
    assert manifest["hash_algorithm"].startswith("SHA-256")
    assert len(manifest["dataset_sha256"]) == 64
    assert len(manifest["manifest_sha256"]) == 64
    assert manifest["row_count"] == 6
    assert manifest["analysis_configuration"]["allocation_design"] == "independent"
    assert manifest["software"]["application"] == "0.4.0"

    second_opinion = payload["second_opinion"]
    assert second_opinion["status"] == "not_applicable"
    assert "unit-1" not in str(payload)


def test_audit_marks_unit_integrity_not_run_without_randomized_unit_identifier():
    csv = (
        "assigned_treatment,exposed_treatment,converted\n"
        "0,0,0\n0,0,0\n0,0,1\n"
        "1,1,0\n1,1,1\n1,1,1\n"
    )
    response = client.post(
        "/api/audit",
        files={"file": ("no-id.csv", csv, "text/csv")},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["participant_unit_audit"]["status"] == "not_run"
    assert payload["reproducibility_manifest"]["row_count"] == 6


def test_audit_rejects_blank_randomized_unit_identifiers():
    csv = (
        "participant_id,assigned_treatment,converted\n"
        "unit-1,0,0\n"
        ",1,1\n"
    )
    response = client.post(
        "/api/audit",
        files={"file": ("blank-id.csv", csv, "text/csv")},
    )
    assert response.status_code == 422
    assert "participant_id" in response.json()["detail"]


def test_stratified_api_returns_crude_versus_standardized_second_opinion():
    rows = ["assigned_treatment,stratum,converted"]
    values = {
        "A": {0: (180, 18), 1: (20, 4)},
        "B": {0: (20, 16), 1: (180, 162)},
    }
    for stratum, arms in values.items():
        for arm, (assigned_n, conversions) in arms.items():
            rows.extend([f"{arm},{stratum},1"] * conversions)
            rows.extend([f"{arm},{stratum},0"] * (assigned_n - conversions))

    response = client.post(
        "/api/audit?allocation_design=stratified_independent",
        files={"file": ("stratified-second-opinion.csv", "\n".join(rows) + "\n", "text/csv")},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    comparison = payload["second_opinion"]["comparisons"][0]
    assert payload["second_opinion"]["status"] == "available"
    assert comparison["crude_effect"] == pytest.approx(0.66)
    assert comparison["design_standardized_effect"] == pytest.approx(0.10)
    assert comparison["standardized_minus_crude"] == pytest.approx(-0.56)


def test_api_accepts_stratum_specific_allocation_shares_for_stratified_audit():
    import urllib.parse

    rows = ["assigned_treatment,stratum,converted"]
    planned = {
        "East": {0: 25, 1: 75},
        "West": {0: 75, 1: 25},
    }
    for stratum, arm_counts in planned.items():
        for arm, n in arm_counts.items():
            conversions = max(1, round(n * 0.10))
            rows.extend([f"{arm},{stratum},1"] * conversions)
            rows.extend([f"{arm},{stratum},0"] * (n - conversions))

    allocation_json = '{"East":0.75,"West":0.25}'
    response = client.post(
        "/api/audit?allocation_design=stratified_independent&expected_allocation_by_stratum="
        + urllib.parse.quote(allocation_json),
        files={"file": ("stratum-shares.csv", "\n".join(rows) + "\n", "text/csv")},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    srm = next(item for item in payload["findings"] if item["id"] == "SRM")
    assert srm["status"] == "not_detected"
    assert "East" in srm["evidence"]
    assert "West" in srm["evidence"]
    assert payload["reproducibility_manifest"]["analysis_configuration"][
        "expected_allocation_by_stratum_json"
    ] == allocation_json


def test_api_rejects_per_stratum_allocation_map_with_missing_stratum_key():
    import urllib.parse

    csv = (
        "assigned_treatment,stratum,converted\n"
        + "0,East,0\n" * 20
        + "1,East,1\n" * 20
        + "0,West,0\n" * 20
        + "1,West,1\n" * 20
    )
    response = client.post(
        "/api/audit?allocation_design=stratified_independent&expected_allocation_by_stratum="
        + urllib.parse.quote('{"East":0.5}'),
        files={"file": ("stratum-shares-bad.csv", csv, "text/csv")},
    )
    assert response.status_code == 422
    assert "exactly match" in response.json()["detail"]


def test_api_preserves_leading_zeros_in_randomized_unit_identifiers():
    csv = (
        "participant_id,assigned_treatment,converted\n"
        "001,0,0\n"
        "1,1,1\n"
        "002,0,0\n"
        "2,1,1\n"
        "003,0,0\n"
        "3,1,1\n"
    )
    response = client.post(
        "/api/audit",
        files={"file": ("identifier-strings.csv", csv, "text/csv")},
    )
    assert response.status_code == 200, response.text
    audit = response.json()["participant_unit_audit"]
    assert audit["unique_units"] == 6
    assert audit["duplicate_identifier_groups"] == 0
