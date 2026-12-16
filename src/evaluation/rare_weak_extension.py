"""Research only. Independent binomial cells, fixed weights, complete outcomes."""
from time import perf_counter

import numpy as np
import pandas as pd
from scipy.special import betaincinv

from .metrics import wilson_interval
from .rare_validation import supported_wald


def projected_reject(n, x, w, alpha):
    """Intersect the joint binomial confidence box with the weighted null."""
    tail = alpha / (2*n.shape[1]*n.shape[2])
    low = np.zeros_like(n, dtype=float)
    high = np.ones_like(low)
    positive, negative = x > 0, x < n
    low[positive] = betaincinv(x[positive], (n-x+1)[positive], tail)
    high[negative] = betaincinv((x+1)[negative], (n-x)[negative], 1-tail)
    return (low @ w).max(1) > (high @ w).min(1)


def hoeffding(n, x, w):
    """Two-sided union bound across treatment versus control differences."""
    means = (x/n) @ w
    scale = (1/n) @ (w*w)
    exponent = -2*(means[:, 1:]-means[:, :1])**2/(scale[:, 1:]+scale[:, :1])
    return np.minimum(1, 2*(n.shape[1]-1)*np.exp(exponent.min(1)))


def restricted_fit(rates, w):
    """Move each arm toward 0 or 1 until all weighted risks coincide."""
    means = (rates @ w)[..., None]
    common = means.mean(axis=1, keepdims=True)
    target = (means < common).astype(float)
    distance = target - means
    fraction = np.divide(common-means, distance, out=np.zeros_like(means),
                         where=distance != 0)
    return np.clip(rates + fraction*(target-rates), 0, 1)


def bootstrap(n, x, w, rng, draws=999):
    """Approximate plug-in null, not an exchangeable randomization test."""
    p = restricted_fit(x/n, w)
    observed = np.ptp((x/n) @ w, axis=1)
    hits = np.zeros(len(n), int)
    for start in range(0, draws, 50):
        samples = rng.binomial(n, p, size=(min(50, draws-start), *n.shape))
        simulated = np.ptp((samples/n) @ w, axis=2)
        hits += (simulated >= observed-1e-12).sum(0)
    return (hits+1)/(draws+1)


def study(reps=2000, methods=("wald", "projection", "hoeffding", "restricted_bootstrap")):
    weights = np.array([.2, .3, .5])
    shares = [[.5, .3, .2], [.2, .4, .4], [.4, .2, .4]]
    for design in (0, 1):
        for index, (size, base, lift) in enumerate([
                (600, .003, 0), (1200, .01, 0), (5000, .05, 0),
                (1200, .01, .012), (5000, .003, .04)]):
            rng, boot = map(np.random.default_rng,
                            np.random.SeedSequence([593817, design, index]).spawn(2))
            totals = np.rint(size*weights).astype(int)
            n = np.stack([rng.multinomial(m, s, reps) if design else
                          np.tile(np.rint(m*np.array(s)).astype(int), (reps, 1))
                          for m, s in zip(totals, shares, strict=True)], axis=2)
            risks = base*np.array([[.5, 1, 1.2], [1.5, 1, .8], [.5, 2, .6]])
            risks[1] += lift
            assert np.allclose(risks @ weights, [base, base+lift, base])
            x = rng.binomial(n, risks)
            assert n.min() >= 2
            for method in methods:
                start = perf_counter()
                if method == "wald":
                    result = supported_wald(n, x, weights)
                    p = result["global_p"]
                    valid = result["global_estimable"]
                elif method == "hoeffding":
                    p = hoeffding(n, x, weights)
                elif method == "restricted_bootstrap":
                    p = bootstrap(n, x, weights, boot)
                row = dict(design=["blocked", "independent"][design], index=index,
                           size=size, base=base, lift=lift, reps=reps, method=method)
                for alpha in (.05, .01):
                    hit = (projected_reject(n, x, weights, alpha)
                           if method == "projection" else p < alpha)
                    count = int(hit.sum())
                    lo, hi = wilson_interval(count, reps)
                    row.update({str(alpha): count/reps, f"{alpha}_lo": lo,
                                f"{alpha}_hi": hi})
                if method != "projection":
                    assert np.isfinite(p[valid] if method == "wald" else p).all()
                row["available"] = int(valid.sum()) if method == "wald" else reps
                row["seconds"] = perf_counter()-start
                yield row


if __name__ == "__main__":
    pd.DataFrame(study()).to_csv("reports/rare_weak_extension.csv", index=False)
