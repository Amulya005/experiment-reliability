"""Fast Monte Carlo calibration benchmark for two- and three-arm binary experiments.

Known assignment counts and Bernoulli outcome rates are used to create
simulation ground truth. Ground truth is retained only by this benchmark
harness and is never supplied to an inference routine. This is a simulation
study, not a real-world performance claim.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd
from scipy.stats import chi2, fisher_exact, norm

from src.evaluation.metrics import wilson_interval


def _largest_remainder_counts(total: int, shares: tuple[float, ...]) -> tuple[int, ...]:
    raw = np.asarray(shares, dtype=float) * total
    counts = np.floor(raw).astype(int)
    remainder = total - int(counts.sum())
    order = np.argsort(-(raw - counts), kind="stable")
    for index in order[:remainder]:
        counts[index] += 1
    return tuple(int(value) for value in counts)


def _scenario_specs(sample_sizes: tuple[int, ...], baselines: tuple[float, ...]) -> list[dict]:
    specs: list[dict] = []
    designs = (
        ("two_arm", ("Control", "Treatment"), ((0.50, 0.50), (0.70, 0.30))),
        ("three_arm", ("Control", "Treatment_A", "Treatment_B"), ((1 / 3, 1 / 3, 1 / 3), (0.50, 0.25, 0.25))),
    )
    for design, arms, allocations in designs:
        for total_n in sample_sizes:
            for baseline in baselines:
                positive = min(0.02, (1.0 - baseline) / 2.0)
                negative = -min(0.02, baseline / 2.0)
                if design == "two_arm":
                    effect_sets = ((0.0,), (positive,), (negative,))
                else:
                    positive_b = min(0.03, (1.0 - baseline) / 2.0)
                    effect_sets = (
                        (0.0, 0.0),
                        (positive, 0.0),
                        (positive, positive_b),
                        (negative, 0.0),
                        (0.0, negative),
                        (positive, negative),
                    )
                for shares in allocations:
                    for effects in effect_sets:
                        if any(baseline + effect < 0 or baseline + effect > 1 for effect in effects):
                            continue
                        effect_label = "_".join(f"{value:.3f}" for value in effects)
                        allocation_label = "-".join(f"{value:.2f}" for value in shares)
                        specs.append({
                            "design": design,
                            "arms": arms,
                            "sample_sizes": _largest_remainder_counts(total_n, shares),
                            "allocation_shares": shares,
                            "baseline_rate": baseline,
                            "treatment_effects": effects,
                            "scenario_id": f"{design}_N{total_n}_p{baseline:.3f}_alloc{allocation_label}_effects{effect_label}",
                        })
    if not specs:
        raise ValueError("No valid benchmark scenarios were generated from the supplied grid.")
    return specs


def _wilson_bounds_array(successes: np.ndarray, total: int, z: float) -> tuple[np.ndarray, np.ndarray]:
    rate = successes / total
    denominator = 1.0 + z * z / total
    center = (rate + z * z / (2.0 * total)) / denominator
    half = z * np.sqrt(rate * (1.0 - rate) / total + z * z / (4.0 * total * total)) / denominator
    return np.maximum(0.0, center - half), np.minimum(1.0, center + half)


def _vectorized_contrast(
    treatment_successes: np.ndarray,
    treatment_n: int,
    control_successes: np.ndarray,
    control_n: int,
    alpha: float = 0.05,
) -> dict[str, np.ndarray]:
    """Vectorized version of the repository's z/Fisher + Newcombe contrast."""
    treatment_rate = treatment_successes / treatment_n
    control_rate = control_successes / control_n
    difference = treatment_rate - control_rate
    pooled = (treatment_successes + control_successes) / (treatment_n + control_n)
    expected_t_success = treatment_n * pooled
    expected_t_failure = treatment_n * (1.0 - pooled)
    expected_c_success = control_n * pooled
    expected_c_failure = control_n * (1.0 - pooled)
    sparse = (
        (expected_t_success < 5)
        | (expected_t_failure < 5)
        | (expected_c_success < 5)
        | (expected_c_failure < 5)
    )
    standard_error = np.sqrt(pooled * (1.0 - pooled) * (1.0 / treatment_n + 1.0 / control_n))
    z_statistic = np.divide(
        difference,
        standard_error,
        out=np.zeros_like(difference, dtype=float),
        where=standard_error > 0,
    )
    p_values = 2.0 * norm.sf(np.abs(z_statistic))
    for index in np.flatnonzero(sparse):
        p_values[index] = float(fisher_exact([
            [int(treatment_successes[index]), treatment_n - int(treatment_successes[index])],
            [int(control_successes[index]), control_n - int(control_successes[index])],
        ], alternative="two-sided").pvalue)

    interval_z = float(norm.ppf(1.0 - alpha / 2.0))
    treatment_low, treatment_high = _wilson_bounds_array(treatment_successes, treatment_n, interval_z)
    control_low, control_high = _wilson_bounds_array(control_successes, control_n, interval_z)
    ci_low = difference - np.sqrt(
        (treatment_rate - treatment_low) ** 2 + (control_high - control_rate) ** 2
    )
    ci_high = difference + np.sqrt(
        (treatment_high - treatment_rate) ** 2 + (control_rate - control_low) ** 2
    )
    return {
        "risk_difference": difference,
        "p_value": p_values,
        "ci_low": ci_low,
        "ci_high": ci_high,
        "test_method": np.where(sparse, "fisher_exact_sparse", "two_proportion_z"),
    }


def _holm_adjust_columns(p_values: np.ndarray) -> np.ndarray:
    """Holm-adjust each simulation column independently."""
    comparisons, repetitions = p_values.shape
    if comparisons == 1:
        return p_values.copy()
    order = np.argsort(p_values, axis=0)
    sorted_values = np.take_along_axis(p_values, order, axis=0)
    multipliers = np.arange(comparisons, 0, -1, dtype=float)[:, None]
    adjusted_sorted = np.maximum.accumulate(sorted_values * multipliers, axis=0)
    adjusted_sorted = np.minimum(adjusted_sorted, 1.0)
    adjusted = np.empty_like(adjusted_sorted)
    np.put_along_axis(adjusted, order, adjusted_sorted, axis=0)
    return adjusted


def _vectorized_omnibus(
    arm_successes: list[np.ndarray],
    group_sizes: tuple[int, ...],
) -> tuple[np.ndarray, np.ndarray]:
    """Vectorized Pearson chi-square omnibus test for repeated multi-arm tables."""
    if len(arm_successes) < 3 or len(arm_successes) != len(group_sizes):
        raise ValueError("The omnibus benchmark requires at least three arms and one group size per arm.")
    repetitions = len(arm_successes[0])
    if any(len(values) != repetitions for values in arm_successes):
        raise ValueError("All arm success arrays must have the same number of repetitions.")
    total_n = int(sum(group_sizes))
    total_successes = np.sum(np.vstack(arm_successes), axis=0)
    degenerate = (total_successes == 0) | (total_successes == total_n)
    statistic = np.zeros(repetitions, dtype=float)
    sparse = np.zeros(repetitions, dtype=bool)
    for n, successes in zip(group_sizes, arm_successes):
        expected_success = n * total_successes / total_n
        expected_failure = n * (total_n - total_successes) / total_n
        sparse |= (expected_success < 5) | (expected_failure < 5)
        statistic += np.divide(
            (successes - expected_success) ** 2,
            expected_success,
            out=np.zeros(repetitions, dtype=float),
            where=expected_success > 0,
        )
        failures = n - successes
        statistic += np.divide(
            (failures - expected_failure) ** 2,
            expected_failure,
            out=np.zeros(repetitions, dtype=float),
            where=expected_failure > 0,
        )
    p_values = chi2.sf(statistic, df=len(group_sizes) - 1)
    p_values[degenerate] = 1.0
    sparse |= degenerate
    return p_values, sparse


def _wilson_summary(successes: int, repetitions: int) -> tuple[float, float]:
    low, high = wilson_interval(successes, repetitions)
    return float(low), float(high)


def run_calibration_benchmark(
    repetitions: int = 500,
    sample_sizes: Iterable[int] = (1200, 6000),
    baselines: Iterable[float] = (0.01, 0.10),
    alpha: float = 0.05,
    seed: int = 20261209,
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Evaluate Type I error, power, coverage, bias/RMSE, and Holm FWER.

    ``sample_sizes`` are total randomized sample sizes, not per-arm sizes.
    Allocation counts use deterministic largest-remainder apportionment.
    Primary contrasts are every treatment arm versus the control.
    """
    if not isinstance(repetitions, int) or repetitions < 1:
        raise ValueError("repetitions must be a positive integer.")
    if not np.isfinite(alpha) or not 0 < alpha < 1:
        raise ValueError("alpha must be finite and between 0 and 1 (exclusive).")
    if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)) or seed < 0:
        raise ValueError("seed must be a non-negative integer.")
    clean_sizes = tuple(int(n) for n in sample_sizes)
    clean_baselines = tuple(float(p) for p in baselines)
    if not clean_sizes or any(n < 60 for n in clean_sizes):
        raise ValueError("sample_sizes must be non-empty and each total sample size at least 60.")
    if not clean_baselines or any(not np.isfinite(p) or not 0 < p < 1 for p in clean_baselines):
        raise ValueError("baselines must be non-empty probabilities strictly between 0 and 1.")

    raw_records: list[dict] = []
    summary_records: list[dict] = []
    specs = _scenario_specs(clean_sizes, clean_baselines)
    scenario_metadata = []

    for scenario_index, spec in enumerate(specs):
        scenario_seed = int(np.random.SeedSequence([int(seed), scenario_index]).generate_state(1)[0])
        rng = np.random.default_rng(scenario_seed)
        arm_successes = []
        arm_rates = [spec["baseline_rate"], *[
            spec["baseline_rate"] + effect for effect in spec["treatment_effects"]
        ]]
        for n, rate in zip(spec["sample_sizes"], arm_rates):
            arm_successes.append(rng.binomial(n, rate, size=repetitions).astype(int))

        contrast_results = []
        for treatment_index in range(1, len(spec["arms"])):
            result = _vectorized_contrast(
                arm_successes[treatment_index],
                spec["sample_sizes"][treatment_index],
                arm_successes[0],
                spec["sample_sizes"][0],
                alpha=alpha,
            )
            true_effect = float(spec["treatment_effects"][treatment_index - 1])
            contrast_results.append({
                "contrast": f"{spec['arms'][treatment_index]} vs Control",
                "true_effect": true_effect,
                **result,
            })

        p_matrix = np.vstack([item["p_value"] for item in contrast_results])
        adjusted_matrix = _holm_adjust_columns(p_matrix)
        null_indices = [index for index, item in enumerate(contrast_results) if item["true_effect"] == 0]
        if null_indices:
            familywise_false_positives = int(np.any(adjusted_matrix[null_indices] < alpha, axis=0).sum())
            fwer = familywise_false_positives / repetitions
            fwer_low, fwer_high = _wilson_summary(familywise_false_positives, repetitions)
        else:
            familywise_false_positives = 0
            fwer = float("nan")
            fwer_low = fwer_high = float("nan")

        for index, item in enumerate(contrast_results):
            adjusted = adjusted_matrix[index]
            true_effect = item["true_effect"]
            rejected = adjusted < alpha
            direction_correct = rejected & (np.sign(item["risk_difference"]) == np.sign(true_effect))
            metric = "type_i_error_rate" if true_effect == 0 else "directional_power"
            primary = rejected if true_effect == 0 else direction_correct
            primary_count = int(primary.sum())
            coverage = (item["ci_low"] <= true_effect) & (item["ci_high"] >= true_effect)
            coverage_count = int(coverage.sum())
            rejection_low, rejection_high = _wilson_summary(primary_count, repetitions)
            coverage_low, coverage_high = _wilson_summary(coverage_count, repetitions)
            errors = item["risk_difference"] - true_effect
            estimates = item["risk_difference"]

            summary_records.append({
                "scenario_id": spec["scenario_id"],
                "design": spec["design"],
                "total_n": int(sum(spec["sample_sizes"])),
                "allocation_shares": json.dumps(spec["allocation_shares"]),
                "baseline_rate": spec["baseline_rate"],
                "contrast": item["contrast"],
                "true_effect": true_effect,
                "metric": metric,
                "rejection_rate_after_holm": primary_count / repetitions,
                "any_rejection_rate_after_holm": int(rejected.sum()) / repetitions,
                "rejection_rate_mc95_low": rejection_low,
                "rejection_rate_mc95_high": rejection_high,
                "ci_coverage": coverage_count / repetitions,
                "ci_coverage_mc95_low": coverage_low,
                "ci_coverage_mc95_high": coverage_high,
                "bias": float(np.mean(errors)),
                "rmse": float(np.sqrt(np.mean(errors ** 2))),
                "fisher_test_share": float(np.mean(item["test_method"] == "fisher_exact_sparse")),
                "n_simulations": repetitions,
            })

            for iteration in range(repetitions):
                raw_records.append({
                    "scenario_id": spec["scenario_id"],
                    "design": spec["design"],
                    "iteration": iteration + 1,
                    "scenario_seed": scenario_seed,
                    "contrast": item["contrast"],
                    "control_n": spec["sample_sizes"][0],
                    "treatment_n": spec["sample_sizes"][index + 1],
                    "control_conversions": int(arm_successes[0][iteration]),
                    "treatment_conversions": int(arm_successes[index + 1][iteration]),
                    "baseline_rate": spec["baseline_rate"],
                    "true_effect": true_effect,
                    "alpha": float(alpha),
                    "risk_difference": float(item["risk_difference"][iteration]),
                    "p_value": float(item["p_value"][iteration]),
                    "holm_adjusted_p_value": float(adjusted[iteration]),
                    "ci_low": float(item["ci_low"][iteration]),
                    "ci_high": float(item["ci_high"][iteration]),
                    "test_method": str(item["test_method"][iteration]),
                    "significant_after_holm": bool(adjusted[iteration] < alpha),
                    "correct_direction_rejection": bool(direction_correct[iteration]),
                    "ci_covers_truth": bool(coverage[iteration]),
                })

        omnibus_rejection_rate = float("nan")
        omnibus_low = omnibus_high = float("nan")
        omnibus_sparse_rate = float("nan")
        sparse_low = sparse_high = float("nan")
        if spec["design"] == "three_arm":
            omnibus_p, sparse = _vectorized_omnibus(arm_successes, spec["sample_sizes"])
            omnibus_rejections = int((omnibus_p < alpha).sum())
            sparse_count = int(sparse.sum())
            omnibus_rejection_rate = omnibus_rejections / repetitions
            omnibus_sparse_rate = sparse_count / repetitions
            omnibus_low, omnibus_high = _wilson_summary(omnibus_rejections, repetitions)
            sparse_low, sparse_high = _wilson_summary(sparse_count, repetitions)

        summary_records.append({
            "scenario_id": spec["scenario_id"],
            "design": spec["design"],
            "total_n": int(sum(spec["sample_sizes"])),
            "allocation_shares": json.dumps(spec["allocation_shares"]),
            "baseline_rate": spec["baseline_rate"],
            "contrast": "__FAMILY__",
            "true_effect": None,
            "metric": "familywise_type_i_error_rate" if null_indices else "not_applicable_no_null_contrasts",
            "rejection_rate_after_holm": fwer,
            "rejection_rate_mc95_low": fwer_low,
            "rejection_rate_mc95_high": fwer_high,
            "ci_coverage": float("nan"),
            "ci_coverage_mc95_low": float("nan"),
            "ci_coverage_mc95_high": float("nan"),
            "bias": float("nan"),
            "rmse": float("nan"),
            "fisher_test_share": float("nan"),
            "n_simulations": repetitions,
            "omnibus_rejection_rate": omnibus_rejection_rate,
            "omnibus_rejection_mc95_low": omnibus_low,
            "omnibus_rejection_mc95_high": omnibus_high,
            "omnibus_sparse_cell_rate": omnibus_sparse_rate,
            "omnibus_sparse_cell_mc95_low": sparse_low,
            "omnibus_sparse_cell_mc95_high": sparse_high,
        })
        scenario_metadata.append({
            "scenario_id": spec["scenario_id"],
            "design": spec["design"],
            "arms": list(spec["arms"]),
            "planned_group_counts": list(spec["sample_sizes"]),
            "allocation_shares": list(spec["allocation_shares"]),
            "baseline_rate": spec["baseline_rate"],
            "treatment_effects_vs_control": list(spec["treatment_effects"]),
            "scenario_seed": scenario_seed,
        })

    raw = pd.DataFrame.from_records(raw_records)
    summary = pd.DataFrame.from_records(summary_records)
    metadata = {
        "benchmark": "two_and_three_arm_binary_conversion_calibration",
        "seed": int(seed),
        "repetitions_per_scenario": repetitions,
        "alpha": float(alpha),
        "inference_confidence_level": 1.0 - alpha,
        "monte_carlo_interval_confidence_level": 0.95,
        "sample_sizes_are_total_n": True,
        "sample_sizes": list(clean_sizes),
        "baseline_rates": list(clean_baselines),
        "scenario_count": len(specs),
        "scenario_specifications": scenario_metadata,
        "seed_schedule": "NumPy SeedSequence([base_seed, zero_based_scenario_index]) creates one reproducible RNG stream per scenario; raw rows retain scenario_seed and iteration.",
        "random_generator": "numpy.random.default_rng with binomial draws for each assigned arm",
        "contrasts_per_simulation": "one for two-arm; two planned treatment-vs-control for three-arm",
        "assignment": "fixed planned group counts generated using largest-remainder apportionment",
        "outcome_generation": "independent Bernoulli conversions by assigned arm with known risk differences",
        "tests": "two-proportion z-test unless any expected 2x2 cell is below five, then two-sided Fisher exact",
        "interval": "Newcombe score interval using vectorized Wilson-score component formula; parity tested against statsmodels",
        "multiplicity": "Holm adjustment across planned treatment-versus-control contrasts within each simulation",
        "caution": "Simulation calibration under these specified mechanisms is not proof of performance on every real experimentation platform.",
    }
    return raw, summary, metadata


def write_benchmark_outputs(raw: pd.DataFrame, summary: pd.DataFrame, metadata: dict, output_dir: Path) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "raw": output_dir / "calibration_benchmark_raw.csv",
        "summary": output_dir / "calibration_benchmark_summary.csv",
        "metadata": output_dir / "calibration_benchmark_metadata.json",
        "report": output_dir / "calibration_benchmark_report.md",
    }
    raw.to_csv(paths["raw"], index=False)
    summary.to_csv(paths["summary"], index=False)
    paths["metadata"].write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    display = summary[summary["contrast"] != "__FAMILY__"]
    lines = [
        "# Statistical calibration benchmark", "",
        f"- Seed: `{metadata['seed']}`",
        f"- Repetitions per scenario: {metadata['repetitions_per_scenario']:,}",
        f"- Scenarios: {metadata['scenario_count']}",
        f"- Alpha: {metadata['alpha']}",
        f"- Newcombe confidence level: {metadata['inference_confidence_level']:.1%}",
        f"- Monte Carlo interval confidence level: {metadata['monte_carlo_interval_confidence_level']:.1%}",
        f"- Runtime seconds: {metadata.get('runtime_seconds', 'not measured by the Python API call')}",
        "- Assignment: fixed planned counts; outcomes: independent Bernoulli by arm.", "",
        "## Contrast-level results", "",
        "| Design | Total N | Baseline | Contrast | True RD | Metric | Rate (MC 95% CI) | Coverage (MC 95% CI) | Bias | RMSE | Fisher share |",
        "|---|---:|---:|---|---:|---|---:|---:|---:|---:|---:|",
    ]
    for row in display.itertuples(index=False):
        lines.append(
            f"| {row.design} | {row.total_n} | {row.baseline_rate:.3%} | {row.contrast} | {row.true_effect:.3%} | {row.metric} | "
            f"{row.rejection_rate_after_holm:.3%} ({row.rejection_rate_mc95_low:.3%}, {row.rejection_rate_mc95_high:.3%}) | "
            f"{row.ci_coverage:.3%} ({row.ci_coverage_mc95_low:.3%}, {row.ci_coverage_mc95_high:.3%}) | "
            f"{row.bias:.5f} | {row.rmse:.5f} | {row.fisher_test_share:.3%} |"
        )
    lines.extend([
        "", "## Familywise results and omnibus screening", "",
        "| Design | Total N | Baseline | Metric | Rate (MC 95% CI) | Omnibus rejection (MC 95% CI) | Sparse omnibus cells (MC 95% CI) |",
        "|---|---:|---:|---|---:|---:|---:|",
    ])
    for row in summary[summary["contrast"] == "__FAMILY__"].itertuples(index=False):
        def fmt_interval(value, low, high):
            return "n/a" if pd.isna(value) else f"{value:.3%} ({low:.3%}, {high:.3%})"
        lines.append(
            f"| {row.design} | {row.total_n} | {row.baseline_rate:.3%} | {row.metric} | "
            f"{fmt_interval(row.rejection_rate_after_holm, row.rejection_rate_mc95_low, row.rejection_rate_mc95_high)} | "
            f"{fmt_interval(getattr(row, 'omnibus_rejection_rate', float('nan')), getattr(row, 'omnibus_rejection_mc95_low', float('nan')), getattr(row, 'omnibus_rejection_mc95_high', float('nan')))} | "
            f"{fmt_interval(getattr(row, 'omnibus_sparse_cell_rate', float('nan')), getattr(row, 'omnibus_sparse_cell_mc95_low', float('nan')), getattr(row, 'omnibus_sparse_cell_mc95_high', float('nan')))} |"
        )
    lines.extend([
        "", "## Interpretation boundary", "",
        "Rates are Monte Carlo estimates under the specified data-generating process. Monte Carlo intervals describe simulation uncertainty, not uncertainty in a particular real experiment. The sparse-cell Fisher selection rule and Newcombe interval are evaluated as implemented; this benchmark does not establish universal optimality. No result in this report is measured business impact.",
        "", "Raw replicate results, the scenario summary, and exact scenario specifications and seeds are stored alongside this report.",
    ])
    paths["report"].write_text("\n".join(lines) + "\n", encoding="utf-8")
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repetitions", type=int, default=500)
    parser.add_argument("--sample-sizes", type=int, nargs="+", default=[1200, 6000])
    parser.add_argument("--baselines", type=float, nargs="+", default=[0.01, 0.10])
    parser.add_argument("--alpha", type=float, default=0.05)
    parser.add_argument("--seed", type=int, default=20261209)
    parser.add_argument("--output-dir", type=Path, default=Path("reports/generated"))
    args = parser.parse_args()
    started = time.perf_counter()
    raw, summary, metadata = run_calibration_benchmark(
        repetitions=args.repetitions, sample_sizes=args.sample_sizes,
        baselines=args.baselines, alpha=args.alpha, seed=args.seed,
    )
    metadata["runtime_seconds"] = round(time.perf_counter() - started, 3)
    paths = write_benchmark_outputs(raw, summary, metadata, args.output_dir)
    print(summary.to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    for name, path in paths.items():
        print(f"{name}: {path}")


if __name__ == "__main__":
    main()
