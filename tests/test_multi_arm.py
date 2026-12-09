import pandas as pd
import pytest

from src.statistics.multi_arm import run_multi_arm_inference, run_multi_arm_mnar_sensitivity
from src.auditing.multi_arm_audit import audit_multi_arm_experiment


def make_three_arm_data():
    rows = []
    for arm, conversions in (("Control", 10), ("Mens", 18), ("Womens", 15)):
        for i in range(100):
            rows.append({
                "assigned_arm": arm,
                "exposed_arm": arm,
                "converted": 1 if i < conversions else 0,
            })
    return pd.DataFrame(rows)


def test_multi_arm_inference_returns_omnibus_and_holm_adjusted_planned_contrasts():
    result = run_multi_arm_inference(make_three_arm_data(), control_arm="Control")
    assert len(result["arms"]) == 3
    assert result["omnibus"]["method"] == "pearson_chi_square_independence"
    assert len(result["planned_control_comparisons"]) == 2
    assert len(result["all_pairwise_secondary_comparisons"]) == 3
    assert result["planned_control_comparisons"][0]["holm_adjusted_p_value"] >= result["planned_control_comparisons"][0]["p_value"]
    mens = next(x for x in result["planned_control_comparisons"] if x["arm_a"] == "Mens")
    assert mens["risk_difference"] == pytest.approx(0.08)
    assert mens["ci_low"] < mens["ci_high"]


def test_multi_arm_handles_missing_outcomes_and_identification_bounds():
    data = make_three_arm_data()
    data.loc[(data["assigned_arm"] == "Mens") & (data.index % 10 == 0), "converted"] = None
    result = run_multi_arm_inference(data, control_arm="Control")
    mens = next(x for x in result["arms"] if x["arm"] == "Mens")
    assert mens["missing_n"] == 10
    contrast = next(x for x in result["planned_control_comparisons"] if x["arm_a"] == "Mens")
    assert contrast["missing_outcome_bounds"]["lower"] <= contrast["risk_difference"]
    assert contrast["missing_outcome_bounds"]["upper"] >= contrast["risk_difference"]


def test_multi_arm_mnar_requires_assumption_for_each_arm_and_creates_pairwise_grids():
    data = make_three_arm_data()
    data.loc[(data["assigned_arm"] == "Mens") & (data.index % 10 == 0), "converted"] = None
    result = run_multi_arm_mnar_sensitivity(
        data,
        control_arm="Control",
        missing_conversion_rates={"Control": 0.2, "Mens": 0.5, "Womens": 0.3},
    )
    assert set(result["adjusted_conversion_rates"]) == {"Control", "Mens", "Womens"}
    assert result["pairwise_grids"]["Mens"]["scenario_count"] == 121
    assert result["comparisons_vs_control"]["Mens"]["risk_difference_vs_control"] == pytest.approx(0.11)


def test_multi_arm_rejects_missing_assumption_key():
    with pytest.raises(ValueError, match="exactly one"):
        run_multi_arm_mnar_sensitivity(
            make_three_arm_data(), "Control", {"Control": 0.2, "Mens": 0.3}
        )


def test_multi_arm_diagnostics_check_three_category_allocation_and_exposure():
    result = audit_multi_arm_experiment(
        make_three_arm_data(),
        control_arm="Control",
        expected_arm_allocation={"Control": 1 / 3, "Mens": 1 / 3, "Womens": 1 / 3},
    )
    assert result["allocation_diagnostic"]["status"] == "not_detected"
    assert result["overall_status"] == "no_major_issues_detected"
    assert len(result["findings"]) == 3


def test_multi_arm_requires_three_arms_and_valid_control():
    data = make_three_arm_data()
    with pytest.raises(ValueError, match="at least three"):
        run_multi_arm_inference(data[data.assigned_arm != "Womens"], "Control")
    with pytest.raises(ValueError, match="not found"):
        run_multi_arm_inference(data, "Missing")


def test_multi_arm_zero_missing_outcomes_is_reported_without_chi_square_failure():
    data = make_three_arm_data()
    result = run_multi_arm_inference(data, control_arm="Control")
    missingness = result["missingness_comparison"]
    assert missingness["method"] == "no_missing_outcomes"
    assert missingness["p_value"] == pytest.approx(1.0)  # Backward-compatible sentinel; no test was run.
    assert missingness["sparse_expected_cells"] is False


def test_zero_missing_outcomes_audit_does_not_show_false_sparse_cell_warning():
    result = audit_multi_arm_experiment(make_three_arm_data(), control_arm="Control")
    finding = next(x for x in result["findings"] if x["id"] == "DIFFERENTIAL_MISSING_OUTCOMES")
    assert finding["status"] == "not_detected"
    assert finding["severity"] == "info"
    assert finding["p_value"] is None
    assert "No missing outcomes" in finding["evidence"]
    assert "chi-square" not in finding["evidence"]
    assert "below five" not in finding["explanation"]
    assert "test was not needed" in finding["explanation"]


def test_multi_arm_grid_rejects_duplicate_or_out_of_range_rates():
    data = make_three_arm_data()
    assumptions = {"Control": 0.2, "Mens": 0.3, "Womens": 0.4}
    with pytest.raises(ValueError, match="unique"):
        run_multi_arm_mnar_sensitivity(data, "Control", assumptions, grid_rates=(0.0, 0.5, 0.5))
    with pytest.raises(ValueError, match="between 0 and 1"):
        run_multi_arm_mnar_sensitivity(data, "Control", assumptions, grid_rates=(0.0, 1.1))



def test_exposure_diagnostic_accepts_distinct_no_delivery_label():
    data = make_three_arm_data()
    data.loc[(data["assigned_arm"] == "Mens") & (data.index % 10 == 0), "exposed_arm"] = "Not Delivered"
    result = audit_multi_arm_experiment(data, control_arm="Control")
    finding = next(x for x in result["findings"] if x["id"] == "ASSIGNMENT_EXPOSURE_MISMATCH")
    assert finding["status"] == "detected"
    assert "Not Delivered" not in finding["evidence"]  # Evidence intentionally reports mismatch count/rate.
    assert "10/300" in finding["evidence"]


def make_stratified_three_arm_data():
    rows = []
    for stratum in ("East", "West"):
        for arm in ("Control", "Mens", "Womens"):
            for i in range(30):
                rows.append({"assigned_arm": arm, "stratum": stratum, "converted": int(i < 5)})
    return pd.DataFrame(rows)


def test_fixed_size_allocation_uses_exact_planned_counts_without_p_value():
    data = make_three_arm_data()
    result = audit_multi_arm_experiment(
        data, "Control", expected_arm_allocation={"Control": 1 / 3, "Mens": 1 / 3, "Womens": 1 / 3},
        allocation_design="fixed_size",
    )
    diagnostic = result["allocation_diagnostic"]
    assert diagnostic["method"] == "exact_fixed_size_count_check"
    assert diagnostic["status"] == "not_detected"
    assert diagnostic["p_value"] is None


def test_stratified_independent_allocation_combines_within_stratum_tests():
    data = make_stratified_three_arm_data()
    result = audit_multi_arm_experiment(
        data, "Control", expected_arm_allocation={"Control": 1 / 3, "Mens": 1 / 3, "Womens": 1 / 3},
        allocation_design="stratified_independent",
    )
    diagnostic = result["allocation_diagnostic"]
    assert diagnostic["method"] == "stratum_conditional_pearson_goodness_of_fit"
    assert diagnostic["degrees_of_freedom"] == 4
    assert diagnostic["status"] == "not_detected"
    assert diagnostic["p_value"] == pytest.approx(1.0)


def test_blocked_fixed_size_checks_exact_counts_inside_each_block():
    data = make_stratified_three_arm_data()
    result = audit_multi_arm_experiment(
        data, "Control", expected_arm_allocation={"Control": 1 / 3, "Mens": 1 / 3, "Womens": 1 / 3},
        allocation_design="blocked_fixed_size",
    )
    assert result["allocation_diagnostic"]["status"] == "not_detected"
    data.loc[(data["stratum"] == "East") & (data["assigned_arm"] == "Mens"), "assigned_arm"] = "Womens"
    changed = audit_multi_arm_experiment(
        data, "Control", expected_arm_allocation={"Control": 1 / 3, "Mens": 1 / 3, "Womens": 1 / 3},
        allocation_design="blocked_fixed_size",
    )
    assert changed["allocation_diagnostic"]["status"] == "detected"
    assert changed["allocation_diagnostic"]["mismatched_blocks"] == ["East"]
    assert changed["multi_arm_analysis"]["design_inference_status"] == "not_estimable"
    assert "not a substitute for design-adjusted inference" in changed["multi_arm_analysis"]["inference_note"]


def test_stratified_design_requires_stratum_column_and_known_design():
    with pytest.raises(ValueError, match="requires a 'stratum' column"):
        audit_multi_arm_experiment(
            make_three_arm_data(), "Control", allocation_design="stratified_independent"
        )
    with pytest.raises(ValueError, match="allocation_design must be one of"):
        audit_multi_arm_experiment(make_three_arm_data(), "Control", allocation_design="clustered")
