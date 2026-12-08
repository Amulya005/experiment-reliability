import pandas as pd
import pytest

from src.auditing.multi_arm_audit import audit_multi_arm_experiment
from src.evaluation.analyze_hillstrom_multi_arm import (
    build_hillstrom_multi_arm_report,
    prepare_hillstrom_upload_frame,
)


def make_hillstrom_like():
    rows = []
    for arm, conversions in (("No E-Mail", 10), ("Mens E-Mail", 18), ("Womens E-Mail", 15)):
        for i in range(100):
            rows.append({"segment": arm, "conversion": int(i < conversions)})
    return pd.DataFrame(rows)


def test_hillstrom_three_arm_mapping_runs_all_three_groups():
    data = make_hillstrom_like()
    frame = pd.DataFrame({"assigned_arm": data["segment"], "converted": data["conversion"]})
    result = audit_multi_arm_experiment(
        frame,
        control_arm="No E-Mail",
        expected_arm_allocation={"No E-Mail": 1 / 3, "Mens E-Mail": 1 / 3, "Womens E-Mail": 1 / 3},
    )
    assert [x["arm"] for x in result["multi_arm_analysis"]["arms"]] == ["No E-Mail", "Mens E-Mail", "Womens E-Mail"]
    assert result["multi_arm_analysis"]["arms"][1]["risk_difference_vs_control"] == pytest.approx(0.08)
    assert result["multi_arm_analysis"]["arms"][2]["risk_difference_vs_control"] == pytest.approx(0.05)


def test_hillstrom_real_data_analysis_module_requires_expected_source_columns(tmp_path):
    bad = tmp_path / "bad.csv"
    pd.DataFrame({"segment": ["No E-Mail"], "conversion": [0]}).to_csv(bad, index=False)
    with pytest.raises(ValueError, match="Expected exactly"):
        build_hillstrom_multi_arm_report(bad)



def test_hillstrom_upload_frame_maps_source_to_native_three_arm_contract():
    source = make_hillstrom_like()
    upload = prepare_hillstrom_upload_frame(source)
    assert list(upload.columns) == ["assigned_arm", "converted"]
    assert len(upload) == 300
    assert set(upload["assigned_arm"].unique()) == {"No E-Mail", "Mens E-Mail", "Womens E-Mail"}
    assert upload["converted"].sum() == 43
