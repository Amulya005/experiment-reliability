from __future__ import annotations

import pandas as pd
import pytest

from src.auditing.independent_audit import (
    build_independent_second_opinion,
    build_participant_unit_audit,
    build_reproducibility_manifest,
)


def test_participant_unit_audit_does_not_expose_identifiers_and_flags_conflicts():
    frame = pd.DataFrame({
        "participant_id": ["p-1", "p-1", "p-2", "p-3"],
        "assigned_treatment": [0, 1, 0, 1],
        "converted": [0, 1, 0, 0],
        "stratum": ["East", "West", "East", "West"],
    })
    result = build_participant_unit_audit(frame)
    assert result["status"] == "detected"
    assert result["unique_units"] == 3
    assert result["duplicate_identifier_groups"] == 1
    assert result["extra_rows_for_duplicate_identifiers"] == 1
    assert result["conflicting_assignment_groups"] == 1
    assert result["conflicting_stratum_groups"] == 1
    assert result["conflicting_observed_outcome_groups"] == 1
    assert "p-1" not in str(result)


def test_participant_unit_audit_is_explicitly_not_run_without_identifier():
    frame = pd.DataFrame({
        "assigned_treatment": [0, 1],
        "converted": [0, 1],
    })
    result = build_participant_unit_audit(frame)
    assert result["status"] == "not_run"
    assert result["duplicate_identifier_groups"] is None


def test_reproducibility_manifest_is_deterministic_and_binds_file_bytes():
    raw = b"assigned_treatment,converted\n0,0\n1,1\n"
    frame = pd.read_csv(pd.io.common.BytesIO(raw))
    config = {"alpha": 0.05, "allocation_design": "independent"}
    first = build_reproducibility_manifest(raw, "sample.csv", frame, "binary", config)
    second = build_reproducibility_manifest(raw, "sample.csv", frame, "binary", config)
    assert first == second
    assert first["dataset_sha256"]
    assert first["manifest_sha256"]
    changed = build_reproducibility_manifest(raw + b"\n", "sample.csv", frame, "binary", config)
    assert changed["dataset_sha256"] != first["dataset_sha256"]


def test_second_opinion_compares_crude_and_standardized_effects():
    report = {
        "inference": {
            "design_inference_status": "estimated",
            "control_crude_rate": 0.10,
            "treatment_crude_rate": 0.12,
            "observed_effect": 0.05,
        }
    }
    result = build_independent_second_opinion(report, "stratified_independent")
    assert result["status"] == "available"
    assert result["comparisons"][0]["crude_effect"] == pytest.approx(0.02)
    assert result["comparisons"][0]["design_standardized_effect"] == pytest.approx(0.05)
    assert result["comparisons"][0]["standardized_minus_crude"] == pytest.approx(0.03)
