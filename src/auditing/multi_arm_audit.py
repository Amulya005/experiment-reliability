"""Transparent diagnostics for categorical multi-arm randomized experiments."""
from __future__ import annotations

import math
from typing import Any

import pandas as pd
from scipy.stats import chisquare

from src.statistics.multi_arm import run_multi_arm_inference


def audit_multi_arm_experiment(
    data: pd.DataFrame,
    control_arm: str,
    alpha: float = 0.05,
    expected_arm_allocation: dict[str, float] | None = None,
    arm_column: str = "assigned_arm",
    outcome_column: str = "converted",
    exposure_column: str = "exposed_arm",
) -> dict[str, Any]:
    analysis = run_multi_arm_inference(data, control_arm, alpha, arm_column, outcome_column)
    labels = data[arm_column].astype(str).str.strip()
    arms = list(analysis_arm["arm"] for analysis_arm in analysis["arms"])
    findings = []

    def add(finding_id: str, status: str, severity: str, evidence: str, explanation: str, impact: str, recommendation: str, p_value: float | None = None) -> None:
        findings.append({
            "id": finding_id, "detected": status == "detected", "status": status,
            "severity": severity, "evidence": evidence, "explanation": explanation,
            "potential_impact": impact, "recommendation": recommendation,
            "p_value": p_value,
        })

    if expected_arm_allocation is None:
        allocation = {"status": "not_run", "expected_proportions": None, "observed_counts": data[arm_column].value_counts().to_dict(), "p_value": None}
        add("SAMPLE_RATIO_MISMATCH", "not_run", "info", "Expected allocation proportions were not supplied.", "A multi-category allocation check requires the planned share for every arm.", "An allocation discrepancy can indicate assignment, eligibility, or logging defects.", "Supply the pre-specified allocation proportion for each assigned arm.")
    else:
        if set(expected_arm_allocation) != set(arms):
            raise ValueError("expected_arm_allocation must contain exactly the observed arm labels.")
        proportions = {str(k): float(v) for k, v in expected_arm_allocation.items()}
        total_proportion = sum(proportions.values())
        if any(not math.isfinite(v) or v <= 0 or v >= 1 for v in proportions.values()) or not math.isclose(total_proportion, 1.0, rel_tol=0, abs_tol=1e-6):
            raise ValueError("Expected arm allocation proportions must be positive and sum to 1.")
        # Remove harmless rounding drift so scipy receives expected counts
        # whose total exactly matches the observed number of assignments.
        proportions = {arm: value / total_proportion for arm, value in proportions.items()}
        observed = labels.value_counts().reindex(arms, fill_value=0)
        expected = [len(data) * proportions[arm] for arm in arms]
        statistic, p_value = chisquare(observed.to_numpy(), f_exp=expected)
        detected = bool(p_value < alpha)
        sparse_expected = bool(any(value < 5 for value in expected))
        allocation = {
            "status": "detected" if detected else "not_detected",
            "expected_proportions": proportions,
            "observed_counts": {arm: int(observed[arm]) for arm in arms},
            "expected_counts": {arm: float(len(data) * proportions[arm]) for arm in arms},
            "minimum_expected_count": float(min(expected)),
            "sparse_expected_counts": sparse_expected,
            "caution": "At least one planned expected arm count is below five; interpret the asymptotic allocation p-value cautiously." if sparse_expected else "All planned expected arm counts are at least five.",
            "statistic": float(statistic), "degrees_of_freedom": len(arms) - 1,
            "p_value": float(p_value),
        }
        add("SAMPLE_RATIO_MISMATCH", allocation["status"], "high" if detected else "info",
            "; ".join(f"{arm}: {int(observed[arm])}/{len(data)} observed vs {proportions[arm]:.2%} expected" for arm in arms) + ("; sparse expected counts, p-value is approximate" if sparse_expected else ""),
            "A Pearson chi-square goodness-of-fit check compared observed arm counts with the supplied planned allocation. " + allocation["caution"],
            "Allocation discrepancies can signal implementation, eligibility, or logging defects; the test does not diagnose their cause.",
            "Verify randomization code, eligibility, assignment logging, and whether the test matches the actual blocked or fixed-size design.", float(p_value))

    if exposure_column in data.columns:
        raw_exposure = data[exposure_column]
        if raw_exposure.isna().any():
            raise ValueError(f"{exposure_column} must contain non-missing observed delivery labels.")
        exposure = raw_exposure.astype(str).str.strip()
        if (exposure == "").any():
            raise ValueError(f"{exposure_column} must contain nonblank observed delivery labels.")
        # Delivery can differ from assignment (including no-delivery labels);
        # those differences are the signal this diagnostic is meant to detect.
        mismatch = labels != exposure
        mismatch_n = int(mismatch.sum())
        mismatch_rate = float(mismatch.mean())
        detected = mismatch_rate > 0.01
        add("ASSIGNMENT_EXPOSURE_MISMATCH", "detected" if detected else "not_detected", "high" if detected else "info",
            f"{mismatch_n}/{len(data)} records ({mismatch_rate:.4%}) have exposure different from assignment; screening threshold 1.0000%.",
            "Observed exposure labels were compared with randomized assignment labels.",
            "Noncompliance or exposure logging defects can complicate interpretation; assignment remains the ITT grouping variable.",
            "Investigate campaign delivery and event logging by assigned arm.")
    else:
        add("ASSIGNMENT_EXPOSURE_MISMATCH", "not_run", "info", "No exposed_arm column was supplied.",
            "Exposure consistency cannot be evaluated without observed exposure-arm records.",
            "Absence of exposure data limits interpretation of treatment delivery.",
            "Capture actual exposure separately; do not infer exposure from assignment.")

    miss = analysis["missingness_comparison"]
    difference = miss["absolute_rate_range"]
    if miss["method"] == "no_missing_outcomes":
        add("DIFFERENTIAL_MISSING_OUTCOMES", "not_detected", "info",
            "No missing outcomes were observed across assigned arms.",
            "All assigned arms had complete outcome observations; a differential-missingness test was not needed.",
            "There are no missing outcomes in this dataset to create complete-case selection through missingness.",
            "No missingness-specific follow-up is needed for this upload. Reassess if future data contain missing outcomes.",
            None)
    else:
        detected = bool(miss["p_value"] < alpha and difference >= 0.01)
        missing_caution = " At least one expected missingness cell is below five; interpret the asymptotic p-value cautiously." if miss["sparse_expected_cells"] else ""
        add("DIFFERENTIAL_MISSING_OUTCOMES", "detected" if detected else "not_detected", "high" if detected else ("moderate" if difference >= 0.01 else "info"),
            "; ".join(f"{arm}: {rate:.4%} missing" for arm, rate in miss["rates_by_arm"].items()) + f"; range={difference:.4%}; chi-square p={miss['p_value']:.6g}." + missing_caution,
            "Missing versus observed outcome counts were compared across all assigned arms." + missing_caution,
            "Complete-case conversion comparisons can be biased if missingness relates to treatment or the unobserved outcome.",
            "Investigate outcome collection by arm and run justified missing-outcome sensitivity analyses.", float(miss["p_value"]))

    detected_count = sum(item["status"] == "detected" for item in findings)
    not_run_count = sum(item["status"] == "not_run" for item in findings)
    if detected_count:
        status = "review_required"
        interpretation = "At least one configured multi-arm diagnostic threshold was crossed. Investigate the evidence before relying on the estimate."
    elif not_run_count:
        status = "incomplete_checks"
        interpretation = "One or more multi-arm diagnostics could not be run because required design or exposure information was not supplied."
    else:
        status = "no_major_issues_detected"
        interpretation = "No configured multi-arm diagnostic threshold was crossed. This is not proof that the experiment is free of problems."

    return {
        "multi_arm_analysis": analysis,
        "findings": findings,
        "detected_finding_count": detected_count,
        "not_run_finding_count": not_run_count,
        "overall_status": status,
        "interpretation": interpretation,
        "decision_guidance": "Do not make an automatic ship/no-ship decision from the audit label. Review the randomization design, evidence, and business context.",
        "allocation_diagnostic": allocation,
    }
