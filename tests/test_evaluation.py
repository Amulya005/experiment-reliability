import pandas as pd
import pytest

from src.evaluation.metrics import summarize_diagnostic_detection, summarize_results, wilson_interval
from src.experiments.run_benchmark import run_benchmark
from src.experiments.sequential import simulate_repeated_peeking


def test_wilson_interval_bounds():
    low, high = wilson_interval(50, 100)
    assert 0 < low < 0.5 < high < 1


def test_summary_bias_rmse_and_coverage():
    frame = pd.DataFrame({
        "true_effect": [0.1, 0.1],
        "observed_effect": [0.08, 0.12],
        "significant": [True, False],
        "ci_low": [0.05, 0.07],
        "ci_high": [0.11, 0.13],
    })
    summary = summarize_results(frame)
    assert summary["bias"] == pytest.approx(0.0)
    assert summary["rmse"] == pytest.approx(0.02)
    assert summary["ci_coverage"] == 1.0
    assert summary["correct_direction_significant_rate"] == 0.5


def test_detection_metrics():
    frame = pd.DataFrame({
        "injected_fault": [True, True, False, False],
        "diagnostic_alert": [True, False, True, False],
    })
    metrics = summarize_diagnostic_detection(frame)
    assert metrics["precision"] == 0.5
    assert metrics["recall"] == 0.5
    assert metrics["f1"] == 0.5


def test_benchmark_smoke_reproducible_and_complete():
    first = run_benchmark(repetitions=3, n_users=1000, starting_seed=900)
    second = run_benchmark(repetitions=3, n_users=1000, starting_seed=900)
    assert first[0].equals(second[0])
    assert len(first[0]) == 18
    assert len(first[1]) == 6
    assert "precision" in first[2]


def test_peeking_smoke_reproducible():
    first = simulate_repeated_peeking(repetitions=3, n_users=1000, starting_seed=200)
    second = simulate_repeated_peeking(repetitions=3, n_users=1000, starting_seed=200)
    assert first.equals(second)
    assert len(first) == 3
    assert {"repeated_peeking_significant", "fixed_horizon_significant"}.issubset(first.columns)
