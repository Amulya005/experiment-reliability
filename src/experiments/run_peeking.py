"""CLI for a null-effect repeated-peeking demonstration."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.evaluation.metrics import wilson_interval
from src.experiments.sequential import simulate_repeated_peeking


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repetitions", type=int, default=1_000)
    parser.add_argument("--n-users", type=int, default=10_000)
    parser.add_argument("--seed", type=int, default=50_000)
    parser.add_argument("--output", type=Path, default=Path("reports/repeated_peeking_results.csv"))
    args = parser.parse_args()
    results = simulate_repeated_peeking(
        repetitions=args.repetitions,
        n_users=args.n_users,
        treatment_effect=0.0,
        starting_seed=args.seed,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    results.to_csv(args.output, index=False)
    n = len(results)
    repeated = int(results["repeated_peeking_significant"].sum())
    fixed = int(results["fixed_horizon_significant"].sum())
    repeated_ci = wilson_interval(repeated, n)
    fixed_ci = wilson_interval(fixed, n)
    summary = {
        "scenario": "null effect; ordinary unadjusted two-sided p-value checked at each look",
        "repetitions": n,
        "repeated_peeking_false_positive_rate": repeated / n,
        "repeated_peeking_ci95": repeated_ci,
        "fixed_horizon_type_i_error_rate": fixed / n,
        "fixed_horizon_ci95": fixed_ci,
        "look_fractions": [0.25, 0.50, 0.75, 1.0],
        "warning": "This simulates invalid repeated fixed-sample testing, not a valid sequential testing procedure.",
    }
    summary_path = args.output.with_name("repeated_peeking_summary.json")
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print(f"Saved raw results: {args.output}")
    print(f"Saved summary: {summary_path}")


if __name__ == "__main__":
    main()
