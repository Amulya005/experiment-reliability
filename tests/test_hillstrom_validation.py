import numpy as np
import pandas as pd
import pytest

from src.evaluation.hillstrom_validation import (
    make_binary_contrast,
    manual_pooled_z_test,
    profile_source_data,
    run_mnar_stress_test,
)
from src.statistics.validate_experiment import validate_experiment


def small_hillstrom_frame():
    rows = []
    for segment, n, conversions in (
        ("No E-Mail", 1000, 60),
        ("Mens E-Mail", 1000, 90),
        ("Womens E-Mail", 1000, 75),
    ):
        for i in range(n):
            converted = int(i < conversions)
            rows.append({
                "recency": 2 + (i % 10),
                "history_segment": "2) $100 - $200",
                "history": 150.0 + (i % 7),
                "mens": int(i % 2 == 0),
                "womens": int(i % 3 == 0),
                "zip_code": "Suburban",
                "newbie": int(i % 4 == 0),
                "channel": "Web",
                "segment": segment,
                "visit": int(converted or i % 4 == 0),
                "conversion": converted,
                "spend": 25.0 if converted else 0.0,
            })
    return pd.DataFrame(rows)


def test_profile_reports_duplicates_and_zero_inflated_spend_without_mutating_rows():
    data = small_hillstrom_frame()
    duplicated = pd.concat([data, data.iloc[[0]]], ignore_index=True)
    baseline_duplicate_count = int(data.duplicated().sum())
    profile = profile_source_data(duplicated)
    assert profile["rows"] == len(data) + 1
    assert profile["exact_duplicate_rows"] == baseline_duplicate_count + 1
    assert profile["total_missing_cells"] == 0
    assert profile["spend"]["zero_count"] > 0
    assert len(duplicated) == len(data) + 1


def test_two_arm_mapping_excludes_other_campaign_and_manual_baseline_matches_core():
    data = small_hillstrom_frame()
    selected, frame = make_binary_contrast(data, "Mens E-Mail")
    assert len(selected) == 2000
    assert set(frame["assigned_treatment"].unique()) == {0, 1}
    assert int(frame["assigned_treatment"].sum()) == 1000
    core = validate_experiment(frame)
    baseline = manual_pooled_z_test(frame)
    assert baseline["risk_difference"] == pytest.approx(core["observed_effect"])
    assert baseline["p_value"] == pytest.approx(core["p_value"], abs=1e-10)


def test_missingness_stress_is_outcome_dependent_and_recovers_known_truth():
    data = small_hillstrom_frame()
    _, frame = make_binary_contrast(data, "Mens E-Mail")
    first = run_mnar_stress_test(frame, seed=123)
    second = run_mnar_stress_test(frame, seed=123)
    assert first == second
    assert first["missingness_is_outcome_dependent"] is True
    assert first["missing_outcomes_total"] > 0
    assert first["absolute_recovery_error"] < 1e-12
    assert first["sensitivity_grid_scenario_count"] == 121
    assert first["status"] == "passed"


def test_mnar_stress_rejects_mcar_probabilities():
    _, frame = make_binary_contrast(small_hillstrom_frame(), "Mens E-Mail")
    with pytest.raises(ValueError, match="depend on the unobserved outcome"):
        run_mnar_stress_test(
            frame,
            seed=1,
            missing_if_converted=0.10,
            missing_if_not_converted=0.10,
        )
