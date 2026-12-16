"""Design-aware complete-case effect estimators for stratified experiments.

The estimand is the sample-population-standardized risk difference, weighting
strata by their share of all assigned participants. Pairwise p-values use a
Cochran-Mantel-Haenszel score test; confidence intervals use a Neyman-style
variance estimate for the standardized risk difference. These are related but
not algebraic inverses and are reported as distinct procedures.
"""
from __future__ import annotations

import math
from typing import Any

from src.statistics.reliability import reliability

import numpy as np
import pandas as pd
from scipy.stats import chi2, norm


class DesignInferenceNotEstimable(ValueError):
    """Raised when the requested design-adjusted estimator is not estimable."""


def _prepare_strata(
    data: pd.DataFrame,
    arm_column: str,
    outcome_column: str,
    strata_column: str,
    arms: list[str],
) -> list[dict[str, Any]]:
    required = {arm_column, outcome_column, strata_column}
    missing = required - set(data.columns)
    if missing:
        if strata_column in missing:
            raise ValueError(f"Stratified inference requires a {strata_column!r} column.")
        raise ValueError(f"Stratified inference requires columns: {sorted(missing)}")
    raw_strata = data[strata_column]
    if raw_strata.isna().any():
        raise ValueError(f"{strata_column} must not contain missing values for stratified inference.")
    strata = raw_strata.astype(str).str.strip()
    if (strata == "").any():
        raise ValueError(f"{strata_column} must not contain blank values for stratified inference.")

    labels = data[arm_column].astype(str).str.strip()
    outcome = pd.to_numeric(data[outcome_column], errors="coerce")
    records: list[dict[str, Any]] = []
    total_assigned = len(data)

    for stratum_value in pd.unique(strata):
        stratum_mask = strata == stratum_value
        stratum_frame = data.loc[stratum_mask]
        stratum_labels = labels.loc[stratum_mask]
        stratum_outcome = outcome.loc[stratum_mask]
        arm_stats: dict[str, dict[str, Any]] = {}
        for arm in arms:
            assigned_mask = stratum_labels == arm
            assigned_values = stratum_outcome.loc[assigned_mask]
            observed = assigned_values.dropna().to_numpy(dtype=float)
            assigned_n = int(assigned_mask.sum())
            if assigned_n == 0:
                raise DesignInferenceNotEstimable(
                    f"Stratum {str(stratum_value)!r} has no assigned participants in arm {arm!r}; "
                    "design-adjusted inference requires every analyzed arm in every stratum."
                )
            if len(observed) < 2:
                raise DesignInferenceNotEstimable(
                    f"Stratum {str(stratum_value)!r}, arm {arm!r}, has fewer than two observed outcomes. "
                    "At least two observed outcomes per arm and stratum are required to estimate variance."
                )
            conversions = int(observed.sum())
            arm_stats[arm] = {
                "assigned_n": assigned_n,
                "observed_n": int(len(observed)),
                "missing_n": int(assigned_n - len(observed)),
                "conversions": conversions,
                "rate": float(observed.mean()),
                "variance_of_mean": float(np.var(observed, ddof=1) / len(observed)),
            }
        stratum_n = int(stratum_mask.sum())
        records.append({
            "stratum": str(stratum_value),
            "assigned_n": stratum_n,
            "weight": float(stratum_n / total_assigned),
            "arms": arm_stats,
        })
    return records


def _cmh_score_test(
    records: list[dict[str, Any]],
    arm_a: str,
    arm_b: str,
) -> dict[str, Any]:
    """Two-sided CMH score test for no within-stratum arm/outcome association."""
    score = 0.0
    variance = 0.0
    expected_cells: list[list[list[float]]] = []
    for record in records:
        a_stats = record["arms"][arm_a]
        b_stats = record["arms"][arm_b]
        a = a_stats["conversions"]
        n_a = a_stats["observed_n"]
        c = b_stats["conversions"]
        n_b = b_stats["observed_n"]
        b = n_a - a
        d = n_b - c
        n = n_a + n_b
        successes = a + c
        failures = n - successes
        expected_a_success = n_a * successes / n
        expected_a_failure = n_a * failures / n
        expected_b_success = n_b * successes / n
        expected_b_failure = n_b * failures / n
        expected_cells.append([
            [float(expected_a_success), float(expected_a_failure)],
            [float(expected_b_success), float(expected_b_failure)],
        ])
        if n > 1:
            score += a - expected_a_success
            variance += (n_a * n_b * successes * failures) / (n * n * (n - 1))

    sparse = any(value < 5 for table in expected_cells for row in table for value in row)
    if variance > 0:
        statistic = float((score * score) / variance)
        z_statistic = float(score / math.sqrt(variance))
        p_value = float(chi2.sf(statistic, 1))
    else:
        statistic = 0.0 if abs(score) <= 1e-12 else None
        z_statistic = 0.0 if abs(score) <= 1e-12 else None
        p_value = 1.0 if abs(score) <= 1e-12 else 0.0
    return {
        "informative": bool(variance > 0),
        "statistic": statistic,
        "z_statistic": z_statistic,
        "p_value": p_value,
        "expected_cell_counts": expected_cells,
        "sparse_expected_cells": bool(sparse),
    }


def _weighted_contrast(
    records: list[dict[str, Any]],
    arm_a: str,
    arm_b: str,
    alpha: float,
) -> dict[str, Any]:
    rate_a = sum(r["weight"] * r["arms"][arm_a]["rate"] for r in records)
    rate_b = sum(r["weight"] * r["arms"][arm_b]["rate"] for r in records)
    effect = float(rate_a - rate_b)
    variance = 0.0
    lower = 0.0
    upper = 0.0
    per_stratum = []
    for record in records:
        a = record["arms"][arm_a]
        b = record["arms"][arm_b]
        weight = record["weight"]
        variance += weight * weight * (a["variance_of_mean"] + b["variance_of_mean"])
        lower += weight * (
            a["conversions"] / a["assigned_n"]
            - (b["conversions"] + b["missing_n"]) / b["assigned_n"]
        )
        upper += weight * (
            (a["conversions"] + a["missing_n"]) / a["assigned_n"]
            - b["conversions"] / b["assigned_n"]
        )
        per_stratum.append({
            "stratum": record["stratum"],
            "weight": weight,
            "arm_a_rate": a["rate"],
            "arm_b_rate": b["rate"],
            "risk_difference": float(a["rate"] - b["rate"]),
            "arm_a_observed_n": a["observed_n"],
            "arm_b_observed_n": b["observed_n"],
        })
    standard_error = math.sqrt(max(0.0, variance))
    if standard_error > 0:
        critical = float(norm.ppf(1 - alpha / 2))
        ci_low = max(-1.0, effect - critical * standard_error)
        ci_high = min(1.0, effect + critical * standard_error)
    else:
        # A zero plug-in variance occurs when every observed outcome is constant
        # within every arm/stratum. Do not imply a precise interval in that case.
        ci_low = None
        ci_high = None
    test = _cmh_score_test(records, arm_a, arm_b)
    reasons = []
    if test["sparse_expected_cells"]:
        reasons.append("sparse_expected_cells")
    if any(r["arms"][a]["missing_n"] for r in records for a in (arm_a, arm_b)):
        reasons.append("missing_outcomes")
    if any(r["arms"][a]["variance_of_mean"] == 0 for r in records for a in (arm_a, arm_b)):
        reasons.append("constant_cells")
    if not test["informative"]:
        reasons.append("zero_score_variance")
    return {
        "arm_a": arm_a,
        "arm_b": arm_b,
        "arm_a_rate": float(rate_a),
        "arm_b_rate": float(rate_b),
        "risk_difference": effect,
        "standard_error": float(standard_error),
        "ci_low": None if ci_low is None else float(ci_low),
        "ci_high": None if ci_high is None else float(ci_high),
        "p_value": test["p_value"],
        "reliability": reliability("within_stratum_association", test["p_value"], reasons,
                                   degenerate=not test["informative"]),
        "test_method": "stratified_cmh_score_test",
        "test_null_hypothesis": "No within-stratum association between assigned arm and observed binary outcome.",
        "confidence_interval_method": "stratified_weighted_risk_difference_wald",
        "confidence_interval_status": "not_estimable_zero_within_cell_variance" if standard_error == 0 else "estimated",
        "missing_outcome_bounds": {"lower": float(lower), "upper": float(upper)},
        "stratum_specific_effects": per_stratum,
        "cmh_statistic": test["statistic"],
        "cmh_z_statistic": test["z_statistic"],
        "expected_cell_counts": test["expected_cell_counts"],
        "sparse_expected_cells": test["sparse_expected_cells"],
    }


def stratified_binary_inference(
    data: pd.DataFrame,
    alpha: float = 0.05,
    assignment_column: str = "assigned_treatment",
    outcome_column: str = "converted",
    strata_column: str = "stratum",
) -> dict[str, Any]:
    """Estimate a sample-weighted stratified RD and its design-aware test."""
    frame = data.copy()
    numeric_assignment = pd.to_numeric(frame[assignment_column], errors="coerce")
    if numeric_assignment.isna().any() or not numeric_assignment.isin([0, 1]).all():
        raise ValueError(f"{assignment_column} must contain only non-missing 0/1 values.")
    frame[assignment_column] = numeric_assignment.astype(int)
    records = _prepare_strata(frame, assignment_column, outcome_column, strata_column, ["0", "1"])
    contrast = _weighted_contrast(records, "1", "0", alpha)
    control_rate = contrast["arm_b_rate"]
    treatment_rate = contrast["arm_a_rate"]
    expected = contrast["expected_cell_counts"]
    return {
        "control_rate": control_rate,
        "treatment_rate": treatment_rate,
        "observed_effect": contrast["risk_difference"],
        "ci_low": contrast["ci_low"],
        "ci_high": contrast["ci_high"],
        "standard_error": contrast["standard_error"],
        "z_statistic": contrast["cmh_z_statistic"],
        "p_value": contrast["p_value"],
        "test_method": contrast["test_method"],
        "test_null_hypothesis": contrast["test_null_hypothesis"],
        "confidence_interval_method": contrast["confidence_interval_method"],
        "confidence_interval_status": contrast["confidence_interval_status"],
        "expected_cell_counts": expected,
        "sparse_table": contrast["sparse_expected_cells"],
        "missing_outcome_bounds": contrast["missing_outcome_bounds"],
        "stratum_details": records,
        "standardization_weights": {r["stratum"]: r["weight"] for r in records},
        "stratum_specific_effects": contrast["stratum_specific_effects"],
    }


def stratified_multi_arm_inference(
    data: pd.DataFrame,
    arms: list[str],
    control_arm: str,
    alpha: float = 0.05,
    arm_column: str = "assigned_arm",
    outcome_column: str = "converted",
    strata_column: str = "stratum",
) -> dict[str, Any]:
    """Return stratified pairwise contrasts and a covariance-aware global test."""
    records = _prepare_strata(data, arm_column, outcome_column, strata_column, arms)
    standardized_rates = {
        arm: float(sum(r["weight"] * r["arms"][arm]["rate"] for r in records))
        for arm in arms
    }
    contrasts: dict[tuple[str, str], dict[str, Any]] = {}
    for i, arm_a in enumerate(arms):
        for arm_b in arms[i + 1:]:
            contrasts[(arm_a, arm_b)] = _weighted_contrast(records, arm_a, arm_b, alpha)
            reverse = _weighted_contrast(records, arm_b, arm_a, alpha)
            contrasts[(arm_b, arm_a)] = reverse

    treatment_arms = [arm for arm in arms if arm != control_arm]
    beta = np.asarray([standardized_rates[arm] - standardized_rates[control_arm] for arm in treatment_arms], dtype=float)
    covariance = np.zeros((len(treatment_arms), len(treatment_arms)), dtype=float)
    for record in records:
        weight_squared = record["weight"] ** 2
        control_variance = record["arms"][control_arm]["variance_of_mean"]
        for i, arm_i in enumerate(treatment_arms):
            variance_i = record["arms"][arm_i]["variance_of_mean"]
            covariance[i, i] += weight_squared * (variance_i + control_variance)
            for j in range(i + 1, len(treatment_arms)):
                covariance[i, j] += weight_squared * control_variance
                covariance[j, i] += weight_squared * control_variance

    rank = int(np.linalg.matrix_rank(covariance))
    covariance_dimension = len(treatment_arms)
    covariance_inverse = np.linalg.pinv(covariance)
    projected_beta = covariance @ covariance_inverse @ beta
    estimability_residual = beta - projected_beta
    estimability_residual_norm = float(np.linalg.norm(estimability_residual))
    beta_norm = float(np.linalg.norm(beta))
    estimability_tolerance = 1e-10 * max(1.0, beta_norm)
    effect_in_estimable_space = estimability_residual_norm <= estimability_tolerance

    if rank == 0:
        equal_effects = bool(beta_norm <= estimability_tolerance)
        statistic = 0.0 if equal_effects else None
        degrees_of_freedom = covariance_dimension
        p_value = 1.0 if equal_effects else None
        test_status = (
            "degenerate_zero_covariance_equal_effects"
            if equal_effects else "not_estimable_zero_covariance"
        )
        degenerate = True
    elif not effect_in_estimable_space:
        # A pseudoinverse silently projects beta onto the covariance column
        # space. If beta has a component in a zero-variance direction, that
        # component would be discarded and could produce a misleadingly large
        # p-value (including p=1). Do not report a Wald test in that case.
        statistic = None
        degrees_of_freedom = rank
        p_value = None
        test_status = "not_estimable_effect_outside_covariance_space"
        degenerate = True
    else:
        statistic = float(max(0.0, beta @ covariance_inverse @ beta))
        degrees_of_freedom = rank
        p_value = float(chi2.sf(statistic, degrees_of_freedom))
        test_status = "estimated" if rank == covariance_dimension else "estimated_rank_deficient"
        degenerate = False

    expected_cells = []
    for record in records:
        observed_total = sum(record["arms"][arm]["observed_n"] for arm in arms)
        success_total = sum(record["arms"][arm]["conversions"] for arm in arms)
        for arm in arms:
            n_arm = record["arms"][arm]["observed_n"]
            expected_success = n_arm * success_total / observed_total
            expected_failure = n_arm - expected_success
            expected_cells.append([float(expected_success), float(expected_failure)])
    minimum_expected = float(min(v for row in expected_cells for v in row))
    sparse = minimum_expected < 5
    caution_parts = []
    if sparse:
        caution_parts.append("At least one within-stratum expected outcome cell is below five; interpret asymptotic tests cautiously.")
    else:
        caution_parts.append("All within-stratum expected outcome cells are at least five.")
    constant_cells = sum(
        cell["variance_of_mean"] == 0
        for record in records for cell in record["arms"].values()
    )
    reasons = []
    if sparse:
        reasons.append("sparse_expected_cells")
    if rank < covariance_dimension:
        reasons.append("rank_deficient")
    if rank == 0:
        reasons.append("zero_covariance")
    if not effect_in_estimable_space:
        reasons.append("outside_covariance_space")
    if any(cell["missing_n"] for record in records for cell in record["arms"].values()):
        reasons.append("missing_outcomes")
        caution_parts.append("Complete-case inference requires defensible missingness assumptions.")
    if constant_cells:
        reasons.append("constant_cells")
        caution_parts.append(
            f"{constant_cells} arm-by-stratum cells have constant outcomes and contribute "
            "zero estimated within-cell variance. This does not establish zero uncertainty."
        )
    if sparse or constant_cells or rank < covariance_dimension:
        caution_parts.append(
            "The asymptotic Wald test of zero weighted risk differences can reject too "
            "often even at full rank. Wald intervals may undercover. With complete outcomes "
            "and exchangeable assignments within each randomization group conditional on "
            "arm counts, the separate randomization test targets Fisher's sharp null "
            "of no effect for any unit, a stronger hypothesis."
        )
    if test_status == "not_estimable_effect_outside_covariance_space":
        caution_parts.append(
            "The observed contrast vector has a component outside the estimated covariance column space; "
            "the global Wald test is not estimable and no p-value is reported."
        )
    elif test_status == "not_estimable_zero_covariance":
        caution_parts.append("The omnibus covariance has zero estimated rank; the global test is not estimable.")
    elif test_status == "degenerate_zero_covariance_equal_effects":
        caution_parts.append("The omnibus covariance has zero estimated rank and all estimated contrasts are zero; the p-value is a degenerate sentinel, not evidence of adequate precision.")
    elif rank < len(treatment_arms):
        caution_parts.append("The estimated contrast covariance is rank-deficient; the observed effect vector lies in its estimable column space and the Wald test uses the numerical rank as degrees of freedom.")

    return {
        "standardized_rates": standardized_rates,
        "contrasts": contrasts,
        "omnibus": {
            "method": "stratified_wald_omnibus",
            "reliability": reliability("weighted_risk_differences", p_value, reasons,
                                       degenerate=rank == 0),
            "constant_cell_count": int(constant_cells),
            "statistic": statistic,
            "p_value": p_value,
            "degrees_of_freedom": int(degrees_of_freedom),
            "significant": bool(p_value is not None and p_value < alpha),
            "test_status": test_status,
            "covariance_rank": int(rank),
            "covariance_dimension": int(covariance_dimension),
            "effect_in_estimable_space": bool(effect_in_estimable_space),
            "estimability_residual_norm": estimability_residual_norm,
            "expected_cell_counts": expected_cells,
            "minimum_expected_cell_count": minimum_expected,
            "sparse_expected_cells": bool(sparse),
            "caution": " ".join(caution_parts),
        },
        "stratum_details": records,
        "standardization_weights": {r["stratum"]: r["weight"] for r in records},
    }
