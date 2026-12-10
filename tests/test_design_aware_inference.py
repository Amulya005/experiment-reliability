from __future__ import annotations

import pandas as pd
import pytest

from src.auditing.audit import audit_experiment
from src.statistics.multi_arm import run_multi_arm_inference
from src.statistics.validate_experiment import validate_experiment


def binary_strata() -> pd.DataFrame:
    rows = []
    for stratum, arms in {
        "A": {0: (180, 18), 1: (20, 4)},
        "B": {0: (20, 16), 1: (180, 162)},
    }.items():
        for arm, (assigned_n, conversions) in arms.items():
            rows.extend({"assigned_treatment": arm, "exposed_treatment": arm, "stratum": stratum, "converted": 1} for _ in range(conversions))
            rows.extend({"assigned_treatment": arm, "exposed_treatment": arm, "stratum": stratum, "converted": 0} for _ in range(assigned_n - conversions))
    return pd.DataFrame(rows)


def multi_arm_strata() -> pd.DataFrame:
    rows = []
    values = {
        "A": {"Control": (180, 18), "Mens": (60, 12), "Womens": (60, 15)},
        "B": {"Control": (12, 10), "Mens": (54, 49), "Womens": (54, 46)},
    }
    for stratum, arms in values.items():
        for arm, (assigned_n, conversions) in arms.items():
            rows.extend({"assigned_arm": arm, "stratum": stratum, "converted": 1} for _ in range(conversions))
            rows.extend({"assigned_arm": arm, "stratum": stratum, "converted": 0} for _ in range(assigned_n - conversions))
    return pd.DataFrame(rows)


def test_two_arm_stratified_estimator_avoids_simpson_reversal_and_reports_methods():
    data = binary_strata()
    result = validate_experiment(data, allocation_design="stratified_independent")
    assert result["observed_effect"] == pytest.approx(0.10)
    assert result["control_crude_rate"] == pytest.approx(34 / 200)
    assert result["treatment_crude_rate"] == pytest.approx(166 / 200)
    assert result["control_rate"] == pytest.approx(0.45)
    assert result["treatment_rate"] == pytest.approx(0.55)
    assert result["estimate_type"] == "stratified_complete_case_by_assignment"
    assert result["test_method"] == "stratified_cmh_score_test"
    assert result["confidence_interval_method"] == "stratified_weighted_risk_difference_wald"
    assert set(result["standardization_weights"]) == {"A", "B"}
    assert sum(result["standardization_weights"].values()) == pytest.approx(1.0)
    assert 0 <= result["p_value"] <= 1


def test_blocked_fixed_size_uses_same_stratified_estimand_and_audit_routes_design():
    data = binary_strata()
    result = audit_experiment(data, allocation_design="blocked_fixed_size")
    assert result["inference"]["allocation_design"] == "blocked_fixed_size"
    assert result["inference"]["observed_effect"] == pytest.approx(0.10)
    assert "Neyman" in result["inference"]["inference_note"] or "sample variances" in result["inference"]["inference_note"]


def test_stratified_binary_inference_requires_complete_strata_and_two_observations_per_arm():
    data = binary_strata().drop(columns="stratum")
    with pytest.raises(ValueError, match="requires a 'stratum' column"):
        validate_experiment(data, allocation_design="stratified_independent")

    data = binary_strata()
    data.loc[(data["stratum"] == "A") & (data["assigned_treatment"] == 1), "converted"] = None
    with pytest.raises(ValueError, match="fewer than two observed outcomes"):
        validate_experiment(data, allocation_design="blocked_fixed_size")


def test_multi_arm_stratified_analysis_uses_standardized_rates_and_covariance_aware_omnibus():
    result = run_multi_arm_inference(
        multi_arm_strata(), "Control", allocation_design="stratified_independent"
    )
    assert result["omnibus"]["method"] == "stratified_wald_omnibus"
    assert result["omnibus"]["degrees_of_freedom"] == 2
    assert 0 <= result["omnibus"]["p_value"] <= 1
    mens = next(x for x in result["planned_control_comparisons"] if x["arm_a"] == "Mens")
    assert mens["risk_difference"] == pytest.approx(
        (300 / 420) * (12 / 60 - 18 / 180) + (120 / 420) * (49 / 54 - 10 / 12)
    )
    assert mens["test_method"] == "stratified_cmh_score_test"
    assert mens["confidence_interval_method"] == "stratified_weighted_risk_difference_wald"
    mens_row = next(x for x in result["arms"] if x["arm"] == "Mens")
    assert mens_row["standardized_conversion_rate"] != pytest.approx(mens_row["conversion_rate"])
    assert "shared control arm" in result["inference_note"]
    assert len(result["all_pairwise_secondary_comparisons"]) == 3


def test_blocked_multi_arm_requires_each_arm_in_every_stratum():
    data = multi_arm_strata()
    data = data.loc[~((data["stratum"] == "A") & (data["assigned_arm"] == "Womens"))]
    with pytest.raises(ValueError, match="has no assigned participants"):
        run_multi_arm_inference(data, "Control", allocation_design="blocked_fixed_size")


def test_multi_arm_global_test_does_not_fabricate_p_value_when_covariance_is_zero():
    rows = []
    for stratum in ("East", "West"):
        for arm, outcome in (("Control", 0), ("Mens", 1), ("Womens", 0)):
            rows.extend({"assigned_arm": arm, "stratum": stratum, "converted": outcome} for _ in range(20))
    result = run_multi_arm_inference(
        pd.DataFrame(rows), "Control", allocation_design="stratified_independent"
    )
    assert result["omnibus"]["test_status"] == "not_estimable_zero_covariance"
    assert result["omnibus"]["p_value"] is None


def test_binary_audit_reports_pooled_fallback_when_stratum_support_is_missing():
    data = binary_strata()
    data = data.loc[~((data["stratum"] == "A") & (data["assigned_treatment"] == 1))].copy()
    result = audit_experiment(data, allocation_design="blocked_fixed_size")
    assert result["inference"]["design_inference_status"] == "not_estimable"
    assert result["inference"]["estimate_type"] == "pooled_fallback_not_design_adjusted"
    finding = next(x for x in result["findings"] if x["id"] == "DESIGN_AWARE_INFERENCE")
    assert finding["status"] == "not_run"
    assert "not a substitute for design-adjusted inference" in result["inference"]["inference_note"]



def test_rank_deficient_global_test_rejects_effect_outside_covariance_column_space():
    # Both treatment arms are deterministic but differ from each other. The
    # shared control arm has variation, so the covariance has rank one while
    # the two-dimensional effect vector points into its null space. A naive
    # pseudoinverse projects that effect away and can incorrectly return p=1.
    rows = []
    outcomes = {
        "Control": [1] * 10 + [0] * 10,
        "AlwaysZero": [0] * 20,
        "AlwaysOne": [1] * 20,
    }
    for arm, arm_outcomes in outcomes.items():
        rows.extend(
            {"assigned_arm": arm, "stratum": "Only", "converted": value}
            for value in arm_outcomes
        )
    result = run_multi_arm_inference(
        pd.DataFrame(rows), "Control", allocation_design="stratified_independent"
    )
    omnibus = result["omnibus"]
    assert omnibus["covariance_rank"] == 1
    assert omnibus["covariance_dimension"] == 2
    assert omnibus["effect_in_estimable_space"] is False
    assert omnibus["test_status"] == "not_estimable_effect_outside_covariance_space"
    assert omnibus["statistic"] is None
    assert omnibus["p_value"] is None
    assert omnibus["significant"] is False


def test_rank_deficient_global_test_runs_when_effect_is_in_covariance_column_space():
    rows = []
    outcomes = {
        "Control": [1] * 10 + [0] * 10,
        "TreatmentA": [0] * 20,
        "TreatmentB": [0] * 20,
    }
    for arm, arm_outcomes in outcomes.items():
        rows.extend(
            {"assigned_arm": arm, "stratum": "Only", "converted": value}
            for value in arm_outcomes
        )
    result = run_multi_arm_inference(
        pd.DataFrame(rows), "Control", allocation_design="stratified_independent"
    )
    omnibus = result["omnibus"]
    assert omnibus["covariance_rank"] == 1
    assert omnibus["effect_in_estimable_space"] is True
    assert omnibus["test_status"] == "estimated_rank_deficient"
    assert omnibus["p_value"] is not None
    assert 0 <= omnibus["p_value"] <= 1
