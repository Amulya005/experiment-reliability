"""Omnibus and pairwise inference for randomized experiments with 3+ arms."""
from __future__ import annotations

import math
from itertools import combinations
from typing import Any

from src.statistics.reliability import reliability

import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency, fisher_exact
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import confint_proportions_2indep, proportions_ztest

from src.statistics.design_aware import stratified_multi_arm_inference


def _validate(data: pd.DataFrame, arm_column: str, outcome_column: str) -> tuple[list[str], dict[str, dict[str, Any]]]:
    if not isinstance(data, pd.DataFrame):
        raise TypeError("data must be a pandas DataFrame.")
    if data.empty:
        raise ValueError("data must contain at least one row.")
    missing = {arm_column, outcome_column} - set(data.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")

    arms_series = data[arm_column]
    if arms_series.isna().any():
        raise ValueError(f"{arm_column} must not contain missing arm labels.")
    labels = arms_series.astype(str).str.strip()
    if (labels == "").any():
        raise ValueError(f"{arm_column} must not contain blank arm labels.")
    arms = list(dict.fromkeys(labels.tolist()))
    if len(arms) < 3:
        raise ValueError("Multi-arm analysis requires at least three distinct assigned arms.")

    outcome = pd.to_numeric(data[outcome_column], errors="coerce")
    invalid_text = data[outcome_column].notna() & outcome.isna()
    if invalid_text.any() or not set(outcome.dropna().unique()).issubset({0, 1}):
        raise ValueError(f"{outcome_column} must contain only binary 0/1 values or blanks for missing outcomes.")

    summaries: dict[str, dict[str, Any]] = {}
    for arm in arms:
        values = outcome.loc[labels == arm]
        observed = values.dropna()
        if observed.empty:
            raise ValueError(f"Arm {arm!r} must contain at least one observed outcome.")
        assigned_n = int(len(values))
        observed_n = int(len(observed))
        conversions = int(observed.sum())
        summaries[arm] = {
            "assigned_n": assigned_n,
            "observed_n": observed_n,
            "missing_n": assigned_n - observed_n,
            "conversions": conversions,
            "conversion_rate": float(conversions / observed_n),
            "missing_rate": float((assigned_n - observed_n) / assigned_n),
        }
    return arms, summaries


def run_multi_arm_inference(
    data: pd.DataFrame,
    control_arm: str,
    alpha: float = 0.05,
    arm_column: str = "assigned_arm",
    outcome_column: str = "converted",
    allocation_design: str = "independent",
    strata_column: str = "stratum",
) -> dict[str, Any]:
    """Run pooled or design-aware omnibus and multiplicity-adjusted contrasts.

    Stratified modes standardize arm rates over the assigned-population stratum
    distribution. Pairwise p-values use CMH score tests; risk-difference CIs use
    a separate stratified Wald variance estimate. The omnibus stratified test
    is a Wald test using the covariance induced by the shared control arm.
    """
    if not math.isfinite(alpha) or not 0 < alpha < 1:
        raise ValueError("alpha must be finite and between 0 and 1 (exclusive).")
    supported = {"independent", "fixed_size", "stratified_independent", "blocked_fixed_size"}
    if allocation_design not in supported:
        raise ValueError(f"allocation_design must be one of {sorted(supported)}.")
    arms, summaries = _validate(data, arm_column, outcome_column)
    if control_arm not in arms:
        raise ValueError(f"control_arm {control_arm!r} was not found in {arm_column}.")
    is_stratified = allocation_design in {"stratified_independent", "blocked_fixed_size"}
    design_result = None
    if is_stratified:
        design_result = stratified_multi_arm_inference(
            data, arms, control_arm, alpha=alpha, arm_column=arm_column,
            outcome_column=outcome_column, strata_column=strata_column,
        )

    labels = data[arm_column].astype(str).str.strip()
    outcome = pd.to_numeric(data[outcome_column], errors="coerce")
    if design_result is not None:
        omnibus = design_result["omnibus"]
    else:
        contingency = []
        for arm in arms:
            values = outcome.loc[labels == arm].dropna()
            successes = int(values.sum())
            contingency.append([successes, int(len(values) - successes)])
        contingency_array = np.asarray(contingency, dtype=int)
        if np.any(contingency_array.sum(axis=0) == 0):
            chi2_stat, omnibus_p, dof = 0.0, 1.0, len(arms) - 1
            expected = np.zeros_like(contingency_array, dtype=float)
            expected[:, 0] = contingency_array.sum(axis=1)
            sparse = True
            omnibus_method = "degenerate_no_outcome_variation"
            caution = "No variation in the observed binary outcome; the omnibus association test is not informative."
        else:
            chi2_stat, omnibus_p, dof, expected = chi2_contingency(contingency_array, correction=False)
            sparse = bool((expected < 5).any())
            omnibus_method = "pearson_chi_square_independence"
            caution = (
                "At least one expected cell count is below five; interpret the asymptotic omnibus p-value cautiously."
                if sparse else "All expected cell counts are at least five."
            )
        omnibus = {
            "method": omnibus_method,
            "statistic": float(chi2_stat),
            "p_value": float(omnibus_p),
            "degrees_of_freedom": int(dof),
            "significant": bool(omnibus_p < alpha),
            "expected_cell_counts": expected.tolist(),
            "minimum_expected_cell_count": float(expected.min()),
            "sparse_expected_cells": sparse,
            "caution": caution,
        }

        reasons = []
        if sparse:
            reasons.append("sparse_expected_cells")
        if any(s["missing_n"] for s in summaries.values()):
            reasons.append("missing_outcomes")
        constant = omnibus_method == "degenerate_no_outcome_variation"
        if constant:
            reasons.append("constant_outcome")
        omnibus["reliability"] = reliability("pooled_association", float(omnibus_p),
                                             reasons, degenerate=constant)

    def contrast(left: str, right: str) -> dict[str, Any]:
        if design_result is not None:
            result = dict(design_result["contrasts"][(left, right)])
            left_stats, right_stats = summaries[left], summaries[right]
            result.update({
                "risk_difference_label": f"{left} minus {right}",
                "arm_a_observed_n": left_stats["observed_n"],
                "arm_b_observed_n": right_stats["observed_n"],
                "arm_a_conversions": left_stats["conversions"],
                "arm_b_conversions": right_stats["conversions"],
            })
            return result

        left_stats, right_stats = summaries[left], summaries[right]
        x1, n1 = left_stats["conversions"], left_stats["observed_n"]
        x0, n0 = right_stats["conversions"], right_stats["observed_n"]
        p1, p0 = x1 / n1, x0 / n0
        expected_2x2 = np.array([
            [(x1 + x0) * n1 / (n1 + n0), (n1 - x1 + n0 - x0) * n1 / (n1 + n0)],
            [(x1 + x0) * n0 / (n1 + n0), (n1 - x1 + n0 - x0) * n0 / (n1 + n0)],
        ])
        table = [[x1, n1 - x1], [x0, n0 - x0]]
        if bool((expected_2x2 < 5).any()):
            p_value = float(fisher_exact(table, alternative="two-sided").pvalue)
            method = "fisher_exact_sparse"
        else:
            _, p_value = proportions_ztest([x1, x0], [n1, n0], alternative="two-sided")
            p_value = float(p_value)
            method = "two_proportion_z"
        ci_low, ci_high = confint_proportions_2indep(x1, n1, x0, n0, method="newcomb", alpha=alpha)
        n1_all, n0_all = left_stats["assigned_n"], right_stats["assigned_n"]
        n1_missing, n0_missing = left_stats["missing_n"], right_stats["missing_n"]
        reasons = []
        if method == "fisher_exact_sparse":
            reasons.append("sparse_expected_cells")
        if n1_missing or n0_missing:
            reasons.append("missing_outcomes")
        constant = x1 + x0 in (0, n1+n0)
        if constant:
            reasons.append("constant_outcome")
        lower = x1 / n1_all - (x0 + n0_missing) / n0_all
        upper = (x1 + n1_missing) / n1_all - x0 / n0_all
        return {
            "arm_a": left,
            "arm_b": right,
            "risk_difference": float(p1 - p0),
            "risk_difference_label": f"{left} minus {right}",
            "arm_a_rate": float(p1),
            "arm_b_rate": float(p0),
            "arm_a_observed_n": n1,
            "arm_b_observed_n": n0,
            "arm_a_conversions": x1,
            "arm_b_conversions": x0,
            "ci_low": float(ci_low),
            "ci_high": float(ci_high),
            "p_value": p_value,
            "test_method": method,
            "reliability": reliability("pooled_association", p_value, reasons,
                                       degenerate=constant, reference="exact" if method == "fisher_exact_sparse" else "asymptotic"),
            "confidence_interval_method": "newcombe_score_interval",
            "missing_outcome_bounds": {"lower": float(lower), "upper": float(upper)},
        }

    control_comparisons = [contrast(arm, control_arm) for arm in arms if arm != control_arm]
    control_adjusted = multipletests([x["p_value"] for x in control_comparisons], alpha=alpha, method="holm")[1]
    for item, adjusted in zip(control_comparisons, control_adjusted):
        item["holm_adjusted_p_value"] = float(adjusted)
        item["significant_after_holm"] = bool(adjusted < alpha)
        item["comparison_family"] = "each_treatment_vs_control"

    all_pairwise = [contrast(a, b) for a, b in combinations(arms, 2)]
    all_adjusted = multipletests([x["p_value"] for x in all_pairwise], alpha=alpha, method="holm")[1]
    for item, adjusted in zip(all_pairwise, all_adjusted):
        item["holm_adjusted_p_value"] = float(adjusted)
        item["significant_after_holm"] = bool(adjusted < alpha)
        item["comparison_family"] = "all_pairwise_secondary"

    standardized_rates = (
        design_result["standardized_rates"] if design_result is not None
        else {arm: summaries[arm]["conversion_rate"] for arm in arms}
    )
    control_rate_for_lift = standardized_rates[control_arm]
    arm_results = []
    for arm in arms:
        item = {"arm": arm, **summaries[arm], "standardized_conversion_rate": float(standardized_rates[arm])}
        if arm == control_arm:
            item.update({"risk_difference_vs_control": 0.0, "ci_low_vs_control": 0.0, "ci_high_vs_control": 0.0, "p_value_vs_control": 1.0, "holm_adjusted_p_value_vs_control": 1.0})
        else:
            comp = next(x for x in control_comparisons if x["arm_a"] == arm)
            item.update({
                "risk_difference_vs_control": comp["risk_difference"],
                "ci_low_vs_control": comp["ci_low"],
                "ci_high_vs_control": comp["ci_high"],
                "p_value_vs_control": comp["p_value"],
                "holm_adjusted_p_value_vs_control": comp["holm_adjusted_p_value"],
            })
        item["relative_lift_vs_control"] = (
            float(standardized_rates[arm] / control_rate_for_lift - 1) if control_rate_for_lift > 0 else None
        )
        arm_results.append(item)

    missing_table = [[summaries[arm]["missing_n"], summaries[arm]["observed_n"]] for arm in arms]
    missing_rates = [summaries[a]["missing_rate"] for a in arms]
    missing_table_array = np.asarray(missing_table, dtype=int)
    if missing_table_array[:, 0].sum() == 0:
        missing_chi2, missing_p, missing_dof = 0.0, 1.0, len(arms) - 1
        missing_expected = np.zeros_like(missing_table_array, dtype=float)
        missing_expected[:, 1] = missing_table_array.sum(axis=1)
        missing_method = "no_missing_outcomes"
        sparse_missing_expected = False
    else:
        missing_chi2, missing_p, missing_dof, missing_expected = chi2_contingency(missing_table_array, correction=False)
        missing_method = "pearson_chi_square_missingness_by_arm"
        sparse_missing_expected = bool((missing_expected < 5).any())
    missingness = {
        "method": missing_method,
        "statistic": float(missing_chi2),
        "p_value": float(missing_p),
        "degrees_of_freedom": int(missing_dof),
        "rates_by_arm": {a: summaries[a]["missing_rate"] for a in arms},
        "absolute_rate_range": float(max(missing_rates) - min(missing_rates)),
        "expected_cell_counts": missing_expected.tolist(),
        "sparse_expected_cells": sparse_missing_expected,
    }

    if allocation_design == "stratified_independent":
        inference_note = (
            "Stratified-independent design: complete-case arm rates are standardized to the assigned-population stratum shares. "
            "Pairwise p-values use CMH score tests; their confidence intervals use a separate weighted risk-difference Wald variance. "
            "The global test is a covariance-aware Wald test that accounts for the shared control arm. CMH pairwise tests target no within-stratum arm/outcome association; their null is not generally identical to a zero weighted average effect when effects are heterogeneous."
        )
    elif allocation_design == "blocked_fixed_size":
        inference_note = (
            "Blocked fixed-size design: complete-case arm rates are standardized to the assigned-population block shares. "
            "Pairwise p-values use CMH conditional score tests. Confidence intervals use a stratified Neyman variance estimate; "
            "the unidentifiable treatment-effect variance term is omitted, making this variance conservative under the stated design. "
            "The global test is a covariance-aware Wald test that accounts for the shared control arm. CMH pairwise tests target no within-block arm/outcome association; their null is not generally identical to a zero weighted average effect when effects are heterogeneous."
        )
    else:
        inference_note = (
            "Complete-case proportions and tests use observed outcomes only and are grouped by assigned arm. "
            "The pooled analysis does not make a stratum adjustment; fixed-size allocation affects the assignment-count diagnostic, not the pooled estimator."
        )
    if design_result is not None:
        if any(item["sparse_expected_cells"] for item in control_comparisons):
            inference_note += " At least one planned pairwise within-stratum expected 2x2 cell is below five; interpret CMH p-values cautiously."
        inference_note += " The pairwise MNAR sensitivity scenarios, when requested, remain pooled arm-level point estimates and are not stratified-adjusted inference."

    result = {
        "arm_column": arm_column,
        "outcome_column": outcome_column,
        "control_arm": control_arm,
        "alpha": float(alpha),
        "allocation_design": allocation_design,
        "strata_column": strata_column if is_stratified else None,
        "standardization_weights": design_result["standardization_weights"] if design_result is not None else None,
        "stratum_details": design_result["stratum_details"] if design_result is not None else None,
        "arms": arm_results,
        "omnibus": omnibus,
        "planned_control_comparisons": control_comparisons,
        "all_pairwise_secondary_comparisons": all_pairwise,
        "missingness_comparison": missingness,
        "interpretation": (
            "The omnibus test evaluates whether conversion proportions differ across any assigned arms. "
            "Pairwise tests identify which contrasts differ, with Holm correction applied within each reported family."
        ),
        "inference_note": inference_note,
    }
    return result

def run_multi_arm_mnar_sensitivity(
    data: pd.DataFrame,
    control_arm: str,
    missing_conversion_rates: dict[str, float],
    arm_column: str = "assigned_arm",
    outcome_column: str = "converted",
    grid_rates: tuple[float, ...] = tuple(i / 10 for i in range(11)),
) -> dict[str, Any]:
    """Run arm-specific pattern-mixture scenarios and pairwise control grids.

    For each treatment arm, its 11x11 grid varies only that arm and control;
    other arms' assumptions remain in the displayed scenario and do not enter
    that specific pairwise risk difference.
    """
    arms, summaries = _validate(data, arm_column, outcome_column)
    if control_arm not in arms:
        raise ValueError(f"control_arm {control_arm!r} was not found.")
    if not isinstance(missing_conversion_rates, dict):
        raise ValueError("missing_conversion_rates must be a mapping of every arm label to a probability.")
    if not grid_rates:
        raise ValueError("At least one sensitivity grid rate is required.")
    clean_grid_rates = []
    for raw_rate in grid_rates:
        try:
            rate = float(raw_rate)
        except (TypeError, ValueError) as exc:
            raise ValueError("Sensitivity grid rates must be finite probabilities.") from exc
        if not math.isfinite(rate) or not 0 <= rate <= 1:
            raise ValueError("Sensitivity grid rates must be between 0 and 1.")
        clean_grid_rates.append(rate)
    if len(set(clean_grid_rates)) != len(clean_grid_rates):
        raise ValueError("Sensitivity grid rates must be unique.")
    if set(missing_conversion_rates) != set(arms):
        raise ValueError("Provide exactly one missing-outcome conversion assumption for every assigned arm.")
    clean_rates: dict[str, float] = {}
    for arm, raw in missing_conversion_rates.items():
        try:
            value = float(raw)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Missing conversion assumption for {arm!r} must be a finite probability.") from exc
        if not math.isfinite(value) or not 0 <= value <= 1:
            raise ValueError(f"Missing conversion assumption for {arm!r} must be between 0 and 1.")
        clean_rates[arm] = value

    adjusted = {}
    for arm in arms:
        s = summaries[arm]
        adjusted[arm] = float((s["conversions"] + s["missing_n"] * clean_rates[arm]) / s["assigned_n"])
    control_rate = adjusted[control_arm]
    comparisons = {}
    grids = {}
    for arm in arms:
        if arm == control_arm:
            continue
        rd = adjusted[arm] - control_rate
        s = summaries[arm]
        control = summaries[control_arm]
        if s["missing_n"] == 0:
            tipping = {"status": "no_treatment_missing_outcomes", "treatment_missing_conversion_rate_at_zero_effect": None}
        else:
            required = (control_rate * s["assigned_n"] - s["conversions"]) / s["missing_n"]
            if required < -1e-12:
                status, value = "no_tipping_point_effect_always_positive", None
            elif required > 1 + 1e-12:
                status, value = "no_tipping_point_effect_always_negative", None
            else:
                status, value = "tipping_point_exists", min(1.0, max(0.0, required))
            tipping = {
                "status": status,
                "treatment_missing_conversion_rate_at_zero_effect": value,
                "assumed_control_missing_conversion_rate": clean_rates[control_arm],
                "interpretation": "A feasible treatment missing-outcome assumption yields a zero contrast." if value is not None else "No feasible treatment-arm missing-outcome rate yields a zero contrast under the fixed control assumption.",
            }
        comparisons[arm] = {
            "risk_difference_vs_control": float(rd),
            "treatment_adjusted_conversion_rate": adjusted[arm],
            "control_adjusted_conversion_rate": control_rate,
            "tipping_point": tipping,
        }
        rows = []
        for control_q in clean_grid_rates:
            for treatment_q in clean_grid_rates:
                effect = (
                    s["conversions"] + s["missing_n"] * treatment_q
                ) / s["assigned_n"] - (
                    control["conversions"] + control["missing_n"] * control_q
                ) / control["assigned_n"]
                rows.append({
                    "control_missing_conversion_rate": float(control_q),
                    "treatment_missing_conversion_rate": float(treatment_q),
                    "risk_difference": float(effect),
                })
        grids[arm] = {"scenario_count": len(rows), "scenarios": rows}

    return {
        "method": "arm_specific_pattern_mixture_sensitivity",
        "assumptions": clean_rates,
        "adjusted_conversion_rates": adjusted,
        "comparisons_vs_control": comparisons,
        "pairwise_grids": grids,
        "inference_note": "Scenario-based point estimates only. Assumptions are analyst-specified and do not create p-values or confidence intervals.",
    }
