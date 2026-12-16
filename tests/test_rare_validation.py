import numpy as np
import pandas as pd
import pytest

from src.evaluation.rare_validation import conditional
from src.statistics.design_aware import stratified_multi_arm_inference


@pytest.mark.parametrize('counts', [(0,0,0), (6,7,8), (0,1,0), (0,1,2)])
def test_sparse_warning_and_finite_resampling(counts):
    sizes = [6,7,8]
    rows = [dict(assigned_arm=a, stratum='h', converted=int(i < k))
            for a, n, k in zip('CAB', sizes, counts) for i in range(n)]
    omnibus = stratified_multi_arm_inference(pd.DataFrame(rows), list('CAB'), 'C')['omnibus']
    assert 'sharp null' in omnibus['caution']
    assert 'constant outcomes' in omnibus['caution']
    assert omnibus['covariance_rank'] == sum(0 < k < n for k,n in zip(counts,sizes))
    _, p = conditional(np.array(sizes)[None,:,None], np.array(counts)[None,:,None],
                       np.random.default_rng(7), 99)
    assert .01 <= p.item() <= 1
    if counts in [(0,0,0), (6,7,8)]:
        assert p.item() == 1


def test_single_event_randomization_tail():
    # One event in the smallest arm is maximally extreme with probability 2/10.
    n = np.array([[[2],[3],[5]]])
    x = np.array([[[1],[0],[0]]])
    _, p = conditional(n, x, np.random.default_rng(91), 9999)
    assert p.item() == pytest.approx(.2, abs=.02)
