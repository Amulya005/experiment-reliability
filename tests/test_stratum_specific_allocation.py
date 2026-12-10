from __future__ import annotations

import pandas as pd
import pytest

from src.auditing.diagnostics import run_diagnostics


def _varying_allocation_frame() -> pd.DataFrame:
    rows = []
    planned = {
        "East": {0: 25, 1: 75},
        "West": {0: 75, 1: 25},
    }
    for stratum, arm_counts in planned.items():
        for arm, n in arm_counts.items():
            conversions = max(1, round(n * 0.10))
            rows.extend(
                {"assigned_treatment": arm, "stratum": stratum, "converted": 1}
                for _ in range(conversions)
            )
            rows.extend(
                {"assigned_treatment": arm, "stratum": stratum, "converted": 0}
                for _ in range(n - conversions)
            )
    return pd.DataFrame(rows)


@pytest.mark.parametrize(
    "design",
    ["stratified_independent", "blocked_fixed_size"],
)
def test_stratum_specific_expected_shares_match_observed_plan(design):
    result = run_diagnostics(
        _varying_allocation_frame(),
        expected_allocation_ratio=0.50,
        expected_allocation_by_stratum={"East": 0.75, "West": 0.25},
        allocation_design=design,
    )
    srm = next(item for item in result if item["id"] == "SRM")
    assert srm["status"] == "not_detected"
    assert "East" in srm["evidence"]
    assert "West" in srm["evidence"]


def test_stratum_specific_expected_shares_require_all_observed_strata():
    with pytest.raises(ValueError, match="exactly match"):
        run_diagnostics(
            _varying_allocation_frame(),
            expected_allocation_by_stratum={"East": 0.75},
            allocation_design="stratified_independent",
        )


def test_stratum_specific_expected_shares_are_restricted_to_stratified_designs():
    with pytest.raises(ValueError, match="only supported"):
        run_diagnostics(
            _varying_allocation_frame(),
            expected_allocation_by_stratum={"East": 0.75, "West": 0.25},
            allocation_design="independent",
        )
