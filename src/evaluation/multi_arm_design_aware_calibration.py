"""Monte Carlo calibration for stratified/blocked three-arm inference.

This evaluates this repository's covariance-aware global Wald test, pairwise
CMH tests, weighted Wald intervals, and Holm family under explicit simulated
designs. It is not a commercial-platform benchmark.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd
from scipy.stats import chi2, norm

from src.evaluation.metrics import wilson_interval

_STRATUM_SHARES = (0.10, 0.20, 0.30, 0.40)
_BASELINE_MULTIPLIERS = np.asarray([0.50, 0.80, 1.20, 1.50])


def _apportion(total: int, shares: Iterable[float]) -> tuple[int, ...]:
    values = np.asarray(tuple(shares), dtype=float)
    raw = values * total
    counts = np.floor(raw).astype(int)
    remaining = total - int(counts.sum())
    order = np.argsort(-(raw - counts), kind="stable")
    for index in order[:remaining]:
        counts[index] += 1
    return tuple(int(value) for value in counts)


def _holm_two(p_values: np.ndarray) -> np.ndarray:
    """Holm-adjust two p-values row-wise, preserving NaNs."""
    p = np.asarray(p_values, dtype=float)
    if p.ndim != 2 or p.shape[1] != 2:
        raise ValueError("p_values must have shape (repetitions, 2).")
    order = np.argsort(p, axis=1)
    sorted_p = np.take_along_axis(p, order, axis=1)
    adjusted_sorted = np.column_stack((np.minimum(1.0, 2.0 * sorted_p[:, 0]), sorted_p[:, 1]))
    adjusted_sorted[:, 1] = np.minimum(
        1.0, np.maximum(adjusted_sorted[:, 0], adjusted_sorted[:, 1])
    )
    result = np.empty_like(p)
    np.put_along_axis(result, order, adjusted_sorted, axis=1)
    result[~np.isfinite(p)] = np.nan
    return result


def _wald_global(
    estimates: np.ndarray,
    covariance: np.ndarray,
    *, outside_space: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Rank-aware Wald omnibus test with covariance-column-space guard."""
    n = estimates.shape[0]
    p_values = np.full(n, np.nan, dtype=float)
    statistics = np.full(n, np.nan, dtype=float)
    ranks = np.zeros(n, dtype=int)
    for i in range(n):
        cov = covariance[i]
        beta = estimates[i]
        rank = int(np.linalg.matrix_rank(cov))
        ranks[i] = rank
        inverse = np.linalg.pinv(cov)
        residual = beta - cov @ inverse @ beta
        tolerance = 1e-10 * max(1.0, float(np.linalg.norm(beta)))
        estimable = float(np.linalg.norm(residual)) <= tolerance
        if outside_space is not None:
            outside_space[i] = not estimable
        if rank == 0:
            if float(np.linalg.norm(beta)) <= tolerance:
                p_values[i] = 1.0
                statistics[i] = 0.0
            continue
        if not estimable:
            continue
        statistic = max(0.0, float(beta @ inverse @ beta))
        statistics[i] = statistic
        p_values[i] = float(chi2.sf(statistic, rank))
    return p_values, statistics, ranks


def _multi_arm_arrays(
    assigned_n: np.ndarray,
    observed_n: np.ndarray,
    conversions: np.ndarray,
    weights: np.ndarray,
    alpha: float,
) -> dict[str, np.ndarray]:
    """Vectorized three-arm estimator; arm order is control, treatment A, B."""
    if assigned_n.shape != observed_n.shape or assigned_n.shape != conversions.shape:
        raise ValueError("Assigned, observed, and conversion arrays must have matching shapes.")
    if assigned_n.ndim != 3 or assigned_n.shape[1] != 3 or assigned_n.shape[2] != len(weights):
        raise ValueError("Arrays must have shape (repetitions, 3 arms, strata).")
    if np.any(observed_n < 2):
        raise ValueError("Every observed arm/stratum cell needs at least two outcomes.")

    rates = conversions / observed_n
    variances = rates * (1.0 - rates) / (observed_n - 1)
    standardized_rates = rates @ weights
    effects = standardized_rates[:, 1:] - standardized_rates[:, [0]]

    # The variance is the sum of squared stratum weights times the two
    # within-arm sample variances in each stratum.
    pairwise_variance = (
        (weights ** 2)[None, None, :] * (variances[:, 0:1, :] + variances[:, 1:, :])
    ).sum(axis=2)
    pairwise_se = np.sqrt(np.maximum(pairwise_variance, 0.0))
    critical = float(norm.ppf(1.0 - alpha / 2.0))
    ci_low = np.where(pairwise_se > 0, np.maximum(-1.0, effects - critical * pairwise_se), np.nan)
    ci_high = np.where(pairwise_se > 0, np.minimum(1.0, effects + critical * pairwise_se), np.nan)

    pairwise_p = np.zeros((len(observed_n), 2), dtype=float)
    for j, arm_index in enumerate((1, 2)):
        n_t = observed_n[:, arm_index, :]
        n_c = observed_n[:, 0, :]
        x_t = conversions[:, arm_index, :]
        x_c = conversions[:, 0, :]
        combined_n = n_t + n_c
        combined_x = x_t + x_c
        combined_failures = combined_n - combined_x
        score = (x_t - n_t * combined_x / combined_n).sum(axis=1)
        variance = (
            n_t * n_c * combined_x * combined_failures
            / (combined_n ** 2 * (combined_n - 1))
        ).sum(axis=1)
        statistic = np.divide(score ** 2, variance, out=np.zeros_like(score), where=variance > 0)
        p = chi2.sf(statistic, 1)
        zero_variance = variance <= 0
        p[zero_variance] = np.where(np.abs(score[zero_variance]) <= 1e-12, 1.0, 0.0)
        pairwise_p[:, j] = p

    covariance = np.zeros((len(observed_n), 2, 2), dtype=float)
    for j, arm_index in enumerate((1, 2)):
        covariance[:, j, j] = (
            (weights ** 2)[None, :] * (variances[:, arm_index, :] + variances[:, 0, :])
        ).sum(axis=1)
    shared_control_covariance = (
        (weights ** 2)[None, :] * variances[:, 0, :]
    ).sum(axis=1)
    covariance[:, 0, 1] = shared_control_covariance
    covariance[:, 1, 0] = shared_control_covariance
    outside_space = np.zeros(len(effects), dtype=bool)
    global_p, global_statistic, covariance_rank = _wald_global(
        effects, covariance, outside_space=outside_space
    )
    global_estimable = (covariance_rank > 0) & np.isfinite(global_p)

    pooled_rates = conversions.sum(axis=2) / observed_n.sum(axis=2)
    pooled_effects = pooled_rates[:, 1:] - pooled_rates[:, [0]]
    return {
        "standardized_rates": standardized_rates,
        "effects": effects,
        "ci_low": ci_low,
        "ci_high": ci_high,
        "pairwise_p": pairwise_p,
        "pairwise_holm_p": _holm_two(pairwise_p),
        "pairwise_se": pairwise_se,
        "global_p": global_p,
        "global_statistic": global_statistic,
        "covariance_rank": covariance_rank,
        "global_estimable": global_estimable,
        "outside_space": outside_space,
        "pooled_crude_effects": pooled_effects,
        "assigned_n": assigned_n.sum(axis=2),
        "observed_n": observed_n.sum(axis=2),
        "total_conversions": conversions.sum(axis=(1, 2)),
        "zero_event_cells": (conversions == 0).sum(axis=(1, 2)),
        "zero_event_arms": (conversions.sum(axis=2) == 0).sum(axis=1),
        "estimated_covariance": covariance,
    }


def _observed_counts(
    rng: np.random.Generator,
    assigned_n: np.ndarray,
    probability: np.ndarray,
    missing_if_zero: float,
    missing_if_one: float,
) -> tuple[np.ndarray, np.ndarray]:
    observed_probability = (
        probability * (1.0 - missing_if_one)
        + (1.0 - probability) * (1.0 - missing_if_zero)
    )
    observed_n = rng.binomial(assigned_n, observed_probability)
    observed_rate = np.divide(
        probability * (1.0 - missing_if_one), observed_probability,
        out=np.zeros_like(probability, dtype=float), where=observed_probability > 0,
    )
    conversions = rng.binomial(observed_n, observed_rate)
    return observed_n.astype(int), conversions.astype(int)


def run_multi_arm_design_aware_calibration(
    repetitions: int = 500,
    sample_sizes: Iterable[int] = (1200, 6000),
    baselines: Iterable[float] = (0.01, 0.10),
    treatment_shares: Iterable[float] = (0.50, 0.70),
    allocation_patterns: Iterable[str] = ("balanced", "varying_by_stratum"),
    missingness_scenarios: Iterable[str] = ("complete_outcomes", "mcar_10pct", "outcome_dependent_missingness"),
    alpha: float = 0.05,
    seed: int = 20261210,
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    if not isinstance(repetitions, int) or isinstance(repetitions, bool) or repetitions < 1:
        raise ValueError("repetitions must be a positive integer.")
    if not np.isfinite(alpha) or not 0 < alpha < 1:
        raise ValueError("alpha must be finite and between 0 and 1 (exclusive).")
    if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)) or seed < 0:
        raise ValueError("seed must be a non-negative integer.")
    sizes = tuple(int(x) for x in sample_sizes)
    baseline_values = tuple(float(x) for x in baselines)
    shares = tuple(float(x) for x in treatment_shares)
    patterns = tuple(str(x) for x in allocation_patterns)
    missingness = tuple(str(x) for x in missingness_scenarios)
    allowed_patterns = {"balanced", "varying_by_stratum"}
    allowed_missingness = {
        "complete_outcomes": (0.0, 0.0),
        "mcar_10pct": (0.10, 0.10),
        "outcome_dependent_missingness": (0.05, 0.30),
    }
    if not sizes or any(x < 240 for x in sizes):
        raise ValueError("sample_sizes must be non-empty and at least 240.")
    if not baseline_values or any(not np.isfinite(x) or not 0 < x < 0.50 for x in baseline_values):
        raise ValueError("baselines must be between 0 and 0.50 (exclusive).")
    if not shares or any(not np.isfinite(x) or not 0.25 <= x <= 0.75 for x in shares):
        raise ValueError("treatment_shares must be between 0.25 and 0.75.")
    if not patterns or any(x not in allowed_patterns for x in patterns):
        raise ValueError(f"allocation_patterns must be selected from {sorted(allowed_patterns)}.")
    if not missingness or any(x not in allowed_missingness for x in missingness):
        raise ValueError(f"missingness_scenarios must be selected from {sorted(allowed_missingness)}.")

    raw_records: list[dict] = []
    summaries: list[dict] = []
    scenario_specs: list[dict] = []
    scenario_index = 0
    for design in ("stratified_independent", "blocked_fixed_size"):
        for total_n in sizes:
            stratum_sizes = np.asarray(_apportion(total_n, _STRATUM_SHARES), dtype=int)
            if stratum_sizes.min() < 12:
                raise ValueError("Each stratum must contain at least 12 participants.")
            weights = stratum_sizes / stratum_sizes.sum()
            for baseline in baseline_values:
                control_probability = np.clip(baseline * _BASELINE_MULTIPLIERS, 1e-8, 0.95)
                delta = min(0.02, baseline * 0.25, (1.0 - 1.5 * baseline) * 0.25)
                effect_scenarios = {
                    "global_null": (np.zeros(4), np.zeros(4)),
                    "one_treatment_positive": (np.full(4, delta), np.zeros(4)),
                    "both_treatments_positive": (np.full(4, delta), np.full(4, delta)),
                    "heterogeneous_zero_average": (
                        np.asarray([-delta, 0.0, 0.0, 0.25 * delta]), np.zeros(4)
                    ),
                }
                for overall_treatment_share in shares:
                    for pattern in patterns:
                        if pattern == "balanced":
                            within_stratum_treatment_share = np.full(4, overall_treatment_share)
                        else:
                            offsets = np.asarray([0.25, -0.25, 0.25, 0.0])
                            offsets[-1] = -float(np.dot(weights[:-1], offsets[:-1]) / weights[-1])
                            amplitude = min(
                                (0.75 - overall_treatment_share) / float(offsets.max()),
                                (overall_treatment_share - 0.25) / float(-offsets.min()),
                                1.0,
                            )
                            within_stratum_treatment_share = overall_treatment_share + amplitude * offsets
                        arm_probabilities = np.column_stack((
                            1.0 - within_stratum_treatment_share,
                            within_stratum_treatment_share / 2.0,
                            within_stratum_treatment_share / 2.0,
                        ))
                        for effect_name, (effect_a, effect_b) in effect_scenarios.items():
                            probabilities = np.vstack((
                                control_probability,
                                control_probability + effect_a,
                                control_probability + effect_b,
                            ))
                            if np.any(probabilities <= 0) or np.any(probabilities >= 1):
                                raise ValueError("The generated outcome probabilities must be between 0 and 1.")
                            true_effects = np.asarray([np.dot(weights, effect_a), np.dot(weights, effect_b)])
                            for missing_name in missingness:
                                miss_zero, miss_one = allowed_missingness[missing_name]
                                scenario_seed = int(np.random.SeedSequence([int(seed), scenario_index]).generate_state(1)[0])
                                rng = np.random.default_rng(scenario_seed)
                                if design == "blocked_fixed_size":
                                    planned = np.asarray([
                                        _apportion(int(n_h), arm_shares)
                                        for n_h, arm_shares in zip(stratum_sizes, arm_probabilities, strict=True)
                                    ], dtype=int)
                                    assigned = np.tile(planned.T[None, :, :], (repetitions, 1, 1))
                                else:
                                    assigned = np.empty((repetitions, 3, 4), dtype=int)
                                    for h in range(4):
                                        assigned[:, :, h] = rng.multinomial(
                                            int(stratum_sizes[h]), arm_probabilities[h], size=repetitions
                                        )
                                if np.any(assigned < 2):
                                    raise ValueError("A simulated arm/stratum cell has fewer than two assigned records.")
                                observed = np.empty_like(assigned)
                                conversions = np.empty_like(assigned)
                                for arm_index in range(3):
                                    p = np.broadcast_to(probabilities[arm_index], (repetitions, 4))
                                    observed[:, arm_index, :], conversions[:, arm_index, :] = _observed_counts(
                                        rng, assigned[:, arm_index, :], p, miss_zero, miss_one
                                    )
                                if np.any(observed < 2):
                                    raise ValueError("A simulated arm/stratum cell has fewer than two observed outcomes.")
                                result = _multi_arm_arrays(assigned, observed, conversions, weights, alpha)
                                effects = result["effects"]
                                ci_covered = (
                                    (result["ci_low"] <= true_effects[None, :])
                                    & (result["ci_high"] >= true_effects[None, :])
                                )
                                ci_estimable = np.isfinite(result["ci_low"]) & np.isfinite(result["ci_high"])
                                global_estimable = result["global_estimable"]
                                global_reject = global_estimable & (result["global_p"] < alpha)
                                if effect_name in {"global_null", "heterogeneous_zero_average"}:
                                    global_metric = "type_i_error_rate_for_weighted_rd_vector_null"
                                    global_interpretation = "The two weighted standardized risk differences are zero; for heterogeneous_zero_average, stratum-specific effects are not all zero."
                                else:
                                    global_metric = "global_wald_power"
                                    global_interpretation = "At least one weighted standardized treatment-versus-control risk difference is positive."
                                holm = result["pairwise_holm_p"]
                                pairwise_any = np.any(holm < alpha, axis=1)
                                global_count = int(global_reject.sum())
                                global_low, global_high = wilson_interval(global_count, repetitions)
                                fwer_count = int(pairwise_any.sum())
                                fwer_low, fwer_high = wilson_interval(fwer_count, repetitions)
                                summary = {
                                    "scenario_id": f"{design}_N{total_n}_base{baseline:.3f}_share{overall_treatment_share:.2f}_{pattern}_{effect_name}_{missing_name}",
                                    "allocation_design": design,
                                    "total_n": int(total_n),
                                    "baseline_rate_parameter": baseline,
                                    "overall_treatment_share": overall_treatment_share,
                                    "allocation_pattern": pattern,
                                    "within_stratum_treatment_shares": json.dumps(within_stratum_treatment_share.tolist()),
                                    "effect_scenario": effect_name,
                                    "missingness_scenario": missing_name,
                                    "true_weighted_rd_treatment_a": float(true_effects[0]),
                                    "true_weighted_rd_treatment_b": float(true_effects[1]),
                                    "global_wald_operating_metric": global_metric,
                                    "global_wald_rejection_rate": float(global_count / repetitions),
                                    "global_wald_rejection_mc95_low": float(global_low),
                                    "global_wald_rejection_mc95_high": float(global_high),
                                    "global_test_estimable_share": float(np.mean(global_estimable)),
                                    "global_test_zero_rank_share": float(np.mean(result["covariance_rank"] == 0)),
                                    "pairwise_holm_metric": (
                                        "familywise_error_rate_under_global_null"
                                        if effect_name == "global_null"
                                        else "any_adjusted_rejection_rate_not_familywise_error"
                                    ),
                                    "pairwise_holm_any_rejection_rate": float(fwer_count / repetitions),
                                    "pairwise_holm_any_rejection_mc95_low": float(fwer_low),
                                    "pairwise_holm_any_rejection_mc95_high": float(fwer_high),
                                    "treatment_a_ci_coverage": float(np.mean(ci_covered[:, 0][ci_estimable[:, 0]])) if ci_estimable[:, 0].any() else float("nan"),
                                    "treatment_b_ci_coverage": float(np.mean(ci_covered[:, 1][ci_estimable[:, 1]])) if ci_estimable[:, 1].any() else float("nan"),
                                    "pairwise_ci_estimable_share": float(np.mean(ci_estimable)),
                                    "treatment_a_rd_bias": float(np.mean(effects[:, 0] - true_effects[0])),
                                    "treatment_b_rd_bias": float(np.mean(effects[:, 1] - true_effects[1])),
                                    "treatment_a_rd_rmse": float(np.sqrt(np.mean((effects[:, 0] - true_effects[0]) ** 2))),
                                    "treatment_b_rd_rmse": float(np.sqrt(np.mean((effects[:, 1] - true_effects[1]) ** 2))),
                                    "n_simulations": repetitions,
                                    "global_wald_interpretation": global_interpretation,
                                }
                                summaries.append(summary)
                                for iteration in range(repetitions):
                                    raw_records.append({
                                        "scenario_id": summary["scenario_id"],
                                        "allocation_design": design,
                                        "iteration": iteration + 1,
                                        "scenario_seed": scenario_seed,
                                        "global_wald_p_value": None if not global_estimable[iteration] else float(result["global_p"][iteration]),
                                        "global_wald_statistic": None if not global_estimable[iteration] else float(result["global_statistic"][iteration]),
                                        "global_wald_rank": int(result["covariance_rank"][iteration]),
                                        "total_conversions": int(result["total_conversions"][iteration]),
                                        "zero_event_cells": int(result["zero_event_cells"][iteration]),
                                        "zero_event_arms": int(result["zero_event_arms"][iteration]),
                                        "estimated_cov_aa": float(result["estimated_covariance"][iteration, 0, 0]),
                                        "estimated_cov_ab": float(result["estimated_covariance"][iteration, 0, 1]),
                                        "estimated_cov_bb": float(result["estimated_covariance"][iteration, 1, 1]),
                                        "treatment_a_effect": float(effects[iteration, 0]),
                                        "treatment_b_effect": float(effects[iteration, 1]),
                                        "treatment_a_cmh_p_value": float(result["pairwise_p"][iteration, 0]),
                                        "treatment_b_cmh_p_value": float(result["pairwise_p"][iteration, 1]),
                                        "treatment_a_holm_p_value": float(holm[iteration, 0]),
                                        "treatment_b_holm_p_value": float(holm[iteration, 1]),
                                        "treatment_a_ci_low": None if not ci_estimable[iteration, 0] else float(result["ci_low"][iteration, 0]),
                                        "treatment_a_ci_high": None if not ci_estimable[iteration, 0] else float(result["ci_high"][iteration, 0]),
                                        "treatment_b_ci_low": None if not ci_estimable[iteration, 1] else float(result["ci_low"][iteration, 1]),
                                        "treatment_b_ci_high": None if not ci_estimable[iteration, 1] else float(result["ci_high"][iteration, 1]),
                                        "allocation_pattern": pattern,
                                        "missingness_scenario": missing_name,
                                    })
                                scenario_specs.append({
                                    "scenario_id": summary["scenario_id"],
                                    "seed": scenario_seed,
                                    "weights": weights.tolist(),
                                    "stratum_sizes": stratum_sizes.tolist(),
                                    "baseline_probabilities": control_probability.tolist(),
                                    "treatment_a_effects": effect_a.tolist(),
                                    "treatment_b_effects": effect_b.tolist(),
                                    "stratum_treatment_shares": within_stratum_treatment_share.tolist(),
                                    "arm_allocation_by_stratum": arm_probabilities.tolist(),
                                    "missingness": {"p_missing_if_y0": miss_zero, "p_missing_if_y1": miss_one},
                                })
                                scenario_index += 1
    raw = pd.DataFrame.from_records(raw_records)
    summary = pd.DataFrame.from_records(summaries)
    metadata = {
        "benchmark": "stratified_blocked_three_arm_design_aware_calibration",
        "seed": int(seed),
        "repetitions_per_scenario": repetitions,
        "scenario_count": len(scenario_specs),
        "sample_sizes": list(sizes),
        "baselines": list(baseline_values),
        "overall_treatment_shares": list(shares),
        "allocation_patterns": list(patterns),
        "missingness_scenarios": list(missingness),
        "alpha": float(alpha),
        "scenarios": scenario_specs,
        "methods": {
            "global_test": "Covariance-aware Wald omnibus test for the two weighted standardized treatment-versus-control risk differences, with rank and estimability checks.",
            "pairwise_tests": "Two-sided Cochran-Mantel-Haenszel score tests; the planned two contrasts are Holm-adjusted as one family.",
            "intervals": "Separate weighted Wald confidence intervals for each standardized risk difference.",
        },
        "claim_boundary": "Internal simulation evidence only; not a comparison with commercial experimentation platforms. CMH rejection under heterogeneous zero-average effects is not labeled Type I error for the weighted risk-difference estimand.",
    }
    return raw, summary, metadata


def write_multi_arm_calibration_outputs(raw: pd.DataFrame, summary: pd.DataFrame, metadata: dict, output_dir: Path) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "raw": output_dir / "multi_arm_design_aware_calibration_raw.csv",
        "summary": output_dir / "multi_arm_design_aware_calibration_summary.csv",
        "metadata": output_dir / "multi_arm_design_aware_calibration_metadata.json",
        "report": output_dir / "multi_arm_design_aware_calibration_report.md",
    }
    raw.to_csv(paths["raw"], index=False)
    summary.to_csv(paths["summary"], index=False)
    paths["metadata"].write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    report = [
        "# Multi-arm design-aware statistical calibration", "",
        f"- Seed: `{metadata['seed']}`",
        f"- Repetitions per scenario: `{metadata['repetitions_per_scenario']:,}`",
        f"- Scenarios: `{metadata['scenario_count']}`",
        f"- Alpha: `{metadata['alpha']}`", "",
        "## Interpretation limits", "",
        "- This evaluates the repository's three-arm stratified/blocked methods; it is not a commercial-platform head-to-head.",
        "- The global Wald test targets the vector of weighted standardized risk differences. The CMH pairwise test has a no-within-stratum-association null, which is not equivalent to a zero weighted-average effect under heterogeneity.",
        "- The heterogeneous zero-average scenario is reported separately to prevent mislabeling CMH rejection as Type I error for the weighted risk-difference estimand.",
        "- Outcome-dependent missingness measures complete-case sensitivity; it is not a correction procedure.",
        "",
    ]
    paths["report"].write_text("\n".join(report), encoding="utf-8")
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description="Calibrate stratified and blocked three-arm inference.")
    parser.add_argument("--repetitions", type=int, default=500)
    parser.add_argument("--sample-sizes", type=int, nargs="+", default=[1200, 6000])
    parser.add_argument("--baselines", type=float, nargs="+", default=[0.01, 0.10])
    parser.add_argument("--treatment-shares", type=float, nargs="+", default=[0.50, 0.70])
    parser.add_argument("--allocation-patterns", nargs="+", default=["balanced", "varying_by_stratum"])
    parser.add_argument("--missingness-scenarios", nargs="+", default=["complete_outcomes", "mcar_10pct", "outcome_dependent_missingness"])
    parser.add_argument("--alpha", type=float, default=0.05)
    parser.add_argument("--seed", type=int, default=20261210)
    parser.add_argument("--output-dir", type=Path, default=Path("reports/generated/multi-arm-design-aware-calibration"))
    args = parser.parse_args()
    raw, summary, metadata = run_multi_arm_design_aware_calibration(
        repetitions=args.repetitions, sample_sizes=args.sample_sizes, baselines=args.baselines,
        treatment_shares=args.treatment_shares, allocation_patterns=args.allocation_patterns,
        missingness_scenarios=args.missingness_scenarios, alpha=args.alpha, seed=args.seed,
    )
    paths = write_multi_arm_calibration_outputs(raw, summary, metadata, args.output_dir)
    print(f"Completed {metadata['scenario_count']} multi-arm scenarios; {len(raw):,} replicate rows.")
    print(f"Report: {paths['report']}")


if __name__ == "__main__":
    main()
