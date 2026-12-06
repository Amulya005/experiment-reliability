
"""Complete-case inference and missing-outcome bounds for binary outcomes."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import fisher_exact
from statsmodels.stats.proportion import (
    confint_proportions_2indep,
    proportions_ztest,
)


def validate_experiment(data: pd.DataFrame, alpha: float = 0.05) -> dict:
    """Estimate the complete-case risk difference and test it using a documented policy.

    Assignment, not exposure, defines the analysis groups. Participants with
    missing outcomes remain in assigned-population counts but are excluded from
    complete-case rates, tests, and the Newcombe confidence interval. The
    complete-case estimate is not automatically an unbiased ITT estimate.
    Identification bounds use all randomized participants and extreme
    assumptions for missing binary outcomes.

    Use Fisher's exact test if any expected cell count in the 2x2 table is
    below 5; otherwise use the two-sided pooled two-proportion z-test.

    The Newcombe confidence interval is calculated separately from the test.
    """
    if not isinstance(data, pd.DataFrame):
        raise TypeError("data must be a pandas DataFrame.")
    if not np.isfinite(alpha) or not 0 < alpha < 1:
        raise ValueError("alpha must be finite and between 0 and 1 (exclusive).")

    required = {"assigned_treatment", "converted"}
    missing_columns = required - set(data.columns)
    if missing_columns:
        raise ValueError(f"Missing required columns: {sorted(missing_columns)}")
    if data.empty:
        raise ValueError("data must contain at least one row.")

    assignment = data["assigned_treatment"]
    if assignment.isna().any() or not set(assignment.unique()).issubset({0, 1}):
        raise ValueError("assigned_treatment must contain only non-missing 0/1 values.")

    outcome = data["converted"]
    if not set(outcome.dropna().unique()).issubset({0, 1}):
        raise ValueError("Non-missing converted values must be binary 0/1.")

    control_all = data.loc[assignment == 0, "converted"]
    treatment_all = data.loc[assignment == 1, "converted"]

    if control_all.empty or treatment_all.empty:
        raise ValueError("Both assigned control and treatment groups must be non-empty.")

    control = control_all.dropna()
    treatment = treatment_all.dropna()

    if control.empty or treatment.empty:
        raise ValueError("Each arm must contain at least one observed outcome.")

    control_n = len(control)
    treatment_n = len(treatment)
    control_conversions = int(control.sum())
    treatment_conversions = int(treatment.sum())

    control_rate = control_conversions / control_n
    treatment_rate = treatment_conversions / treatment_n
    observed_effect = treatment_rate - control_rate

    contingency_table = np.array([
        [treatment_conversions, treatment_n - treatment_conversions],
        [control_conversions, control_n - control_conversions],
    ])

    pooled_rate = (
        treatment_conversions + control_conversions
    ) / (treatment_n + control_n)

    expected = np.array([
        [treatment_n * pooled_rate, treatment_n * (1 - pooled_rate)],
        [control_n * pooled_rate, control_n * (1 - pooled_rate)],
    ])

    sparse_table = bool(np.any(expected < 5))

    if sparse_table:
        _, p_value = fisher_exact(
            contingency_table,
            alternative="two-sided",
        )
        z_stat = None
        test_method = "fisher_exact_sparse"
    else:
        z_stat, p_value = proportions_ztest(
            np.array([treatment_conversions, control_conversions]),
            np.array([treatment_n, control_n]),
            alternative="two-sided",
        )
        z_stat = float(z_stat)
        test_method = "two_proportion_z"

    ci_low, ci_high = confint_proportions_2indep(
        treatment_conversions,
        treatment_n,
        control_conversions,
        control_n,
        method="newcomb",
        alpha=alpha,
    )

    control_missing = int(control_all.isna().sum())
    treatment_missing = int(treatment_all.isna().sum())
    control_total = len(control_all)
    treatment_total = len(treatment_all)

    # Worst-/best-case identification bounds for the treatment-minus-control
    # risk difference. These are not confidence limits.
    lower_bound = (
        treatment_conversions / treatment_total
        - (control_conversions + control_missing) / control_total
    )
    upper_bound = (
        (treatment_conversions + treatment_missing) / treatment_total
        - control_conversions / control_total
    )

    return {
        "estimate_type": "complete_case_by_assignment",
        "estimate_label": "Complete-case effect",
        "control_n": control_n,
        "treatment_n": treatment_n,
        "control_assigned_n": control_total,
        "treatment_assigned_n": treatment_total,
        "control_conversions": control_conversions,
        "treatment_conversions": treatment_conversions,
        "control_rate": float(control_rate),
        "treatment_rate": float(treatment_rate),
        "observed_effect": float(observed_effect),
        "complete_case_effect": float(observed_effect),
        "missing_outcome_bounds": {
            "lower": float(lower_bound),
            "upper": float(upper_bound),
            "interpretation": (
                "Worst-/best-case identification bounds for the treatment-minus-control "
                "risk difference. These are not confidence intervals."
            ),
        },
        "ci_low": float(ci_low),
        "ci_high": float(ci_high),
        "confidence_interval": (float(ci_low), float(ci_high)),
        "z_statistic": z_stat,
        "p_value": float(p_value),
        "significant": bool(p_value < alpha),
        "alpha": float(alpha),
        "test_method": test_method,
        "expected_cell_counts": expected.tolist(),
        "sparse_table": sparse_table,
        "control_missing_n": control_missing,
        "treatment_missing_n": treatment_missing,
        "control_missing_rate": control_missing / control_total,
        "treatment_missing_rate": treatment_missing / treatment_total,
        "missing_outcome_n": control_missing + treatment_missing,
    }
