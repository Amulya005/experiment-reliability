# Core Benchmark Methodology

## Estimand and baseline analysis

The primary outcome is binary conversion. The primary estimand is the
intention-to-treat (ITT) risk difference:

`P(conversion = 1 | assigned treatment) - P(conversion = 1 | assigned control)`.

Assignment, not observed exposure, determines the analysis arm. The inference
module uses a two-sided two-proportion z-test at the configured alpha and a
Newcombe confidence interval for the absolute risk difference. The p-value and
confidence interval are distinct procedures; each is reported rather than
forcing them to be identical at borderline cases.

## Controlled scenarios

| Scenario | Injection | What the benchmark checks |
|---|---|---|
| Clean null | No fault; zero treatment effect | Type I error and nominal interval coverage |
| Clean effect | No fault; nonzero treatment effect | Power, bias, RMSE, interval coverage |
| SRM | Actual Bernoulli assignment probability differs from planned probability | Detection of allocation discrepancy |
| Exposure leakage | A configured fraction of records have exposure flipped relative to assignment | Assignment/exposure discrepancy and ITT attenuation |
| Differential missingness | Treatment converters have a higher configured outcome-missing probability | Missingness alert and complete-case estimation impact |
| Compound | SRM, exposure mismatch, and differential missingness together | Detection under multiple simultaneous data/design faults |

The SRM scenario deliberately changes the allocation probability but still
assigns users independently. An SRM finding is therefore interpreted as an
allocation discrepancy, not by itself as proof of confounding or bias.

For symmetric exposure flipping at probability q, and an exposure-level risk
difference tau, the assignment-based ITT risk difference is
`(1 - 2q) * tau`. The benchmark uses this attenuated ITT effect as ground truth
for bias, RMSE, and confidence interval coverage in exposure-leakage scenarios.

In the differential-missingness scenario, treatment converters have a higher
probability of having their outcome missing. Inference uses observed outcomes
(complete cases) and reports missingness by arm. This intentionally creates a
setting where complete-case estimates may be biased; no missing-data correction
is silently applied.

## Diagnostics

1. **SRM:** two-sided exact binomial test of the treatment count against the
   configured Bernoulli assignment probability.
2. **Assignment/exposure mismatch:** observed mismatch rate compared with a
   configurable screening threshold (default 1%).
3. **Differential missingness:** Fisher exact test of missing versus observed
   outcomes by assignment arm, combined with a minimum absolute missing-rate
   difference (default 1%).

These diagnostics identify evidence patterns. They do not prove root cause or
make automatic experiment-validity decisions. The integrated audit returns
findings, evidence, impact, and recommended investigation steps; it does not
produce an arbitrary weighted reliability score.

## Evaluation metrics

- Type I error: rejection proportion when the true ITT effect is zero.
- Power: rejection proportion when the true ITT effect is nonzero.
- Confidence interval coverage: fraction of intervals containing the known ITT
  effect.
- Bias: average estimated ITT effect minus known ITT effect.
- RMSE: square root of mean squared estimation error.
- False positive/negative decision counts under the known simulated effect.
- Diagnostic precision, recall, F1, false-alarm rate, and miss rate against
  injected-fault labels. These assess fault-detection rules, not experiment
  validity.
- Wilson 95% Monte Carlo intervals for reported binomial rates and coverage.

## Repeated peeking

The separate peeking simulation checks ordinary fixed-sample p-values at
25%, 50%, 75%, and 100% of accrued sample size, without sequential adjustment.
It compares any-look rejection with one final fixed-horizon rejection under a
null effect. This is a demonstration of repeated-testing risk, not a valid
sequential testing method.

## Limitations

The simulated mechanisms are controlled examples, not an exhaustive model of
real experimentation systems. The specified probabilities and thresholds are
assumptions. A real deployment should tailor SRM checks to its randomization
design, investigate the data lineage, pre-register the analysis, and evaluate
missing-data sensitivity. The benchmark does not establish commercial impact
or prove that an integrated audit reduces all forms of decision error.
### Statistical validation methodology

The primary analysis follows the intention-to-treat (ITT) principle. Participants are analyzed according to their assigned experimental group rather than their observed exposure group.

The primary effect estimate is the absolute difference in conversion rates:

`Treatment conversion rate - Control conversion rate`

Missing conversion outcomes are excluded from the primary conversion-rate calculation. However, missing outcome counts and missingness rates are reported separately for each assigned group. Complete-case estimates may be biased if outcome missingness depends on treatment assignment or conversion status; therefore, missingness diagnostics are evaluated separately.

#### Hypothesis testing

For ordinary cases, statistical significance is evaluated using a two-sided two-proportion z-test.

For degenerate cases where both groups have zero conversions or both groups have 100% conversions, the pooled standard error is zero. In these cases, Fisher's exact test is used as a fallback.

The selected test is recorded in the output using the `test_method` field:

- `two_proportion_z`
- `fisher_exact_degenerate`

The z-statistic is reported as `None` when Fisher's exact test is used because no z-statistic is calculated for that procedure.

#### Confidence intervals

The absolute risk difference is accompanied by a Newcombe confidence interval, calculated separately from the hypothesis test.

The confidence interval and p-value represent different statistical procedures and are reported independently.

The significance decision uses the configured significance level (`alpha`). Statistical significance does not, by itself, establish practical or business importance.