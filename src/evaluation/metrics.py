
"""Evaluation metrics and Wilson Monte Carlo intervals."""
from __future__ import annotations

import math
import pandas as pd


def wilson_interval(
    successes: int,
    total: int,
    z: float = 1.959963984540054,
) -> tuple[float, float]:
    """Return a two-sided 95% Wilson score interval."""
    if total < 0 or successes < 0 or successes > total:
        raise ValueError("Require 0 <= successes <= total.")
    if total == 0:
        return (float("nan"), float("nan"))

    p = successes / total
    denominator = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denominator
    half = z * math.sqrt(
        (p * (1 - p) / total) + (z * z / (4 * total * total))
    ) / denominator

    return (
        max(0.0, center - half),
        min(1.0, center + half),
    )


def summarize_results(results: pd.DataFrame) -> dict:
    """Summarize repeated simulation outcomes for one scenario."""
    required = {
        "true_effect",
        "observed_effect",
        "significant",
        "ci_low",
        "ci_high",
    }
    missing = required - set(results.columns)
    if missing:
        raise ValueError(f"Missing result columns: {sorted(missing)}")
    if results.empty:
        raise ValueError("results must not be empty.")

    true_effects = results["true_effect"].dropna().unique()
    if len(true_effects) != 1:
        raise ValueError(
            "Summarize one scenario at a time; true_effect must be constant."
        )

    true_effect = float(true_effects[0])
    n = len(results)

    observed = results["observed_effect"].astype(float)
    significant = results["significant"].astype(bool)

    # Overall statistical rejection rate.
    rejections = int(significant.sum())
    rejection_rate = rejections / n
    rejection_low, rejection_high = wilson_interval(rejections, n)

    # Confidence interval coverage.
    errors = observed - true_effect
    coverage = (
        (results["ci_low"] <= true_effect)
        & (results["ci_high"] >= true_effect)
    ).fillna(False)

    coverage_n = int(coverage.sum())
    coverage_low, coverage_high = wilson_interval(coverage_n, n)

    # Direction-aware evaluation.
    if true_effect > 0:
        correct_direction = significant & (observed > 0)
        wrong_direction = significant & (observed < 0)
    elif true_effect < 0:
        correct_direction = significant & (observed < 0)
        wrong_direction = significant & (observed > 0)
    else:
        correct_direction = pd.Series(False, index=results.index)
        wrong_direction = pd.Series(False, index=results.index)

    correct_n = int(correct_direction.sum())
    wrong_n = int(wrong_direction.sum())

    correct_rate = correct_n / n
    wrong_rate = wrong_n / n
    nonsignificant_n = int((~significant).sum())
    wrong_direction_n = wrong_n
    incorrect_decisions = nonsignificant_n + wrong_direction_n
    correct_low, correct_high = wilson_interval(correct_n, n)
    wrong_low, wrong_high = wilson_interval(wrong_n, n)
    if true_effect == 0:
        false_positive = rejections
        false_negative = 0
        incorrect_decisions = false_positive
        primary_rate_name = "type_i_error_rate"
        primary_rate = rejection_rate
        primary_rate_low = rejection_low
        primary_rate_high = rejection_high
        correct_direction_rate = float("nan")
        wrong_direction_rate = float("nan")
        decision_error_rate = false_positive / n

    else:
        false_positive = 0
        false_negative = nonsignificant_n
        incorrect_decisions = nonsignificant_n + wrong_direction_n
        primary_rate_name = "correct_direction_power"
        primary_rate = correct_rate
        primary_rate_low = correct_low
        primary_rate_high = correct_high
        correct_direction_rate = correct_rate
        wrong_direction_rate = wrong_rate
        decision_error_rate = incorrect_decisions / n

    return {
        "n_simulations": n,
        "true_effect": true_effect,

        # Primary metric: type I error under null, directional power
        # under a nonzero effect.
        "primary_rate_name": primary_rate_name,
        "primary_rate": primary_rate,
        "primary_rate_ci95_low": primary_rate_low,
        "primary_rate_ci95_high": primary_rate_high,

        # Additional rejection metrics.
        "rejection_rate": rejection_rate,
        "rejection_rate_ci95_low": rejection_low,
        "rejection_rate_ci95_high": rejection_high,

        # Direction-aware metrics.
        "correct_direction_significant_rate": correct_direction_rate,
        "correct_direction_ci95_low": (
            correct_low if true_effect != 0 else float("nan")
        ),
        "correct_direction_ci95_high": (
            correct_high if true_effect != 0 else float("nan")
        ),
        "wrong_direction_significant_rate": wrong_direction_rate,
        "wrong_direction_ci95_low": (
            wrong_low if true_effect != 0 else float("nan")
        ),
        "wrong_direction_ci95_high": (
            wrong_high if true_effect != 0 else float("nan")
        ),

        # Decision errors.
        "false_positive_decisions": false_positive,
        "false_negative_decisions": false_negative,
        "wrong_direction_significant_decisions": wrong_direction_n,
        "non_significant_decisions": nonsignificant_n,
        "incorrect_decisions": incorrect_decisions,
        "false_positive_decision_rate": false_positive / n,
        "false_negative_decision_rate": false_negative / n,
        "decision_error_rate": incorrect_decisions / n,

        # Estimation performance.
        "mean_observed_effect": float(observed.mean()),
        "bias": float(errors.mean()),
        "rmse": float((errors.pow(2).mean()) ** 0.5),
        "ci_coverage": coverage_n / n,
        "ci_coverage_ci95_low": coverage_low,
        "ci_coverage_ci95_high": coverage_high,
    }


def summarize_diagnostic_detection(results: pd.DataFrame) -> dict:
    """Evaluate alert detection against injected-fault labels."""
    required = {"injected_fault", "diagnostic_alert"}
    missing = required - set(results.columns)
    if missing:
        raise ValueError(
            f"Missing columns for diagnostic evaluation: {sorted(missing)}"
        )

    if results.empty:
        raise ValueError("results must not be empty.")

    truth = results["injected_fault"].astype(bool)
    pred = results["diagnostic_alert"].astype(bool)

    tp = int((truth & pred).sum())
    fp = int((~truth & pred).sum())
    fn = int((truth & ~pred).sum())
    tn = int((~truth & ~pred).sum())

    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall else 0.0
    )

    return {
        "true_positive": tp,
        "false_positive": fp,
        "false_negative": fn,
        "true_negative": tn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "false_alarm_rate_on_clean": (
            fp / (fp + tn) if fp + tn else float("nan")
        ),
        "miss_rate_on_faulted": (
            fn / (tp + fn) if tp + fn else float("nan")
        ),
        "target_definition": (
            "Detection of an injected data/design anomaly, "
            "not proof that an experiment is invalid."
        ),
    }
