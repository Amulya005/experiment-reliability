"""Demonstrate conventional repeated-peeking error inflation under a null."""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.data.generate_experiments import generate_experiment
from src.statistics.validate_experiment import validate_experiment


def simulate_repeated_peeking(
    repetitions: int = 500,
    n_users: int = 10_000,
    baseline_conversion_rate: float = 0.10,
    treatment_effect: float = 0.0,
    look_fractions: tuple[float, ...] = (0.25, 0.50, 0.75, 1.0),
    alpha: float = 0.05,
    starting_seed: int = 50_000,
) -> pd.DataFrame:
    """Compare fixed-horizon testing with naive repeated p-value checking.

    At each look, the ordinary fixed-sample z-test is applied to the accrued
    sample, with no sequential adjustment. This intentionally illustrates an
    invalid repeated-testing workflow; it is not a valid sequential design.
    """
    if repetitions < 1 or n_users < 20:
        raise ValueError("repetitions must be >= 1 and n_users must be >= 20.")
    if not look_fractions or any(not 0 < x <= 1 for x in look_fractions):
        raise ValueError("look_fractions must contain values in (0, 1].")
    fractions = tuple(sorted(set(float(x) for x in look_fractions)))
    if fractions[-1] != 1.0:
        raise ValueError("look_fractions must include a final look at 1.0.")

    records = []
    for i in range(repetitions):
        seed = starting_seed + i
        data, _ = generate_experiment(
            n_users=n_users,
            baseline_conversion_rate=baseline_conversion_rate,
            treatment_effect=treatment_effect,
            seed=seed,
        )
        any_early_significance = False
        looks_completed = 0
        for fraction in fractions:
            stop = max(2, int(round(n_users * fraction)))
            interim = data.iloc[:stop]
            # A look with a missing arm is not analyzable; otherwise record it.
            if set(interim["assigned_treatment"].unique()) != {0, 1}:
                continue
            result = validate_experiment(interim, alpha=alpha)
            looks_completed += 1
            any_early_significance = any_early_significance or result["significant"]
        final_result = validate_experiment(data, alpha=alpha)
        records.append({
            "iteration": i + 1,
            "seed": seed,
            "n_users": n_users,
            "true_effect": treatment_effect,
            "looks_completed": looks_completed,
            "repeated_peeking_significant": bool(any_early_significance),
            "fixed_horizon_significant": bool(final_result["significant"]),
            "final_p_value": final_result["p_value"],
        })
    return pd.DataFrame(records)
