from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.evaluation.design_aware_calibration import (
    _design_aware_arrays,
    run_design_aware_calibration,
    write_design_aware_calibration_outputs,
)
from src.statistics.design_aware import stratified_binary_inference


def test_vectorized_design_aware_benchmark_matches_production_estimator():
    control_n = np.asarray([[30, 50, 70, 90]])
    treatment_n = np.asarray([[40, 40, 60, 80]])
    control_x = np.asarray([[3, 10, 14, 27]])
    treatment_x = np.asarray([[6, 8, 18, 32]])
    stratum_n = (control_n + treatment_n)[0]
    weights = stratum_n / stratum_n.sum()

    vectorized = _design_aware_arrays(
        control_n, control_x, treatment_n, treatment_x, weights, 0.05
    )

    rows = []
    for index, stratum in enumerate(("A", "B", "C", "D")):
        for arm, n, x in (
            (0, int(control_n[0, index]), int(control_x[0, index])),
            (1, int(treatment_n[0, index]), int(treatment_x[0, index])),
        ):
            rows.extend(
                {"assigned_treatment": arm, "converted": 1, "stratum": stratum}
                for _ in range(x)
            )
            rows.extend(
                {"assigned_treatment": arm, "converted": 0, "stratum": stratum}
                for _ in range(n - x)
            )
    production = stratified_binary_inference(pd.DataFrame(rows))
    assert vectorized["risk_difference"][0] == pytest.approx(production["observed_effect"])
    assert vectorized["p_value"][0] == pytest.approx(production["p_value"])
    assert vectorized["ci_low"][0] == pytest.approx(production["ci_low"])
    assert vectorized["ci_high"][0] == pytest.approx(production["ci_high"])


def test_design_aware_calibration_is_reproducible_and_has_all_research_metrics(tmp_path):
    kwargs = dict(
        repetitions=12,
        sample_sizes=(240,),
        baselines=(0.10,),
        allocation_shares=(0.50,),
        allocation_patterns=("balanced",),
        missingness_scenarios=("complete_outcomes",),
        seed=912,
    )
    first = run_design_aware_calibration(**kwargs)
    second = run_design_aware_calibration(**kwargs)
    pd.testing.assert_frame_equal(first[0], second[0])
    pd.testing.assert_frame_equal(first[1], second[1])
    assert first[2] == second[2]
    assert first[2]["scenario_count"] == 6
    assert {"stratified_independent", "blocked_fixed_size"} == set(first[1]["allocation_design"])
    assert {"type_i_error_rate", "directional_power", "not_applicable_cmh_null_differs_from_weighted_rd_null"}.issubset(
        set(first[1]["cmh_operating_metric"])
    )
    assert {"weighted_rd_bias", "weighted_rd_rmse", "weighted_rd_ci_coverage", "pooled_crude_rd_rmse"}.issubset(
        first[1].columns
    )
    paths = write_design_aware_calibration_outputs(*first, tmp_path)
    assert all(path.exists() for path in paths.values())
    report = paths["report"].read_text(encoding="utf-8")
    assert "not a head-to-head benchmark" in report


def test_design_aware_calibration_validates_minimum_sample_size():
    with pytest.raises(ValueError, match="at least 240"):
        run_design_aware_calibration(
            repetitions=1, sample_sizes=(120,), baselines=(0.1,),
            allocation_shares=(0.5,), allocation_patterns=("balanced",),
            missingness_scenarios=("complete_outcomes",)
        )


def test_design_aware_calibration_preserves_zero_average_heterogeneous_estimand():
    result = run_design_aware_calibration(
        repetitions=2, sample_sizes=(240,), baselines=(0.1,),
        allocation_shares=(0.5,), missingness_scenarios=("complete_outcomes",)
    )
    hetero = result[1][result[1]["effect_scenario"] == "heterogeneous_zero_average"]
    assert np.allclose(hetero["true_weighted_risk_difference"], 0.0, atol=1e-12)
    assert hetero["cmh_operating_metric"].str.startswith("not_applicable").all()


def test_varying_stratum_allocation_exposes_crude_weighting_bias():
    result = run_design_aware_calibration(
        repetitions=500,
        sample_sizes=(1200,),
        baselines=(0.10,),
        allocation_shares=(0.50,),
        allocation_patterns=("varying_by_stratum",),
        missingness_scenarios=("complete_outcomes",),
        seed=20261210,
    )
    heterogeneous = result[1][
        (result[1]["effect_scenario"] == "heterogeneous_zero_average")
    ]
    assert set(heterogeneous["allocation_pattern"]) == {"varying_by_stratum"}
    assert np.allclose(heterogeneous["true_weighted_risk_difference"], 0.0, atol=1e-12)
    # The design-aware estimator targets the assigned-population weighted RD.
    # The crude pooled contrast weights strata by the realized arm composition.
    assert heterogeneous["weighted_rd_bias"].abs().max() < 0.01
    assert heterogeneous["pooled_crude_rd_bias"].abs().max() > 0.002
