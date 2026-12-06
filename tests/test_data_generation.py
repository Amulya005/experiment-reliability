import pytest

from src.data.generate_experiments import generate_experiment


def test_generator_shape_and_columns():
    data, metadata = generate_experiment(n_users=800, seed=8)
    assert len(data) == 800
    assert {"user_id", "assigned_treatment", "exposed_treatment", "converted"}.issubset(data.columns)
    assert metadata["true_ate"] == 0.02


def test_generator_reproducible():
    first, _ = generate_experiment(n_users=500, seed=101)
    second, _ = generate_experiment(n_users=500, seed=101)
    assert first.equals(second)


@pytest.mark.parametrize("kwargs", [
    {"n_users": 1},
    {"baseline_conversion_rate": 1.2},
    {"allocation_ratio": 0},
    {"treatment_effect": 1.0},
])
def test_generator_rejects_invalid_inputs(kwargs):
    with pytest.raises(ValueError):
        generate_experiment(**kwargs)
