"""Monte Carlo calibration for the stratified/blocked binary estimator.

This benchmark evaluates the production estimand and CMH/Wald procedures
under explicit data-generating mechanisms. It is not a benchmark of Eppo,
Statsig, Optimizely, or any proprietary platform.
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
_STRATUM_BASELINE_MULTIPLIERS = np.asarray([0.50, 0.80, 1.20, 1.50])


def _apportion(total: int, shares: tuple[float, ...]) -> tuple[int, ...]:
    raw = np.asarray(shares, dtype=float) * total
    counts = np.floor(raw).astype(int)
    remaining = total - int(counts.sum())
    order = np.argsort(-(raw - counts), kind="stable")
    for index in order[:remaining]:
        counts[index] += 1
    return tuple(int(value) for value in counts)


def _effect_scenarios(baseline: float) -> dict[str, tuple[float, ...]]:
    delta = min(0.02, baseline * 0.25, (1.0 - 1.5 * baseline) * 0.25)
    return {
        "global_null": (0.0, 0.0, 0.0, 0.0),
        "homogeneous_positive": (delta, delta, delta, delta),
        # With the fixed stratum weights (0.10, 0.20, 0.30, 0.40), this
        # deliberately heterogeneous effect vector has a weighted average of 0.
        # The CMH null is nevertheless false because effects are nonzero in
        # some strata. Its rejection rate is descriptive, not Type I error.
        "heterogeneous_zero_average": (-delta, 0.0, 0.0, 0.25 * delta),
    }


def _observed_binary_counts(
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
        probability * (1.0 - missing_if_one),
        observed_probability,
        out=np.zeros_like(probability, dtype=float),
        where=observed_probability > 0,
    )
    conversions = rng.binomial(observed_n, observed_rate)
    return observed_n.astype(int), conversions.astype(int)


def _design_aware_arrays(
    control_n: np.ndarray,
    control_x: np.ndarray,
    treatment_n: np.ndarray,
    treatment_x: np.ndarray,
    stratum_weights: np.ndarray,
    alpha: float,
) -> dict[str, np.ndarray]:
    """Vectorized implementation parity-checked against production inference."""
    if not (
        control_n.shape == control_x.shape == treatment_n.shape == treatment_x.shape
    ):
        raise ValueError("All per-stratum count arrays must have identical shapes.")
    if control_n.ndim != 2 or control_n.shape[1] != len(stratum_weights):
        raise ValueError("Count arrays must have shape (repetitions, number_of_strata).")
    if np.any(control_n < 2) or np.any(treatment_n < 2):
        raise ValueError("Every simulated arm/stratum cell needs at least two assigned records.")

    control_rate = control_x / control_n
    treatment_rate = treatment_x / treatment_n
    differences = treatment_rate - control_rate
    estimate = differences @ stratum_weights

    # This matches np.var(binary_outcomes, ddof=1) / n from the production code:
    # p * (1-p) / (n-1), not the usual plug-in p * (1-p) / n.
    control_variance_of_mean = control_rate * (1.0 - control_rate) / (control_n - 1)
    treatment_variance_of_mean = treatment_rate * (1.0 - treatment_rate) / (treatment_n - 1)
    variance = (
        (stratum_weights ** 2)
        * (control_variance_of_mean + treatment_variance_of_mean)
    ).sum(axis=1)
    standard_error = np.sqrt(np.maximum(variance, 0.0))
    critical = float(norm.ppf(1.0 - alpha / 2.0))
    ci_low = np.where(
        standard_error > 0,
        np.maximum(-1.0, estimate - critical * standard_error),
        np.nan,
    )
    ci_high = np.where(
        standard_error > 0,
        np.minimum(1.0, estimate + critical * standard_error),
        np.nan,
    )

    combined_n = control_n + treatment_n
    combined_successes = control_x + treatment_x
    combined_failures = combined_n - combined_successes
    score_by_stratum = treatment_x - (
        treatment_n * combined_successes / combined_n
    )
    variance_by_stratum = (
        treatment_n * control_n * combined_successes * combined_failures
        / (combined_n ** 2 * (combined_n - 1))
    )
    score = score_by_stratum.sum(axis=1)
    score_variance = variance_by_stratum.sum(axis=1)
    statistic = np.divide(
        score ** 2,
        score_variance,
        out=np.zeros_like(score, dtype=float),
        where=score_variance > 0,
    )
    p_value = chi2.sf(statistic, df=1)
    zero_variance = score_variance <= 0
    p_value[zero_variance] = np.where(
        np.abs(score[zero_variance]) <= 1e-12, 1.0, 0.0
    )

    pooled_control = control_x.sum(axis=1) / control_n.sum(axis=1)
    pooled_treatment = treatment_x.sum(axis=1) / treatment_n.sum(axis=1)
    return {
        "risk_difference": estimate,
        "ci_low": ci_low,
        "ci_high": ci_high,
        "p_value": p_value,
        "standard_error": standard_error,
        "pooled_crude_risk_difference": pooled_treatment - pooled_control,
        "control_observed_n": control_n.sum(axis=1),
        "treatment_observed_n": treatment_n.sum(axis=1),
    }


def _wilson(successes: int, total: int) -> tuple[float, float]:
    low, high = wilson_interval(successes, total)
    return float(low), float(high)


def run_design_aware_calibration(
    repetitions: int = 500,
    sample_sizes: Iterable[int] = (1200, 6000),
    baselines: Iterable[float] = (0.01, 0.10),
    allocation_shares: Iterable[float] = (0.50, 0.70),
    allocation_patterns: Iterable[str] = ("balanced", "varying_by_stratum"),
    missingness_scenarios: Iterable[str] = (
        "complete_outcomes", "mcar_10pct", "outcome_dependent_missingness"
    ),
    alpha: float = 0.05,
    seed: int = 20261210,
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Evaluate Type I error, power, coverage, bias and RMSE under stratification."""
    if not isinstance(repetitions, int) or isinstance(repetitions, bool) or repetitions < 1:
        raise ValueError("repetitions must be a positive integer.")
    if not np.isfinite(alpha) or not 0 < alpha < 1:
        raise ValueError("alpha must be finite and between 0 and 1 (exclusive).")
    if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)) or seed < 0:
        raise ValueError("seed must be a non-negative integer.")

    sizes = tuple(int(value) for value in sample_sizes)
    baseline_values = tuple(float(value) for value in baselines)
    shares = tuple(float(value) for value in allocation_shares)
    patterns = tuple(str(value) for value in allocation_patterns)
    missingness = tuple(str(value) for value in missingness_scenarios)
    supported_patterns = {"balanced", "varying_by_stratum"}
    if not patterns or any(value not in supported_patterns for value in patterns):
        raise ValueError(f"allocation_patterns must be selected from {sorted(supported_patterns)}.")
    supported_missingness = {
        "complete_outcomes": (0.0, 0.0),
        "mcar_10pct": (0.10, 0.10),
        "outcome_dependent_missingness": (0.05, 0.30),
    }
    if not sizes or any(value < 240 for value in sizes):
        raise ValueError("sample_sizes must be non-empty; each total N must be at least 240.")
    if not baseline_values or any(not np.isfinite(value) or not 0 < value < 0.50 for value in baseline_values):
        raise ValueError("baselines must be probabilities greater than 0 and below 0.50.")
    if not shares or any(not np.isfinite(value) or not 0.25 <= value <= 0.75 for value in shares):
        raise ValueError("allocation_shares must be treatment shares between 0.25 and 0.75.")
    if not missingness or any(value not in supported_missingness for value in missingness):
        raise ValueError(f"missingness_scenarios must be selected from {sorted(supported_missingness)}.")

    raw_records: list[dict] = []
    summary_records: list[dict] = []
    scenario_metadata: list[dict] = []
    scenario_index = 0

    for design in ("stratified_independent", "blocked_fixed_size"):
        for total_n in sizes:
            stratum_sizes = np.asarray(_apportion(total_n, _STRATUM_SHARES), dtype=int)
            if np.min(stratum_sizes) < 12:
                raise ValueError("Each generated stratum must contain at least 12 participants.")
            weights = stratum_sizes / stratum_sizes.sum()
            for baseline in baseline_values:
                control_probabilities = np.clip(
                    baseline * _STRATUM_BASELINE_MULTIPLIERS, 1e-8, 0.95
                )
                for treatment_share in shares:
                    for allocation_pattern in patterns:
                        if allocation_pattern == "balanced":
                            stratum_treatment_shares = np.full(
                                len(stratum_sizes), treatment_share, dtype=float
                            )
                        else:
                            # The offsets have a weighted mean of zero under
                            # the generated population strata. Thus the
                            # configured overall treatment share is retained,
                            # while the within-stratum shares differ.
                            offsets = np.asarray([0.25, -0.25, 0.25, 0.0], dtype=float)
                            offsets[-1] = -float(
                                np.dot(weights[:-1], offsets[:-1]) / weights[-1]
                            )
                            upward_room = 0.75 - treatment_share
                            downward_room = treatment_share - 0.25
                            amplitude = min(
                                1.0,
                                upward_room / float(np.max(offsets)),
                                downward_room / float(-np.min(offsets)),
                            )
                            stratum_treatment_shares = treatment_share + amplitude * offsets
                        if (
                            np.any(stratum_treatment_shares < 0.25 - 1e-12)
                            or np.any(stratum_treatment_shares > 0.75 + 1e-12)
                        ):
                            raise ValueError(
                                "Generated stratum-specific shares are outside [0.25, 0.75]."
                            )

                        for effect_name, effects_tuple in _effect_scenarios(baseline).items():
                            effects = np.asarray(effects_tuple, dtype=float)
                            treatment_probabilities = control_probabilities + effects
                            if np.any(treatment_probabilities <= 0) or np.any(treatment_probabilities >= 1):
                                raise ValueError(
                                    "The selected baseline/effect grid produced invalid outcome probabilities."
                                )
                            true_effect = float(np.dot(weights, effects))

                            for missingness_name in missingness:
                                miss_zero, miss_one = supported_missingness[missingness_name]
                                scenario_seed = int(
                                    np.random.SeedSequence([int(seed), scenario_index])
                                    .generate_state(1)[0]
                                )
                                rng = np.random.default_rng(scenario_seed)

                                if design == "blocked_fixed_size":
                                    planned_counts = [
                                        _apportion(
                                            int(n_h),
                                            (1.0 - float(stratum_share), float(stratum_share)),
                                        )
                                        for n_h, stratum_share in zip(
                                            stratum_sizes, stratum_treatment_shares, strict=True
                                        )
                                    ]
                                    control_assigned = np.tile(
                                        np.asarray([item[0] for item in planned_counts], dtype=int),
                                        (repetitions, 1),
                                    )
                                    treatment_assigned = np.tile(
                                        np.asarray([item[1] for item in planned_counts], dtype=int),
                                        (repetitions, 1),
                                    )
                                else:
                                    treatment_assigned = rng.binomial(
                                        stratum_sizes[None, :],
                                        stratum_treatment_shares[None, :],
                                        size=(repetitions, len(stratum_sizes)),
                                    )
                                    control_assigned = stratum_sizes[None, :] - treatment_assigned

                                if np.any(control_assigned < 2) or np.any(treatment_assigned < 2):
                                    raise ValueError(
                                        "A simulated arm/stratum cell has fewer than two assigned participants."
                                    )

                                control_observed_n, control_x = _observed_binary_counts(
                                    rng, control_assigned,
                                    np.broadcast_to(control_probabilities, control_assigned.shape),
                                    miss_zero, miss_one,
                                )
                                treatment_observed_n, treatment_x = _observed_binary_counts(
                                    rng, treatment_assigned,
                                    np.broadcast_to(treatment_probabilities, treatment_assigned.shape),
                                    miss_zero, miss_one,
                                )
                                if np.any(control_observed_n < 2) or np.any(treatment_observed_n < 2):
                                    raise ValueError(
                                        "A simulated arm/stratum cell has fewer than two observed outcomes."
                                    )

                                estimates = _design_aware_arrays(
                                    control_observed_n, control_x,
                                    treatment_observed_n, treatment_x,
                                    weights, alpha,
                                )
                                estimate = estimates["risk_difference"]
                                p_values = estimates["p_value"]
                                ci_low, ci_high = estimates["ci_low"], estimates["ci_high"]
                                ci_estimable = np.isfinite(ci_low) & np.isfinite(ci_high)
                                covers = ci_estimable & (ci_low <= true_effect) & (ci_high >= true_effect)
                                errors = estimate - true_effect
                                pooled_errors = estimates["pooled_crude_risk_difference"] - true_effect

                                if effect_name == "global_null":
                                    operating_metric = "type_i_error_rate"
                                    operating = p_values < alpha
                                    interpretation = "CMH null is true in every stratum."
                                elif effect_name == "homogeneous_positive":
                                    operating_metric = "directional_power"
                                    operating = (p_values < alpha) & (estimate > 0)
                                    interpretation = "CMH null is false in every stratum; the risk difference is homogeneous."
                                else:
                                    operating_metric = "not_applicable_cmh_null_differs_from_weighted_rd_null"
                                    operating = p_values < alpha
                                    interpretation = (
                                        "CMH rejection is descriptive only: nonzero stratum effects coexist with a zero "
                                        "weighted average risk difference, so the CMH null differs from the weighted-RD null."
                                    )

                                operating_count = int(operating.sum())
                                operating_low, operating_high = _wilson(operating_count, repetitions)
                                coverage_count = int(covers.sum())
                                coverage_denominator = int(ci_estimable.sum())
                                if coverage_denominator:
                                    coverage_low, coverage_high = _wilson(coverage_count, coverage_denominator)
                                    coverage = coverage_count / coverage_denominator
                                else:
                                    coverage_low = coverage_high = coverage = float("nan")

                                scenario_id = (
                                    f"{design}_N{total_n}_base{baseline:.3f}_treat{treatment_share:.2f}_"
                                    f"{allocation_pattern}_{effect_name}_{missingness_name}"
                                )
                                summary_records.append({
                                    "scenario_id": scenario_id,
                                    "allocation_design": design,
                                    "total_n": int(total_n),
                                    "stratum_sizes": json.dumps(stratum_sizes.tolist()),
                                    "stratum_weights": json.dumps(weights.tolist()),
                                    "baseline_rate_parameter": baseline,
                                    "treatment_allocation_share": treatment_share,
                                    "allocation_pattern": allocation_pattern,
                                    "stratum_treatment_shares": json.dumps(stratum_treatment_shares.tolist()),
                                    "effect_scenario": effect_name,
                                    "missingness_scenario": missingness_name,
                                    "true_weighted_risk_difference": true_effect,
                                    "cmh_operating_metric": operating_metric,
                                    "cmh_operating_rate": float(operating_count / repetitions),
                                    "cmh_operating_rate_mc95_low": operating_low,
                                    "cmh_operating_rate_mc95_high": operating_high,
                                    "cmh_rejection_rate_descriptive": float(np.mean(p_values < alpha)),
                                    "weighted_rd_ci_coverage": float(coverage),
                                    "weighted_rd_ci_coverage_mc95_low": coverage_low,
                                    "weighted_rd_ci_coverage_mc95_high": coverage_high,
                                    "ci_estimable_share": float(np.mean(ci_estimable)),
                                    "weighted_rd_bias": float(np.mean(errors)),
                                    "weighted_rd_rmse": float(np.sqrt(np.mean(errors ** 2))),
                                    "pooled_crude_rd_bias": float(np.mean(pooled_errors)),
                                    "pooled_crude_rd_rmse": float(np.sqrt(np.mean(pooled_errors ** 2))),
                                    "mean_missing_outcome_share": float(
                                        1.0 - (
                                            estimates["control_observed_n"].mean()
                                            + estimates["treatment_observed_n"].mean()
                                        ) / total_n
                                    ),
                                    "n_simulations": repetitions,
                                    "p_value_interpretation": interpretation,
                                })

                                for iteration in range(repetitions):
                                    raw_records.append({
                                        "scenario_id": scenario_id,
                                        "allocation_design": design,
                                        "iteration": iteration + 1,
                                        "scenario_seed": scenario_seed,
                                        "total_n": int(total_n),
                                        "baseline_rate_parameter": baseline,
                                        "treatment_allocation_share": treatment_share,
                                        "allocation_pattern": allocation_pattern,
                                        "stratum_treatment_shares": json.dumps(stratum_treatment_shares.tolist()),
                                        "effect_scenario": effect_name,
                                        "missingness_scenario": missingness_name,
                                        "true_weighted_risk_difference": true_effect,
                                        "estimated_weighted_risk_difference": float(estimate[iteration]),
                                        "pooled_crude_risk_difference": float(estimates["pooled_crude_risk_difference"][iteration]),
                                        "cmh_p_value": float(p_values[iteration]),
                                        "confidence_interval_low": None if not ci_estimable[iteration] else float(ci_low[iteration]),
                                        "confidence_interval_high": None if not ci_estimable[iteration] else float(ci_high[iteration]),
                                        "confidence_interval_covers_truth": None if not ci_estimable[iteration] else bool(covers[iteration]),
                                        "ci_estimable": bool(ci_estimable[iteration]),
                                        "control_observed_n": int(estimates["control_observed_n"][iteration]),
                                        "treatment_observed_n": int(estimates["treatment_observed_n"][iteration]),
                                        "alpha": float(alpha),
                                    })

                                scenario_metadata.append({
                                    "scenario_id": scenario_id,
                                    "scenario_seed": scenario_seed,
                                    "allocation_design": design,
                                    "stratum_sizes": stratum_sizes.tolist(),
                                    "stratum_weights": weights.tolist(),
                                    "control_probabilities_by_stratum": control_probabilities.tolist(),
                                    "treatment_probabilities_by_stratum": treatment_probabilities.tolist(),
                                    "treatment_effects_by_stratum": effects.tolist(),
                                    "true_weighted_risk_difference": true_effect,
                                    "planned_treatment_counts_by_stratum": (
                                        None if design == "stratified_independent"
                                        else [int(item[1]) for item in planned_counts]
                                    ),
                                    "treatment_allocation_share": treatment_share,
                                    "allocation_pattern": allocation_pattern,
                                    "stratum_treatment_shares": stratum_treatment_shares.tolist(),
                                    "missingness_scenario": missingness_name,
                                    "missing_probability_if_outcome_zero": miss_zero,
                                    "missing_probability_if_outcome_one": miss_one,
                                })
                                scenario_index += 1

    raw = pd.DataFrame.from_records(raw_records)
    summary = pd.DataFrame.from_records(summary_records)
    metadata = {
        "benchmark": "stratified_and_blocked_binary_design_aware_calibration",
        "seed": int(seed),
        "repetitions_per_scenario": repetitions,
        "alpha": float(alpha),
        "confidence_level": 1.0 - alpha,
        "monte_carlo_confidence_level": 0.95,
        "sample_sizes": list(sizes),
        "baseline_rate_parameters": list(baseline_values),
        "treatment_allocation_shares": list(shares),
        "allocation_patterns": list(patterns),
        "missingness_scenarios": list(missingness),
        "stratum_population_shares": list(_STRATUM_SHARES),
        "stratum_baseline_multipliers": _STRATUM_BASELINE_MULTIPLIERS.tolist(),
        "scenario_count": len(scenario_metadata),
        "scenario_specifications": scenario_metadata,
        "random_generator": "numpy.random.default_rng with scenario-specific SeedSequence streams",
        "assignment_mechanisms": {
            "stratified_independent": "Within each fixed-size stratum, treatment assignment is Bernoulli with the configured stratum-specific share; control receives the complement.",
            "blocked_fixed_size": "Within each stratum, fixed arm counts are obtained by deterministic largest-remainder apportionment using the configured stratum-specific share.",
        },
        "estimator": "Sample-population-standardized complete-case risk difference using assigned-population stratum weights N_h/N.",
        "confidence_interval": "Normal Wald interval using sum_h w_h^2 times within-arm sample variances divided by observed arm counts; zero estimated variance is not estimable.",
        "test": "Two-sided Cochran-Mantel-Haenszel score test of no within-stratum arm/outcome association.",
        "pooled_reference": "Crude difference in pooled observed arm conversion rates; descriptive reference only. Varying-by-stratum allocation can change the stratum composition of the observed arm samples.",
        "missingness": (
            "Complete outcomes, MCAR 10%, and outcome-dependent missingness with P(missing|Y=0)=0.05 "
            "and P(missing|Y=1)=0.30 in both arms. The production estimator remains complete-case; "
            "MNAR scenarios intentionally measure sensitivity/bias rather than claiming correction."
        ),
        "interpretation_boundary": (
            "For heterogeneous effects, the CMH no-within-stratum-association null is not equivalent to a zero "
            "weighted-average risk difference. Its rejection rate is therefore descriptive in the zero-average "
            "heterogeneity scenario, not a Type I error rate. Monte Carlo calibration is not a comparison with "
            "commercial platforms and does not prove universal performance."
        ),
    }
    return raw, summary, metadata


def write_design_aware_calibration_outputs(
    raw: pd.DataFrame,
    summary: pd.DataFrame,
    metadata: dict,
    output_dir: Path,
) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "raw": output_dir / "design_aware_calibration_raw.csv",
        "summary": output_dir / "design_aware_calibration_summary.csv",
        "metadata": output_dir / "design_aware_calibration_metadata.json",
        "report": output_dir / "design_aware_calibration_report.md",
    }
    raw.to_csv(paths["raw"], index=False)
    summary.to_csv(paths["summary"], index=False)
    paths["metadata"].write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    report_lines = [
        "# Design-aware statistical calibration",
        "",
        f"- Seed: `{metadata['seed']}`",
        f"- Repetitions per scenario: `{metadata['repetitions_per_scenario']:,}`",
        f"- Scenarios: `{metadata['scenario_count']}`",
        f"- Alpha: `{metadata['alpha']}`",
        "",
        "## Summary",
        "",
        "The CSV summary contains the CMH operating characteristic, confidence-interval coverage, estimability share, bias/RMSE, and a crude pooled reference for each scenario.",
        "",
        "## Interpretation limits",
        "",
        "- The benchmark evaluates this repository's stratified/blocked binary inference under the stated data-generating process. It is not a head-to-head benchmark of Eppo, Statsig, or Optimizely.",
        "- In the heterogeneous zero-average scenario, the CMH null is false even though the weighted average risk difference is zero. Its rejection rate is descriptive, not Type I error.",
        "- Outcome-dependent missingness is intentionally included to show how complete-case estimates can become biased. It is not a missing-data correction method.",
        "- A high coverage rate in one simulation grid is not proof of universal confidence-interval calibration.",
        "",
        "## Reproduction",
        "",
        "```powershell",
        "python -m src.evaluation.design_aware_calibration --repetitions 500 --sample-sizes 1200 6000 --baselines 0.01 0.10 --allocation-shares 0.50 0.70 --allocation-patterns balanced varying_by_stratum --seed 20261210 --output-dir reports/generated/design-aware-calibration",
        "```",
        "",
        "Retain the raw replicate CSV and metadata JSON with any reported benchmark numbers.",
    ]
    paths["report"].write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description="Calibrate stratified and blocked binary inference.")
    parser.add_argument("--repetitions", type=int, default=500)
    parser.add_argument("--sample-sizes", type=int, nargs="+", default=[1200, 6000])
    parser.add_argument("--baselines", type=float, nargs="+", default=[0.01, 0.10])
    parser.add_argument("--allocation-shares", type=float, nargs="+", default=[0.50, 0.70])
    parser.add_argument("--allocation-patterns", nargs="+", default=["balanced", "varying_by_stratum"])
    parser.add_argument(
        "--missingness-scenarios", nargs="+",
        default=["complete_outcomes", "mcar_10pct", "outcome_dependent_missingness"],
    )
    parser.add_argument("--alpha", type=float, default=0.05)
    parser.add_argument("--seed", type=int, default=20261210)
    parser.add_argument("--output-dir", type=Path, default=Path("reports/generated/design-aware-calibration"))
    args = parser.parse_args()
    raw, summary, metadata = run_design_aware_calibration(
        repetitions=args.repetitions,
        sample_sizes=args.sample_sizes,
        baselines=args.baselines,
        allocation_shares=args.allocation_shares,
        allocation_patterns=args.allocation_patterns,
        missingness_scenarios=args.missingness_scenarios,
        alpha=args.alpha,
        seed=args.seed,
    )
    paths = write_design_aware_calibration_outputs(raw, summary, metadata, args.output_dir)
    print(f"Completed {metadata['scenario_count']} scenarios; {len(raw):,} replicate rows.")
    print(f"Report: {paths['report']}")


if __name__ == "__main__":
    main()
