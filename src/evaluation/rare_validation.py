"""Run with python -m src.evaluation.rare_validation from repository root."""
from time import perf_counter

import numpy as np
import pandas as pd
from scipy.stats import chi2

from .metrics import wilson_interval
from .multi_arm_design_aware_calibration import _apportion, _multi_arm_arrays, _wald_global


def conditional(n, x, rng, draws=399):
    """Sum local Pearson scores. Sample event labels conditional on margins."""
    if n.ndim != 3 or n.shape != x.shape or n.shape[1] != 3:
        raise ValueError("Expected counts with shape (trials, 3, strata)")
    if draws < 1 or (x < 0).any() or (x > n).any():
        raise ValueError("Require positive draws and valid event counts")
    score = np.zeros((len(n), draws + 1))
    df = np.zeros(len(n), int)
    for sizes, observed in zip(n.T, x.T):
        total = sizes.sum(0)
        events = observed.sum(0)
        p = np.divide(events, total, out=np.zeros(len(n)), where=total > 0)
        df += ((sizes > 0).sum(0) - 1) * ((events > 0) & (events < total))
        remaining = events[:, None]
        for j, count in enumerate(sizes):
            simulated = (rng.hypergeometric(count[:, None], (total-count)[:, None],
                                           remaining, size=(len(n), draws))
                         if j < 2 else remaining)
            remaining = remaining - simulated
            total = total - count
            residual = np.column_stack((observed[j], simulated)) - (count*p)[:, None]
            variance = (count*p*(1-p))[:, None]
            score += np.divide(residual**2, variance, where=variance > 0,
                               out=np.zeros_like(score))
    obs = score[:, :1]
    hits = (score[:, 1:] >= obs - 1e-12*np.maximum(1, obs)).sum(1)
    return chi2.sf(obs[:, 0], df), (hits+1)/(draws+1)


def rates(row, name, hit):
    low, high = wilson_interval(int(hit.sum()), len(hit))
    row.update({name: hit.mean(), name+'_lo': low, name+'_hi': high})


def supported_wald(n, x, weights):
    """Keep unsupported draws in denominators without imputing cell statistics."""
    supported = (n >= 2).all(axis=(1, 2))
    result = dict(global_p=np.full(len(n), np.nan),
                  global_estimable=np.zeros(len(n), bool),
                  outside_space=np.zeros(len(n), bool),
                  covariance_rank=np.full(len(n), -1),
                  ci_low=np.full((len(n), 2), np.nan),
                  ci_high=np.full((len(n), 2), np.nan))
    if supported.any():
        sub = _multi_arm_arrays(n[supported], n[supported], x[supported], weights, .05)
        for key in result:
            result[key][supported] = sub[key]
    return result


def scenario(stage, reps, design, index, size, base, unequal, heterogeneous, truth):
    start = perf_counter()
    rng, perm = map(np.random.default_rng, np.random.SeedSequence(
        [859712, stage, design, index]).spawn(2))
    shares = [[.55,.30,.15], [.45,.20,.35]] if unequal else [[1/3]*3]*2
    n = np.stack([rng.multinomial(size//2, s, reps) if design else
                  np.tile(_apportion(size//2, s), (reps, 1)) for s in shares], axis=2)
    supported = (n >= 2).all(axis=(1, 2))
    prob = np.full((3, 2), float(base))
    if heterogeneous:
        prob *= [.5, 1.5]
    if truth == 'weak':
        prob[1] += [.004, -.004]
    if truth == 'alternative':
        prob[1] += .012
    x = rng.binomial(n, prob)
    result = supported_wald(n, x, np.array([.5, .5]))
    rank = result['covariance_rank']
    tests = {'wald': (result['global_p'], result['global_estimable'])}
    if truth != 'weak':
        total = n.sum(1)
        pool = x.sum(1)/total
        # Conditional hypergeometric covariance of weighted differences.
        positive = (n > 0).all(axis=(1, 2))
        v = (.25*(pool*(1-pool)*total/(total-1))[:, None, :]/np.maximum(n, 1)).sum(2)
        cov = np.broadcast_to(v[:, :1, None], (reps,2,2)).copy()
        cov[:,0,0] += v[:,1]
        cov[:,1,1] += v[:,2]
        pooled = np.full(reps, np.nan)
        r = np.zeros(reps, int)
        if positive.any():
            means = (x[positive]/n[positive]).mean(2)
            pooled[positive], _, r[positive] = _wald_global(means[:, 1:] - means[:, :1], cov[positive])
        score, fisher = conditional(n, x, perm)
        # Pearson still uses informative strata when one arm is absent.
        informative = ((pool > 0) & (pool < 1) & ((n > 0).sum(1) >= 2)).any(1)
        tests.update(pooled=(pooled, r>0), score=(score, informative),
                     fisher=(fisher, np.ones(reps, bool)))
    effect = prob[1:].mean(1)-prob[0].mean()
    covered = (result['ci_low'] <= effect) & (effect <= result['ci_high'])
    events = x.sum((1,2))
    elapsed = perf_counter()-start
    for band, mask in [('all', events>=0), ('0-5', events<=5),
                       ('6-10', (events>=6)&(events<=10)), ('11+', events>10)]:
        if not mask.any():
            continue
        for method, (p, available) in tests.items():
            row = dict(stage=stage, design=['blocked','independent'][design],
                       size=size, base=base, unequal=unequal, heterogeneous=heterogeneous,
                       truth=truth, method=method, band=band, count=mask.sum(),
                       scenario_seconds=elapsed, deficient=(mask & supported & (rank < 2)).sum(),
                       unsupported=(mask & ~supported).sum(),
                       empty_cells=(mask & (n == 0).any(axis=(1, 2))).sum(),
                       available=available[mask].sum(),
                       failures=(mask & available & ~np.isfinite(p)).sum())
            if method == 'wald':
                outside = result['outside_space']
                row['outside_space'] = (mask & outside).sum()
                row['failures'] = (mask & (rank > 0) & ~outside & ~np.isfinite(p)).sum()
            for alpha in [.05,.01]:
                rates(row, str(alpha), (p[mask] < alpha) & available[mask])
            if method == 'wald':
                for j in range(2):
                    valid = mask & np.isfinite(result['ci_low'][:, j])
                    row[f'intervals{j}'] = valid.sum()
                    rates(row, 'coverage'+str(j), covered[mask,j])
                    if valid.any():
                        rates(row, 'given_interval'+str(j), covered[valid,j])
            yield row


if __name__ == '__main__':
    grid = [(300,.001,False,False,'sharp'), (600,.005,True,False,'sharp'),
            (1200,.01,True,True,'sharp'), (1200,.005,False,True,'sharp'),
            (5000,.1,False,False,'sharp'), (1200,.01,True,True,'weak'),
            (1200,.01,True,True,'alternative'), (5000,.001,True,True,'alternative'),
            (300,0,False,False,'sharp'), (300,1,True,False,'sharp')]
    for stage, reps in enumerate([300, 2000]):
        if stage:
            grid = grid + [(1800,.003,True,True,'sharp'), (3000,.025,False,True,'weak')]
        rows = [row for d in range(2) for i, args in enumerate(grid)
                for row in scenario(stage, reps, d, i, *args)]
        frame = pd.DataFrame(rows)
        frame.to_csv(f'reports/rare_stage{stage}.csv', index=False)
