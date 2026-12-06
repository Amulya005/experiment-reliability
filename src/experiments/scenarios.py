"""Controlled data-generating mechanisms for experiment reliability studies.

A scenario's metadata contains ground truth for evaluation. Metadata must never
be passed into the audit function: audits must use only observed experiment data.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.data.generate_experiments import generate_experiment

SCENARIOS = (
    "clean",
    "srm",
    "exposure_leakage",
    "differential_missingness",
    "compound",
)


def generate_scenario(
    scenario: str,
    n_users: int = 10_000,
    baseline_conversion_rate: float = 0.10,
    treatment_effect: float = 0.02,
    expected_allocation_ratio: float = 0.50,
    seed: int = 42,
    srm_actual_allocation_ratio: float = 0.65,
    exposure_mismatch_rate: float = 0.10,
    treatment_converter_missing_rate: float = 0.50,
    other_missing_rate: float = 0.02,
) -> tuple[pd.DataFrame, dict]:
    """Generate a clean or deliberately perturbed experiment.

    Scenarios:
      * ``clean``: correct randomization, exposure, and complete outcomes.
      * ``srm``: assignment uses a different allocation probability than planned.
      * ``exposure_leakage``: some users' exposure differs from assignment;
        outcomes are generated from exposure, while inference remains ITT.
      * ``differential_missingness``: outcome capture is less complete for
        treatment converters, creating outcome-dependent missingness.
      * ``compound``: combines SRM, exposure mismatch, and differential missingness.

    SRM is treated as evidence of an allocation implementation discrepancy,
    not automatic proof that the estimate is biased or the test invalid.
    """
    if scenario not in SCENARIOS:
        raise ValueError(f"scenario must be one of {SCENARIOS}; got {scenario!r}.")
    for name, value in (
        ("expected_allocation_ratio", expected_allocation_ratio),
        ("srm_actual_allocation_ratio", srm_actual_allocation_ratio),
        ("exposure_mismatch_rate", exposure_mismatch_rate),
        ("treatment_converter_missing_rate", treatment_converter_missing_rate),
        ("other_missing_rate", other_missing_rate),
    ):
        if not isinstance(value, (int, float)) or not 0 <= value <= 1:
            raise ValueError(f"{name} must be in [0, 1].")

    use_srm = scenario in {"srm", "compound"}
    use_leakage = scenario in {"exposure_leakage", "compound"}
    use_missingness = scenario in {"differential_missingness", "compound"}
    actual_ratio = srm_actual_allocation_ratio if use_srm else expected_allocation_ratio

    # A single RNG stream makes every scenario fully reproducible by seed.
    rng = np.random.default_rng(seed)
    assignment = rng.binomial(1, actual_ratio, size=n_users).astype(int)
    exposure = assignment.copy()

    if use_leakage:
        mismatches = rng.random(n_users) < exposure_mismatch_rate
        exposure[mismatches] = 1 - exposure[mismatches]
    # Record the actual mismatch rate in this simulation.
    actual_exposure_mismatch_rate = float(
        np.mean(assignment != exposure)
    )

    treatment_rate = baseline_conversion_rate + treatment_effect
    if not 0 <= baseline_conversion_rate <= 1 or not 0 <= treatment_rate <= 1:
        raise ValueError("Both control and treatment conversion probabilities must be in [0, 1].")
    probabilities = np.where(exposure == 1, treatment_rate, baseline_conversion_rate)
    observed_outcome = rng.binomial(1, probabilities, size=n_users).astype(float)

    if use_missingness:
        missing_probability = np.full(n_users, other_missing_rate, dtype=float)
        treatment_converters = (assignment == 1) & (observed_outcome == 1)
        missing_probability[treatment_converters] = treatment_converter_missing_rate
        missing = rng.random(n_users) < missing_probability
        observed_outcome[missing] = np.nan

    data = pd.DataFrame({
        "user_id": np.arange(1, n_users + 1),
        "assigned_treatment": assignment,
        "exposed_treatment": exposure,
        "converted": observed_outcome,
    })
    faults = []
    if use_srm:
        faults.append("srm")
    if use_leakage:
        faults.append("exposure_leakage")
    if use_missingness:
        faults.append("differential_missingness")

    metadata = {
        "scenario": scenario,
        "seed": seed,
        "n_users": n_users,
        "expected_allocation_ratio": expected_allocation_ratio,
        "actual_assignment_ratio": float(assignment.mean()),
        "true_control_rate": float(baseline_conversion_rate),
        "true_treatment_rate": float(treatment_rate),
        # The primary estimand is ITT: outcomes compared by assignment.
        # Symmetric flipping of exposure attenuates that effect by (1 - 2q).
        "true_ate": float(treatment_effect * (1 - 2 * exposure_mismatch_rate) if use_leakage else treatment_effect),
        "true_exposure_effect": float(treatment_effect),
        "injected_fault": bool(faults),
        "injected_faults": faults,
        "configured_exposure_mismatch_rate": exposure_mismatch_rate if use_leakage else 0.0,
        "actual_exposure_mismatch_rate": actual_exposure_mismatch_rate,
        "configured_treatment_converter_missing_rate": treatment_converter_missing_rate if use_missingness else 0.0,
        "configured_other_missing_rate": other_missing_rate if use_missingness else 0.0,
    }
    return data, metadata
