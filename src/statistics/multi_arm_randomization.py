"""Design-preserving conditional randomization inference for multi-arm experiments."""
from __future__ import annotations

from itertools import combinations
from math import factorial
from typing import Iterator

from src.statistics.reliability import reliability

import numpy as np
import pandas as pd


_SUPPORTED_DESIGNS = {
    "independent", "fixed_size", "stratified_independent", "blocked_fixed_size"
}


def _multinomial_count(counts: tuple[int, ...]) -> int:
    result = factorial(sum(counts))
    for count in counts:
        result //= factorial(count)
    return result


def _iter_local_assignments(
    n: int, arms: tuple[str, ...], counts: tuple[int, ...]
) -> Iterator[np.ndarray]:
    """Yield each unique assignment vector with the supplied arm totals."""
    labels = np.empty(n, dtype=object)

    def visit(arm_index: int, available: tuple[int, ...]):
        if arm_index == len(arms) - 1:
            if len(available) == counts[arm_index]:
                labels[list(available)] = arms[arm_index]
                yield labels.copy()
            return
        needed = counts[arm_index]
        for selected in combinations(available, needed):
            chosen = set(selected)
            labels[list(selected)] = arms[arm_index]
            remaining = tuple(i for i in available if i not in chosen)
            yield from visit(arm_index + 1, remaining)

    yield from visit(0, tuple(range(n)))


def _iter_joint_assignments(groups, arms, n_rows):
    assignment = np.empty(n_rows, dtype=object)

    def visit(group_index):
        if group_index == len(groups):
            yield assignment.copy()
            return
        indices, counts = groups[group_index]
        for local in _iter_local_assignments(len(indices), arms, counts):
            assignment[indices] = local
            yield from visit(group_index + 1)

    yield from visit(0)


def _statistic(assignment, outcome, groups, arms) -> float:
    """Sum Pearson arm-by-binary-outcome statistics within randomization strata."""
    value = 0.0
    for indices in groups:
        local_assignment = assignment[indices]
        local_outcome = outcome[indices]
        table = np.zeros((len(arms), 2), dtype=float)
        for j, arm in enumerate(arms):
            mask = local_assignment == arm
            successes = float(local_outcome[mask].sum())
            table[j] = (float(mask.sum()) - successes, successes)
        expected = np.outer(table.sum(axis=1), table.sum(axis=0)) / float(table.sum())
        valid = expected > 0
        value += float(np.sum((table[valid] - expected[valid]) ** 2 / expected[valid]))
    return value


def run_multi_arm_randomization_test(
    data: pd.DataFrame,
    *,
    allocation_design: str = "independent",
    arm_column: str = "assigned_arm",
    outcome_column: str = "converted",
    strata_column: str = "stratum",
    method: str = "auto",
    n_resamples: int = 9_999,
    seed: int = 20261210,
    max_exact_assignments: int = 100_000,
    alpha: float = 0.05,
) -> dict:
    """Run a conditional Fisher sharp-null omnibus randomization test.

    Independent assignment is conditioned on observed overall arm counts;
    stratified-independent assignment is conditioned on observed arm counts
    within each stratum. Fixed-size designs preserve their fixed margins.
    Missing outcomes are rejected rather than silently dropped. Assignment,
    not exposure, defines the intention-to-treat comparison.
    """
    if not isinstance(data, pd.DataFrame):
        raise TypeError("data must be a pandas DataFrame.")
    if data.empty:
        raise ValueError("data must contain at least one row.")
    if allocation_design not in _SUPPORTED_DESIGNS:
        raise ValueError(f"allocation_design must be one of {sorted(_SUPPORTED_DESIGNS)}.")
    if method not in {"auto", "exact", "monte_carlo"}:
        raise ValueError("method must be 'auto', 'exact', or 'monte_carlo'.")
    if not np.isfinite(alpha) or not 0 < alpha < 1:
        raise ValueError("alpha must be finite and between 0 and 1.")
    if isinstance(n_resamples, bool) or not isinstance(n_resamples, int) or n_resamples < 1:
        raise ValueError("n_resamples must be a positive integer.")
    if isinstance(max_exact_assignments, bool) or not isinstance(max_exact_assignments, int) or max_exact_assignments < 1:
        raise ValueError("max_exact_assignments must be a positive integer.")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a non-negative integer.")

    required = {arm_column, outcome_column}
    stratified = allocation_design in {"stratified_independent", "blocked_fixed_size"}
    if stratified:
        required.add(strata_column)
    missing = required - set(data.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")

    raw_labels = data[arm_column]
    if raw_labels.isna().any():
        raise ValueError(f"{arm_column} must not contain missing values.")
    labels = raw_labels.astype(str).str.strip().to_numpy(dtype=object)
    if any(not label for label in labels):
        raise ValueError(f"{arm_column} must not contain blank labels.")
    arms = tuple(dict.fromkeys(labels.tolist()))
    if len(arms) < 3:
        raise ValueError("Multi-arm randomization inference requires at least three arms.")

    outcome_series = pd.to_numeric(data[outcome_column], errors="coerce")
    if outcome_series.isna().any():
        raise ValueError(
            f"{outcome_column} must be fully observed; handle missing outcomes "
            "with a separately justified sensitivity analysis."
        )
    if not set(outcome_series.unique()).issubset({0, 1}):
        raise ValueError(f"{outcome_column} must contain only binary 0/1 values.")
    outcome = outcome_series.to_numpy(dtype=int)

    if stratified:
        raw_strata = data[strata_column]
        if raw_strata.isna().any():
            raise ValueError(f"{strata_column} must not contain missing values.")
        strata = raw_strata.astype(str).str.strip().to_numpy(dtype=object)
        if any(not label for label in strata):
            raise ValueError(f"{strata_column} must not contain blank labels.")
        strata_order = tuple(dict.fromkeys(strata.tolist()))
        groups = [np.flatnonzero(strata == name) for name in strata_order]
        group_names = list(strata_order)
    else:
        groups = [np.arange(len(data), dtype=int)]
        group_names = ["__all__"]

    conditional_groups = []
    counts_by_group = {}
    assignment_space = 1
    for name, indices in zip(group_names, groups, strict=True):
        counts = tuple(int(np.sum(labels[indices] == arm)) for arm in arms)
        counts_by_group[name] = dict(zip(arms, counts, strict=True))
        conditional_groups.append((indices, counts))
        assignment_space *= _multinomial_count(counts)

    selected_method = method
    if method == "auto":
        selected_method = "exact" if assignment_space <= max_exact_assignments else "monte_carlo"
    if selected_method == "exact" and assignment_space > max_exact_assignments:
        raise ValueError(
            f"Exact enumeration requires {assignment_space:,} assignments, exceeding "
            f"max_exact_assignments={max_exact_assignments:,}."
        )

    observed_stat = _statistic(labels, outcome, groups, arms)
    tolerance = 1e-12 * max(1.0, abs(observed_stat))
    exceedances = 0
    ties = 0

    if selected_method == "exact":
        evaluated = 0
        for candidate in _iter_joint_assignments(conditional_groups, arms, len(data)):
            candidate_stat = _statistic(candidate, outcome, groups, arms)
            exceedances += candidate_stat >= observed_stat - tolerance
            ties += abs(candidate_stat - observed_stat) <= tolerance
            evaluated += 1
        if evaluated != assignment_space:
            raise RuntimeError(f"Enumerated {evaluated} assignments; expected {assignment_space}.")
        p_value = exceedances / evaluated
        resamples = evaluated
        p_method = "exact_conditional_tail_probability"
    else:
        rng = np.random.default_rng(seed)
        for _ in range(n_resamples):
            candidate = labels.copy()
            for indices, _counts in conditional_groups:
                candidate[indices] = rng.permutation(labels[indices])
            candidate_stat = _statistic(candidate, outcome, groups, arms)
            exceedances += candidate_stat >= observed_stat - tolerance
            ties += abs(candidate_stat - observed_stat) <= tolerance
        resamples = n_resamples
        p_value = (exceedances + 1) / (resamples + 1)
        p_method = "monte_carlo_plus_one"

    fixed = all(np.ptp(outcome[idx]) == 0 or len(set(labels[idx])) == 1 for idx in groups)
    degenerate = fixed or (selected_method == "exact" and ties == resamples)
    reasons = ["constant_statistic"] if degenerate else (
        ["all_sampled_statistics_tied"] if ties == resamples else []
    )
    return {
        "method": "design_preserving_randomization_test",
        "tie_count": int(ties),
        "reliability": reliability("fisher_sharp_null", float(p_value), reasons,
                                   degenerate=degenerate, reference=selected_method),
        "test_type": "omnibus_fisher_sharp_null",
        "statistic_name": "sum_within_stratum_pearson_arm_outcome_statistics",
        "statistic": float(observed_stat),
        "p_value": float(p_value),
        "alpha": float(alpha),
        "significant": bool(p_value < alpha),
        "p_value_method": p_method,
        "allocation_design": allocation_design,
        "conditioning_scope": "within_stratum_arm_counts" if stratified else "overall_arm_counts",
        "design_assumption_warning": (
            "For fixed-size designs, confirm these observed counts equal the protocol's planned counts. "
            "This function conditions on observed counts but does not know the external allocation schedule."
            if allocation_design in {"fixed_size", "blocked_fixed_size"} else
            "Independent-design tests condition on observed arm counts; verify that the stated independent assignment mechanism matches the protocol."
        ),
        "arms": list(arms),
        "counts_by_group": counts_by_group,
        "assignment_space_size": int(assignment_space),
        "enumerated_or_sampled_assignments": int(resamples),
        "exceedance_count": int(exceedances),
        "seed": seed if selected_method == "monte_carlo" else None,
        "requested_method": method,
        "used_method": selected_method,
        "null_hypothesis": "No unit's binary outcome would change under any arm assignment (Fisher sharp null).",
        "interpretation": (
            "Conditional on the observed arm counts and specified allocation design. "
            "This is an omnibus sharp-null test, not an average-effect estimate or confidence interval."
        ),
        "limitations": [
            "All outcomes must be observed; missing outcomes are not imputed.",
            "Assigned arm is used for intention-to-treat inference; actual exposure is not substituted.",
            "Pairwise effects, confidence intervals, and missing-outcome sensitivity remain separate procedures.",
            "The assignment mechanism and conditioning strata must match the experiment protocol.",
        ],
    }
