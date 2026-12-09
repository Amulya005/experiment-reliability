"""Combine inferential results and observed diagnostics without a weighted score."""
from __future__ import annotations

import pandas as pd

from src.auditing.diagnostics import run_diagnostics
from src.statistics.validate_experiment import validate_experiment


def audit_experiment(
    data: pd.DataFrame,
    expected_allocation_ratio: float = 0.50,
    alpha: float = 0.05,
    allocation_design: str = "independent",
) -> dict:
    """Return inference and transparent audit findings.

    ``review_required`` means an observed diagnostic crossed its configured
    threshold. ``incomplete_checks`` means at least one check could not run.
    Neither label proves an experiment valid or invalid.
    """
    inference = validate_experiment(data, alpha=alpha)
    findings = run_diagnostics(
        data,
        expected_allocation_ratio=expected_allocation_ratio,
        alpha=alpha,
        allocation_design=allocation_design,
    )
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
