from fastapi.testclient import TestClient
import pytest

from backend.app.main import app

client = TestClient(app)


def _binary_stratified_csv() -> str:
    rows = ["assigned_treatment,exposed_treatment,stratum,converted"]
    for stratum, arms in {
        "A": {0: (180, 18), 1: (20, 4)},
        "B": {0: (20, 16), 1: (180, 162)},
    }.items():
        for arm, (assigned_n, conversions) in arms.items():
            rows.extend([f"{arm},{arm},{stratum},1"] * conversions)
            rows.extend([f"{arm},{arm},{stratum},0"] * (assigned_n - conversions))
    return "\n".join(rows) + "\n"


def _multi_stratified_csv() -> str:
    rows = ["assigned_arm,stratum,converted"]
    values = {
        "A": {"Control": (180, 18), "Mens": (60, 12), "Womens": (60, 15)},
        "B": {"Control": (12, 10), "Mens": (54, 49), "Womens": (54, 46)},
    }
    for stratum, arms in values.items():
        for arm, (assigned_n, conversions) in arms.items():
            rows.extend([f"{arm},{stratum},1"] * conversions)
            rows.extend([f"{arm},{stratum},0"] * (assigned_n - conversions))
    return "\n".join(rows) + "\n"


def test_binary_stratified_api_returns_design_adjusted_estimate_and_distinct_methods():
    response = client.post(
        "/api/audit?allocation_design=stratified_independent",
        files={"file": ("stratified.csv", _binary_stratified_csv(), "text/csv")},
    )
    assert response.status_code == 200, response.text
    inference = response.json()["inference"]
    assert inference["allocation_design"] == "stratified_independent"
    assert inference["observed_effect"] == pytest.approx(0.10)
    assert inference["test_method"] == "stratified_cmh_score_test"
    assert inference["confidence_interval_method"] == "stratified_weighted_risk_difference_wald"
    assert inference["standardization_weights"] == {"A": 0.5, "B": 0.5}


def test_multi_arm_blocked_api_returns_stratified_global_and_pairwise_inference():
    response = client.post(
        "/api/audit?control_arm=Control&allocation_design=blocked_fixed_size",
        files={"file": ("blocked.csv", _multi_stratified_csv(), "text/csv")},
    )
    assert response.status_code == 200, response.text
    analysis = response.json()["multi_arm_analysis"]
    assert analysis["allocation_design"] == "blocked_fixed_size"
    assert analysis["omnibus"]["method"] == "stratified_wald_omnibus"
    assert all(x["test_method"] == "stratified_cmh_score_test" for x in analysis["planned_control_comparisons"])
