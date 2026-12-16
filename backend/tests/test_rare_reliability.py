from fastapi.testclient import TestClient
import pytest

from backend.app.main import app


client = TestClient(app)


def audit(pattern, randomization=False):
    text = "assigned_arm,stratum,converted\n"
    for h, cells in enumerate(pattern):
        for arm, outcomes in zip("CAB", cells, strict=True):
            text += "".join(f"{arm},{h},{outcome}\n" for outcome in outcomes)
    query = "/api/audit?control_arm=C&allocation_design=blocked_fixed_size"
    if randomization:
        query += "&randomization_inference=true&randomization_resamples=19"
    return client.post(query, files={"file": ("tiny.csv", text, "text/csv")})


@pytest.mark.parametrize("cell", [[], [1], [1, ""]])
def test_insufficient_support_is_diagnostic_only(cell):
    response = audit([[cell, [0,1], [0,1]], [[0,1]]*3])
    assert response.status_code == 200, response.text
    result = response.json()["multi_arm_analysis"]
    for item in [result["omnibus"], *result["planned_control_comparisons"],
                 *result["all_pairwise_secondary_comparisons"]]:
        assert item["diagnostic_only"]
        assert item["reliability"]["status"] == "unavailable"
        assert item["reliability"]["inferential_p_value"] is None


@pytest.mark.parametrize("outcome", [0, 1])
def test_degenerate_sentinel_has_no_inferential_value(outcome):
    result = audit([[[outcome]*2]*3], True).json()["multi_arm_analysis"]
    for item in [result["omnibus"], result["randomization_inference"],
                 *result["planned_control_comparisons"]]:
        assert item["p_value"] == 1
        assert item["reliability"]["status"] == "degenerate"
        assert item["reliability"]["inferential_p_value"] is None
        assert not item["reliability"]["equivalence_test"]


def test_missingness_caution_and_sharp_null_refusal():
    cells = [[[0,1]*8, [0,1]*8, [0,1]*8]]
    result = audit(cells).json()["multi_arm_analysis"]["omnibus"]
    assert result["reliability"]["status"] == "asymptotic"
    assert result["reliability"]["inferential_p_value"] == result["p_value"] == 1
    cells[0][0][0] = ""
    meta = audit(cells).json()["multi_arm_analysis"]["omnibus"]["reliability"]
    assert meta["status"] == "caution"
    assert "missing_outcomes" in meta["reason_codes"]
    assert audit(cells, True).status_code == 422
    cells[0][0] = [""]*16
    assert audit(cells).status_code == 422


def test_large_assignment_space_survives_browser_transport():
    from math import comb

    result = audit([[[0,1]*200]*3], True).json()["multi_arm_analysis"]["randomization_inference"]
    exact = comb(1200, 400)*comb(800, 400)
    assert result["assignment_space_decimal"] == str(exact)
    assert result["assignment_space_size"] == str(exact)


def test_full_rank_sparse_and_out_of_space_have_distinct_statuses():
    result = audit([[[0,0], [0,1], [0,1]]]).json()["multi_arm_analysis"]["omnibus"]
    assert result["reliability"]["status"] == "caution"
    assert "constant_cells" in result["reliability"]["reason_codes"]
    result = audit([[[0,0], [1,1], [0,1]]]).json()["multi_arm_analysis"]["omnibus"]
    assert result["reliability"]["status"] == "unavailable"
    assert "outside_covariance_space" in result["reliability"]["reason_codes"]
