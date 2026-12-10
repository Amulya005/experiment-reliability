"""Independent experiment preflight, second-opinion summaries, and provenance.

The module returns diagnostic evidence only. It never drops duplicate rows,
changes an estimand, stores participant identifiers, or produces a composite
validity score.
"""
from __future__ import annotations

import hashlib
import json
import platform
from typing import Any

import numpy as np
import pandas as pd
import scipy
import statsmodels


def build_participant_unit_audit(
    data: pd.DataFrame,
    participant_id_column: str = "participant_id",
) -> dict[str, Any]:
    """Audit repeated randomized units without returning identifier values.

    ``participant_id`` must identify the unit randomized by the experiment.
    Repeated identifiers are flagged for review, not silently deduplicated.
    """
    if participant_id_column not in data.columns:
        return {
            "status": "not_run",
            "identifier_column": participant_id_column,
            "unique_units": None,
            "duplicate_identifier_groups": None,
            "extra_rows_for_duplicate_identifiers": None,
            "conflicting_assignment_groups": None,
            "conflicting_stratum_groups": None,
            "conflicting_observed_outcome_groups": None,
            "exact_duplicate_rows": None,
            "severity": "info",
            "interpretation": (
                "Participant-unit integrity was not checked because no "
                "participant_id column was supplied."
            ),
            "recommendation": (
                "Include the identifier for the experiment's randomized unit "
                "when policy permits. Do not use a session or event identifier "
                "unless that is the actual randomization unit."
            ),
            "privacy_note": "Identifier values are never returned by this audit.",
        }

    ids = data[participant_id_column].astype("string").str.strip()
    if ids.isna().any() or ids.eq("").any():
        raise ValueError(f"{participant_id_column} must contain nonblank identifiers.")

    assignment_column = (
        "assigned_arm" if "assigned_arm" in data.columns else "assigned_treatment"
    )
    grouped = data.assign(_audit_participant_id=ids).groupby(
        "_audit_participant_id", sort=False, dropna=False
    )
    group_sizes = grouped.size()
    duplicate_sizes = group_sizes[group_sizes > 1]
    duplicate_groups = int(len(duplicate_sizes))
    extra_rows = int((duplicate_sizes - 1).sum()) if duplicate_groups else 0
    conflicting_assignments = int(
        (grouped[assignment_column].nunique(dropna=False) > 1).sum()
    )
    conflicting_outcomes = int(
        (grouped["converted"].nunique(dropna=True) > 1).sum()
    )
    conflicting_strata = (
        int((grouped["stratum"].nunique(dropna=False) > 1).sum())
        if "stratum" in data.columns else None
    )
    exact_duplicate_rows = int(data.duplicated(keep="first").sum())

    if conflicting_assignments:
        status, severity = "detected", "high"
        interpretation = (
            "At least one randomized-unit identifier appears under multiple "
            "assigned arms. This may indicate assignment instability, a join "
            "problem, or an identifier that is not the true randomization unit."
        )
        recommendation = (
            "Reconcile the assignment source and randomization unit before "
            "interpreting treatment effects. Do not automatically keep the "
            "first or last record."
        )
    elif duplicate_groups:
        status, severity = "detected", "moderate"
        interpretation = (
            "Repeated randomized-unit identifiers were found. The upload may "
            "contain multiple records per unit; row-level inference can then "
            "overstate the effective sample size."
        )
        recommendation = (
            "Determine whether repeated rows are legitimate repeated measures "
            "or duplicate/joined records. Use a unit-level or dependence-aware "
            "analysis that matches the experiment design before relying on "
            "row-level standard errors."
        )
    else:
        status, severity = "not_detected", "info"
        interpretation = (
            "No repeated participant identifiers were detected in the "
            "supplied identifier column."
        )
        recommendation = (
            "Confirm that participant_id represents the true randomized unit; "
            "a clean identifier check cannot detect missing participants or "
            "incorrect identifiers upstream."
        )

    return {
        "status": status,
        "identifier_column": participant_id_column,
        "unique_units": int(group_sizes.size),
        "duplicate_identifier_groups": duplicate_groups,
        "extra_rows_for_duplicate_identifiers": extra_rows,
        "conflicting_assignment_groups": conflicting_assignments,
        "conflicting_stratum_groups": conflicting_strata,
        "conflicting_observed_outcome_groups": conflicting_outcomes,
        "exact_duplicate_rows": exact_duplicate_rows,
        "severity": severity,
        "interpretation": interpretation,
        "recommendation": recommendation,
        "privacy_note": "Identifier values are never returned by this audit.",
    }


def build_independent_second_opinion(
    report: dict[str, Any],
    allocation_design: str,
) -> dict[str, Any]:
    """Compare crude and design-standardized effects where both are available.

    The comparison is descriptive, not a formal test that one estimator is
    universally superior. Under stratification, the two numbers can reflect
    different weighting of the strata.
    """
    if allocation_design not in {"stratified_independent", "blocked_fixed_size"}:
        return {
            "status": "not_applicable",
            "comparisons": [],
            "interpretation": (
                "A pooled-versus-design-standardized comparison is only "
                "available for the supported stratified and blocked analyses."
            ),
        }

    comparisons: list[dict[str, Any]] = []
    inference = report.get("inference")
    if inference is not None:
        if inference.get("design_inference_status") != "estimated":
            return {
                "status": "not_estimable",
                "comparisons": [],
                "interpretation": (
                    "The design-aware estimate was not estimable. A pooled "
                    "fallback is retained for context and is not presented as "
                    "a design-adjusted second opinion."
                ),
            }
        crude = float(inference["treatment_crude_rate"] - inference["control_crude_rate"])
        adjusted = float(inference["observed_effect"])
        comparisons.append({
            "contrast": "Treatment vs control",
            "crude_effect": crude,
            "design_standardized_effect": adjusted,
            "standardized_minus_crude": adjusted - crude,
            "direction_reversal": bool(crude * adjusted < 0),
        })
    else:
        analysis = report.get("multi_arm_analysis") or {}
        if analysis.get("design_inference_status") != "estimated":
            return {
                "status": "not_estimable",
                "comparisons": [],
                "interpretation": (
                    "The design-aware multi-arm estimate was not estimable. "
                    "Pooled fallback contrasts are not presented as a "
                    "design-adjusted second opinion."
                ),
            }
        arms = {item["arm"]: item for item in analysis.get("arms", [])}
        control_arm = analysis.get("control_arm")
        control = arms.get(control_arm)
        if control is None or control.get("standardized_conversion_rate") is None:
            return {
                "status": "not_estimable",
                "comparisons": [],
                "interpretation": "The required standardized arm rates are unavailable.",
            }
        for arm, values in arms.items():
            if arm == control_arm:
                continue
            crude = float(values["conversion_rate"] - control["conversion_rate"])
            adjusted = float(
                values["standardized_conversion_rate"]
                - control["standardized_conversion_rate"]
            )
            comparisons.append({
                "contrast": f"{arm} vs {control_arm}",
                "crude_effect": crude,
                "design_standardized_effect": adjusted,
                "standardized_minus_crude": adjusted - crude,
                "direction_reversal": bool(crude * adjusted < 0),
            })

    reversals = sum(item["direction_reversal"] for item in comparisons)
    return {
        "status": "available",
        "effect_scale": "absolute risk difference",
        "comparisons": comparisons,
        "direction_reversal_count": reversals,
        "interpretation": (
            "Crude arm-rate differences are shown beside effects standardized "
            "to the assigned-population stratum distribution. These summaries "
            "can differ because they weight strata differently. This is a "
            "diagnostic comparison, not a formal hypothesis test or proof that "
            "one estimate is always preferable. The pre-specified estimand and "
            "randomization protocol determine the primary analysis."
        ),
    }


def build_reproducibility_manifest(
    raw_file_bytes: bytes,
    file_name: str,
    data: pd.DataFrame,
    schema_mode: str,
    analysis_configuration: dict[str, Any],
    application_version: str = "0.4.0",
) -> dict[str, Any]:
    """Create a deterministic, privacy-preserving manifest for an analysis run."""
    dataset_sha256 = hashlib.sha256(raw_file_bytes).hexdigest()
    manifest: dict[str, Any] = {
        "manifest_version": "1.0",
        "file_name": file_name,
        "dataset_sha256": dataset_sha256,
        "hash_algorithm": "SHA-256 over the exact uploaded file bytes",
        "row_count": int(len(data)),
        "columns": [str(column) for column in data.columns],
        "schema_mode": schema_mode,
        "analysis_configuration": analysis_configuration,
        "software": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "scipy": scipy.__version__,
            "statsmodels": statsmodels.__version__,
            "application": application_version,
        },
        "storage": (
            "The application does not persist uploaded CSV contents. Retain "
            "the original file separately; its SHA-256 hash verifies byte-level "
            "identity when reproducing this run."
        ),
    }
    canonical = json.dumps(
        manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False, default=str,
    )
    manifest["manifest_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return manifest
