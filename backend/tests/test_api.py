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



def _three_arm_csv() -> str:
    rows = ["assigned_arm,exposed_arm,converted"]
    for arm, conversions in (("No E-Mail", 10), ("Mens E-Mail", 18), ("Womens E-Mail", 15)):
        rows.extend([f"{arm},{arm},1"] * conversions)
        rows.extend([f"{arm},{arm},0"] * (100 - conversions))
    return "\n".join(rows) + "\n"


def test_three_arm_endpoint_returns_omnibus_and_adjusted_pairwise_results():
    response = client.post(
        "/api/audit?control_arm=No%20E-Mail&expected_arm_allocation=%7B%22No%20E-Mail%22%3A0.3333333333%2C%22Mens%20E-Mail%22%3A0.3333333333%2C%22Womens%20E-Mail%22%3A0.3333333334%7D",
        files={"file": ("three-arm.csv", _three_arm_csv(), "text/csv")},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    analysis = payload["multi_arm_analysis"]
    assert len(analysis["arms"]) == 3
    assert analysis["omnibus"]["method"] == "pearson_chi_square_independence"
    assert len(analysis["planned_control_comparisons"]) == 2
    assert len(analysis["all_pairwise_secondary_comparisons"]) == 3
    assert analysis["planned_control_comparisons"][0]["holm_adjusted_p_value"] is not None
    assert payload["overall_status"] == "no_major_issues_detected"


def test_three_arm_endpoint_runs_arm_specific_mnar_sensitivity():
    csv = _three_arm_csv().replace("Mens E-Mail,Mens E-Mail,0\n", "Mens E-Mail,Mens E-Mail,\n", 5)
    rates = '{"No E-Mail":0.2,"Mens E-Mail":0.5,"Womens E-Mail":0.3}'
    import urllib.parse
    response = client.post(
        "/api/audit?control_arm=No%20E-Mail&missing_conversion_rates=" + urllib.parse.quote(rates),
        files={"file": ("three-arm-mnar.csv", csv, "text/csv")},
    )
    assert response.status_code == 200, response.text
    sensitivity = response.json()["multi_arm_analysis"]["sensitivity_analysis"]
    assert set(sensitivity["adjusted_conversion_rates"]) == {"No E-Mail", "Mens E-Mail", "Womens E-Mail"}
    assert sensitivity["pairwise_grids"]["Mens E-Mail"]["scenario_count"] == 121


def test_three_arm_requires_control_label():
    response = client.post(
        "/api/audit",
        files={"file": ("three-arm.csv", _three_arm_csv(), "text/csv")},
    )
    assert response.status_code == 422
    assert "control_arm" in response.json()["detail"]


def test_multi_arm_rejects_invalid_allocation_json_and_mixed_schema():
    import urllib.parse
    csv = _three_arm_csv()
    response = client.post(
        "/api/audit?control_arm=No%20E-Mail&expected_arm_allocation=" + urllib.parse.quote("null"),
        files={"file": ("three-arm.csv", csv, "text/csv")},
    )
    assert response.status_code == 422
    mixed = csv.replace("assigned_arm,exposed_arm,converted", "assigned_arm,exposed_arm,assigned_treatment,converted")
    mixed = mixed.replace("No E-Mail,No E-Mail,", "No E-Mail,No E-Mail,0,")
    mixed = mixed.replace("Mens E-Mail,Mens E-Mail,", "Mens E-Mail,Mens E-Mail,1,")
    mixed = mixed.replace("Womens E-Mail,Womens E-Mail,", "Womens E-Mail,Womens E-Mail,1,")
    response = client.post(
        "/api/audit?control_arm=No%20E-Mail",
        files={"file": ("mixed-schema.csv", mixed, "text/csv")},
    )
    assert response.status_code == 422
    assert "do not mix" in response.json()["detail"]



def test_three_arm_endpoint_accepts_unassigned_exposure_label_and_flags_mismatch():
    csv = _three_arm_csv().replace(
        "Mens E-Mail,Mens E-Mail,1\n",
        "Mens E-Mail,Not Delivered,1\n",
        5,
    )
    response = client.post(
        "/api/audit?control_arm=No%20E-Mail",
        files={"file": ("three-arm-exposure.csv", csv, "text/csv")},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    finding = next(item for item in payload["findings"] if item["id"] == "ASSIGNMENT_EXPOSURE_MISMATCH")
    assert finding["status"] == "detected"
    assert "5/300 records" in finding["evidence"]

def test_two_arm_endpoint_supports_stratified_independent_allocation_diagnostic():
    rows = ["assigned_treatment,stratum,converted"]
    for stratum in ("East", "West"):
        for arm, conversions in ((0, 10), (1, 10)):
            rows.extend([f"{arm},{stratum},1"] * conversions)
            rows.extend([f"{arm},{stratum},0"] * 20)
    response = client.post(
        "/api/audit?allocation_design=stratified_independent&expected_allocation_ratio=0.5",
        files={"file": ("binary-stratified.csv", "\n".join(rows) + "\n", "text/csv")},
    )
    assert response.status_code == 200, response.text
    srm = next(item for item in response.json()["findings"] if item["id"] == "SRM")
    assert srm["status"] == "not_detected"
    assert "2 strata" in srm["evidence"]


def test_three_arm_endpoint_supports_stratified_independent_allocation_diagnostic():
    import urllib.parse
    rows = ["assigned_arm,stratum,converted"]
    for stratum in ("East", "West"):
        for arm, conversions in (("Control", 10), ("Mens", 10), ("Womens", 10)):
            rows.extend([f"{arm},{stratum},1"] * conversions)
            rows.extend([f"{arm},{stratum},0"] * 20)
    allocation = '{"Control":0.3333333333,"Mens":0.3333333333,"Womens":0.3333333334}'
    params = "control_arm=Control&allocation_design=stratified_independent&expected_arm_allocation=" + urllib.parse.quote(allocation)
    response = client.post(
        "/api/audit?" + params,
        files={"file": ("stratified.csv", "\n".join(rows) + "\n", "text/csv")},
    )
    assert response.status_code == 200, response.text
    diagnostic = response.json()["allocation_diagnostic"]
    assert diagnostic["method"] == "stratum_conditional_pearson_goodness_of_fit"
    assert diagnostic["degrees_of_freedom"] == 4
    assert diagnostic["status"] == "not_detected"


def _randomization_inference_csv(include_strata: bool = True, include_missing: bool = False) -> str:
    header = "assigned_arm,stratum,converted" if include_strata else "assigned_arm,converted"
    rows = [header]
    assignments = [
        ("Control", "East", 0), ("Mens", "East", 1), ("Womens", "East", 0),
        ("Control", "West", 0), ("Mens", "West", 1), ("Womens", "West", 0),
    ]
    for index, (arm, stratum, outcome) in enumerate(assignments):
        value = "" if include_missing and index == 0 else str(outcome)
        row = f"{arm},{stratum},{value}" if include_strata else f"{arm},{value}"
        rows.append(row)
    return "\n".join(rows) + "\n"


@pytest.mark.parametrize(
    ("design", "has_strata", "expected_scope"),
    [
        ("independent", False, "overall_arm_counts"),
        ("fixed_size", False, "overall_arm_counts"),
        ("stratified_independent", True, "within_stratum_arm_counts"),
        ("blocked_fixed_size", True, "within_stratum_arm_counts"),
    ],
)
def test_multi_arm_randomization_inference_supports_each_design(design, has_strata, expected_scope):
    csv = _randomization_inference_csv(include_strata=has_strata)
    response = client.post(
        f"/api/audit?control_arm=Control&allocation_design={design}&randomization_inference=true",
        files={"file": ("randomization.csv", csv, "text/csv")},
    )
    assert response.status_code == 200, response.text
    result = response.json()["multi_arm_analysis"]["randomization_inference"]
    assert result["allocation_design"] == design
    assert result["conditioning_scope"] == expected_scope
    assert result["used_method"] == "exact"
    assert result["assignment_space_size"] >= 1
    assert 0 <= result["p_value"] <= 1
    assert result["test_type"] == "omnibus_fisher_sharp_null"


def test_multi_arm_randomization_inference_supports_reproducible_monte_carlo():
    csv = _randomization_inference_csv(include_strata=False)
    url = (
        "/api/audit?control_arm=Control&randomization_inference=true"
        "&randomization_method=monte_carlo&randomization_resamples=499&randomization_seed=77"
    )
    first = client.post(url, files={"file": ("randomization.csv", csv, "text/csv")})
    second = client.post(url, files={"file": ("randomization.csv", csv, "text/csv")})
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    a = first.json()["multi_arm_analysis"]["randomization_inference"]
    b = second.json()["multi_arm_analysis"]["randomization_inference"]
    assert a["used_method"] == "monte_carlo"
    assert a["p_value"] == b["p_value"]
    assert a["exceedance_count"] == b["exceedance_count"]


def test_multi_arm_randomization_inference_rejects_missing_outcomes():
    csv = _randomization_inference_csv(include_strata=False, include_missing=True)
    response = client.post(
        "/api/audit?control_arm=Control&randomization_inference=true",
        files={"file": ("randomization-missing.csv", csv, "text/csv")},
    )
    assert response.status_code == 422
    assert "fully observed" in response.json()["detail"]


def test_randomization_inference_is_rejected_for_two_arm_schema():
    csv = "assigned_treatment,converted\n0,0\n0,1\n1,0\n1,1\n"
    response = client.post(
        "/api/audit?randomization_inference=true",
        files={"file": ("binary.csv", csv, "text/csv")},
    )
    assert response.status_code == 422
    assert "only for multi-arm" in response.json()["detail"]


def test_randomization_inference_rejects_negative_seed_at_api_boundary():
    csv = _randomization_inference_csv(include_strata=False)
    response = client.post(
        "/api/audit?control_arm=Control&randomization_inference=true&randomization_seed=-1",
        files={"file": ("randomization.csv", csv, "text/csv")},
    )
    assert response.status_code == 422
