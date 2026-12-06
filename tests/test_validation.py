
import numpy as np
import pandas as pd
import pytest

from src.statistics.validate_experiment import validate_experiment


def sample_data():
    return pd.DataFrame({
        "assigned_treatment": [0] * 100 + [1] * 100,
        "converted": [0] * 90 + [1] * 10 + [0] * 85 + [1] * 15,
    })


def test_validation_returns_effect_and_ci():
    result = validate_experiment(sample_data())

    assert result["observed_effect"] == pytest.approx(0.05)
    assert result["ci_low"] < result["ci_high"]
    assert result["confidence_interval"] == (
        result["ci_low"],
        result["ci_high"],
    )


def test_validation_uses_assignment_not_exposure():
    data = sample_data()
    data["exposed_treatment"] = 1 - data["assigned_treatment"]

    result = validate_experiment(data)

    assert result["observed_effect"] == pytest.approx(0.05)


def test_validation_reports_missing_outcomes():
    data = sample_data()
    data.loc[100:109, "converted"] = np.nan

    result = validate_experiment(data)

    assert result["treatment_missing_n"] == 10
    assert result["missing_outcome_n"] == 10


def test_validation_rejects_bad_input():
    with pytest.raises(ValueError):
        validate_experiment(
            pd.DataFrame({
                "assigned_treatment": [0, 1],
                "converted": [0, 2],
            })
        )

    with pytest.raises(ValueError):
        validate_experiment(sample_data(), alpha=1)


def test_validation_handles_zero_conversions():
    data = pd.DataFrame({
        "assigned_treatment": [0] * 100 + [1] * 100,
        "converted": [0] * 200,
    })

    result = validate_experiment(data)

    assert result["observed_effect"] == 0.0
    assert result["p_value"] == pytest.approx(1.0)
    assert np.isfinite(result["p_value"])


def test_validation_handles_all_conversions():
    data = pd.DataFrame({
        "assigned_treatment": [0] * 100 + [1] * 100,
        "converted": [1] * 200,
    })

    result = validate_experiment(data)

    assert result["observed_effect"] == 0.0
    assert result["p_value"] == pytest.approx(1.0)
    assert np.isfinite(result["p_value"])


def test_degenerate_cases_use_fisher_exact():
    data = pd.DataFrame({
        "assigned_treatment": [0] * 100 + [1] * 100,
        "converted": [0] * 200,
    })

    result = validate_experiment(data)

    assert result["test_method"] == "fisher_exact_sparse"
    assert result["z_statistic"] is None
    assert np.isfinite(result["p_value"])


def test_validation_rejects_all_missing_outcomes_in_one_arm():
    data = pd.DataFrame({
        "assigned_treatment": [0] * 5 + [1] * 5,
        "converted": [0, 1, 0, 1, 0] + [np.nan] * 5,
    })

    with pytest.raises(
        ValueError,
        match="Each arm must contain at least one observed outcome",
    ):
        validate_experiment(data)


def test_validation_reports_missingness_in_both_arms():
    data = sample_data()
    data.loc[0:4, "converted"] = np.nan
    data.loc[100:109, "converted"] = np.nan

    result = validate_experiment(data)

    assert result["control_missing_n"] == 5
    assert result["treatment_missing_n"] == 10
    assert result["missing_outcome_n"] == 15


def test_validation_handles_one_observed_outcome_per_arm():
    data = pd.DataFrame({
        "assigned_treatment": [0, 0, 1, 1],
        "converted": [0, np.nan, 1, np.nan],
    })

    result = validate_experiment(data)

    assert result["control_n"] == 1
    assert result["treatment_n"] == 1
    assert result["observed_effect"] == 1.0
    assert result["control_missing_n"] == 1
    assert result["treatment_missing_n"] == 1

def test_validation_handles_zero_vs_some_conversions():
    data = pd.DataFrame({
        "assigned_treatment": [0] * 100 + [1] * 100,
        "converted": [0] * 100 + [0] * 98 + [1] * 2,
    })

    result = validate_experiment(data)

    assert result["observed_effect"] == pytest.approx(0.02)
    assert np.isfinite(result["p_value"])
    assert 0 <= result["p_value"] <= 1


def test_validation_handles_all_vs_partial_conversions():
    data = pd.DataFrame({
        "assigned_treatment": [0] * 100 + [1] * 100,
        "converted": [1] * 100 + [1] * 98 + [0] * 2,
    })

    result = validate_experiment(data)

    assert result["observed_effect"] == pytest.approx(-0.02)
    assert np.isfinite(result["p_value"])
    assert 0 <= result["p_value"] <= 1


def test_validation_handles_small_sample():
    data = pd.DataFrame({
        "assigned_treatment": [0] * 20 + [1] * 20,
        "converted": [0] * 19 + [1] + [0] * 12 + [1] * 8,
    })

    result = validate_experiment(data)

    assert result["control_n"] == 20
    assert result["treatment_n"] == 20
    assert result["observed_effect"] == pytest.approx(0.35)
    assert np.isfinite(result["p_value"])
    assert 0 <= result["p_value"] <= 1
def test_sparse_non_degenerate_table_uses_fisher_exact():
    data = pd.DataFrame({
        "assigned_treatment": [0] * 100 + [1] * 100,
        "converted": [0] * 99 + [1] + [0] * 98 + [1] * 2,
    })

    result = validate_experiment(data)

    assert result["test_method"] == "fisher_exact_sparse"
    assert result["sparse_table"] is True
    assert result["z_statistic"] is None
    assert np.isfinite(result["p_value"])


def test_expected_cell_counts_exactly_five_use_z_test():
    data = pd.DataFrame({
        "assigned_treatment": [0] * 100 + [1] * 100,
        "converted": [0] * 95 + [1] * 5 + [0] * 95 + [1] * 5,
    })

    result = validate_experiment(data)

    assert result["test_method"] == "two_proportion_z"
    assert result["sparse_table"] is False
    assert result["expected_cell_counts"][0][0] == pytest.approx(5.0)
    assert result["expected_cell_counts"][1][0] == pytest.approx(5.0)
    assert result["z_statistic"] == pytest.approx(0.0)


def test_ordinary_table_uses_two_proportion_z_test():
    result = validate_experiment(sample_data())

    assert result["test_method"] == "two_proportion_z"
    assert result["sparse_table"] is False
    assert result["z_statistic"] is not None
    assert np.isfinite(result["p_value"])


def test_expected_cell_counts_are_returned():
    result = validate_experiment(sample_data())

    expected = result["expected_cell_counts"]

    assert len(expected) == 2
    assert len(expected[0]) == 2
    assert len(expected[1]) == 2
    assert all(value >= 5 for row in expected for value in row)
@pytest.mark.parametrize(
    "alpha",
    [float("nan"), float("inf"), float("-inf")],
)
def test_validate_experiment_rejects_non_finite_alpha(alpha):
    with pytest.raises(ValueError, match="alpha must be finite"):
        validate_experiment(sample_data(), alpha=alpha)