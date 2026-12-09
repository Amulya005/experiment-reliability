# Randomization-design-aware allocation diagnostics

## Why the design matters

A sample-ratio diagnostic is only meaningful relative to the assignment mechanism. A multinomial goodness-of-fit test is appropriate when assignments are independently drawn with the declared arm probabilities. It is not the right default for a fixed-size allocation whose arm totals are constrained by design. In blocked or stratified experiments, the allocation condition is applied within the randomization strata, not only to the pooled sample.

The API therefore requires an explicit `allocation_design`. It does not infer the assignment procedure from the observed arm counts. For two-arm experiments, `independent` uses an exact binomial test; for multi-arm experiments it uses a Pearson multinomial goodness-of-fit test.

## Supported modes

### `independent`

Uses a Pearson multinomial goodness-of-fit statistic comparing total observed arm counts to the proportions supplied in `expected_arm_allocation`. The asymptotic p-value is accompanied by a caution if any expected arm count is below five. The interpretation assumes independent assignment with common arm probabilities.

### `fixed_size`

Compares total observed arm counts to deterministic planned counts derived from the supplied shares using largest-remainder apportionment. A mismatch is reported as a count discrepancy. No p-value is returned because the totals are constrained by design rather than stochastic independent assignment. The caller must ensure the supplied shares represent the actual fixed allocation plan.

### `stratified_independent`

Requires a nonblank `stratum` column. Within each stratum, the observed arm counts are compared with the declared assignment shares using a Pearson goodness-of-fit statistic. The statistics are summed and their degrees of freedom are added across strata. The resulting chi-square tail probability assumes independent assignment within each stratum and the same declared allocation probabilities in every stratum. Sparse expected stratum-arm counts are flagged.

### `blocked_fixed_size`

Requires a nonblank `stratum` column identifying each block. Within each block, observed counts are compared with deterministic planned counts derived by largest-remainder apportionment from the declared shares. Any within-block discrepancy is flagged. No p-value is returned because the design fixes block-level counts.

## API contract

POST `/api/audit` with the usual three-arm CSV fields:

- Required: `assigned_arm`, `converted`.
- Optional: `exposed_arm`.
- Required for stratified/blocked modes: `stratum`.

Parameters:

- `control_arm`: exact control label.
- `allocation_design`: one of `independent`, `fixed_size`, `stratified_independent`, `blocked_fixed_size` (defaults to `independent`).
- `expected_arm_allocation`: JSON object with every arm label mapped to a positive share; shares must sum to one.

For multi-arm input, use `expected_arm_allocation={"Control":0.3333,"Mens":0.3333,"Womens":0.3334}`. For binary two-arm input, the existing `expected_allocation_ratio` supplies the treatment share. The `stratum` column is categorical and must be nonblank for stratified or blocked modes.

## Interpretation rules

- A detected allocation discrepancy is an investigation signal, not proof of the cause or proof that treatment-effect estimates are biased.
- `not_run` means planned allocation information was not supplied; it does not mean allocation was verified.
- Exact fixed-size checks have `p_value: null` intentionally. Do not report a synthetic p-value for deterministic counts.
- The supported independent-strata mode is not a substitute for cluster-robust inference or randomization inference for complex designs.
- The application does not yet implement clustered, covariate-adaptive, rerandomized, unequal-probability, or time-varying assignment checks.


## Two-arm implementation details

- `independent`: exact two-sided binomial test for the treatment assignment count under the configured treatment probability.
- `fixed_size`: exact total arm-count comparison using deterministic largest-remainder apportionment; no p-value.
- `stratified_independent`: exact binomial test within each stratum; independent stratum p-values are combined using Fisher's method.
- `blocked_fixed_size`: exact planned treatment/control counts are checked within each block; no p-value.

For fixed-size two-arm apportionment, ties in fractional remainders are resolved control-first for reproducibility. These checks derive planned counts from the observed frame size and supplied shares; they cannot detect assignment records that are entirely absent unless an authoritative planned total or roster is separately reconciled.
