"""Run reproducible scenario benchmarks and save raw plus summarized results."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from src.auditing.diagnostics import run_diagnostics
from src.data.generate_experiments import generate_experiment
from src.evaluation.metrics import summarize_diagnostic_detection, summarize_results
from src.experiments.scenarios import generate_scenario
from src.statistics.validate_experiment import validate_experiment


def _run_one(
    scenario: str,
    effect: float,
    iteration: int,
    seed: int,
    n_users: int,
    baseline_conversion_rate: float,
    alpha: float,
) -> dict:
    if scenario == "clean_null" or scenario == "clean_effect":
        data, metadata = generate_experiment(
            n_users=n_users,
            baseline_conversion_rate=baseline_conversion_rate,
            treatment_effect=effect,
            seed=seed,
        )
        expected_ratio = 0.50
        metadata["scenario"] = scenario
    else:
        data, metadata = generate_scenario(
            scenario=scenario,
            n_users=n_users,
            baseline_conversion_rate=baseline_conversion_rate,
            treatment_effect=effect,
            seed=seed,
        )
        expected_ratio = metadata["expected_allocation_ratio"]
        effect = float(metadata["true_ate"])
    analysis = validate_experiment(data, alpha=alpha)
    findings = run_diagnostics(data, expected_allocation_ratio=expected_ratio, alpha=alpha)
    return {
        "scenario": scenario,
        "iteration": iteration,
        "seed": seed,
        "n_users": n_users,
        "true_effect": effect,
        "observed_effect": analysis["observed_effect"],
        "p_value": analysis["p_value"],
        "significant": analysis["significant"],
        "ci_low": analysis["ci_low"],
        "ci_high": analysis["ci_high"],
        "injected_fault": bool(metadata["injected_fault"]),
        "injected_faults": ";".join(metadata["injected_faults"]),
        "diagnostic_alert": any(item["detected"] for item in findings),
        "diagnostic_alert_ids": ";".join(item["id"] for item in findings if item["detected"]),
        "observed_missing_n": analysis["missing_outcome_n"],
    }


def run_benchmark(
    repetitions: int = 250,
    n_users: int = 5_000,
    baseline_conversion_rate: float = 0.10,
    treatment_effect: float = 0.02,
    alpha: float = 0.05,
    starting_seed: int = 1_000,
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Run clean null/effect plus four controlled fault scenarios."""
    if repetitions < 1:
        raise ValueError("repetitions must be at least 1.")
    if n_users < 20:
        raise ValueError("n_users must be at least 20.")
    if not 0 < alpha < 1:
        raise ValueError("alpha must be between 0 and 1 (exclusive).")
    scenario_specs = [
        ("clean_null", 0.0),
        ("clean_effect", treatment_effect),
        ("srm", treatment_effect),
        ("exposure_leakage", treatment_effect),
        ("differential_missingness", treatment_effect),
        ("compound", treatment_effect),
    ]
    records = []
    total = len(scenario_specs) * repetitions
    for scenario_index, (scenario, effect) in enumerate(scenario_specs):
        for i in range(repetitions):
            seed = starting_seed + scenario_index * repetitions + i
            records.append(_run_one(
                scenario=scenario,
                effect=effect,
                iteration=i + 1,
                seed=seed,
                n_users=n_users,
                baseline_conversion_rate=baseline_conversion_rate,
                alpha=alpha,
            ))
    results = pd.DataFrame.from_records(records)

    summary_records = []
    for scenario, group in results.groupby("scenario", sort=False):
        metrics = summarize_results(group)
        metrics["scenario"] = scenario
        summary_records.append(metrics)
    summary = pd.DataFrame(summary_records)
    detection = summarize_diagnostic_detection(results)
    return results, summary, detection


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repetitions", type=int, default=250)
    parser.add_argument("--n-users", type=int, default=5_000)
    parser.add_argument("--alpha", type=float, default=0.05)
    parser.add_argument("--seed", type=int, default=1_000)
    parser.add_argument("--output-dir", type=Path, default=Path("reports"))
    args = parser.parse_args()

    args.output_dir.mkdir(parents=True, exist_ok=True)
    results, summary, detection = run_benchmark(
        repetitions=args.repetitions,
        n_users=args.n_users,
        alpha=args.alpha,
        starting_seed=args.seed,
    )
    raw_path = args.output_dir / "benchmark_simulation_results.csv"
    summary_path = args.output_dir / "benchmark_summary.csv"
    detection_path = args.output_dir / "diagnostic_detection_summary.json"
    results.to_csv(raw_path, index=False)
    summary.to_csv(summary_path, index=False)
    detection_path.write_text(json.dumps(detection, indent=2), encoding="utf-8")

    print("\n=== SCENARIO SUMMARY ===")
    print(summary.to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print("\n=== DIAGNOSTIC DETECTION (injected anomalies, not invalidity) ===")
    print(json.dumps(detection, indent=2))
    print(f"\nSaved raw results: {raw_path}")
    print(f"Saved scenario summary: {summary_path}")
    print(f"Saved diagnostic summary: {detection_path}")


if __name__ == "__main__":
    main()
