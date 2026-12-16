"""Independent small-design reference and sharp-null Monte Carlo sensitivity."""
from collections import Counter
from fractions import Fraction
from itertools import permutations, product
from math import comb, prod
from time import perf_counter

import numpy as np
import pandas as pd

from src.statistics.multi_arm_randomization import run_multi_arm_randomization_test
from .metrics import wilson_interval
from .rare_validation import conditional


def frame(n, x):
    return pd.DataFrame([
        (str(h), arm, int(i < events))
        for h, (sizes, successes) in enumerate(zip(n, x, strict=True))
        for arm, size, events in zip("CAB", sizes, successes, strict=True)
        for i in range(size)
    ], columns=["stratum", "assigned_arm", "converted"])


def score(n, x):
    """Exact rational form of Pearson, omitting zero margins."""
    total, events = sum(n), sum(x)
    if events in (0, total):
        return Fraction(0)
    return sum(Fraction((total*k - m*events)**2, m*events*(total-events))
               for m, k in zip(n, x, strict=True) if m)


def local_distribution(n, events, labels):
    mass = Counter()
    if labels:
        # Put the event rows first and enumerate distinct allocation strings.
        population = [a for a, m in enumerate(n) for _ in range(m)]
        if len(population) > 8:
            raise ValueError("Exhaustive reference is restricted to tiny strata")
        allocations = set(permutations(population))
        for allocation in allocations:
            x = [allocation[:events].count(a) for a in range(len(n))]
            mass[score(n, x)] += Fraction(1, len(allocations))
    else:
        for x in product(*(range(m+1) for m in n)):
            if sum(x) != events:
                continue
            ways = prod(comb(m, k) for m, k in zip(n, x, strict=True))
            mass[score(n, x)] += Fraction(ways, comb(sum(n), events))
    return mass


def reference(n, x, labels=True):
    distribution = Counter({Fraction(0): Fraction(1)})
    observed = Fraction(0)
    for sizes, successes in zip(n, x, strict=True):
        observed += score(sizes, successes)
        local = local_distribution(sizes, sum(successes), labels)
        joint = Counter()
        for a, pa in distribution.items():
            for b, pb in local.items():
                joint[a+b] += pa*pb
        distribution = joint
    assert sum(distribution.values()) == 1
    return observed, distribution


CASES = {
    "unequal": ([[2, 2, 1], [1, 2, 3]], [[0, 0, 1], [1, 1, 0]]),
    "empty_cell": ([[3, 0, 1], [0, 2, 1]], [[0, 0, 1], [0, 1, 0]]),
    "all_ties": ([[1, 1, 1], [2, 2, 2]], [[1, 0, 0], [0, 1, 0]]),
    "constant": ([[2, 1, 1], [1, 1, 2]], [[0, 0, 0], [1, 1, 2]]),
    "rare_tail": ([[2, 2, 2], [2, 2, 2]], [[2, 0, 0], [0, 2, 0]]),
}


def benchmark():
    for i, (name, (n, x)) in enumerate(CASES.items()):
        observed, law = reference(n, x)
        assert (observed, law) == reference(n, x, labels=False)
        tail = sum(prob for value, prob in law.items() if value >= observed)
        data = frame(n, x)
        for design in ("blocked_fixed_size", "stratified_independent"):
            exact = run_multi_arm_randomization_test(data, method="exact", allocation_design=design)
            space = exact["assignment_space_size"]
            assert exact["tie_count"] == space * law[observed]
            assert exact["exceedance_count"] == space * tail
        for draws in (399, 999, 9999):
            seed = 782340 + 10000*i + draws
            start = perf_counter()
            mc = run_multi_arm_randomization_test(
                data, allocation_design="blocked_fixed_size", method="monte_carlo",
                seed=seed, n_resamples=draws)
            middle = perf_counter()
            _, p = conditional(np.array(n).T[None], np.array(x).T[None],
                               np.random.default_rng(seed+1), draws)
            end = perf_counter()
            for impl, hits, estimate, elapsed in [
                ("labels", mc["exceedance_count"], mc["p_value"], middle-start),
                ("counts", round(p.item()*(draws+1))-1, p.item(), end-middle),
            ]:
                assert estimate == (hits+1)/(draws+1)
                lo, hi = wilson_interval(hits, draws)
                yield dict(case=name, assignments=space, statistic=str(observed),
                           exact_p=str(tail), tie_mass=str(law[observed]), method=impl,
                           seed=seed+int(impl=="counts"), draws=draws, hits=hits,
                           p=estimate, error=estimate-float(tail), seconds=elapsed,
                           tail_lo=lo, tail_hi=hi)


if __name__ == "__main__":
    pd.DataFrame(benchmark()).to_csv("reports/rare_randomization_parity.csv", index=False)
