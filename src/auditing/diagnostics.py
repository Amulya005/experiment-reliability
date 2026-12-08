
"""Transparent, rule-based diagnostics for common experiment-data problems."""
from __future__ import annotations

import pandas as pd
from scipy.stats import binomtest, fisher_exact


def _finding(
    finding_id: str,
    detected: bool,
    severity: str,
    evidence: str,
    explanation: str,
    potential_impact: str,
    recommendation: str,
    p_value: float | None = None,
    not_run: bool = False,
) -> dict:
    status = "not_run" if not_run else ("detected" if detected else "not_detected")
    return {
        "id": finding_id,
        "detected": bool(detected),
        "status": status,
        "severity": severity,
        "evidence": evidence,
        "explanation": explanation,
        "potential_impact": potential_impact,
        "recommendation": recommendation,
        "p_value": None if p_value is None else float(p_value),
    }


def run_diagnostics(
    data: pd.DataFrame,
    expected_allocation_ratio: float = 0.50,
    alpha: float = 0.05,
    exposure_mismatch_threshold: float = 0.01,
    missingness_difference_threshold: float = 0.01,
) -> list[dict]:
    """Run SRM, assignment/exposure, and differential-missingness checks.

    SRM inference assumes independent Bernoulli assignment at the configured
    allocation probability. Fixed-size or blocked designs need a design-
    matched allocation check. Thresholds are screening rules, not proof.
    """
    if not isinstance(data, pd.DataFrame):
        raise TypeError("data must be a pandas DataFrame.")
    if data.empty:
        raise ValueError("data must contain at least one row.")

    required = {"assigned_treatment", "converted"}
    missing = required - set(data.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")

    if not 0 < expected_allocation_ratio < 1:
        raise ValueError("expected_allocation_ratio must be between 0 and 1.")
    if not 0 < alpha < 1:
        raise ValueError("alpha must be between 0 and 1 (exclusive).")

    for name, value in (
        ("exposure_mismatch_threshold", exposure_mismatch_threshold),
        ("missingness_difference_threshold", missingness_difference_threshold),
    ):
        if not 0 <= value <= 1:
            raise ValueError(f"{name} must be between 0 and 1.")

    assignment = data["assigned_treatment"]
    if assignment.isna().any() or not set(assignment.unique()).issubset({0, 1}):
        raise ValueError("assigned_treatment must contain only non-missing 0/1 values.")

    outcome = data["converted"]
    if not set(outcome.dropna().unique()).issubset({0, 1}):
        raise ValueError("Non-missing converted values must be binary 0/1.")

    if not (assignment == 0).any() or not (assignment == 1).any():
        raise ValueError("Both assigned control and treatment groups must be non-empty.")

    n = len(data)
    treatment_n = int((assignment == 1).sum())
    observed_ratio = treatment_n / n

    srm_p = binomtest(
        treatment_n,
        n=n,
        p=expected_allocation_ratio,
        alternative="two-sided",
    ).pvalue
    srm_detected = bool(srm_p < alpha)

    findings = [
        _finding(
            "SRM",
            srm_detected,
            "high" if srm_detected else "info",
            f"Treatment assignment ratio was {observed_ratio:.4%} ({treatment_n}/{n}); expected {expected_allocation_ratio:.4%}; exact binomial p={srm_p:.6g}.",
            (
                "A statistically significant sample-ratio mismatch was detected under the "
                "configured Bernoulli allocation assumption."
                if srm_detected
                else "No statistically significant sample-ratio mismatch was detected under "
                "the configured Bernoulli allocation assumption."
            ),
            "An allocation discrepancy can signal implementation or eligibility problems. An SRM alert alone does not establish bias or invalidate the treatment estimate.",
            "Verify eligibility rules, assignment logging, randomization implementation, and whether Bernoulli rather than fixed-size assignment was used.",
            srm_p,
        )
    ]

    if "exposed_treatment" in data:
        exposure = data["exposed_treatment"]
        if exposure.isna().any() or not set(exposure.unique()).issubset({0, 1}):
            raise ValueError("exposed_treatment must contain only non-missing 0/1 values.")

        mismatch_n = int((assignment != exposure).sum())
        mismatch_rate = mismatch_n / n
        mismatch_detected = mismatch_rate > exposure_mismatch_threshold

        findings.append(
            _finding(
                "ASSIGNMENT_EXPOSURE_MISMATCH",
                mismatch_detected,
                "high" if mismatch_detected else "info",
                f"{mismatch_n}/{n} users ({mismatch_rate:.4%}) have exposure different from assignment; screening threshold {exposure_mismatch_threshold:.4%}.",
                (
                    "The observed assignment/exposure mismatch rate exceeded the configured "
                    "screening threshold."
                    if mismatch_detected
                    else "The observed assignment/exposure mismatch rate did not exceed the "
                    "configured screening threshold."
                ),
                "The intention-to-treat effect remains defined by assignment, but noncompliance or logging errors can dilute or complicate interpretation.",
                "Keep assignment as the primary analysis grouping; investigate exposure instrumentation and report the mismatch rate.",
            )
        )
    else:
        findings.append(
            _finding(
                "ASSIGNMENT_EXPOSURE_MISMATCH",
                False,
                "info",
                "No exposed_treatment column was supplied; this diagnostic was not run.",
                "Exposure consistency cannot be evaluated without exposure records.",
                "Absence of exposure data limits interpretation of treatment delivery.",
                "Capture exposure events where feasible; do not infer exposure from assignment.",
                not_run=True,
            )
        )

    rows = []
    for arm in (0, 1):
        arm_outcome = outcome.loc[assignment == arm]
        missing_n = int(arm_outcome.isna().sum())
        observed_n = int(arm_outcome.notna().sum())
        rows.append((missing_n, observed_n))

    table = [
        [rows[0][0], rows[0][1]],
        [rows[1][0], rows[1][1]],
    ]
    missing_p = fisher_exact(table, alternative="two-sided").pvalue

    missing_rates = [
        rows[0][0] / sum(rows[0]),
        rows[1][0] / sum(rows[1]),
    ]
    missing_difference = abs(missing_rates[1] - missing_rates[0])

    missing_detected = bool(
        missing_p < alpha
        and missing_difference >= missingness_difference_threshold
    )

    findings.append(
        _finding(
            "DIFFERENTIAL_MISSING_OUTCOMES",
            missing_detected,
            "high" if missing_detected else (
                "moderate"
                if missing_difference >= missingness_difference_threshold
                else "info"
            ),
            f"Control missing rate {missing_rates[0]:.4%}; treatment missing rate {missing_rates[1]:.4%}; absolute difference {missing_difference:.4%}; Fisher exact p={missing_p:.6g}.",
            (
                "The observed missing-outcome rate difference met both the configured rate "
                "and statistical significance thresholds."
                if missing_detected
                else (
                    "The observed missing-outcome rate difference met the configured rate "
                    "threshold but did not meet the statistical significance threshold."
                    if missing_difference >= missingness_difference_threshold
                    else "The observed missing-outcome rate difference did not meet the "
                    "configured rate threshold."
                )
            ),
            "Complete-case conversion rates may be biased if missingness depends on treatment or the unobserved outcome; precision may also be reduced.",
            "Investigate outcome collection by arm, quantify missingness, and use sensitivity analyses or justified missing-data methods before making a decision.",
            missing_p,
        )
    )

    return findings
