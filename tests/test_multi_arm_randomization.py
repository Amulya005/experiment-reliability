import pandas as pd
import pytest

from src.statistics.multi_arm_randomization import run_multi_arm_randomization_test


def three_arm_data():
    rows = []
    values = {
        "Control": [1, 1, 0, 0],
        "TreatmentA": [1, 1, 1, 0],
        "TreatmentB": [1, 0, 0, 0],
    }
    for arm, outcomes in values.items():
        for outcome in outcomes:
            rows.append({"assigned_arm": arm, "converted": outcome, "exposed_arm": arm})
    return pd.DataFrame(rows)


def test_exact_global_assignment_space_and_p_value():
    result = run_multi_arm_randomization_test(
        three_arm_data(), allocation_design="fixed_size", method="exact",
        max_exact_assignments=50_000,
    )
    assert result["used_method"] == "exact"
    assert result["assignment_space_size"] == 34_650
    assert result["enumerated_or_sampled_assignments"] == 34_650
    assert result["p_value_method"] == "exact_conditional_tail_probability"
    assert 0 <= result["p_value"] <= 1


def test_auto_monte_carlo_is_reproducible():
    args = dict(method="auto", max_exact_assignments=10, n_resamples=499, seed=71)
    first = run_multi_arm_randomization_test(three_arm_data(), **args)
    second = run_multi_arm_randomization_test(three_arm_data(), **args)
    assert first["used_method"] == "monte_carlo"
    assert first["p_value"] == second["p_value"]
    assert first["exceedance_count"] == second["exceedance_count"]
    assert first["p_value_method"] == "monte_carlo_plus_one"


def test_blocked_randomization_preserves_each_stratum_count():
    rows = []
    for stratum in ("East", "West"):
        for arm, outcomes in {
            "Control": [1, 0],
            "TreatmentA": [1, 1],
            "TreatmentB": [1, 0],
        }.items():
            rows.extend({"stratum": stratum, "assigned_arm": arm, "converted": y} for y in outcomes)
    result = run_multi_arm_randomization_test(
        pd.DataFrame(rows), allocation_design="blocked_fixed_size",
        method="exact", max_exact_assignments=10_000,
    )
    assert result["conditioning_scope"] == "within_stratum_arm_counts"
    assert result["assignment_space_size"] == 90**2
    assert result["counts_by_group"]["East"] == {
        "Control": 2, "TreatmentA": 2, "TreatmentB": 2
    }


def test_stratified_independent_conditions_within_stratum():
    data = three_arm_data().assign(stratum=["East"] * 6 + ["West"] * 6)
    result = run_multi_arm_randomization_test(
        data, allocation_design="stratified_independent", method="exact",
        max_exact_assignments=100_000,
    )
    assert result["allocation_design"] == "stratified_independent"
    assert result["conditioning_scope"] == "within_stratum_arm_counts"


def test_actual_exposure_does_not_replace_assignment():
    data = three_arm_data()
    first = run_multi_arm_randomization_test(data, method="exact", max_exact_assignments=50_000)
    data["exposed_arm"] = "Not delivered"
    second = run_multi_arm_randomization_test(data, method="exact", max_exact_assignments=50_000)
    assert first["statistic"] == pytest.approx(second["statistic"])
    assert first["p_value"] == pytest.approx(second["p_value"])


def test_missing_outcomes_are_rejected_not_silently_dropped():
    data = three_arm_data()
    data.loc[0, "converted"] = None
    with pytest.raises(ValueError, match="fully observed"):
        run_multi_arm_randomization_test(data)


def test_exact_enumeration_respects_hard_limit():
    with pytest.raises(ValueError, match="exceeding max_exact_assignments"):
        run_multi_arm_randomization_test(
            three_arm_data(), method="exact", max_exact_assignments=10
        )


def test_validation_requires_three_arms_and_binary_outcomes():
    data = three_arm_data()
    with pytest.raises(ValueError, match="at least three arms"):
        run_multi_arm_randomization_test(data[data.assigned_arm != "TreatmentB"])
    data.loc[0, "converted"] = 2
    with pytest.raises(ValueError, match="binary 0/1"):
        run_multi_arm_randomization_test(data)


def test_randomization_seed_must_be_non_negative():
    with pytest.raises(ValueError, match="non-negative integer"):
        run_multi_arm_randomization_test(
            three_arm_data(), method="monte_carlo", seed=-1, n_resamples=10
        )
    with pytest.raises(ValueError, match="non-negative integer"):
        run_multi_arm_randomization_test(
            three_arm_data(), method="monte_carlo", seed=True, n_resamples=10
        )


def test_exact_randomization_p_value_matches_independent_brute_force_reference():
    from itertools import permutations
    import numpy as np

    data = pd.DataFrame({
        "assigned_arm": ["Control", "Control", "A", "A", "B", "B"],
        "converted": [1, 0, 1, 1, 0, 0],
    })
    result = run_multi_arm_randomization_test(
        data, allocation_design="fixed_size", method="exact",
        max_exact_assignments=100,
    )

    # Independent reference: enumerate unique permutations of the observed
    # labels and calculate Pearson's 3x2 statistic directly from cell counts.
    labels = data["assigned_arm"].tolist()
    outcomes = data["converted"].to_numpy()
    candidates = sorted(set(permutations(labels)))
    observed = result["statistic"]
    reference_stats = []
    for candidate in candidates:
        table = np.asarray([
            [sum((candidate[i] == arm) and outcomes[i] == 0 for i in range(6)),
             sum((candidate[i] == arm) and outcomes[i] == 1 for i in range(6))]
            for arm in ("Control", "A", "B")
        ], dtype=float)
        expected = np.outer(table.sum(axis=1), table.sum(axis=0)) / table.sum()
        valid = expected > 0
        reference_stats.append(float(np.sum((table[valid] - expected[valid]) ** 2 / expected[valid])))

    tolerance = 1e-12 * max(1.0, abs(observed))
    reference_p = sum(value >= observed - tolerance for value in reference_stats) / len(reference_stats)
    assert len(candidates) == result["assignment_space_size"] == 90
    assert result["p_value"] == pytest.approx(reference_p)
