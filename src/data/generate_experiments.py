
"""Generate reproducible randomized A/B experiments with known ground truth."""

from __future__ import annotations

import math
from numbers import Integral, Real

import numpy as np
import pandas as pd


def _validate_probability(
    name: str,
    value: float,
    *,
    allow_boundary: bool = True,
) -> None:
    """Validate a finite real-valued probability."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a real number.")

    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite.")

    if allow_boundary:
        valid = 0 <= value <= 1
        expected = "[0, 1]"
    else:
        valid = 0 < value < 1
        expected = "(0, 1)"

    if not valid:
        raise ValueError(f"{name} must be in {expected}.")


def generate_experiment(
    n_users: int = 10_000,
    baseline_conversion_rate: float = 0.10,
    treatment_effect: float = 0.02,
    allocation_ratio: float = 0.50,
    seed: int = 42,
) -> tuple[pd.DataFrame, dict]:
    """Generate one clean randomized experiment.

    treatment_effect is an absolute risk difference. For example, 0.02
    means a two-percentage-point increase, not a 2% relative increase.

    Assignment is Bernoulli with probability allocation_ratio.
    """

    if (
        isinstance(n_users, (bool, np.bool_))
        or not isinstance(n_users, Integral)
        or n_users < 2
    ):
        raise ValueError("n_users must be an integer of at least 2.")

    if (
        isinstance(seed, (bool, np.bool_))
        or not isinstance(seed, Integral)
        or seed < 0
    ):
        raise ValueError("seed must be a non-negative integer.")

    _validate_probability(
        "baseline_conversion_rate",
        baseline_conversion_rate,
    )
    _validate_probability(
        "allocation_ratio",
        allocation_ratio,
        allow_boundary=False,
    )

    if isinstance(treatment_effect, (bool, np.bool_)) or not isinstance(
        treatment_effect, Real
    ):
        raise ValueError("treatment_effect must be a real number.")

    if not math.isfinite(treatment_effect):
        raise ValueError("treatment_effect must be finite.")

    treatment_rate = baseline_conversion_rate + treatment_effect

    if not 0 <= treatment_rate <= 1:
        raise ValueError(
            "baseline_conversion_rate + treatment_effect must be in [0, 1]."
        )

    rng = np.random.default_rng(int(seed))

    assignment = rng.binomial(
        1,
        allocation_ratio,
        size=int(n_users),
    ).astype(int)

    exposure = assignment.copy()

    probabilities = np.where(
        assignment == 1,
        treatment_rate,
        baseline_conversion_rate,
    )

    outcome = rng.binomial(
        1,
        probabilities,
        size=int(n_users),
    ).astype(int)

    data = pd.DataFrame(
        {
            "user_id": np.arange(1, int(n_users) + 1),
            "assigned_treatment": assignment,
            "exposed_treatment": exposure,
            "converted": outcome,
        }
    )

    metadata = {
        "scenario": "clean",
        "seed": int(seed),
        "n_users": int(n_users),
        "expected_allocation_ratio": float(allocation_ratio),
        "actual_assignment_ratio": float(assignment.mean()),
        "true_control_rate": float(baseline_conversion_rate),
        "true_treatment_rate": float(treatment_rate),
        "true_ate": float(treatment_effect),
        "injected_fault": False,
        "injected_faults": [],
    }

    return data, metadata
