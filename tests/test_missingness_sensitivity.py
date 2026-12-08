
import numpy as np
import pandas as pd
import pytest

from src.statistics.missingness_sensitivity import (
    build_sensitivity_grid,
    find_treatment_tipping_point,
    run_mnar_sensitivity,
)


def make_data():
    return pd.DataFrame({
        "assigned_treatment": [0] * 100 + [1] * 100,
        "converted": (
            [1] * 8 + [0] * 72 + [None] * 20
            + [1] * 12 + [0] * 68 + [None] * 20
        ),
    })


def test_sensitivity_adjusts_both_arms_correctly():
    result = run_mnar_sensitivity(
        make_data(),
        control_missing_conversion_rate=0.25,
        treatment_missing_conversion_rate=0.50,
    )

    assert result["control"]["sensitivity_adjusted_conversion_rate"] == pytest.approx(0.13)
    assert result["treatment"]["sensitivity_adjusted_conversion_rate"] == pytest.approx(0.22)
    assert result["risk_difference"] == pytest.approx(0.09)


def test_tipping_point_is_calculated_correctly():
    result = find_treatment_tipping_point(
        make_data(),
        control_missing_conversion_rate=0.25,
    )

    assert result["status"] == "tipping_point_exists"
    assert result["treatment_missing_conversion_rate_at_zero_effect"] == pytest.approx(0.05)


def test_tipping_point_produces_zero_effect():
    data = make_data()

    result = find_treatment_tipping_point(
        data,
        control_missing_conversion_rate=0.25,
    )

    tipping_rate = result["treatment_missing_conversion_rate_at_zero_effect"]

    sensitivity = run_mnar_sensitivity(
        data,
        control_missing_conversion_rate=0.25,
        treatment_missing_conversion_rate=tipping_rate,
    )

    assert sensitivity["risk_difference"] == pytest.approx(0.0)


def test_no_tipping_point_when_effect_always_positive():
    result = find_treatment_tipping_point(
        make_data(),
        control_missing_conversion_rate=0.0,
    )

    assert result["status"] == "no_tipping_point_effect_always_positive"
    assert result["treatment_missing_conversion_rate_at_zero_effect"] is None
    assert result["minimum_possible_effect"] > 0


def test_no_tipping_point_when_effect_always_negative():
    data = pd.DataFrame({
        "assigned_treatment": [0] * 100 + [1] * 100,
        "converted": (
            [1] * 60 + [0] * 20 + [None] * 20
            + [1] * 4 + [0] * 76 + [None] * 20
        ),
    })

    result = find_treatment_tipping_point(
        data,
        control_missing_conversion_rate=0.0,
    )

    assert result["status"] == "no_tipping_point_effect_always_negative"
    assert result["treatment_missing_conversion_rate_at_zero_effect"] is None
    assert result["maximum_possible_effect"] < 0


def test_sensitivity_grid_contains_all_combinations():
    result = build_sensitivity_grid(
        make_data(),
        missing_conversion_rates=[0.0, 0.5, 1.0],
    )

    assert result["scenario_count"] == 9
    assert len(result["scenarios"]) == 9
    assert len(result["tipping_points"]) == 3


def test_grid_rejects_duplicate_rates():
    with pytest.raises(ValueError):
        build_sensitivity_grid(
            make_data(),
            missing_conversion_rates=[0.0, 0.5, 0.5],
        )


@pytest.mark.parametrize("rate", [-0.1, 1.1, np.nan, np.inf])
def test_invalid_assumptions_are_rejected(rate):
    with pytest.raises(ValueError):
        run_mnar_sensitivity(
            make_data(),
            control_missing_conversion_rate=rate,
            treatment_missing_conversion_rate=0.5,
        )


def test_missing_treatment_outcomes_are_required_for_tipping_point():
    data = pd.DataFrame({
        "assigned_treatment": [0] * 4 + [1] * 4,
        "converted": [0, 1, None, 0, 1, 0, 1, 0],
    })

    result = find_treatment_tipping_point(
        data,
        control_missing_conversion_rate=0.5,
    )

    assert result["status"] == "no_treatment_missing_outcomes"
    assert result["treatment_missing_conversion_rate_at_zero_effect"] is None
def test_real_10000_user_audit_cannot_reverse_effect():
    data = pd.DataFrame({
        "assigned_treatment": [0] * 5000 + [1] * 5000,
        "converted": (
            [1] * 400 + [0] * 4550 + [None] * 50
            + [1] * 540 + [0] * 3960 + [None] * 500
        ),
    })

    result = find_treatment_tipping_point(
        data,
        control_missing_conversion_rate=1.0,
    )

    assert result["status"] == "no_tipping_point_effect_always_positive"
    assert result["treatment_missing_conversion_rate_at_zero_effect"] is None
    assert result["minimum_possible_effect"] == pytest.approx(0.018)