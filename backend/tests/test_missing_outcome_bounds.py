import pandas as pd
import pytest

from src.statistics.validate_experiment import validate_experiment


def test_bounds_use_all_randomized_participants_and_are_not_ci():
    data = pd.DataFrame({
        "assigned_treatment": [0] * 10 + [1] * 10,
        "converted": [1, 1, 1, 1, 0, 0, 0, 0, None, None]
        + [1, 1, 1, 1, 1, 0, 0, 0, None, None],
    })

    result = validate_experiment(data)
    inference = result

    assert inference["control_assigned_n"] == 10
    assert inference["treatment_assigned_n"] == 10
    assert inference["control_n"] == 8
    assert inference["treatment_n"] == 8
    assert inference["estimate_type"] == "complete_case_by_assignment"
    assert inference["complete_case_effect"] == pytest.approx(0.125)
    assert inference["missing_outcome_bounds"]["lower"] == pytest.approx(-0.1)
    assert inference["missing_outcome_bounds"]["upper"] == pytest.approx(0.3)
    assert "not confidence intervals" in inference["missing_outcome_bounds"]["interpretation"]
    assert inference["ci_low"] < inference["ci_high"]


def test_bounds_collapse_to_observed_effect_when_no_outcomes_missing():
    data = pd.DataFrame({
        "assigned_treatment": [0] * 10 + [1] * 10,
        "converted": [1] * 2 + [0] * 8 + [1] * 4 + [0] * 6,
    })

    result = validate_experiment(data)
    bounds = result["missing_outcome_bounds"]

    assert bounds["lower"] == pytest.approx(result["complete_case_effect"])
    assert bounds["upper"] == pytest.approx(result["complete_case_effect"])


def test_bounds_handle_missing_outcomes_in_treatment_only():
    data = pd.DataFrame({
        "assigned_treatment": [0] * 10 + [1] * 10,
        "converted": [1] * 2 + [0] * 8 + [1] * 3 + [0] * 4 + [None] * 3,
    })

    result = validate_experiment(data)
    bounds = result["missing_outcome_bounds"]

    assert bounds["lower"] <= result["complete_case_effect"]
    assert bounds["upper"] >= result["complete_case_effect"]
    assert result["treatment_missing_n"] == 3
    assert result["control_missing_n"] == 0


def test_bounds_handle_missing_outcomes_in_control_only():
    data = pd.DataFrame({
        "assigned_treatment": [0] * 10 + [1] * 10,
        "converted": [1] * 2 + [0] * 5 + [None] * 3 + [1] * 4 + [0] * 6,
    })

    result = validate_experiment(data)
    bounds = result["missing_outcome_bounds"]

    assert bounds["lower"] <= result["complete_case_effect"]
    assert bounds["upper"] >= result["complete_case_effect"]
    assert result["control_missing_n"] == 3
    assert result["treatment_missing_n"] == 0
