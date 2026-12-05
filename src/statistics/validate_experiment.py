
"""Intention-to-treat analysis for a binary conversion outcome."""

from __future__ import annotations

import numpy as np
import pandas as pd

from scipy.stats import fisher_exact
from statsmodels.stats.proportion import (
    confint_proportions_2indep,
    proportions_ztest,
)


def validate_experiment(data: pd.DataFrame, alpha: float = 0.05) -> dict:
    """
    Estimate the treatment-control risk difference using observed outcomes.

    Assignment, not exposure, defines the primary ITT groups.

    Missing outcomes are excluded from the numerator and denominator
    and explicitly reported. The complete-case estimate can be biased
    when outcome capture depends on treatment or the outcome.

    The two-proportion z-test is used for ordinary cases.
    Fisher's exact test is used when both groups have either zero
    conversions or 100% conversions, where the pooled z-test
    standard error is zero.
    """

    # Validate input
    if not isinstance(data, pd.DataFrame):
        raise TypeError("data must be a pandas DataFrame.")

    if not 0 < alpha < 1:
        raise ValueError("alpha must be between 0 and 1 (exclusive).")

    required = {"assigned_treatment", "converted"}
    missing_columns = required - set(data.columns)

    if missing_columns:
        raise ValueError(
            f"Missing required columns: {sorted(missing_columns)}"
        )

    if data.empty:
        raise ValueError("data must contain at least one row.")

    assignment = data["assigned_treatment"]

    if (
        assignment.isna().any()
        or not set(assignment.unique()).issubset({0, 1})
    ):
        raise ValueError(
            "assigned_treatment must contain only non-missing 0/1 values."
        )

    outcome = data["converted"]
    observed_values = set(outcome.dropna().unique())

    if not observed_values.issubset({0, 1}):
        raise ValueError(
            "Non-missing converted values must be binary 0/1."
        )

    # Separate groups using assignment, not exposure
    control_all = data.loc[assignment == 0, "converted"]
    treatment_all = data.loc[assignment == 1, "converted"]

    if control_all.empty or treatment_all.empty:
        raise ValueError(
            "Both assigned control and treatment groups must be non-empty."
        )

    # Exclude missing outcomes from the primary calculation
    control = control_all.dropna()
    treatment = treatment_all.dropna()

    if control.empty or treatment.empty:
        raise ValueError(
            "Each arm must contain at least one observed outcome."
        )

    # Calculate sample sizes and conversions
    control_n = len(control)
    treatment_n = len(treatment)

    control_conversions = int(control.sum())
    treatment_conversions = int(treatment.sum())

    # Calculate conversion rates and treatment effect
    control_rate = control_conversions / control_n
    treatment_rate = treatment_conversions / treatment_n

    observed_effect = treatment_rate - control_rate

    # Statistical significance test
    if (
        (control_conversions == 0 and treatment_conversions == 0)
        or (
            control_conversions == control_n
            and treatment_conversions == treatment_n
        )
    ):
        # The pooled standard error is zero in these cases.
        # Use Fisher's exact test as a defined fallback.
        contingency_table = [
            [
                treatment_conversions,
                treatment_n - treatment_conversions,
            ],
            [
                control_conversions,
                control_n - control_conversions,
            ],
        ]

        _, p_value = fisher_exact(
            contingency_table,
            alternative="two-sided",
        )

        z_stat = None
        test_method = "fisher_exact_degenerate"

    else:
        z_stat, p_value = proportions_ztest(
            np.array([
                treatment_conversions,
                control_conversions,
            ]),
            np.array([
                treatment_n,
                control_n,
            ]),
            alternative="two-sided",
        )

        z_stat = float(z_stat)
        test_method = "two_proportion_z"

    # Calculate Newcombe confidence interval for risk difference
    ci_low, ci_high = confint_proportions_2indep(
        treatment_conversions,
        treatment_n,
        control_conversions,
        control_n,
        method="newcomb",
        alpha=alpha,
    )

    # Calculate missing outcome information
    control_missing = int(control_all.isna().sum())
    treatment_missing = int(treatment_all.isna().sum())

    control_total = len(control_all)
    treatment_total = len(treatment_all)

    # Return results
    return {
        "control_n": control_n,
        "treatment_n": treatment_n,
        "control_assigned_n": control_total,
        "treatment_assigned_n": treatment_total,
        "control_conversions": control_conversions,
        "treatment_conversions": treatment_conversions,
        "control_rate": float(control_rate),
        "treatment_rate": float(treatment_rate),
        "observed_effect": float(observed_effect),
        "ci_low": float(ci_low),
        "ci_high": float(ci_high),
        "confidence_interval": (
            float(ci_low),
            float(ci_high),
        ),
        "z_statistic": z_stat,
        "p_value": float(p_value),
        "significant": bool(p_value < alpha),
        "alpha": float(alpha),
        "test_method": test_method,
        "control_missing_n": control_missing,
        "treatment_missing_n": treatment_missing,
        "control_missing_rate": control_missing / control_total,
        "treatment_missing_rate": treatment_missing / treatment_total,
        "missing_outcome_n": control_missing + treatment_missing,
    }
