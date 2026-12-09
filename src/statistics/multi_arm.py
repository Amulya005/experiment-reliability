"""Omnibus and pairwise inference for randomized experiments with 3+ arms."""
from __future__ import annotations

import math
from itertools import combinations
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency, fisher_exact
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import confint_proportions_2indep, proportions_ztest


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
) -> dict[str, Any]:
    """Run an omnibus Pearson chi-square test and multiplicity-adjusted contrasts.

    The primary contrast family is every non-control arm versus the selected
    control. A second, explicitly secondary family includes all unordered pairs.
    Complete-case outcomes are used for tests and confidence intervals; assigned
    denominators and missing-outcome bounds are retained in the report.
    """
    if not math.isfinite(alpha) or not 0 < alpha < 1:
        raise ValueError("alpha must be finite and between 0 and 1 (exclusive).")
    arms, summaries = _validate(data, arm_column, outcome_column)
    if control_arm not in arms:
        raise ValueError(f"control_arm {control_arm!r} was not found in {arm_column}.")

    labels = data[arm_column].astype(str).str.strip()
    outcome = pd.to_numeric(data[outcome_column], errors="coerce")
    contingency = []
    for arm in arms:
        values = outcome.loc[labels == arm].dropna()
        successes = int(values.sum())
        contingency.append([successes, int(len(values) - successes)])
    contingency_array = np.asarray(contingency, dtype=int)
    if np.any(contingency_array.sum(axis=0) == 0):
        # If every observed outcome is identical, there is no arm/outcome
        # variation to test; return a transparent degenerate result.
        chi2, omnibus_p, dof = 0.0, 1.0, len(arms) - 1
        expected = np.zeros_like(contingency_array, dtype=float)
        expected[:, 0] = contingency_array.sum(axis=1)
        sparse = True
        omnibus_method = "degenerate_no_outcome_variation"
        caution = "No variation in the observed binary outcome; the omnibus association test is not informative."
    else:
        chi2, omnibus_p, dof, expected = chi2_contingency(contingency_array, correction=False)
        sparse = bool((expected < 5).any())
        omnibus_method = "pearson_chi_square_independence"
        caution = (
            "At least one expected cell count is below five; interpret the asymptotic omnibus p-value cautiously."
            if sparse else "All expected cell counts are at least five."
        )
    omnibus = {
        "method": omnibus_method,
        "statistic": float(chi2),
        "p_value": float(omnibus_p),
        "degrees_of_freedom": int(dof),
        "significant": bool(omnibus_p < alpha),
        "expected_cell_counts": expected.tolist(),
        "minimum_expected_cell_count": float(expected.min()),
        "sparse_expected_cells": sparse,
        "caution": caution,
    }

    def contrast(left: str, right: str) -> dict[str, Any]:
        # Risk difference is first arm minus second arm.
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

    arm_results = []
    control_rate = summaries[control_arm]["conversion_rate"]
    for arm in arms:
        item = {"arm": arm, **summaries[arm]}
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
            float(item["conversion_rate"] / control_rate - 1) if control_rate > 0 else None
        )
        arm_results.append(item)

    missing_table = []
    for arm in arms:
        missing_table.append([summaries[arm]["missing_n"], summaries[arm]["observed_n"]])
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

    return {
        "arm_column": arm_column,
        "outcome_column": outcome_column,
        "control_arm": control_arm,
        "alpha": float(alpha),
        "arms": arm_results,
        "omnibus": omnibus,
        "planned_control_comparisons": control_comparisons,
        "all_pairwise_secondary_comparisons": all_pairwise,
        "missingness_comparison": missingness,
        "interpretation": (
            "The omnibus test evaluates whether conversion proportions differ across any assigned arms. "
            "Pairwise tests identify which contrasts differ, with Holm correction applied within each reported family."
        ),
        "inference_note": (
            "Complete-case proportions and tests use observed outcomes only. Assigned-arm denominators and "
            "worst-/best-case missing-outcome bounds are reported separately. Results depend on the randomization design."
        ),
    }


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
