import pandas as pd

from src.auditing.audit import audit_experiment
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
