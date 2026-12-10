
"""Transparent, rule-based diagnostics for common experiment-data problems."""
from __future__ import annotations

import math

import pandas as pd
from scipy.stats import binomtest, combine_pvalues, fisher_exact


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
    allocation_design: str = "independent",
    strata_column: str = "stratum",
    expected_allocation_by_stratum: dict[str, float] | None = None,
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
    supported_designs = {"independent", "fixed_size", "stratified_independent", "blocked_fixed_size"}
    if allocation_design not in supported_designs:
        raise ValueError(f"allocation_design must be one of {sorted(supported_designs)}.")
    uses_strata = allocation_design in {"stratified_independent", "blocked_fixed_size"}
    strata = None
    if uses_strata:
        if strata_column not in data.columns:
            raise ValueError(f"allocation_design={allocation_design!r} requires a {strata_column!r} column.")
        raw_strata = data[strata_column]
        if raw_strata.isna().any():
            raise ValueError(f"{strata_column} must not contain missing values for {allocation_design}.")
        strata = raw_strata.astype(str).str.strip()
        if (strata == "").any():
            raise ValueError(f"{strata_column} must not contain blank values for {allocation_design}.")

    expected_by_stratum = None
    if expected_allocation_by_stratum is not None:
        if not uses_strata:
            raise ValueError(
                "expected_allocation_by_stratum is only supported for stratified or blocked designs."
            )
        if not isinstance(expected_allocation_by_stratum, dict):
            raise ValueError("expected_allocation_by_stratum must map stratum labels to treatment shares.")
        try:
            expected_by_stratum = {
                str(key): float(value) for key, value in expected_allocation_by_stratum.items()
            }
        except (TypeError, ValueError) as exc:
            raise ValueError("Every stratum-specific treatment share must be numeric.") from exc
        observed_strata = set(strata.astype(str).unique())
        if set(expected_by_stratum) != observed_strata:
            raise ValueError(
                "expected_allocation_by_stratum keys must exactly match the observed stratum labels."
            )
        if any(not math.isfinite(value) or not 0 < value < 1 for value in expected_by_stratum.values()):
            raise ValueError("Every stratum-specific treatment share must be finite and between 0 and 1.")

    def planned_binary_counts(
        total: int, treatment_share: float | None = None
    ) -> dict[int, int]:
        share = expected_allocation_ratio if treatment_share is None else treatment_share
        shares = {0: 1 - share, 1: share}
        raw = {arm: total * shares[arm] for arm in (0, 1)}
        counts = {arm: int(raw[arm] // 1) for arm in (0, 1)}
        remainder = total - sum(counts.values())
        # Stable ties go to control (0), then treatment (1).
        order = sorted((0, 1), key=lambda arm: (-(raw[arm] - counts[arm]), arm))
        for arm in order[:remainder]:
            counts[arm] += 1
        return counts

    p_value = None
    statistic = None
    method = allocation_design
    if allocation_design == "independent":
        p_value = float(binomtest(
            treatment_n, n=n, p=expected_allocation_ratio, alternative="two-sided"
        ).pvalue)
        detected = bool(p_value < alpha)
        evidence = f"Treatment assignment ratio was {observed_ratio:.4%} ({treatment_n}/{n}); expected {expected_allocation_ratio:.4%}; exact binomial p={p_value:.6g}."
        explanation = (
            "A statistically significant sample-ratio mismatch was detected under the configured independent Bernoulli assignment assumption."
            if detected else
            "No statistically significant sample-ratio mismatch was detected under the configured independent Bernoulli assignment assumption."
        )
        recommendation = "Verify eligibility, assignment logging, and that independent Bernoulli assignment matches the pre-specified randomization protocol."
    elif allocation_design == "fixed_size":
        planned = planned_binary_counts(n)
        observed = {0: int((assignment == 0).sum()), 1: treatment_n}
        differences = {arm: observed[arm] - planned[arm] for arm in (0, 1)}
        detected = any(value != 0 for value in differences.values())
        evidence = f"Exact fixed-size count check: control {observed[0]} observed vs {planned[0]} planned; treatment {observed[1]} observed vs {planned[1]} planned."
        explanation = "Observed arm totals were compared with exact planned counts derived deterministically from the declared shares for fixed-size assignment; no stochastic p-value is appropriate for totals constrained by design."
        recommendation = "Verify the planned total arm counts and assignment log; confirm the configured treatment share represents the fixed allocation plan."
    elif allocation_design == "stratified_independent":
        per_stratum = []
        p_values = []
        for stratum_value in pd.unique(strata):
            mask = strata == stratum_value
            stratum_n = int(mask.sum())
            stratum_treatment = int((assignment.loc[mask] == 1).sum())
            stratum_ratio = (
                expected_by_stratum[str(stratum_value)]
                if expected_by_stratum is not None else expected_allocation_ratio
            )
            stratum_p = float(binomtest(
                stratum_treatment, n=stratum_n, p=stratum_ratio, alternative="two-sided"
            ).pvalue)
            p_values.append(stratum_p)
            per_stratum.append(
                f"{stratum_value}: {stratum_treatment}/{stratum_n} treatment (expected {stratum_ratio:.2%}; p={stratum_p:.4g})"
            )
        # Fisher's method combines independent stratum-level tests. Clip exact
        # zero values only for numerical stability in the logarithm.
        safe_p_values = [max(value, 2.2250738585072014e-308) for value in p_values]
        statistic, combined_p = combine_pvalues(safe_p_values, method="fisher")
        p_value = float(combined_p)
        detected = bool(p_value < alpha)
        evidence = f"Fisher-combined exact binomial allocation checks across {len(per_stratum)} strata (independent assignments); " + "; ".join(per_stratum) + f"; combined p={p_value:.6g}."
        allocation_assumption = (
            "stratum-specific declared treatment probabilities"
            if expected_by_stratum is not None else "the declared common treatment probability"
        )
        explanation = (
            "Treatment allocation was tested separately within each stratum using exact binomial tests, "
            f"then combined with Fisher's method; this assumes independence between strata and {allocation_assumption}."
        )
        recommendation = (
            "Verify the stratum definition and confirm the pre-specified treatment share in every stratum."
            if expected_by_stratum is not None else
            "Verify the stratum definition and confirm independent Bernoulli assignment within each stratum at the configured allocation probability."
        )
    else:  # blocked_fixed_size
        stratum_details = []
        mismatched = []
        for stratum_value in pd.unique(strata):
            mask = strata == stratum_value
            stratum_n = int(mask.sum())
            stratum_ratio = (
                expected_by_stratum[str(stratum_value)]
                if expected_by_stratum is not None else expected_allocation_ratio
            )
            planned = planned_binary_counts(stratum_n, stratum_ratio)
            observed = {0: int(((assignment == 0) & mask).sum()), 1: int(((assignment == 1) & mask).sum())}
            if observed != planned:
                mismatched.append(str(stratum_value))
            stratum_details.append(
                f"{stratum_value}: control {observed[0]}/{planned[0]}, treatment {observed[1]}/{planned[1]}"
            )
        detected = bool(mismatched)
        evidence = f"Exact fixed-size allocation check across {len(stratum_details)} blocks; mismatched blocks: {mismatched or 'none'}; " + "; ".join(stratum_details)
        explanation = "Observed control/treatment counts were compared with deterministic planned counts inside each block; no stochastic p-value is appropriate when block totals are fixed by design."
        recommendation = "Verify the block definitions and each block's pre-specified allocation counts against the assignment log."

    findings = [
        _finding(
            "SRM",
            detected,
            "high" if detected else "info",
            evidence,
            explanation,
            "An allocation discrepancy can signal implementation or eligibility problems. A mismatch is not by itself proof of bias; the inference depends on the actual assignment mechanism.",
            recommendation,
            p_value,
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
