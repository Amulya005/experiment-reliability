"""Independent reference, sparse support and weak-null research checks."""
from fractions import Fraction

import numpy as np
import pytest

from src.evaluation.rare_parity import CASES, frame, reference
from src.evaluation.rare_validation import conditional, scenario, supported_wald
from src.evaluation.rare_weak_extension import (
    bootstrap, hoeffding, projected_reject, restricted_fit,
)
from src.statistics.multi_arm_randomization import run_multi_arm_randomization_test
from src.statistics.design_aware import stratified_multi_arm_inference


@pytest.mark.parametrize("case", CASES)
@pytest.mark.parametrize("design", ["stratified_independent", "blocked_fixed_size"])
def test_production_matches_rational_assignment_law(case, design):
    n, x = CASES[case]
    t, mass = reference(n, x)
    assert reference(n, x, labels=False) == (t, mass)
    tail = sum(p for value, p in mass.items() if value >= t)
    exact = run_multi_arm_randomization_test(frame(n, x), allocation_design=design, method="exact")
    space = exact["assignment_space_size"]
    assert Fraction(exact["tie_count"], space) == mass[t]
    assert Fraction(exact["exceedance_count"], space) == tail
    assert exact["statistic"] == pytest.approx(float(t))
    assert exact["p_value"] == float(tail)
    assert (exact["reliability"]["status"] == "degenerate") == (len(mass) == 1)


def test_count_and_label_samplers_reproducible_with_inclusive_ties():
    n, x = CASES["unequal"]
    kwargs = dict(allocation_design="blocked_fixed_size", method="monte_carlo",
                  n_resamples=999, seed=314)
    mc = run_multi_arm_randomization_test(frame(n, x), **kwargs)
    assert mc == run_multi_arm_randomization_test(frame(n, x), **kwargs)
    assert mc["p_value"] == (1+mc["exceedance_count"])/1000
    assert 0 < mc["tie_count"] <= mc["exceedance_count"]
    draws = [conditional(np.array(n).T[None], np.array(x).T[None],
                         np.random.default_rng(456), 999)[1].item() for _ in range(2)]
    assert draws[0] == draws[1]
    for estimate in (draws[0], mc["p_value"]):
        assert estimate == pytest.approx(.04, abs=.025)


def test_zero_margins_and_unsupported_draws_are_retained():
    n = np.array([[[0], [0], [6]], [[2], [1], [3]], [[2], [2], [2]]])
    x = np.array([[[0], [0], [2]], [[0], [1], [1]], [[0], [2], [1]]])
    result = supported_wald(n, x, np.array([1.]))
    assert result["covariance_rank"].tolist() == [-1, -1, 1]
    assert result["outside_space"].tolist() == [False, False, True]
    assert not result["global_estimable"].any()
    assert np.isnan(result["global_p"]).all()
    score, fisher = conditional(n, x, np.random.default_rng(89))
    assert fisher[0] == 1 and np.isnan(score[0])


def test_empty_cells_do_not_force_all_methods_unavailable():
    rows = {r["method"]: r for r in scenario(2, 100, 1, 0, 12, .1, True, True, "sharp")
            if r["band"] == "all"}
    assert rows["wald"]["unsupported"] >= rows["wald"]["empty_cells"] > 0
    assert rows["score"]["available"] > rows["pooled"]["available"]
    assert rows["fisher"]["available"] == 100
    assert not any(r["failures"] for r in rows.values())


def test_unequal_weights_and_zero_event_arm_match_manual_contrasts():
    n = [[3, 3, 3], [6, 6, 6]]
    x = [[0, 1, 2], [0, 4, 3]]
    result = stratified_multi_arm_inference(frame(n, x), list("CAB"), "C")
    assert result["standardized_rates"] == pytest.approx({"C": 0, "A": 5/9, "B": 5/9})
    assert result["omnibus"]["covariance_rank"] == 2
    assert "constant_cells" in result["omnibus"]["reliability"]["reason_codes"]
    vector = supported_wald(np.array(n).T[None], np.array(x).T[None], np.array([1/3, 2/3]))
    assert vector["global_p"][0] == pytest.approx(result["omnibus"]["p_value"])


def test_weak_null_intersection_and_restricted_fit_boundaries():
    w = np.array([.25, .75])
    n = np.full((4, 3, 2), 300)
    x = np.array([np.zeros((3, 2)), np.full((3, 2), 300),
                  [[0,100], [300,0], [75,75]], [[0,0], [300,300], [0,0]]], int)
    fitted = restricted_fit(x/n, w)
    assert np.all((0 <= fitted) & (fitted <= 1))
    assert np.allclose(np.ptp(fitted @ w, axis=1), 0)
    assert np.allclose(fitted[2], x[2]/n[2])
    assert projected_reject(n, x, w, .05).tolist() == [False, False, False, True]
    assert (hoeffding(n, x, w) < .05).tolist() == [False, False, False, True]
    p = bootstrap(n, x, w, np.random.default_rng(9), 99)
    assert p.tolist() == [1, 1, 1, .01]
