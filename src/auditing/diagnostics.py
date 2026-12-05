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
) -> dict:
    return {
        "id": finding_id,
        "detected": bool(detected),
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
    """Run SRM, assignment/exposure, and differential missingness checks.

    Diagnostic thresholds are screening rules, not proof of a causal failure.
    The SRM p-value assumes independent Bernoulli assignment at the specified
    expected allocation probability. If the experiment used fixed-size/block
    randomization, replace this test with a design-matched allocation check.
    """
    if not 0 < expected_allocation_ratio < 1:
        raise ValueError("expected_allocation_ratio must be between 0 and 1.")
    if not 0 < alpha < 1:
        raise ValueError("alpha must be between 0 and 1 (exclusive).")
    if exposure_mismatch_threshold < 0 or missingness_difference_threshold < 0:
        raise ValueError("Diagnostic rate thresholds cannot be negative.")
    if "assigned_treatment" not in data or data["assigned_treatment"].isna().any():
        raise ValueError("A valid assigned_treatment column is required.")

    n = len(data)
    treatment_n = int((data["assigned_treatment"] == 1).sum())
    observed_ratio = treatment_n / n
    srm_p = binomtest(treatment_n, n=n, p=expected_allocation_ratio, alternative="two-sided").pvalue
    srm_detected = bool(srm_p < alpha)
    findings = [
        _finding(
            "SRM",
            srm_detected,
            "high" if srm_detected else "info",
            f"Treatment assignment ratio was {observed_ratio:.4%} ({treatment_n}/{n}); expected {expected_allocation_ratio:.4%}; exact binomial p={srm_p:.6g}.",
            "Observed allocation is inconsistent with the configured Bernoulli assignment probability at the selected significance level.",
            "An allocation discrepancy can signal implementation or eligibility problems. An SRM alert alone does not establish bias or invalidate the treatment estimate.",
            "Verify eligibility rules, assignment logging, randomization implementation, and whether Bernoulli rather than fixed-size assignment was used.",
            srm_p,
        )
    ]

    if "exposed_treatment" in data:
        if data["exposed_treatment"].isna().any() or not set(data["exposed_treatment"].unique()).issubset({0, 1}):
            raise ValueError("exposed_treatment must contain only non-missing 0/1 values.")
        mismatch_n = int((data["assigned_treatment"] != data["exposed_treatment"]).sum())
        mismatch_rate = mismatch_n / n if n else 0.0
        mismatch_detected = mismatch_rate > exposure_mismatch_threshold
        findings.append(_finding(
            "ASSIGNMENT_EXPOSURE_MISMATCH",
            mismatch_detected,
            "high" if mismatch_detected else "info",
            f"{mismatch_n}/{n} users ({mismatch_rate:.4%}) have exposure different from assignment; screening threshold {exposure_mismatch_threshold:.4%}.",
            "Treatment exposure does not consistently match randomized assignment.",
            "The intention-to-treat effect remains defined by assignment, but noncompliance or logging errors can dilute or complicate interpretation.",
            "Keep assignment as the primary analysis grouping; investigate exposure instrumentation and report the mismatch rate.",
        ))
    else:
        findings.append(_finding(
            "ASSIGNMENT_EXPOSURE_MISMATCH", False, "info",
            "No exposed_treatment column was supplied; this diagnostic was not run.",
            "Exposure consistency cannot be evaluated without exposure records.",
            "Absence of exposure data limits interpretation of treatment delivery.",
            "Capture exposure events where feasible; do not infer exposure from assignment.",
        ))

    outcome = data["converted"]
    rows = []
    for arm in (0, 1):
        arm_outcome = outcome.loc[data["assigned_treatment"] == arm]
        missing_n = int(arm_outcome.isna().sum())
        observed_n = int(arm_outcome.notna().sum())
        rows.append((missing_n, observed_n))
    table = [[rows[0][0], rows[0][1]], [rows[1][0], rows[1][1]]]
    if sum(sum(row) for row in table) > 0:
        missing_p = fisher_exact(table, alternative="two-sided").pvalue
    else:
        missing_p = 1.0
    missing_rates = [rows[0][0] / sum(rows[0]), rows[1][0] / sum(rows[1])]
    missing_difference = abs(missing_rates[1] - missing_rates[0])
    missing_detected = bool(missing_p < alpha and missing_difference >= missingness_difference_threshold)
    findings.append(_finding(
        "DIFFERENTIAL_MISSING_OUTCOMES",
        missing_detected,
        "high" if missing_detected else ("moderate" if missing_difference >= missingness_difference_threshold else "info"),
        f"Control missing rate {missing_rates[0]:.4%}; treatment missing rate {missing_rates[1]:.4%}; absolute difference {missing_difference:.4%}; Fisher exact p={missing_p:.6g}.",
        "Outcome observability differs between randomized arms when the difference meets both the statistical and rate thresholds.",
        "Complete-case conversion rates may be biased if missingness depends on treatment or the unobserved outcome; precision may also be reduced.",
        "Investigate outcome collection by arm, quantify missingness, and use sensitivity analyses or justified missing-data methods before making a decision.",
        missing_p,
    ))
    return findings
