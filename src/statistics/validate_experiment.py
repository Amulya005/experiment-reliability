
"""Complete-case inference and missing-outcome bounds for binary outcomes."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import fisher_exact
from statsmodels.stats.proportion import (
    confint_proportions_2indep,
    proportions_ztest,
)

from src.statistics.design_aware import stratified_binary_inference


def validate_experiment(
    data: pd.DataFrame,
    alpha: float = 0.05,
    allocation_design: str = "independent",
    strata_column: str = "stratum",
) -> dict:
    """Estimate complete-case effects using the selected randomization design.

    Independent and pooled fixed-size designs retain the original pooled
    two-proportion procedure. Stratified-independent and blocked-fixed-size
    designs use a sample-population-standardized risk difference, a CMH score
    test, and a separate stratified Wald confidence interval.
    """
    if not isinstance(data, pd.DataFrame):
        raise TypeError("data must be a pandas DataFrame.")
    if not np.isfinite(alpha) or not 0 < alpha < 1:
        raise ValueError("alpha must be finite and between 0 and 1 (exclusive).")
    supported = {"independent", "fixed_size", "stratified_independent", "blocked_fixed_size"}
    if allocation_design not in supported:
        raise ValueError(f"allocation_design must be one of {sorted(supported)}.")

    required = {"assigned_treatment", "converted"}
    missing_columns = required - set(data.columns)
    if missing_columns:
        raise ValueError(f"Missing required columns: {sorted(missing_columns)}")
    if data.empty:
        raise ValueError("data must contain at least one row.")

    assignment = data["assigned_treatment"]
    if assignment.isna().any() or not set(assignment.unique()).issubset({0, 1}):
        raise ValueError("assigned_treatment must contain only non-missing 0/1 values.")
    outcome = pd.to_numeric(data["converted"], errors="coerce")
    invalid_text = data["converted"].notna() & outcome.isna()
    if invalid_text.any() or not set(outcome.dropna().unique()).issubset({0, 1}):
        raise ValueError("Non-missing converted values must be binary 0/1.")

    control_all = outcome.loc[assignment == 0]
    treatment_all = outcome.loc[assignment == 1]
    if control_all.empty or treatment_all.empty:
        raise ValueError("Both assigned control and treatment groups must be non-empty.")
    control = control_all.dropna()
    treatment = treatment_all.dropna()
    if control.empty or treatment.empty:
        raise ValueError("Each arm must contain at least one observed outcome.")

    control_n = len(control)
    treatment_n = len(treatment)
    control_conversions = int(control.sum())
    treatment_conversions = int(treatment.sum())
    crude_control_rate = control_conversions / control_n
    crude_treatment_rate = treatment_conversions / treatment_n
    pooled_effect = crude_treatment_rate - crude_control_rate

    pooled_rate = (treatment_conversions + control_conversions) / (treatment_n + control_n)
    expected = np.array([
        [treatment_n * pooled_rate, treatment_n * (1 - pooled_rate)],
        [control_n * pooled_rate, control_n * (1 - pooled_rate)],
    ])
    sparse_table = bool(np.any(expected < 5))
    contingency_table = np.array([
        [treatment_conversions, treatment_n - treatment_conversions],
        [control_conversions, control_n - control_conversions],
    ])
    if sparse_table:
        _, p_value = fisher_exact(contingency_table, alternative="two-sided")
        z_stat = None
        test_method = "fisher_exact_sparse"
    else:
        z_stat, p_value = proportions_ztest(
            np.array([treatment_conversions, control_conversions]),
            np.array([treatment_n, control_n]),
            alternative="two-sided",
        )
        z_stat = float(z_stat)
        test_method = "two_proportion_z"
    ci_low, ci_high = confint_proportions_2indep(
        treatment_conversions, treatment_n, control_conversions, control_n,
        method="newcomb", alpha=alpha,
    )

    control_missing = int(control_all.isna().sum())
    treatment_missing = int(treatment_all.isna().sum())
    control_total = len(control_all)
    treatment_total = len(treatment_all)
    lower_bound = (
        treatment_conversions / treatment_total
        - (control_conversions + control_missing) / control_total
    )
    upper_bound = (
        (treatment_conversions + treatment_missing) / treatment_total
        - control_conversions / control_total
    )

    is_stratified = allocation_design in {"stratified_independent", "blocked_fixed_size"}
    if is_stratified:
        design_result = stratified_binary_inference(
            data, alpha=alpha, assignment_column="assigned_treatment",
            outcome_column="converted", strata_column=strata_column,
        )
        control_rate = design_result["control_rate"]
        treatment_rate = design_result["treatment_rate"]
        effect = design_result["observed_effect"]
        ci_low = design_result["ci_low"]
        ci_high = design_result["ci_high"]
        p_value = design_result["p_value"]
        z_stat = design_result["z_statistic"]
        test_method = design_result["test_method"]
        sparse_table = design_result["sparse_table"]
        expected_counts = design_result["expected_cell_counts"]
        lower_bound = design_result["missing_outcome_bounds"]["lower"]
        upper_bound = design_result["missing_outcome_bounds"]["upper"]
        estimate_type = "stratified_complete_case_by_assignment"
        estimate_label = "Stratum-standardized complete-case effect"
        ci_method = design_result["confidence_interval_method"]
        ci_status = design_result["confidence_interval_status"]
        standardization_weights = design_result["standardization_weights"]
        stratum_details = design_result["stratum_details"]
        stratum_effects = design_result["stratum_specific_effects"]
        inference_note = (
            f"{allocation_design} inference: complete-case rates are calculated within each stratum and standardized "
            "using each stratum's share of all assigned participants. The two-sided p-value is a Cochran-Mantel-Haenszel "
            "score test of no within-stratum arm/outcome association; the confidence interval targets the standardized "
            "risk difference using a separate weighted Wald variance with within-arm sample variances. These procedures "
            "test/quantify related but not identical hypotheses under effect heterogeneity. Missing-outcome bounds are standardized using the same "
            "assigned-population weights. Complete-case results are not automatically unbiased ITT effects."
        )
        if sparse_table:
            inference_note += " At least one within-stratum expected 2x2 cell is below five; interpret the CMH p-value cautiously."
        if ci_status != "estimated":
            inference_note += " The weighted Wald interval is not estimable because the plug-in within-cell variance is zero."
    else:
        control_rate = float(crude_control_rate)
        treatment_rate = float(crude_treatment_rate)
        effect = float(pooled_effect)
        expected_counts = expected.tolist()
        estimate_type = "complete_case_by_assignment"
        estimate_label = "Complete-case effect"
        ci_method = "newcombe_score_interval"
        ci_status = "estimated"
        standardization_weights = None
        stratum_details = None
        stratum_effects = None
        inference_note = (
            "The pooled complete-case risk difference, two-sided test, and Newcombe confidence interval use observed outcomes "
            "grouped by randomized assignment. Assignment, not exposure, defines the analysis groups. Fixed-size pooled "
            "allocation does not require an independent assignment-count test; missing-outcome bounds use all randomized participants."
        )

    return {
        "estimate_type": estimate_type,
        "estimate_label": estimate_label,
        "allocation_design": allocation_design,
        "strata_column": strata_column if is_stratified else None,
        "control_n": int(control_n),
        "treatment_n": int(treatment_n),
        "control_assigned_n": int(control_total),
        "treatment_assigned_n": int(treatment_total),
        "control_conversions": control_conversions,
        "treatment_conversions": treatment_conversions,
        "control_rate": float(control_rate),
        "treatment_rate": float(treatment_rate),
        "control_crude_rate": float(crude_control_rate),
        "treatment_crude_rate": float(crude_treatment_rate),
        "observed_effect": float(effect),
        "complete_case_effect": float(effect),
        "missing_outcome_bounds": {
            "lower": float(lower_bound),
            "upper": float(upper_bound),
            "interpretation": (
                "Worst-/best-case identification bounds for the treatment-minus-control risk difference. "
                "They are not confidence intervals. For stratified designs they use the same assigned-population stratum weights."
            ),
        },
        "ci_low": None if ci_low is None else float(ci_low),
        "ci_high": None if ci_high is None else float(ci_high),
        "confidence_interval": (None if ci_low is None else float(ci_low), None if ci_high is None else float(ci_high)),
        "confidence_interval_method": ci_method,
        "confidence_interval_status": ci_status,
        "z_statistic": None if z_stat is None else float(z_stat),
        "p_value": float(p_value),
        "significant": bool(p_value < alpha),
        "alpha": float(alpha),
        "test_method": test_method,
        "test_null_hypothesis": (
            design_result["test_null_hypothesis"] if is_stratified
            else "Equal complete-case conversion rates between assigned treatment and control groups."
        ),
        "expected_cell_counts": expected_counts,
        "sparse_table": bool(sparse_table),
        "control_missing_n": control_missing,
        "treatment_missing_n": treatment_missing,
        "control_missing_rate": control_missing / control_total,
        "treatment_missing_rate": treatment_missing / treatment_total,
        "missing_outcome_n": control_missing + treatment_missing,
        "standardization_weights": standardization_weights,
        "stratum_details": stratum_details,
        "stratum_specific_effects": stratum_effects,
        "inference_note": inference_note,
    }
