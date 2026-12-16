"""Transparent diagnostics for categorical multi-arm randomized experiments."""
from __future__ import annotations

import math
from typing import Any

import pandas as pd
from scipy.stats import chi2, chisquare

from src.statistics.reliability import reliability
from src.statistics.multi_arm import run_multi_arm_inference
from src.statistics.design_aware import DesignInferenceNotEstimable


def audit_multi_arm_experiment(
    data: pd.DataFrame,
    control_arm: str,
    alpha: float = 0.05,
    expected_arm_allocation: dict[str, float] | None = None,
    arm_column: str = "assigned_arm",
    outcome_column: str = "converted",
    exposure_column: str = "exposed_arm",
    allocation_design: str = "independent",
    strata_column: str = "stratum",
) -> dict[str, Any]:
    try:
        analysis = run_multi_arm_inference(data, control_arm, alpha, arm_column, outcome_column, allocation_design, strata_column)
    except DesignInferenceNotEstimable as exc:
        analysis = run_multi_arm_inference(data, control_arm, alpha, arm_column, outcome_column, "independent", strata_column)
        analysis["allocation_design"] = allocation_design
        analysis["strata_column"] = strata_column
        analysis["design_inference_status"] = "not_estimable"
        analysis["design_inference_note"] = str(exc)
        for item in [analysis["omnibus"], *analysis["planned_control_comparisons"],
                     *analysis["all_pairwise_secondary_comparisons"]]:
            target = "weighted_risk_differences" if item is analysis["omnibus"] else "within_stratum_association"
            item["reliability"] = reliability(target, None, ["insufficient_cell_support", "pooled_fallback"])
            item["diagnostic_only"] = True
        analysis["inference_note"] = (
            f"DESIGN-ADJUSTED INFERENCE NOT ESTIMABLE for {allocation_design}: {exc} "
            "The contrasts and global test below are pooled, unadjusted fallback summaries for diagnostic context only. They are not a substitute for design-adjusted inference."
        )
    else:
        analysis["design_inference_status"] = (
            "estimated" if allocation_design in {"stratified_independent", "blocked_fixed_size"}
            else "not_required"
        )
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

    if analysis.get("design_inference_status") == "not_estimable":
        add(
            "DESIGN_AWARE_INFERENCE", "not_run", "high",
            analysis["design_inference_note"],
            "The selected stratified or blocked estimator could not be calculated because arm-by-stratum support was insufficient.",
            "Pooled fallback estimates do not account for the selected randomization strata and must not be interpreted as design-adjusted effects.",
            "Check arm assignment and outcome coverage in each stratum; obtain adequate support or use a pre-specified method appropriate to the observed design.",
        )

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

    def apportion(total: int, shares: dict[str, float]) -> dict[str, int]:
        raw = {arm: total * shares[arm] for arm in arms}
        counts = {arm: math.floor(raw[arm]) for arm in arms}
        remainder = total - sum(counts.values())
        order = sorted(arms, key=lambda arm: (-(raw[arm] - counts[arm]), arms.index(arm)))
        for arm in order[:remainder]:
            counts[arm] += 1
        return counts

    if expected_arm_allocation is None:
        allocation = {
            "design": allocation_design,
            "method": None,
            "status": "not_run",
            "expected_proportions": None,
            "observed_counts": data[arm_column].value_counts().to_dict(),
            "p_value": None,
        }
        add(
            "SAMPLE_RATIO_MISMATCH", "not_run", "info",
            f"Expected allocation proportions were not supplied for the {allocation_design} design.",
            "The allocation diagnostic requires the pre-specified assignment shares; the test is not inferred from observed counts.",
            "An allocation discrepancy can indicate assignment, eligibility, or logging defects, but the appropriate check depends on the randomization design.",
            "Supply the pre-specified allocation proportions and select the actual randomization design.",
        )
    else:
        if set(expected_arm_allocation) != set(arms):
            raise ValueError("expected_arm_allocation must contain exactly the observed arm labels.")
        proportions = {str(k): float(v) for k, v in expected_arm_allocation.items()}
        total_proportion = sum(proportions.values())
        if any(not math.isfinite(v) or v <= 0 or v >= 1 for v in proportions.values()) or not math.isclose(total_proportion, 1.0, rel_tol=0, abs_tol=1e-6):
            raise ValueError("Expected arm allocation proportions must be positive and sum to 1.")
        proportions = {arm: value / total_proportion for arm, value in proportions.items()}
        observed = labels.value_counts().reindex(arms, fill_value=0)
        p_value = None
        statistic = None
        degrees_of_freedom = None
        sparse_expected = False
        expected_counts: dict[str, Any]
        details: dict[str, Any] = {}
        if allocation_design == "independent":
            expected = [len(data) * proportions[arm] for arm in arms]
            statistic, p_value = chisquare(observed.to_numpy(), f_exp=expected)
            sparse_expected = bool(any(value < 5 for value in expected))
            expected_counts = {arm: float(len(data) * proportions[arm]) for arm in arms}
            method = "pearson_multinomial_goodness_of_fit"
            degrees_of_freedom = len(arms) - 1
            caution = "At least one planned expected arm count is below five; interpret the asymptotic allocation p-value cautiously." if sparse_expected else "All planned expected arm counts are at least five."
            detected = bool(p_value < alpha)
            evidence = "; ".join(
                f"{arm}: {int(observed[arm])}/{len(data)} observed vs {proportions[arm]:.2%} expected"
                for arm in arms
            )
        elif allocation_design == "fixed_size":
            expected_counts = apportion(len(data), proportions)
            mismatches = {arm: int(observed[arm]) - expected_counts[arm] for arm in arms}
            detected = any(value != 0 for value in mismatches.values())
            method = "exact_fixed_size_count_check"
            caution = "Exact planned-count comparison for fixed-size assignment; no stochastic p-value is computed."
            details = {"count_differences": mismatches}
            evidence = "; ".join(
                f"{arm}: {int(observed[arm])} observed vs {expected_counts[arm]} planned"
                for arm in arms
            )
        elif allocation_design == "stratified_independent":
            statistic = 0.0
            degrees_of_freedom = 0
            sparse_expected_values = []
            stratum_counts = {}
            stratum_expected = {}
            for stratum_value in pd.unique(strata):
                mask = strata == stratum_value
                counts = labels.loc[mask].value_counts().reindex(arms, fill_value=0)
                expected = [int(mask.sum()) * proportions[arm] for arm in arms]
                stratum_statistic, _ = chisquare(counts.to_numpy(), f_exp=expected)
                statistic += float(stratum_statistic)
                degrees_of_freedom += len(arms) - 1
                sparse_expected_values.extend(value for value in expected if value < 5)
                stratum_counts[str(stratum_value)] = {arm: int(counts[arm]) for arm in arms}
                stratum_expected[str(stratum_value)] = {arm: float(int(mask.sum()) * proportions[arm]) for arm in arms}
            p_value = float(chi2.sf(statistic, degrees_of_freedom))
            sparse_expected = bool(sparse_expected_values)
            expected_counts = stratum_expected
            method = "stratum_conditional_pearson_goodness_of_fit"
            caution = "At least one stratum-arm expected count is below five; interpret the asymptotic conditional p-value cautiously." if sparse_expected else "All stratum-arm expected counts are at least five."
            detected = bool(p_value < alpha)
            details = {"stratum_observed_counts": stratum_counts}
            evidence = f"Conditional allocation check across {len(stratum_counts)} strata; " + "; ".join(
                f"{stratum}: {', '.join(f'{arm}={count}' for arm, count in counts.items())}"
                for stratum, counts in stratum_counts.items()
            )
        else:  # blocked_fixed_size
            stratum_counts = {}
            stratum_expected = {}
            mismatch_blocks = []
            for stratum_value in pd.unique(strata):
                mask = strata == stratum_value
                counts = labels.loc[mask].value_counts().reindex(arms, fill_value=0)
                planned = apportion(int(mask.sum()), proportions)
                stratum_counts[str(stratum_value)] = {arm: int(counts[arm]) for arm in arms}
                stratum_expected[str(stratum_value)] = planned
                if any(int(counts[arm]) != planned[arm] for arm in arms):
                    mismatch_blocks.append(str(stratum_value))
            detected = bool(mismatch_blocks)
            expected_counts = stratum_expected
            method = "exact_blocked_fixed_size_count_check"
            caution = "Exact planned-count comparison within each block; no stochastic p-value is computed."
            details = {"stratum_observed_counts": stratum_counts, "mismatched_blocks": mismatch_blocks}
            evidence = f"Checked exact planned allocation within {len(stratum_counts)} blocks; mismatched blocks: {mismatch_blocks or 'none'}."

        allocation = {
            "design": allocation_design,
            "method": method,
            "status": "detected" if detected else "not_detected",
            "expected_proportions": proportions,
            "observed_counts": {arm: int(observed[arm]) for arm in arms},
            "expected_counts": expected_counts,
            "sparse_expected_counts": sparse_expected,
            "caution": caution,
            "statistic": None if statistic is None else float(statistic),
            "degrees_of_freedom": degrees_of_freedom,
            "p_value": None if p_value is None else float(p_value),
            **details,
        }
        if allocation_design == "independent":
            allocation["minimum_expected_count"] = float(min(expected))
        add(
            "SAMPLE_RATIO_MISMATCH", allocation["status"], "high" if detected else "info",
            evidence,
            f"Allocation check for design={allocation_design}: {method}. {caution}",
            "Allocation discrepancies can signal implementation, eligibility, or logging defects; they do not diagnose the cause.",
            "Verify assignment code, eligibility, and whether the configured check matches the pre-specified randomization design.",
            None if p_value is None else float(p_value),
        )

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
