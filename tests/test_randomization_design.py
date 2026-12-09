import pandas as pd
import pytest

from src.auditing.diagnostics import run_diagnostics


def make_binary_strata():
    rows = []
    for stratum in ("East", "West"):
        for assignment in (0, 1):
            for index in range(30):
                rows.append({"assigned_treatment": assignment, "stratum": stratum, "converted": int(index < 5)})
    return pd.DataFrame(rows)


def finding_for(result, finding_id="SRM"):
    return next(item for item in result if item["id"] == finding_id)


def test_binary_fixed_size_allocation_is_exact_and_has_no_p_value():
    data = make_binary_strata().drop(columns="stratum")
    result = run_diagnostics(data, expected_allocation_ratio=0.5, allocation_design="fixed_size")
    srm = finding_for(result)
    assert srm["status"] == "not_detected"
    assert srm["p_value"] is None
    assert "exact planned counts" in srm["explanation"]


def test_binary_stratified_independent_allocation_combines_exact_binomial_checks():
    result = run_diagnostics(make_binary_strata(), allocation_design="stratified_independent")
    srm = finding_for(result)
    assert srm["status"] == "not_detected"
    assert srm["p_value"] == pytest.approx(1.0)
    assert "2 strata" in srm["evidence"]


def test_binary_blocked_fixed_size_flags_only_the_imbalanced_block():
    data = make_binary_strata()
    result = run_diagnostics(data, allocation_design="blocked_fixed_size")
    assert finding_for(result)["status"] == "not_detected"
    data.loc[(data["stratum"] == "East") & (data["assigned_treatment"] == 1), "assigned_treatment"] = 0
    changed = run_diagnostics(data, allocation_design="blocked_fixed_size")
    srm = finding_for(changed)
    assert srm["status"] == "detected"
    assert "East" in srm["evidence"]


def test_binary_stratified_design_requires_stratum_and_valid_design():
    data = make_binary_strata().drop(columns="stratum")
    with pytest.raises(ValueError, match="requires a 'stratum' column"):
        run_diagnostics(data, allocation_design="stratified_independent")
    with pytest.raises(ValueError, match="allocation_design must be one of"):
        run_diagnostics(data, allocation_design="clustered")
