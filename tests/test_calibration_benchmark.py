import numpy as np
import pandas as pd
import pytest

from src.evaluation.calibration_benchmark import _holm_adjust_columns, _vectorized_contrast, _vectorized_omnibus, run_calibration_benchmark, write_benchmark_outputs
from src.statistics.multi_arm import run_multi_arm_inference
from src.statistics.validate_experiment import validate_experiment
from statsmodels.stats.multitest import multipletests


def test_calibration_benchmark_is_reproducible_and_reports_core_metrics(tmp_path):
    first = run_calibration_benchmark(repetitions=5, sample_sizes=(120,), baselines=(0.10,), seed=71)
    second = run_calibration_benchmark(repetitions=5, sample_sizes=(120,), baselines=(0.10,), seed=71)
    pd.testing.assert_frame_equal(first[0], second[0])
    pd.testing.assert_frame_equal(first[1], second[1])
    assert first[2] == second[2]
    assert first[2]["scenario_count"] == 18
    assert {"two_arm", "three_arm"}.issubset(set(first[0]["design"]))
    assert {"holm_adjusted_p_value", "ci_covers_truth", "correct_direction_rejection", "test_method", "control_conversions", "treatment_conversions", "scenario_seed"}.issubset(first[0].columns)
    contrast_rows = first[1][first[1]["contrast"] != "__FAMILY__"]
    assert {"type_i_error_rate", "directional_power"}.issubset(set(contrast_rows["metric"]))
    assert (contrast_rows["true_effect"] < 0).any()
    assert (contrast_rows["true_effect"] > 0).any()
    assert contrast_rows["ci_coverage"].between(0, 1).all()
    family_rows = first[1][first[1]["contrast"] == "__FAMILY__"]
    assert "familywise_type_i_error_rate" in set(family_rows["metric"])
    paths = write_benchmark_outputs(*first, tmp_path)
    assert set(paths) == {"raw", "summary", "metadata", "report"}
    assert all(path.exists() for path in paths.values())
    assert "Interpretation boundary" in paths["report"].read_text(encoding="utf-8")


def _binary_frame(control_n: int, control_x: int, treatment_n: int, treatment_x: int) -> pd.DataFrame:
    rows = (
        [{"assigned_treatment": 0, "converted": 1}] * control_x
        + [{"assigned_treatment": 0, "converted": 0}] * (control_n - control_x)
        + [{"assigned_treatment": 1, "converted": 1}] * treatment_x
        + [{"assigned_treatment": 1, "converted": 0}] * (treatment_n - treatment_x)
    )
    return pd.DataFrame(rows)


def test_vectorized_calibration_contrast_matches_production_inference():
    control_n, control_x = 700, 50
    treatment_n, treatment_x = 650, 60
    vectorized = _vectorized_contrast(
        pd.Series([treatment_x]).to_numpy(), treatment_n,
        pd.Series([control_x]).to_numpy(), control_n,
    )
    binary = validate_experiment(_binary_frame(control_n, control_x, treatment_n, treatment_x))
    assert vectorized["risk_difference"][0] == pytest.approx(binary["observed_effect"])
    assert vectorized["p_value"][0] == pytest.approx(binary["p_value"])
    assert vectorized["ci_low"][0] == pytest.approx(binary["ci_low"])
    assert vectorized["ci_high"][0] == pytest.approx(binary["ci_high"])
    assert vectorized["test_method"][0] == binary["test_method"]
    vectorized_99 = _vectorized_contrast(
        pd.Series([treatment_x]).to_numpy(), treatment_n,
        pd.Series([control_x]).to_numpy(), control_n, alpha=0.01,
    )
    binary_99 = validate_experiment(_binary_frame(control_n, control_x, treatment_n, treatment_x), alpha=0.01)
    assert vectorized_99["ci_low"][0] == pytest.approx(binary_99["ci_low"])
    assert vectorized_99["ci_high"][0] == pytest.approx(binary_99["ci_high"])

    sparse_vectorized = _vectorized_contrast(
        pd.Series([3]).to_numpy(), 300,
        pd.Series([5]).to_numpy(), 300,
    )
    sparse_binary = validate_experiment(_binary_frame(300, 5, 300, 3))
    assert sparse_vectorized["test_method"][0] == "fisher_exact_sparse"
    assert sparse_vectorized["p_value"][0] == pytest.approx(sparse_binary["p_value"])
    assert sparse_vectorized["ci_low"][0] == pytest.approx(sparse_binary["ci_low"])
    assert sparse_vectorized["ci_high"][0] == pytest.approx(sparse_binary["ci_high"])

    multi_rows = []
    for arm, n, conversions in (("Control", 700, 50), ("Treatment_A", 650, 60), ("Treatment_B", 620, 70)):
        multi_rows.extend([{"assigned_arm": arm, "converted": 1}] * conversions)
        multi_rows.extend([{"assigned_arm": arm, "converted": 0}] * (n - conversions))
    multi = run_multi_arm_inference(pd.DataFrame(multi_rows), control_arm="Control")
    actual = next(item for item in multi["planned_control_comparisons"] if item["arm_a"] == "Treatment_A")
    assert vectorized["risk_difference"][0] == pytest.approx(actual["risk_difference"])
    assert vectorized["p_value"][0] == pytest.approx(actual["p_value"])
    assert vectorized["ci_low"][0] == pytest.approx(actual["ci_low"])
    assert vectorized["ci_high"][0] == pytest.approx(actual["ci_high"])
    assert vectorized["test_method"][0] == actual["test_method"]


def test_vectorized_holm_adjustment_matches_statsmodels_familywise_adjustment():
    p_values = pd.DataFrame([[0.01, 0.4, 0.03], [0.02, 0.2, 0.05]]).to_numpy()
    adjusted = _holm_adjust_columns(p_values)
    for column in range(p_values.shape[1]):
        expected = multipletests(p_values[:, column], method="holm")[1]
        assert adjusted[:, column] == pytest.approx(expected)


def test_vectorized_three_arm_omnibus_matches_production_inference():
    group_sizes = (700, 650, 620)
    successes = [np.asarray([50]), np.asarray([60]), np.asarray([70])]
    p_values, sparse = _vectorized_omnibus(successes, group_sizes)
    rows = []
    for arm, n, converted in zip(("Control", "Treatment_A", "Treatment_B"), group_sizes, successes):
        rows.extend([{"assigned_arm": arm, "converted": 1}] * int(converted[0]))
        rows.extend([{"assigned_arm": arm, "converted": 0}] * (n - int(converted[0])))
    production = run_multi_arm_inference(pd.DataFrame(rows), control_arm="Control")["omnibus"]
    assert p_values[0] == pytest.approx(production["p_value"])
    assert sparse[0] == production["sparse_expected_cells"]


def test_calibration_benchmark_rejects_invalid_grid():
    with pytest.raises(ValueError, match="at least 60"):
        run_calibration_benchmark(repetitions=1, sample_sizes=(30,), baselines=(0.1,))
    with pytest.raises(ValueError, match="probabilities"):
        run_calibration_benchmark(repetitions=1, sample_sizes=(100,), baselines=(1.0,))
