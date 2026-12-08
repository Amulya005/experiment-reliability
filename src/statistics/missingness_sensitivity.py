
"""Pattern-mixture sensitivity analysis for missing binary outcomes."""
from __future__ import annotations

import math
from itertools import product
from collections.abc import Sequence

import pandas as pd


DEFAULT_MISSING_RATES = tuple(i / 10 for i in range(11))


def _validate_probability(value: float, name: str) -> float:
    try:
        probability = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a finite probability.") from exc

    if not math.isfinite(probability) or not 0 <= probability <= 1:
        raise ValueError(f"{name} must be between 0 and 1.")

    return probability


def _summarize_arms(data: pd.DataFrame) -> dict:
    if not isinstance(data, pd.DataFrame):
        raise TypeError("data must be a pandas DataFrame.")

    if data.empty:
        raise ValueError("data must contain at least one row.")

    required = {"assigned_treatment", "converted"}
    missing_columns = required - set(data.columns)

    if missing_columns:
        raise ValueError(
            f"Missing required columns: {sorted(missing_columns)}"
        )

    assignment = data["assigned_treatment"]
    outcome = data["converted"]

    if assignment.isna().any() or not set(assignment.unique()).issubset({0, 1}):
        raise ValueError("assigned_treatment must contain non-missing 0/1 values.")

    if not set(outcome.dropna().unique()).issubset({0, 1}):
        raise ValueError("Non-missing converted values must be binary 0/1.")

    summaries = {}

    for arm, name in ((0, "control"), (1, "treatment")):
        outcomes = outcome.loc[assignment == arm]

        if outcomes.empty:
            raise ValueError(f"The {name} group must not be empty.")

        observed = outcomes.dropna()
        assigned_n = len(outcomes)
        observed_n = len(observed)
        missing_n = assigned_n - observed_n
        conversions = int(observed.sum())

        summaries[name] = {
            "assigned_n": assigned_n,
            "observed_n": observed_n,
            "missing_n": missing_n,
            "observed_conversions": conversions,
            "observed_conversion_rate": (
                conversions / observed_n if observed_n else None
            ),
        }

    return summaries


def run_mnar_sensitivity(
    data: pd.DataFrame,
    control_missing_conversion_rate: float,
    treatment_missing_conversion_rate: float,
) -> dict:
    """Estimate the risk difference under assumed missing-outcome risks.

    The assumed conversion probabilities among missing participants are
    specified separately for control and treatment.

    This is a pattern-mixture sensitivity analysis, not a missing-data
    correction or a statistical confidence interval.
    """
    control_q = _validate_probability(
        control_missing_conversion_rate,
        "control_missing_conversion_rate",
    )
    treatment_q = _validate_probability(
        treatment_missing_conversion_rate,
        "treatment_missing_conversion_rate",
    )

    arms = _summarize_arms(data)

    adjusted_rates = {}

    for name, assumed_rate in (
        ("control", control_q),
        ("treatment", treatment_q),
    ):
        arm = arms[name]

        expected_conversions = (
            arm["observed_conversions"]
            + arm["missing_n"] * assumed_rate
        )

        adjusted_rates[name] = expected_conversions / arm["assigned_n"]

    effect = adjusted_rates["treatment"] - adjusted_rates["control"]

    return {
        "method": "pattern_mixture_sensitivity",
        "assumptions": {
            "control_missing_conversion_rate": control_q,
            "treatment_missing_conversion_rate": treatment_q,
        },
        "control": {
            **arms["control"],
            "sensitivity_adjusted_conversion_rate": adjusted_rates["control"],
        },
        "treatment": {
            **arms["treatment"],
            "sensitivity_adjusted_conversion_rate": adjusted_rates["treatment"],
        },
        "risk_difference": effect,
        "interpretation": (
            "Positive treatment-minus-control effect under the specified "
            "missing-outcome assumptions."
            if effect > 0
            else (
                "Negative treatment-minus-control effect under the specified "
                "missing-outcome assumptions."
                if effect < 0
                else "Zero treatment-minus-control effect under the specified "
                     "missing-outcome assumptions."
            )
        ),
        "inference_note": (
            "Scenario-based point estimate only. No p-value or confidence "
            "interval is calculated because the missing-outcome assumptions "
            "are supplied by the analyst."
        ),
    }


def find_treatment_tipping_point(
    data: pd.DataFrame,
    control_missing_conversion_rate: float,
) -> dict:
    """Find the treatment missing-outcome conversion rate that gives RD = 0.

    The control missing-outcome conversion rate is held fixed.
    """
    control_q = _validate_probability(
        control_missing_conversion_rate,
        "control_missing_conversion_rate",
    )

    arms = _summarize_arms(data)
    control = arms["control"]
    treatment = arms["treatment"]

    control_adjusted_rate = (
        control["observed_conversions"]
        + control["missing_n"] * control_q
    ) / control["assigned_n"]

    if treatment["missing_n"] == 0:
        fixed_effect = (
            treatment["observed_conversions"] / treatment["assigned_n"]
            - control_adjusted_rate
        )
        return {
            "status": "no_treatment_missing_outcomes",
            "assumed_control_missing_conversion_rate": control_q,
            "treatment_missing_conversion_rate_at_zero_effect": None,
            "control_adjusted_conversion_rate": control_adjusted_rate,
            "minimum_possible_effect": fixed_effect,
            "maximum_possible_effect": fixed_effect,
            "interpretation": (
                "Treatment outcomes are fully observed; no treatment "
                "missing-outcome assumption is needed."
            ),
        }

    required_rate = (
        control_adjusted_rate * treatment["assigned_n"]
        - treatment["observed_conversions"]
    ) / treatment["missing_n"]

    minimum_effect = (
        treatment["observed_conversions"] / treatment["assigned_n"]
        - control_adjusted_rate
    )

    maximum_effect = (
        (treatment["observed_conversions"] + treatment["missing_n"])
        / treatment["assigned_n"]
        - control_adjusted_rate
    )

    if required_rate < -1e-12:
        status = "no_tipping_point_effect_always_positive"
        tipping_point = None
    elif required_rate > 1 + 1e-12:
        status = "no_tipping_point_effect_always_negative"
        tipping_point = None
    else:
        status = "tipping_point_exists"
        tipping_point = min(1.0, max(0.0, required_rate))

    return {
        "status": status,
        "assumed_control_missing_conversion_rate": control_q,
        "treatment_missing_conversion_rate_at_zero_effect": tipping_point,
        "control_adjusted_conversion_rate": control_adjusted_rate,
        "minimum_possible_effect": minimum_effect,
        "maximum_possible_effect": maximum_effect,
        "interpretation": (
            "No feasible treatment missing-outcome conversion rate "
            "can reduce the estimated effect to zero."
            if status == "no_tipping_point_effect_always_positive"
            else (
                "No feasible treatment missing-outcome conversion rate "
                "can increase the estimated effect to zero."
                if status == "no_tipping_point_effect_always_negative"
                else (
                    "A feasible missing-outcome assumption produces "
                    "a zero treatment effect."
                )
            )
        ),
    }


def build_sensitivity_grid(
    data: pd.DataFrame,
    missing_conversion_rates: Sequence[float] = DEFAULT_MISSING_RATES,
) -> dict:
    """Evaluate every pair of control/treatment missing-outcome assumptions."""
    rates = tuple(
        _validate_probability(rate, "missing_conversion_rates")
        for rate in missing_conversion_rates
    )

    if not rates:
        raise ValueError("At least one sensitivity rate is required.")

    if len(set(rates)) != len(rates):
        raise ValueError("Sensitivity rates must be unique.")

    scenarios = []

    for control_q, treatment_q in product(rates, repeat=2):
        result = run_mnar_sensitivity(
            data,
            control_missing_conversion_rate=control_q,
            treatment_missing_conversion_rate=treatment_q,
        )

        scenarios.append({
            "control_missing_conversion_rate": control_q,
            "treatment_missing_conversion_rate": treatment_q,
            "risk_difference": result["risk_difference"],
        })

    tipping_points = [
        find_treatment_tipping_point(data, control_q)
        for control_q in rates
    ]

    return {
        "method": "pattern_mixture_sensitivity_grid",
        "scenario_count": len(scenarios),
        "scenarios": scenarios,
        "tipping_points": tipping_points,
    }
