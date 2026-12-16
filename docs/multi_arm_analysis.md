# Native multi-arm experiment analysis

## CSV contract

The categorical schema uses:

- `assigned_arm`: required, nonblank randomized arm label; at least three distinct labels are required for multi-arm mode.
- `converted`: required binary outcome (`0`, `1`, or blank for missing).
- `exposed_arm`: optional observed campaign-delivery label. It must be nonblank, but it may differ from the assigned-arm vocabulary so non-delivery or unexpected delivery labels can be detected.

This schema is mutually exclusive with the legacy two-arm `assigned_treatment` / `exposed_treatment` schema. Existing two-arm behavior remains unchanged.

## Statistical procedure

> **Design-aware interpretation:** The pooled Pearson / Newcombe / two-proportion procedures described below apply to `independent` and pooled `fixed_size` analyses. When `allocation_design` is `stratified_independent` or `blocked_fixed_size`, the later **Design-aware treatment-effect inference** section governs: stratum-standardized risk differences, CMH score tests, separate weighted Wald intervals, and a covariance-aware global Wald test are used. Do not interpret the pooled procedure below as the estimator used for those designs.


1. **Omnibus comparison:** Pearson chi-square test of independence for observed conversion by assigned arm. The result includes expected cell counts and a sparse-cell caution. The chi-square approximation may be unreliable with small expected counts.
2. **Planned contrasts:** each non-control arm versus the analyst-selected control. Each contrast includes a risk difference, Newcombe score 95% interval, and two-sided pooled two-proportion z-test. If any expected 2×2 cell is below five, the pairwise test uses two-sided Fisher exact instead. Holm adjustment is applied across the planned treatment-versus-control family.
3. **Secondary all-pairwise contrasts:** every unordered arm pair, with its own separately Holm-adjusted p-value family. This includes treatment-versus-treatment comparisons and must be described as secondary unless pre-specified otherwise.
4. **Missingness:** missing-versus-observed outcomes are compared across all arms with a Pearson chi-square test; per-arm rates, expected counts, and the absolute range are returned. Sparse expected counts are flagged for caution. When no outcomes are missing, the test is reported as a degenerate no-missing case rather than failing.
5. **Allocation diagnostic:** a Pearson goodness-of-fit test is run only when the analyst supplies planned allocation proportions for every arm. The supplied proportions must be positive and sum to one. Expected arm counts below five are flagged as a sparse-cell caution. The method assumes independent multinomial assignment; blocked, clustered, stratified, and fixed-size designs require design-matched checks.
6. **Exposure diagnostic:** when `exposed_arm` exists, the observed mismatch rate is reported against a 1% screening threshold. Exposure labels may differ from assigned labels (for example, `Not Delivered`); that difference is counted as a mismatch. Randomized assignment remains the primary analysis grouping.

All conversion-rate tests and intervals are complete-case. Assigned denominators and missing counts remain visible. The audit status is a screening summary, not proof that an experiment is valid or invalid.

## Arm-specific MNAR sensitivity

The `missing_conversion_rates` API parameter is a JSON object mapping every exact arm label to an analyst-specified probability from zero to one. Adjusted arm conversion is calculated as:

`(observed conversions + missing assigned participants × assumed conversion probability among missing) / assigned participants`.

For each treatment arm, the API reports its scenario-adjusted risk difference versus control, a conditional tipping point, and an 11×11 pairwise grid varying only the control and that treatment arm's missing-outcome assumptions. Assumptions for other treatment arms remain in the displayed scenario but do not enter that pairwise risk difference. These are scenario point estimates, not confidence intervals or p-values.

## API example

POST `/api/audit` with multipart CSV file and query parameters:

- `control_arm=No E-Mail`
- `expected_arm_allocation={"No E-Mail":0.3333,"Mens E-Mail":0.3333,"Womens E-Mail":0.3334}` (optional, but required to run the allocation diagnostic)
- `missing_conversion_rates={"No E-Mail":0.25,"Mens E-Mail":0.35,"Womens E-Mail":0.40}` (optional)

Values in both JSON objects are proportions, not percentages. Exact keys must match the CSV's `assigned_arm` labels.

## Hillstrom-specific notes

The existing Hillstrom CSV has three groups (`No E-Mail`, `Mens E-Mail`, `Womens E-Mail`) and a binary `conversion` outcome. The reproduction command maps `segment` to `assigned_arm` and `conversion` to `converted` and runs all three arms in one analysis. Its equal one-third allocation diagnostic is an explicit analyst assumption and should be checked against the source experiment protocol. The source contains no separate observed exposure field.

## Randomization-design-aware allocation checks

The API accepts `allocation_design` with four options for both binary two-arm and categorical multi-arm uploads:

- `independent` (default): exact binomial test for two-arm input; Pearson multinomial goodness-of-fit for multi-arm input.
- `fixed_size`: exact total planned-count comparison; no p-value is computed.
- `stratified_independent`: requires a nonblank `stratum` CSV column; two-arm exact binomial p-values are combined with Fisher's method, while multi-arm Pearson statistics and degrees of freedom are summed across strata.
- `blocked_fixed_size`: requires a nonblank `stratum` block column and compares exact planned counts within each block; no p-value is computed.

For two-arm input, `expected_allocation_ratio` supplies the planned treatment share. For multi-arm input, use an explicit `expected_arm_allocation` map. Fixed-size planned counts use documented largest-remainder apportionment from the supplied shares; verify that this convention matches the actual assignment protocol. These checks are not suitable for clustered, covariate-adaptive, rerandomized, unequal-probability, or time-varying designs without a dedicated method. See [randomization_designs.md](randomization_designs.md).

## Design-aware treatment-effect inference

For `stratified_independent` and `blocked_fixed_size`, the app now standardizes each arm's complete-case conversion rates across strata using each stratum's share of the full assigned population (`N_h / N`). Planned treatment-versus-control and secondary all-pairwise contrasts use weighted risk differences. Pairwise p-values use Cochran-Mantel-Haenszel score tests of no within-stratum arm/outcome association; confidence intervals use a separate stratified weighted-risk-difference Wald variance. Under effect heterogeneity, the CMH null is not generally identical to a zero weighted-average risk difference. The global omnibus test is a covariance-aware Wald test that accounts for the shared control arm.

Every arm must have at least two observed outcomes in every stratum. Incomplete arm-by-stratum support is rejected, not silently removed. For `blocked_fixed_size`, the stratified Neyman variance omits the unidentifiable treatment-effect variance term and is conservative under the stated design. Sparse expected cells or small blocks require caution. The pooled arm-level MNAR scenario outputs are not stratum-standardized estimates or inferential tests.

### When design-adjusted inference is not estimable

An arm with no observed outcomes overall fails input validation. For otherwise valid data, if any analyzed arm is absent from a stratum or has fewer than two observed outcomes in an arm/stratum cell, design-adjusted inference is not estimable. The audit endpoint continues to return allocation diagnostics and a visibly labeled pooled fallback for context only, setting `design_inference_status=not_estimable`. The pooled fallback is not a substitute for design-adjusted inference. Missing or blank stratum labels remain input validation errors.

### Rank-deficient covariance handling

The multi-arm global Wald test checks whether the estimated contrast vector lies in the column space of its estimated covariance matrix before applying a pseudoinverse. If any estimated contrast component lies in a zero-variance direction, the global statistic and p-value are reported as not estimable rather than silently projecting that component away. When the covariance is rank-deficient but the effect vector lies in its column space, the test uses the numerical covariance rank as its degrees of freedom and labels the result accordingly. At zero rank, zero contrasts yield a degenerate sentinel. Nonzero contrasts are unavailable.

### Machine-readable reliability

The omnibus result, both comparison families and optional randomization result each carry a `reliability` object. Read `target` before selecting an inference. The unadjusted `inferential_p_value` is null for degenerate and unavailable results. Never replace this null with the legacy p-value. For multiplicity decisions use the existing family-specific Holm value only when the comparison is informative. The metadata describes the test. Wald intervals have their own confidence_interval_status and can be unavailable even when the CMH test exists.

| Status | Handling |
|---|---|
| asymptotic | No configured warning fired. Calibration still depends on assumptions and sample size. |
| caution | Review reason_codes, design and uncertainty before interpreting the estimate. |
| unavailable | The requested test cannot be reported. Any pooled fallback marked diagnostic_only is descriptive. |
| degenerate | No informative inference. Ignore the legacy p=1 sentinel. |
| exact or monte_carlo | Conditional reference used for an informative test, subject to the stated assignment assumptions. |

The reference field describes the test family even when status is cautionary. The equivalence_test field is always false. A genuine p=1 with positive variance can occur and never establishes equivalence. Sparse expected counts, constant cells, rank loss, missing outcomes, all sampled statistics tied and insufficient support have distinct reason codes. Status is local to each test and does not supersede audit findings.

The Python randomization result keeps an integer assignment_space_size. In API responses beyond the safe JavaScript integer range, assignment_space_decimal carries the exact string. When the value would overflow a browser number, assignment_space_size also uses the decimal string. Consumers should accept that union. The frontend abbreviates large values.

See the [hardening study](../reports/rare_event_hardening.md) for limitations and validation evidence.
