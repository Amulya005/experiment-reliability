from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from statsmodels.stats.multitest import multipletests

from src.evaluation.multi_arm_design_aware_calibration import (
    _holm_two,
    _multi_arm_arrays,
    run_multi_arm_design_aware_calibration,
    write_multi_arm_calibration_outputs,
)
from src.statistics.design_aware import stratified_multi_arm_inference


def test_vectorized_three_arm_benchmark_matches_production_estimator():
    assigned = np.asarray([[[40, 50], [35, 45], [30, 40]]])
    observed = assigned.copy()
    conversions = np.asarray([[[4, 12], [7, 18], [3, 16]]])
    weights = (assigned.sum(axis=1)[0] / assigned.sum())
    vectorized = _multi_arm_arrays(assigned, observed, conversions, weights, 0.05)

    rows = []
    for h, stratum in enumerate(("East", "West")):
        for arm, label in enumerate(("Control", "TreatmentA", "TreatmentB")):
            n = int(assigned[0, arm, h])
            x = int(conversions[0, arm, h])
            rows.extend(
                {"assigned_arm": label, "stratum": stratum, "converted": 1}
                for _ in range(x)
            )
            rows.extend(
                {"assigned_arm": label, "stratum": stratum, "converted": 0}
                for _ in range(n - x)
            )
    production = stratified_multi_arm_inference(
        pd.DataFrame(rows), ["Control", "TreatmentA", "TreatmentB"], "Control"
    )
    assert vectorized["global_p"][0] == pytest.approx(production["omnibus"]["p_value"])
    assert vectorized["global_statistic"][0] == pytest.approx(production["omnibus"]["statistic"])
    assert vectorized["covariance_rank"][0] == production["omnibus"]["covariance_rank"]
    for j, arm in enumerate(("TreatmentA", "TreatmentB")):
        contrast = production["contrasts"][(arm, "Control")]
        assert vectorized["effects"][0, j] == pytest.approx(contrast["risk_difference"])
        assert vectorized["pairwise_p"][0, j] == pytest.approx(contrast["p_value"])
        assert vectorized["ci_low"][0, j] == pytest.approx(contrast["ci_low"])
        assert vectorized["ci_high"][0, j] == pytest.approx(contrast["ci_high"])


def test_holm_two_matches_statsmodels():
    values = np.asarray([[0.001, 0.02], [0.04, 0.01], [0.7, 0.9], [0.5, 0.2]])
    result = _holm_two(values)
    expected = np.vstack([multipletests(row, method="holm")[1] for row in values])
    assert np.allclose(result, expected)


def test_multi_arm_calibration_is_reproducible_and_labels_estimands(tmp_path):
    kwargs = dict(
        repetitions=10,
        sample_sizes=(240,),
        baselines=(0.10,),
        treatment_shares=(0.50,),
        allocation_patterns=("balanced",),
        missingness_scenarios=("complete_outcomes",),
        seed=77,
    )
    first = run_multi_arm_design_aware_calibration(**kwargs)
    second = run_multi_arm_design_aware_calibration(**kwargs)
    pd.testing.assert_frame_equal(first[0], second[0])
    pd.testing.assert_frame_equal(first[1], second[1])
    assert first[2] == second[2]
    assert first[2]["scenario_count"] == 8
    assert set(first[1]["global_wald_operating_metric"]) == {
        "type_i_error_rate_for_weighted_rd_vector_null", "global_wald_power"
    }
    assert set(first[1]["pairwise_holm_metric"]) == {
        "familywise_error_rate_under_global_null",
        "any_adjusted_rejection_rate_not_familywise_error",
    }
    paths = write_multi_arm_calibration_outputs(*first, tmp_path)
    assert all(path.exists() for path in paths.values())
    assert "not a commercial-platform head-to-head" in paths["report"].read_text(encoding="utf-8")


def test_heterogeneous_zero_average_is_a_zero_global_estimand():
    _, summary, _ = run_multi_arm_design_aware_calibration(
        repetitions=5, sample_sizes=(1200,), baselines=(0.10,),
        treatment_shares=(0.50,), allocation_patterns=("varying_by_stratum",),
        missingness_scenarios=("complete_outcomes",), seed=19,
    )
    hetero = summary[summary["effect_scenario"] == "heterogeneous_zero_average"]
    assert np.allclose(hetero["true_weighted_rd_treatment_a"], 0.0, atol=1e-12)
    assert np.allclose(hetero["true_weighted_rd_treatment_b"], 0.0, atol=1e-12)
