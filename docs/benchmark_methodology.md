
# Benchmark Methodology

## Estimand and baseline analysis

The primary outcome is binary conversion. The primary estimand is the intention-to-treat (ITT) risk difference:

`P(conversion = 1 | assigned treatment) - P(conversion = 1 | assigned control)`.

Assignment, not observed exposure, determines the analysis arm. Missing outcomes are excluded from complete-case conversion rates and reported separately by assigned arm. Complete-case estimates may be biased when missingness depends on assignment or the unobserved outcome.

## Hypothesis test selection

The implementation constructs a 2x2 table with rows for treatment/control and columns for conversion/non-conversion. It calculates expected cell counts under the pooled null hypothesis.

- If **any expected cell count is below 5**, it uses a two-sided Fisher exact test (`fisher_exact_sparse`).
- Otherwise, it uses a two-sided pooled two-proportion z-test (`two_proportion_z`).

The selected method and expected cell counts are returned in the inference result. This is a documented screening policy, not a universal theorem that one test is always preferable. Fisher's exact test conditions on table margins and can be conservative in some settings. The policy does not account for clustering, covariate adjustment, stratification, repeated looks, or other design features.

The Newcombe confidence interval for the risk difference is calculated separately from the hypothesis test. Consequently, the p-value and interval can give different threshold-level conclusions.

## Controlled scenarios

| Scenario | Injection | Evaluation target |
|---|---|---|
| Clean null | No fault; zero treatment effect | Type I error and nominal interval coverage |
| Clean effect | No fault; nonzero treatment effect | Directional power, bias, RMSE, interval coverage |
| SRM | Actual Bernoulli assignment probability differs from planned probability | Detection of allocation discrepancy |
| Exposure leakage | Some records have exposure flipped relative to assignment | Assignment/exposure discrepancy and ITT attenuation |
| Differential missingness | Treatment converters have a higher outcome-missing probability | Missingness alert and complete-case estimation impact |
| Compound | SRM, exposure mismatch, and differential missingness together | Detection under simultaneous injected faults |

The SRM scenario changes the allocation probability but still assigns users independently. An SRM finding is interpreted as an allocation discrepancy, not by itself as proof of confounding or bias.

For symmetric exposure flipping at probability q, and an exposure-level risk difference tau, the assignment-based ITT risk difference is `(1 - 2q) * tau`. The benchmark uses this attenuated ITT effect as ground truth in exposure-leakage scenarios.

In the differential-missingness scenario, treatment converters have a higher probability of having their outcome missing. Inference uses observed outcomes (complete cases); no missing-data correction is silently applied.

## Diagnostics

1. **SRM:** two-sided exact binomial test against the configured Bernoulli assignment probability.
2. **Assignment/exposure mismatch:** observed mismatch rate compared with a screening threshold (default 1%).
3. **Differential missingness:** Fisher exact test of missing versus observed outcomes by assignment arm, combined with a minimum absolute missing-rate difference (default 1%).

These diagnostics identify evidence patterns. They do not prove root cause or automatically invalidate an experiment. The integrated audit returns findings, evidence, potential impact, and recommendations rather than an arbitrary weighted reliability score.

## Evaluation metrics

- Type I error: rejection proportion when the true ITT effect is zero.
- Correct-direction power: significant estimates in the direction of the true nonzero ITT effect.
- Rejection rate: all statistically significant results, regardless of direction.
- Confidence interval coverage: fraction of intervals containing the known ITT effect.
- Bias: average estimated ITT effect minus known ITT effect.
- RMSE: square root of mean squared estimation error.
- Diagnostic precision, recall, F1, false-alarm rate, and miss rate against injected-fault labels. These assess fault-detection rules, not experiment validity.
- Wilson 95% Monte Carlo intervals for reported binomial rates and coverage.

## Repeated peeking

The separate peeking simulation checks ordinary fixed-sample p-values at 25%, 50%, 75%, and 100% of accrued sample size without sequential adjustment. It compares any-look rejection with one final fixed-horizon rejection under a null effect. This is a demonstration of repeated-testing risk, not a valid sequential testing method.

## Limitations

The simulated mechanisms are controlled examples, not an exhaustive model of real experimentation systems. Specified probabilities and thresholds are assumptions. A real deployment should tailor diagnostics to its randomization design, investigate data lineage, pre-register the analysis, and evaluate missing-data sensitivity. The benchmark does not establish commercial impact or prove that an integrated audit reduces all forms of decision error.
## Audit Status Interpretation

**Audit status interpretation:** `review_required` indicates that at least one configured diagnostic threshold was crossed. `incomplete_checks` indicates that one or more diagnostics could not be performed because required data were unavailable. `no_major_issues_detected` means all configured checks ran without crossing their thresholds. None of these statuses proves that an experiment is valid or invalid.

## Two-/three-arm statistical calibration

The dedicated two-/three-arm calibration runner is documented in [calibration_benchmark_protocol.md](calibration_benchmark_protocol.md). It crosses total sample sizes, baseline conversion rates, balanced/unbalanced planned allocation, and null/non-null treatment-effect vectors. It reports contrast-level Type I error or power, Newcombe interval coverage, bias, RMSE, Fisher fallback share, and within-replicate Holm family-wise error for true-null contrasts. Three-arm scenarios also report omnibus rejection and sparse-cell frequency. The smoke benchmark in CI verifies code and output reproducibility; it is not a precision claim for final Monte Carlo estimates.
