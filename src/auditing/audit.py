"""Combine inferential results and observed diagnostics without a weighted score."""
from __future__ import annotations

import pandas as pd

from src.auditing.diagnostics import run_diagnostics
from src.statistics.validate_experiment import validate_experiment


def audit_experiment(
    data: pd.DataFrame,
    expected_allocation_ratio: float = 0.50,
    alpha: float = 0.05,
) -> dict:
    """Return analysis plus an interpretable evidence-based audit report.

    ``review_required`` means observed diagnostics warrant investigation; it is
    not an automatic invalidation decision. This function does not receive the
    simulation metadata or any hidden ground-truth labels.
    """
    inference = validate_experiment(data, alpha=alpha)
    findings = run_diagnostics(
        data,
        expected_allocation_ratio=expected_allocation_ratio,
        alpha=alpha,
    )
    detected = [item for item in findings if item["detected"]]
    return {
        "inference": inference,
        "findings": findings,
        "detected_finding_count": len(detected),
        "overall_status": "review_required" if detected else "no_major_issues_detected",
        "interpretation": (
            "At least one diagnostic threshold was crossed. Investigate the evidence before relying on the estimate."
            if detected
            else "No configured diagnostic threshold was crossed. This is not proof that the experiment is free of problems."
        ),
        "decision_guidance": (
            "Do not make an automatic ship/no-ship decision from the audit label. Review the evidence, design, and business context."
        ),
    }
