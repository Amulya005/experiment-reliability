# Rare binary outcomes in three-arm experiments

Keep the weighted Wald omnibus for the joint zero average risk difference null, with explicit warnings. Sparse samples can give misleading p-values even at full rank. No universal correction was established. With complete observations, a credible assignment mechanism and a scientific question about no effect on **any** unit, request the existing separate [randomization test](multi_arm_randomization_inference.md). Preserve the actual blocks and arm counts. Independent allocations require exchangeability conditional on counts within each stratum. Conditioning cannot repair incorrect blocks, informative missingness or within-group propensity differences. Neither that test nor CMH supplies a calibrated interval for the average effect.

## Reanalysis of stored trials

Follow the [reproduction guide](rare_event_reproduction.md) for the two generated inputs and the legacy CSV schema. The [recalculation](../reports/rare_recalculation.csv) uses the global-null rows only. The older reproduction has p-values but lacks event counts and covariance entries. Its blocked and independent 5% rejection rates are 11.15% and 11.10% respectively (see scenario IDs for ordering). Do not pool these seed-related runs.

Across 20,000 baseline-sweep trials at N=1200, the .005 baseline produced 10.65% blocked and 12.10% independent rejection. Among 6–10 events these rose to 15.86% (95% Wilson 13.90–18.06%, n=1185) and 16.97% (14.99–19.16%, n=1249). Only 7 and 5 of those trials respectively lost rank. At baseline .010 the corresponding conditional rates were 15.13% and 17.26%. Event bands describe realized data and are not switching rules.

Across ten unconditional cells the maximum absolute raw mean divided by its Monte Carlo SE was 2.02 or less. Empirical divided by mean estimated diagonal variances ranged from 0.952 to 1.045 and off-diagonal ratios from 0.917 to 1.060. These comparisons give limited evidence for systematic raw bias. They cannot establish unbiasedness.

In the blocked .005 cell 78 of 2000 lost rank. Among full-rank trials the 95th percentile condition number was 14.14 and the statistic's 95th percentile was 7.05 versus 5.99 for chi-square with two degrees of freedom. Standardized means were -0.173 and -0.161 with variances 1.067 and 1.039. The first mean decomposes into mean effect times mean inverse SE (+0.0195, selection column) plus their empirical covariance (-0.1930, studentization column). A rare success moves both the estimate and its estimated uncertainty. Random denominators and full-rank selection change the joint distribution. Correlation of standardized effects (0.197) and average fitted correlation (0.388) are different functionals. Their gap does not identify covariance bias. Discrete tails, variance estimation and rank loss jointly limit the chi-square approximation. Their separate causal contributions remain unresolved.

## Independent experiments

Run python -m src.evaluation.rare_validation. See [criteria](rare_event_protocol.md), [screen](../reports/rare_stage0.csv) and [confirmation](../reports/rare_stage1.csv). Two equal strata use common risks or multipliers 0.5 and 1.5. Allocations are equal or 55/30/15 and 45/20/35 percent, fixed by apportionment or independently multinomial. Conditional binomial draws under equal risks reproduce the distribution from common unit outcomes independent of assignment. The weak-only case adds +.004 and -.004 to arm A, and the alternative adds .012 in both strata. These are population risk contrasts. The study does not certify arbitrary finite-population weak nulls or tiny blocks.

The pooled candidate replaces arm variances with the conditional variance of weighted contrasts. In each stratum multiply the shared-control inverse-count matrix by pooled p(1-p) times N/(N-1) and squared stratum weight. The score candidate sums local Pearson statistics with two degrees per informative stratum. Both rely on within-stratum equality and chi-square approximations. Fisher uses the same Pearson statistic with sequential hypergeometric event allocations, equivalent to permuting labels given margins. Count ties and use (1 + exceedances)/400. Constant outcomes give Fisher p=1 with no discriminatory information. The count implementation benchmarks the reference statistic without enumerating individual assignments.

At N=1200, unequal allocation, heterogeneous risks and baseline .010, confirmation rejection percentages were

| Method | Blocked 5% | Blocked 1% | Independent 5% | Independent 1% |
|---|---:|---:|---:|---:|
| Wald |10.95|4.90|9.20|3.75|
| Pooled |4.75|1.05|4.35|1.05|
| Score |4.10|1.45|4.05|0.70|
| Fisher |4.35|0.90|4.80|0.70|

Blocked Wald 5% rejection had a 9.66–12.39% Wilson interval. Arm A interval coverage among available intervals was 91.84% blocked and 93.35% independent. The blocked score 1% result also triggered the excess criterion. Under heterogeneous zero-average effects Wald rejected 8.20% and 11.35% at 5%. Under the positive alternative Fisher power was 25.45% and 25.00%, rising to 99.55% and 99.85% at N=5000 and baseline .001. Power comparisons require attention to size distortion.

The original screen used 300 draws per cell. Confirmation used independent seeds and 2000 per cell. Two additional settings were added after initial confirmation without changing the methods or criteria. At N=1800 and .003 Wald rejected 9.80% and 9.35% at 5% versus Fisher 4.10% and 3.75%. At N=3000 and .025 the weak-null rates were 4.70% and 5.95%. All 24 confirmation cells together took 19.17 seconds of scenario computation on this run. No unexpected nonfinite p-values occurred among available tests.

Rows report all trials and event subsets. Rejection and coverage use all trials including unavailable results as misses. Given_interval uses only reported intervals, numbered 0 and 1 for A and B. The archived Wald availability count used positive rank alone. No positive-rank nonfinite p-values occurred in these runs. The updated runner also excludes contrasts outside the covariance column space and separately tracks unsupported draws. Deficient counts supported Wald ranks below two. Scenario seconds include all methods and repeat across rows. Wilson limits quantify simulation uncertainty only. Rare bands can be very small. All-zero and all-one stress cases provide no information for variance estimation. The existing expected-cell heuristic and observed constant-cell warnings are cautions, with no safe cutoff implied.
