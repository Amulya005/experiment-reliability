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

## Design-aware treatment-effect inference

Selecting `stratified_independent` or `blocked_fixed_size` now changes the treatment-effect estimator as well as the allocation diagnostic. The analysis computes each arm's complete-case conversion rate separately inside every stratum, then standardizes those rates using `N_h / N`, where `N_h` is the number of all assigned participants in stratum `h` and `N` is the full assigned population. The primary effect is the weighted treatment-minus-control risk difference. The same weights are used for worst-/best-case missing-outcome identification bounds.

Every analyzed arm must have at least one assigned participant and at least two observed outcomes in every stratum. The service rejects incomplete arm-by-stratum support instead of silently dropping a stratum or changing the target population. The target is the sample's assigned-population stratum distribution; it is not a user-supplied external population weight.

Pairwise p-values use a two-sided Cochran-Mantel-Haenszel score test, conditioning on within-stratum margins. Its null is no within-stratum arm/outcome association. Confidence intervals are separate normal-approximation intervals for the weighted risk difference, using the sum of squared stratum weights times arm-specific sample variances divided by observed arm counts. Under effect heterogeneity, the CMH null is not generally identical to a zero weighted-average risk difference; the p-value and confidence interval are distinct inferential summaries, not algebraic inverses. Sparse expected cells and small strata require caution; this is not a substitute for a pre-specified exact randomization procedure where one is required.

For `blocked_fixed_size`, the interval variance uses a stratified Neyman-style estimator and omits the unidentifiable within-block treatment-effect variance term; that omission is conservative under the stated design. For multi-arm experiments, each planned contrast uses the same pairwise CMH/Wald approach. The global treatment-versus-control test is a covariance-aware Wald test whose covariance matrix includes the shared-control contribution across contrasts.

`independent` and pooled `fixed_size` modes retain the existing pooled complete-case estimator. The app does not infer strata, block definitions, or target weights. Verify that the uploaded `stratum` column matches the pre-specified randomization protocol. The optional MNAR sensitivity outputs remain pooled arm-level scenario point estimates; they are not stratum-standardized inference.

### When design-adjusted inference is not estimable

If an analyzed arm is absent from a stratum or has fewer than two observed outcomes in an arm/stratum cell, the lower-level design-aware estimator raises `DesignInferenceNotEstimable`. The audit endpoint preserves allocation and data-quality diagnostics and returns an explicitly labeled pooled fallback for context only, setting `design_inference_status=not_estimable`. The pooled fallback is not design-adjusted evidence and must not be used as a substitute for the pre-specified stratified or blocked analysis. Missing or blank stratum labels remain input validation errors, not fallback conditions.
