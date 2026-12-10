"""Combine inferential results and observed diagnostics without a weighted score."""
from __future__ import annotations

import pandas as pd

from src.auditing.diagnostics import run_diagnostics
from src.statistics.validate_experiment import validate_experiment
from src.statistics.design_aware import DesignInferenceNotEstimable


def audit_experiment(
    data: pd.DataFrame,
    expected_allocation_ratio: float = 0.50,
    alpha: float = 0.05,
    allocation_design: str = "independent",
    strata_column: str = "stratum",
    expected_allocation_by_stratum: dict[str, float] | None = None,
) -> dict:
    """Return inference and transparent audit findings.

    ``review_required`` means an observed diagnostic crossed its configured
    threshold. ``incomplete_checks`` means at least one check could not run.
    Neither label proves an experiment valid or invalid.
    """
    try:
        inference = validate_experiment(data, alpha=alpha, allocation_design=allocation_design, strata_column=strata_column)
    except DesignInferenceNotEstimable as exc:
        inference = validate_experiment(data, alpha=alpha, allocation_design="independent")
        inference.update({
            "allocation_design": allocation_design,
            "strata_column": strata_column,
            "estimate_type": "pooled_fallback_not_design_adjusted",
            "estimate_label": "Pooled fallback (not design-adjusted)",
            "design_inference_status": "not_estimable",
            "design_inference_note": str(exc),
            "inference_note": (
                f"DESIGN-ADJUSTED INFERENCE NOT ESTIMABLE for {allocation_design}: {exc} "
                "The effect, test, and interval below are pooled, unadjusted fallback summaries for diagnostic context only. They are not a substitute for design-adjusted inference."
            ),
        })
    else:
        inference["design_inference_status"] = (
            "estimated" if allocation_design in {"stratified_independent", "blocked_fixed_size"}
            else "not_required"
        )
    findings = run_diagnostics(
        data,
        expected_allocation_ratio=expected_allocation_ratio,
        alpha=alpha,
        allocation_design=allocation_design,
        strata_column=strata_column,
        expected_allocation_by_stratum=expected_allocation_by_stratum,
    )
    if inference.get("design_inference_status") == "not_estimable":
        findings.append({
            "id": "DESIGN_AWARE_INFERENCE",
            "detected": False,
            "status": "not_run",
            "severity": "high",
            "evidence": inference["design_inference_note"],
            "explanation": "The selected stratified or blocked estimator could not be calculated because arm-by-stratum support was insufficient.",
            "potential_impact": "Pooled fallback estimates do not account for the selected randomization strata and must not be interpreted as design-adjusted effects.",
            "recommendation": "Check arm assignment and outcome coverage in each stratum; obtain adequate support or use a pre-specified method appropriate to the observed design.",
            "p_value": None,
        })
    detected = [item for item in findings if item["status"] == "detected"]
    not_run = [item for item in findings if item["status"] == "not_run"]

    if detected:
        overall_status = "review_required"
        interpretation = (
            "At least one configured diagnostic threshold was crossed. "
            "Investigate the evidence before relying on the estimate."
        )
    elif not_run:
        overall_status = "incomplete_checks"
        interpretation = (
            "No configured threshold was crossed among checks that ran, "
            "but one or more diagnostics could not be performed. "
            "Do not interpret this as a clean audit."
        )
    else:
        overall_status = "no_major_issues_detected"
        interpretation = (
            "No configured diagnostic threshold was crossed. "
            "This is not proof that the experiment is free of problems."
        )

    return {
        "inference": inference,
        "findings": findings,
        "detected_finding_count": len(detected),
        "not_run_finding_count": len(not_run),
        "overall_status": overall_status,
        "interpretation": interpretation,
        "decision_guidance": (
            "Do not make an automatic ship/no-ship decision from the audit label. "
            "Review the evidence, design, and business context."
        ),
    }
