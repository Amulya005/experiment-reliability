# Multi-arm design-preserving randomization inference

## Purpose

`run_multi_arm_randomization_test` adds an omnibus Fisher randomization test
for experiments with three or more arms. It holds observed binary outcomes
fixed and redraws assigned-arm labels under the design's conditional assignment
space. It is deliberately separate from `run_multi_arm_inference`; existing
effect estimates, CMH tests, Wald intervals, Holm comparisons, and missingness
sensitivity remain unchanged.

## Supported designs

| Design | Conditional assignment space |
|---|---|
| `independent` | Conditions on observed overall arm totals. This is a conditional test under independent assignment with fixed arm probabilities. |
| `fixed_size` | Preserves observed overall arm totals. |
| `stratified_independent` | Conditions on observed arm totals separately within each stratum. |
| `blocked_fixed_size` | Preserves each block's observed arm totals. |

For stratified designs, the statistic is the sum of within-stratum Pearson
arm-by-outcome statistics. Units never move across strata.

## Example

```python
from src.statistics.multi_arm_randomization import run_multi_arm_randomization_test

result = run_multi_arm_randomization_test(
    data,
    allocation_design="blocked_fixed_size",
    arm_column="assigned_arm",
    outcome_column="converted",
    strata_column="stratum",
    method="auto",
    n_resamples=9_999,
    seed=20261210,
)
print(result["p_value"], result["used_method"])
```

## Exact and Monte Carlo calculation

- `method="exact"` enumerates every unique conditional assignment and refuses
  to exceed `max_exact_assignments`.
- `method="monte_carlo"` samples assignments with replacement and uses the
  plus-one p-value `(exceedances + 1) / (resamples + 1)`.
- `method="auto"` selects exact enumeration only when the assignment space
  does not exceed the explicit limit.
- Monte Carlo runs are reproducible from `seed`.

## Interpretation boundary

This tests the Fisher sharp null: no unit's outcome would change under any
arm assignment. It is not merely a test of a zero average risk difference
under arbitrary effect heterogeneity. It does not estimate effects or create
confidence intervals.

All outcomes must be observed. Missing outcomes are rejected rather than
silently dropped; use the repository's missingness bounds and sensitivity
analyses separately. The test uses `assigned_arm` (intention-to-treat), not
actual exposure. Validity depends on correctly specifying the actual
randomization mechanism and conditioning strata. For fixed-size and blocked
fixed-size experiments, verify that the observed overall or within-block arm
counts match the protocol's planned counts: this function conditions on the
observed margins but does not receive the external allocation schedule.

Run the focused tests with:

```powershell
pytest -q tests/test_multi_arm_randomization.py
```
