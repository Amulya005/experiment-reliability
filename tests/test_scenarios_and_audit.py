import pandas as pd
import pytest

from src.auditing.audit import audit_experiment
from src.auditing.diagnostics import run_diagnostics
from src.experiments.scenarios import generate_scenario

def test_clean_scenario_has_no_injected_faults():
    data, meta = generate_scenario("clean", n_users=3000, seed=11)
    assert meta["injected_fault"] is False
    assert data["assigned_treatment"].equals(data["exposed_treatment"])
    assert data["converted"].notna().all()


def test_srm_is_flagged():
    data, meta = generate_scenario("srm", n_users=5000, seed=12)
    audit = audit_experiment(data, expected_allocation_ratio=meta["expected_allocation_ratio"])
    assert "srm" in meta["injected_faults"]
    assert next(x for x in audit["findings"] if x["id"] == "SRM")["detected"]


def test_exposure_leakage_is_flagged_and_itt_effect_ground_truth_is_attenuated():
    q = 0.10
    data, meta = generate_scenario("exposure_leakage", n_users=5000, exposure_mismatch_rate=q, seed=13)
    audit = audit_experiment(data)
    assert meta["true_ate"] == 0.02 * (1 - 2 * q)
    assert next(x for x in audit["findings"] if x["id"] == "ASSIGNMENT_EXPOSURE_MISMATCH")["detected"]


def test_differential_missingness_is_flagged():
    data, _ = generate_scenario("differential_missingness", n_users=5000, seed=14)
    audit = audit_experiment(data)
    assert data["converted"].isna().any()
    assert next(x for x in audit["findings"] if x["id"] == "DIFFERENTIAL_MISSING_OUTCOMES")["detected"]


def test_compound_scenario_has_all_faults():
    _, meta = generate_scenario("compound", n_users=5000, seed=15)
    assert set(meta["injected_faults"]) == {"srm", "exposure_leakage", "differential_missingness"}
def test_clean_experiment_has_no_detected_findings():
    data, _ = generate_scenario("clean", n_users=3000, seed=11)

    # Match the observed allocation ratio to avoid a random SRM alert.
    expected_ratio = data["assigned_treatment"].mean()

    audit = audit_experiment(
        data,
        expected_allocation_ratio=expected_ratio,
    )

    assert audit["detected_finding_count"] == 0
    assert audit["overall_status"] == "no_major_issues_detected"


def test_missing_exposure_column_is_reported_as_not_run():
    data = pd.DataFrame({
        "assigned_treatment": [0, 0, 1, 1],
        "converted": [0, 1, 0, 1],
    })

    findings = run_diagnostics(data)

    exposure_finding = next(
        x for x in findings
        if x["id"] == "ASSIGNMENT_EXPOSURE_MISMATCH"
    )

    assert exposure_finding["detected"] is False
    assert "was not run" in exposure_finding["evidence"]


def test_equal_missingness_rates_are_not_flagged():
    data = pd.DataFrame({
        "assigned_treatment": [0] * 100 + [1] * 100,
        "converted": (
            [None] * 10 + [0] * 90
            + [None] * 10 + [0] * 90
        ),
    })

    findings = run_diagnostics(data)

    missingness_finding = next(
        x for x in findings
        if x["id"] == "DIFFERENTIAL_MISSING_OUTCOMES"
    )

    assert missingness_finding["detected"] is False
    assert "0.0000%" in missingness_finding["evidence"]


@pytest.mark.parametrize(
    "column, values",
    [
        ("assigned_treatment", [0, 2, 1, 1]),
        ("assigned_treatment", [0, None, 1, 1]),
        ("converted", [0, 1, 2, 1]),
        ("exposed_treatment", [0, 1, None, 1]),
    ],
)
def test_diagnostics_reject_invalid_binary_values(column, values):
    data = pd.DataFrame({
        "assigned_treatment": [0, 0, 1, 1],
        "converted": [0, 1, 0, 1],
    })
    data[column] = values

    with pytest.raises(ValueError):
        run_diagnostics(data)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"expected_allocation_ratio": 0},
        {"expected_allocation_ratio": 1},
        {"alpha": 0},
        {"alpha": 1},
        {"exposure_mismatch_threshold": -0.1},
        {"exposure_mismatch_threshold": 1.1},
        {"missingness_difference_threshold": -0.1},
        {"missingness_difference_threshold": 1.1},
    ],
)
def test_diagnostics_reject_invalid_configuration(kwargs):
    data = pd.DataFrame({
        "assigned_treatment": [0, 0, 1, 1],
        "converted": [0, 1, 0, 1],
    })

    with pytest.raises(ValueError):
        run_diagnostics(data, **kwargs)

def test_audit_reports_incomplete_when_exposure_data_is_missing():
    data = pd.DataFrame({
        "assigned_treatment": [0] * 100 + [1] * 100,
        "converted": [0] * 90 + [1] * 10 + [0] * 85 + [1] * 15,
    })

    audit = audit_experiment(
        data,
        expected_allocation_ratio=0.50,
    )

    exposure_finding = next(
        item for item in audit["findings"]
        if item["id"] == "ASSIGNMENT_EXPOSURE_MISMATCH"
    )

    assert exposure_finding["status"] == "not_run"
    assert exposure_finding["detected"] is False
    assert audit["not_run_finding_count"] == 1
    assert audit["overall_status"] == "incomplete_checks"


def test_audit_reports_no_major_issues_when_all_checks_run():
    data = pd.DataFrame({
        "assigned_treatment": [0] * 100 + [1] * 100,
        "exposed_treatment": [0] * 100 + [1] * 100,
        "converted": [0] * 90 + [1] * 10 + [0] * 85 + [1] * 15,
    })

    audit = audit_experiment(
        data,
        expected_allocation_ratio=0.50,
    )

    assert audit["not_run_finding_count"] == 0
    assert audit["overall_status"] == "no_major_issues_detected"
