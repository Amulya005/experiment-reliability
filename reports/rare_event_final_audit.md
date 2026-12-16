# Rare-event multi-arm inference audit

> **Historical checkpoint before hardening.** Counts, code behavior, proposed changes, file inventory and open tasks below describe that snapshot. The [subsequent study](rare_event_hardening.md) added parity checks, API tests, reliability metadata and more precise availability accounting. See the [reproduction guide](../docs/rare_event_reproduction.md) for current commands. The universal sparse weighted weak-null calibration problem remains unresolved. The restricted bootstrap is exploratory and is not a production correction.

16 December 2026 · Amulya005/experiment-reliability · fix/rare-event-wald-calibration · bcf849a648b5b304d0274ae2c0f06e56d774dcf8

## Decision

**Ready for review as a warning and research update. Statistical calibration remains incomplete.** No corrected weighted weak-null test was implemented. Production Wald p-values and intervals remain unchanged, so a before/after comparison for the same null would be identical. The alternatives below answer stronger questions. Do not label their differences as reductions in weak-null error. No code changes, staging, commit, push or merge during this audit.

## What went wrong

The question was whether the global Wald test maintains size with sparse binary data. The archived global-null sweep has 10 groups of 2,000 at N=1,200. At baseline .005, blocked and independent rejection was 10.65% and 12.10% at nominal 5%. Among 6–10 realized events, 188/1,185 blocked and 212/1,249 independent rejected (15.86%, Wilson 13.90–18.06% and 16.97%, 14.99–19.16%). Only 7 and 5 respectively lost rank. At .010 the conditional estimates were 15.13% and 17.26%. These are descriptive conditional comparisons. A marginal level guarantee alone does not imply conditional level control.

Across the ten cells the largest absolute raw bias divided by its Monte Carlo SE was 2.014. Empirical variance divided by mean estimated variance ranged from .952 to 1.045 across both arms and the off-diagonal ratio from .917 to 1.060. These results give little evidence of a large systematic raw effect shift. They cannot establish unbiasedness.

In the blocked .005 cell, 33.45% had a zero-event arm, 78 lost rank and two lacked a p-value. On full-rank draws the standardized means were −.1735 and −.1613, variances 1.0674 and 1.0391, empirical correlation .1972 and mean fitted correlation .3884. The identity E[b/s] = E[b] E[1/s] + Cov(b,1/s) gives +.0195 − .1930 for arm A on that subset. The first term includes selection and sampling variation. Random studentization accounts algebraically for much of the displacement. Correlation of random ratios and the mean of fitted correlations are distinct quantities. Their gap does not demonstrate covariance estimator bias.

The full-rank condition number's 95th percentile was 14.14. The Wald statistic's 95th percentile was 7.05 against 5.99 for two chi-square degrees of freedom. Sparse successes determine both the estimated contrast and its precision. Constant cells contribute zero estimated variance. The tail failure persists at full rank, so a rank check alone cannot fix it. These diagnostics do not isolate a unique causal mechanism or establish floating-point instability.

## Method and hypotheses

For arm j versus control 0 estimate b_j = Σ_h w_h (p̂_jh − p̂_0h). With independent arm samples the covariance adds w_h² times the control mean variance to every entry and the treatment mean variance to each corresponding diagonal. The plug-in mean variance is p̂(1−p̂)/(n−1). Under a joint normal approximation and consistent variance estimation, bᵀ V⁺ b has an asymptotic chi-square reference on the estimable subspace under b's population null. The weak null allows stratum effects to cancel. Numerical rank from a sparse sample alone does not justify this approximation.

Production checks the projection residual against 1e−10 max(1, ‖b‖). Out-of-space effects are unavailable. Rank zero with zero effects gives a degenerate p=1 sentinel. A positive deficient rank can still yield a test. Constant-cell counts and cautions now appear via the existing omnibus caution field when relevant. The existing expected-cell heuristic, constant cells and deficient rank trigger warnings. They do not define a safe region. No thresholds choose a different test.

**Fisher** tests no outcome change for any unit under any arm. Conditional on correct blocks and observed counts, exchangeable assignments under the sharp null give multivariate hypergeometric event counts. Summing within-group Pearson statistics and comparing against this conditional law gives a valid randomization test. The simulation draws counts sequentially. With 399 draws its p-value is (1 + draws at least as extreme)/400 with relative tie tolerance 1e−12 and floor scale 1. Strict p < .05 and p < .01 allow maxima .0475 and .0075 on that grid. Ties and coarse resolution can further reduce rejection. Production separately offers exact enumeration or Monte Carlo label permutations (default 9,999 draws). Complete outcomes and the actual allocation law are essential.

**Pooled** uses the same contrasts with conditional covariance under within-stratum equality. For each stratum multiply the inverse-count shared-control matrix by w² p̂_pool(1−p̂_pool) N_h/(N_h−1), from sampling without replacement. **Score** uses Pearson with two degrees per informative stratum. Both retain asymptotic references and are research candidates only. Neither generally applies when unequal stratum effects cancel. No Fisher or pooled interval for the weighted effect was validated. Pairwise CMH and Holm were outside this confirmation.

## Design and provenance

Two equal strata, three arms, complete binary outcomes. B means blocked fixed counts by apportionment. I means stratified independent multinomial counts. Equal shares are thirds. Unequal shares in control/A/B order are .55/.30/.15 and .45/.20/.35. Heterogeneous baseline multipliers are .5 and 1.5. Sharp scenarios use equal binomial risks, distributionally compatible with common fixed potential outcomes under random assignment. Weak scenarios add +.004 and −.004 to A. Alternatives add .012 in both strata to A. These are population risk targets. The two-stratum study differs from the archived four-stratum design.

NumPy SeedSequence([859712, stage, design, index]).spawn(2) supplies default_rng streams for counts/outcomes and resampling respectively. Stage 0 used 300 trials in 20 cells. Stage 1 used 2,000 in 24. Design B=0, I=1. Index is the numeric part of each ID. The first ten settings were screened and independently confirmed. Indices 10 and 11 were added after seeing initial confirmation and are supplemental. Replays with the same streams are not additional evidence. The uncommitted protocol records the decision rules but provides no immutable preregistration.

Archived sweep seeds in baseline order .005, .010, .020, .050, .100 were B [3680321462, 2538174117, 3687356060, 3773622214, 178885608] and I [643701959, 159991149, 1422672195, 3654520807, 859067420]. The older .010 reproduction reused seeds B 159991149 and I 643701959. Its 2,000 trials per design yielded 11.15% and 11.10% at 5%, and 3.50% and 4.80% at 1%. It lacks raw covariance and event counts. Do not pool those runs.

## Evidence checks

Seeded in-memory replay matched all non-timing fields in 212 screening and 252 confirmation rows. Recalculation from both original raw CSVs matched all 41 rows. Comparisons used absolute and relative tolerance 1e−12. This verifies reproducibility of the same implementations. It does not independently validate their statistical models.

Audit environment used Python 3.14.3, NumPy 2.5.5, pandas 3.1.1 and SciPy 1.18.1.

Independently reconstructed integer counts and checked all nonmissing rate and coverage limits using SciPy Wilson intervals. Event bands reconcile to total trials, available tests, failures, deficient ranks and rejection counts.

## Confirmation scenarios and timing

Each ID has 2,000 trials. Deficient counts Wald rank below two. Seconds include generation and all applicable methods once per cell, excluding aggregation, CSV writes and startup.

| ID | N | Base | Allocation | Risks | Truth | Deficient | Seconds |
| --- | --- | --- | --- | --- | --- | --- | --- |
| B0 | 300 | 0.001 | equal | same | sharp | 1943 | 0.7376 |
| B1 | 600 | 0.005 | unequal | same | sharp | 679 | 1.1315 |
| B2 | 1200 | 0.01 | unequal | vary | sharp | 3 | 1.322 |
| B3 | 1200 | 0.005 | equal | vary | sharp | 123 | 1.1658 |
| B4 | 5000 | 0.1 | equal | same | sharp | 0 | 1.1449 |
| B5 | 1200 | 0.01 | unequal | vary | weak | 0 | 0.3349 |
| B6 | 1200 | 0.01 | unequal | vary | alternative | 0 | 1.0576 |
| B7 | 5000 | 0.001 | unequal | vary | alternative | 31 | 1.0982 |
| B8 | 300 | 0.0 | equal | same | sharp | 2000 | 0.4363 |
| B9 | 300 | 1.0 | unequal | same | sharp | 2000 | 0.4344 |
| B10 | 1800 | 0.003 | unequal | vary | sharp | 171 | 0.8954 |
| B11 | 3000 | 0.025 | equal | vary | weak | 0 | 0.3477 |
| I0 | 300 | 0.001 | equal | same | sharp | 1945 | 0.5426 |
| I1 | 600 | 0.005 | unequal | same | sharp | 653 | 0.8621 |
| I2 | 1200 | 0.01 | unequal | vary | sharp | 2 | 1.0021 |
| I3 | 1200 | 0.005 | equal | vary | sharp | 106 | 0.9238 |
| I4 | 5000 | 0.1 | equal | same | sharp | 0 | 1.1506 |
| I5 | 1200 | 0.01 | unequal | vary | weak | 5 | 0.3412 |
| I6 | 1200 | 0.01 | unequal | vary | alternative | 0 | 1.0584 |
| I7 | 5000 | 0.001 | unequal | vary | alternative | 47 | 1.0865 |
| I8 | 300 | 0.0 | equal | same | sharp | 2000 | 0.4392 |
| I9 | 300 | 1.0 | unequal | same | sharp | 2000 | 0.4445 |
| I10 | 1800 | 0.003 | unequal | vary | sharp | 203 | 0.866 |
| I11 | 3000 | 0.025 | equal | vary | weak | 0 | 0.3462 |

## Validation decisions

**All criteria passed? No.** For null cells HIGH means the lower 95% pointwise Wilson limit exceeds nominal and LOW means the upper limit is below nominal. Unflagged results are inconclusive about equivalence. Counts include deterministic stress tests, which cannot demonstrate useful size control. No familywise guarantee, power floor, minimum availability or runtime target was specified. Counts below exclude event subsets and alternatives.

| Stage | Method | Null cells | 5% high | 5% low | 1% high | 1% low |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | fisher | 14 | 0 | 9 | 0 | 0 |
| 0 | pooled | 14 | 0 | 8 | 0 | 0 |
| 0 | score | 14 | 0 | 9 | 0 | 0 |
| 0 | wald | 16 | 5 | 7 | 4 | 0 |
| 1 | fisher | 16 | 0 | 12 | 0 | 13 |
| 1 | pooled | 16 | 0 | 8 | 0 | 8 |
| 1 | score | 16 | 0 | 12 | 1 | 8 |
| 1 | wald | 20 | 8 | 8 | 4 | 11 |

Wald exceeded target in 8/20 and 4/20 confirmation null cells at 5% and 1%. Score exceeded 1% once. Pooled and Fisher had no high flags across the 16 applicable null cells but showed conservatism. The warning policy was retained. Coverage failed in multiple cells. Sample counts and finite-resampling rules were met. Zero recorded numerical failures among available results met the narrow numerical criterion.

## All confirmation estimates

Entries are percentages with pointwise 95% Monte Carlo Wilson limits. Every rejection rate divides by 2,000, including unavailable trials as non-rejections. A zero for unavailable tests has no inferential content. Available uses positive rank for Wald and pooled, informative margins for score and all trials for Fisher including ties. Failure counts are nonfinite p-values among those marked available. A zero numerator gives 0% when available is positive and an undefined rate otherwise. Wald availability in the runner omits the production projection check. A positive-rank out-of-space result would count as a failure. No such nonfinite result occurred here.

### Type I error under common risks

| ID | Method | 5% [95% CI] | 1% [95% CI] | Available | Failures |
| --- | --- | --- | --- | --- | --- |
| B0 | wald | 0.00 [0.00, 0.19] LOW | 0.00 [0.00, 0.19] LOW | 518 | 0 |
| B0 | pooled | 0.05 [0.01, 0.28] LOW | 0.00 [0.00, 0.19] LOW | 518 | 0 |
| B0 | score | 0.00 [0.00, 0.19] LOW | 0.00 [0.00, 0.19] LOW | 518 | 0 |
| B0 | fisher | 0.00 [0.00, 0.19] LOW | 0.00 [0.00, 0.19] LOW | 2000 | 0 |
| B1 | wald | 3.25 [2.56, 4.12] LOW | 0.10 [0.03, 0.36] LOW | 1898 | 0 |
| B1 | pooled | 4.30 [3.50, 5.28]  | 1.30 [0.89, 1.90]  | 1898 | 0 |
| B1 | score | 2.80 [2.16, 3.62] LOW | 0.90 [0.57, 1.42]  | 1898 | 0 |
| B1 | fisher | 3.50 [2.78, 4.40] LOW | 0.45 [0.24, 0.85] LOW | 2000 | 0 |
| B2 | wald | 10.95 [9.66, 12.39] HIGH | 4.90 [4.04, 5.94] HIGH | 2000 | 0 |
| B2 | pooled | 4.75 [3.90, 5.77]  | 1.05 [0.69, 1.60]  | 2000 | 0 |
| B2 | score | 4.10 [3.32, 5.06]  | 1.45 [1.01, 2.07] HIGH | 2000 | 0 |
| B2 | fisher | 4.35 [3.54, 5.33]  | 0.90 [0.57, 1.42]  | 2000 | 0 |
| B3 | wald | 9.55 [8.34, 10.92] HIGH | 0.45 [0.24, 0.85] LOW | 1997 | 0 |
| B3 | pooled | 4.95 [4.08, 5.99]  | 0.45 [0.24, 0.85] LOW | 1997 | 0 |
| B3 | score | 2.90 [2.25, 3.73] LOW | 0.10 [0.03, 0.36] LOW | 1997 | 0 |
| B3 | fisher | 1.95 [1.43, 2.65] LOW | 0.15 [0.05, 0.44] LOW | 2000 | 0 |
| B4 | wald | 4.70 [3.86, 5.72]  | 1.20 [0.81, 1.78]  | 2000 | 0 |
| B4 | pooled | 4.75 [3.90, 5.77]  | 1.20 [0.81, 1.78]  | 2000 | 0 |
| B4 | score | 4.25 [3.45, 5.23]  | 0.75 [0.46, 1.23]  | 2000 | 0 |
| B4 | fisher | 3.95 [3.18, 4.90] LOW | 0.55 [0.31, 0.98] LOW | 2000 | 0 |
| B8 | wald | 0.00 [0.00, 0.19] LOW | 0.00 [0.00, 0.19] LOW | 0 | 0 |
| B8 | pooled | 0.00 [0.00, 0.19] LOW | 0.00 [0.00, 0.19] LOW | 0 | 0 |
| B8 | score | 0.00 [0.00, 0.19] LOW | 0.00 [0.00, 0.19] LOW | 0 | 0 |
| B8 | fisher | 0.00 [0.00, 0.19] LOW | 0.00 [0.00, 0.19] LOW | 2000 | 0 |
| B9 | wald | 0.00 [0.00, 0.19] LOW | 0.00 [0.00, 0.19] LOW | 0 | 0 |
| B9 | pooled | 0.00 [0.00, 0.19] LOW | 0.00 [0.00, 0.19] LOW | 0 | 0 |
| B9 | score | 0.00 [0.00, 0.19] LOW | 0.00 [0.00, 0.19] LOW | 0 | 0 |
| B9 | fisher | 0.00 [0.00, 0.19] LOW | 0.00 [0.00, 0.19] LOW | 2000 | 0 |
| B10 | wald | 9.80 [8.57, 11.18] HIGH | 0.70 [0.42, 1.17]  | 1989 | 0 |
| B10 | pooled | 3.90 [3.14, 4.84] LOW | 0.95 [0.61, 1.48]  | 1989 | 0 |
| B10 | score | 3.30 [2.60, 4.18] LOW | 0.85 [0.53, 1.36]  | 1989 | 0 |
| B10 | fisher | 4.10 [3.32, 5.06]  | 0.55 [0.31, 0.98] LOW | 2000 | 0 |
| I0 | wald | 0.00 [0.00, 0.19] LOW | 0.00 [0.00, 0.19] LOW | 523 | 0 |
| I0 | pooled | 0.00 [0.00, 0.19] LOW | 0.00 [0.00, 0.19] LOW | 523 | 0 |
| I0 | score | 0.00 [0.00, 0.19] LOW | 0.00 [0.00, 0.19] LOW | 523 | 0 |
| I0 | fisher | 0.00 [0.00, 0.19] LOW | 0.00 [0.00, 0.19] LOW | 2000 | 0 |
| I1 | wald | 2.75 [2.12, 3.56] LOW | 0.05 [0.01, 0.28] LOW | 1904 | 0 |
| I1 | pooled | 4.30 [3.50, 5.28]  | 1.00 [0.65, 1.54]  | 1904 | 0 |
| I1 | score | 3.30 [2.60, 4.18] LOW | 0.65 [0.38, 1.11]  | 1904 | 0 |
| I1 | fisher | 3.50 [2.78, 4.40] LOW | 0.40 [0.20, 0.79] LOW | 2000 | 0 |
| I2 | wald | 9.20 [8.01, 10.55] HIGH | 3.75 [3.00, 4.68] HIGH | 2000 | 0 |
| I2 | pooled | 4.35 [3.54, 5.33]  | 1.05 [0.69, 1.60]  | 2000 | 0 |
| I2 | score | 4.05 [3.27, 5.01]  | 0.70 [0.42, 1.17]  | 2000 | 0 |
| I2 | fisher | 4.80 [3.95, 5.83]  | 0.70 [0.42, 1.17]  | 2000 | 0 |
| I3 | wald | 8.35 [7.22, 9.64] HIGH | 0.35 [0.17, 0.72] LOW | 1992 | 0 |
| I3 | pooled | 3.35 [2.65, 4.23] LOW | 0.45 [0.24, 0.85] LOW | 1992 | 0 |
| I3 | score | 1.95 [1.43, 2.65] LOW | 0.10 [0.03, 0.36] LOW | 1992 | 0 |
| I3 | fisher | 3.40 [2.69, 4.29] LOW | 0.40 [0.20, 0.79] LOW | 2000 | 0 |
| I4 | wald | 5.25 [4.36, 6.32]  | 1.00 [0.65, 1.54]  | 2000 | 0 |
| I4 | pooled | 5.15 [4.26, 6.21]  | 0.70 [0.42, 1.17]  | 2000 | 0 |
| I4 | score | 4.95 [4.08, 5.99]  | 1.00 [0.65, 1.54]  | 2000 | 0 |
| I4 | fisher | 5.05 [4.17, 6.10]  | 0.55 [0.31, 0.98] LOW | 2000 | 0 |
| I8 | wald | 0.00 [0.00, 0.19] LOW | 0.00 [0.00, 0.19] LOW | 0 | 0 |
| I8 | pooled | 0.00 [0.00, 0.19] LOW | 0.00 [0.00, 0.19] LOW | 0 | 0 |
| I8 | score | 0.00 [0.00, 0.19] LOW | 0.00 [0.00, 0.19] LOW | 0 | 0 |
| I8 | fisher | 0.00 [0.00, 0.19] LOW | 0.00 [0.00, 0.19] LOW | 2000 | 0 |
| I9 | wald | 0.00 [0.00, 0.19] LOW | 0.00 [0.00, 0.19] LOW | 0 | 0 |
| I9 | pooled | 0.00 [0.00, 0.19] LOW | 0.00 [0.00, 0.19] LOW | 0 | 0 |
| I9 | score | 0.00 [0.00, 0.19] LOW | 0.00 [0.00, 0.19] LOW | 0 | 0 |
| I9 | fisher | 0.00 [0.00, 0.19] LOW | 0.00 [0.00, 0.19] LOW | 2000 | 0 |
| I10 | wald | 9.35 [8.15, 10.71] HIGH | 0.55 [0.31, 0.98] LOW | 1989 | 0 |
| I10 | pooled | 4.15 [3.36, 5.12]  | 1.00 [0.65, 1.54]  | 1989 | 0 |
| I10 | score | 3.30 [2.60, 4.18] LOW | 0.95 [0.61, 1.48]  | 1989 | 0 |
| I10 | fisher | 3.75 [3.00, 4.68] LOW | 0.80 [0.49, 1.30]  | 2000 | 0 |

### Type I error under the weighted weak null only

Only the unchanged baseline applies. No corrected result or valid sharp-null substitution exists for these rows.

| ID | Method | 5% [95% CI] | 1% [95% CI] | Available | Failures |
| --- | --- | --- | --- | --- | --- |
| B5 | wald | 8.20 [7.08, 9.48] HIGH | 3.40 [2.69, 4.29] HIGH | 2000 | 0 |
| B11 | wald | 4.70 [3.86, 5.72]  | 0.90 [0.57, 1.42]  | 2000 | 0 |
| I5 | wald | 11.35 [10.03, 12.81] HIGH | 4.15 [3.36, 5.12] HIGH | 2000 | 0 |
| I11 | wald | 5.95 [5.00, 7.07]  | 1.15 [0.77, 1.72]  | 2000 | 0 |

### Power against the specified positive alternative

| ID | Method | 5% [95% CI] | 1% [95% CI] | Available | Failures |
| --- | --- | --- | --- | --- | --- |
| B6 | wald | 17.65 [16.04, 19.38] | 5.30 [4.40, 6.37] | 2000 | 0 |
| B6 | pooled | 26.35 [24.47, 28.32] | 12.50 [11.12, 14.02] | 2000 | 0 |
| B6 | score | 25.35 [23.49, 27.30] | 9.80 [8.57, 11.18] | 2000 | 0 |
| B6 | fisher | 25.45 [23.59, 27.40] | 7.35 [6.29, 8.58] | 2000 | 0 |
| B7 | wald | 98.65 [98.04, 99.07] | 91.10 [89.77, 92.27] | 2000 | 0 |
| B7 | pooled | 99.55 [99.15, 99.76] | 98.85 [98.28, 99.23] | 2000 | 0 |
| B7 | score | 99.50 [99.08, 99.73] | 98.85 [98.28, 99.23] | 2000 | 0 |
| B7 | fisher | 99.55 [99.15, 99.76] | 97.70 [96.95, 98.27] | 2000 | 0 |
| I6 | wald | 17.35 [15.75, 19.07] | 5.40 [4.49, 6.48] | 2000 | 0 |
| I6 | pooled | 25.05 [23.20, 27.00] | 10.45 [9.18, 11.87] | 2000 | 0 |
| I6 | score | 24.00 [22.18, 25.92] | 9.70 [8.48, 11.08] | 2000 | 0 |
| I6 | fisher | 25.00 [23.15, 26.94] | 7.25 [6.19, 8.47] | 2000 | 0 |
| I7 | wald | 98.90 [98.34, 99.27] | 90.10 [88.71, 91.33] | 2000 | 0 |
| I7 | pooled | 100.00 [99.81, 100.00] | 99.50 [99.08, 99.73] | 2000 | 0 |
| I7 | score | 99.75 [99.42, 99.89] | 98.70 [98.10, 99.11] | 2000 | 0 |
| I7 | fisher | 99.85 [99.56, 99.95] | 97.50 [96.72, 98.10] | 2000 | 0 |

Power is descriptive for each hypothesis. At N=1,200 Fisher power at 5% was 25.45% and 25.00% for B and I. At N=5,000 it was 99.55% and 99.85% under a different baseline. Unequal size and different targets preclude a general power ranking. No paired test of differences was conducted.

## Marginal 95% Wald interval coverage

Each entry is a percentage with a Wilson interval. All uses 2,000 trials and counts absent intervals as misses. Given uses only issued intervals. A dash means undefined. Across 48 confirmation arm cells, 34 had upper unconditional limits below 95%. Among issued intervals 14 cells were below and 9 above by the same rule. Deterministic outcomes have no issued intervals. These are marginal intervals without multiplicity adjustment.

| ID | Arm | Issued | All | Given issued |
| --- | --- | --- | --- | --- |
| B0 | A | 361 | 18.05 [16.43, 19.80] LOW | 100.00 [98.95, 100.00] HIGH |
| B0 | B | 371 | 18.55 [16.91, 20.31] LOW | 100.00 [98.98, 100.00] HIGH |
| B1 | A | 1789 | 85.85 [84.25, 87.31] LOW | 95.98 [94.96, 96.79]  |
| B1 | B | 1785 | 86.20 [84.62, 87.64] LOW | 96.58 [95.63, 97.33] HIGH |
| B2 | A | 1998 | 91.75 [90.46, 92.88] LOW | 91.84 [90.56, 92.96] LOW |
| B2 | B | 2000 | 93.60 [92.44, 94.59] LOW | 93.60 [92.44, 94.59] LOW |
| B3 | A | 1959 | 94.10 [92.98, 95.05]  | 96.07 [95.11, 96.84] HIGH |
| B3 | B | 1954 | 93.35 [92.17, 94.36] LOW | 95.55 [94.54, 96.38]  |
| B4 | A | 2000 | 94.60 [93.52, 95.51]  | 94.60 [93.52, 95.51]  |
| B4 | B | 2000 | 95.05 [94.01, 95.92]  | 95.05 [94.01, 95.92]  |
| B5 | A | 2000 | 93.90 [92.76, 94.87] LOW | 93.90 [92.76, 94.87] LOW |
| B5 | B | 2000 | 95.20 [94.17, 96.05]  | 95.20 [94.17, 96.05]  |
| B6 | A | 2000 | 93.05 [91.85, 94.08] LOW | 93.05 [91.85, 94.08] LOW |
| B6 | B | 2000 | 94.80 [93.74, 95.69]  | 94.80 [93.74, 95.69]  |
| B7 | A | 2000 | 93.60 [92.44, 94.59] LOW | 93.60 [92.44, 94.59] LOW |
| B7 | B | 1969 | 92.10 [90.84, 93.20] LOW | 93.55 [92.38, 94.55] LOW |
| B8 | A | 0 | 0.00 [0.00, 0.19] LOW | — |
| B8 | B | 0 | 0.00 [0.00, 0.19] LOW | — |
| B9 | A | 0 | 0.00 [0.00, 0.19] LOW | — |
| B9 | B | 0 | 0.00 [0.00, 0.19] LOW | — |
| B10 | A | 1953 | 89.05 [87.61, 90.34] LOW | 91.19 [89.85, 92.37] LOW |
| B10 | B | 1971 | 92.70 [91.48, 93.76] LOW | 94.06 [92.93, 95.02]  |
| B11 | A | 2000 | 94.70 [93.63, 95.60]  | 94.70 [93.63, 95.60]  |
| B11 | B | 2000 | 95.75 [94.77, 96.55]  | 95.75 [94.77, 96.55]  |
| I0 | A | 369 | 18.45 [16.81, 20.21] LOW | 100.00 [98.97, 100.00] HIGH |
| I0 | B | 379 | 18.95 [17.29, 20.73] LOW | 100.00 [99.00, 100.00] HIGH |
| I1 | A | 1789 | 86.55 [84.98, 87.98] LOW | 96.76 [95.83, 97.48] HIGH |
| I1 | B | 1788 | 86.35 [84.78, 87.79] LOW | 96.59 [95.64, 97.33] HIGH |
| I2 | A | 2000 | 93.35 [92.17, 94.36] LOW | 93.35 [92.17, 94.36] LOW |
| I2 | B | 2000 | 94.15 [93.03, 95.10]  | 94.15 [93.03, 95.10]  |
| I3 | A | 1959 | 94.55 [93.47, 95.46]  | 96.53 [95.62, 97.25] HIGH |
| I3 | B | 1958 | 92.90 [91.69, 93.95] LOW | 94.89 [93.83, 95.78]  |
| I4 | A | 2000 | 94.95 [93.90, 95.83]  | 94.95 [93.90, 95.83]  |
| I4 | B | 2000 | 94.80 [93.74, 95.69]  | 94.80 [93.74, 95.69]  |
| I5 | A | 2000 | 91.65 [90.36, 92.78] LOW | 91.65 [90.36, 92.78] LOW |
| I5 | B | 1999 | 92.85 [91.64, 93.90] LOW | 92.90 [91.69, 93.94] LOW |
| I6 | A | 2000 | 92.45 [91.21, 93.53] LOW | 92.45 [91.21, 93.53] LOW |
| I6 | B | 2000 | 93.80 [92.66, 94.78] LOW | 93.80 [92.66, 94.78] LOW |
| I7 | A | 2000 | 94.25 [93.14, 95.19]  | 94.25 [93.14, 95.19]  |
| I7 | B | 1953 | 92.25 [91.00, 93.34] LOW | 94.47 [93.37, 95.40]  |
| I8 | A | 0 | 0.00 [0.00, 0.19] LOW | — |
| I8 | B | 0 | 0.00 [0.00, 0.19] LOW | — |
| I9 | A | 0 | 0.00 [0.00, 0.19] LOW | — |
| I9 | B | 0 | 0.00 [0.00, 0.19] LOW | — |
| I10 | A | 1939 | 88.75 [87.29, 90.06] LOW | 91.54 [90.22, 92.70] LOW |
| I10 | B | 1963 | 92.15 [90.89, 93.25] LOW | 93.89 [92.74, 94.86] LOW |
| I11 | A | 2000 | 94.65 [93.58, 95.55]  | 94.65 [93.58, 95.55]  |
| I11 | B | 2000 | 95.10 [94.06, 95.96]  | 95.10 [94.06, 95.96]  |

## Conditional check at 6–10 events

All nonempty confirmation null subsets in this band follow. Other bands and alternative subsets are in rare_stage1.csv. Small conditional samples yield wide uncertainty. These analyses did not set a threshold.

| ID | Method | Trials | 5% [95% CI] | 1% [95% CI] |
| --- | --- | --- | --- | --- |
| B1 | wald | 170 | 21.76 [16.22, 28.55] HIGH | 1.18 [0.32, 4.19]  |
| B1 | pooled | 170 | 4.12 [2.01, 8.25]  | 2.35 [0.92, 5.89]  |
| B1 | score | 170 | 4.71 [2.40, 9.01]  | 1.18 [0.32, 4.19]  |
| B1 | fisher | 170 | 5.29 [2.81, 9.75]  | 0.00 [0.00, 2.21]  |
| B2 | wald | 655 | 17.71 [14.98, 20.82] HIGH | 4.12 [2.85, 5.93] HIGH |
| B2 | pooled | 655 | 4.89 [3.48, 6.82]  | 0.76 [0.33, 1.77]  |
| B2 | score | 655 | 3.97 [2.72, 5.75]  | 1.53 [0.83, 2.79]  |
| B2 | fisher | 655 | 4.89 [3.48, 6.82]  | 1.22 [0.62, 2.39]  |
| B3 | wald | 1005 | 16.62 [14.44, 19.04] HIGH | 0.60 [0.27, 1.30]  |
| B3 | pooled | 1005 | 4.28 [3.19, 5.71]  | 0.20 [0.05, 0.72] LOW |
| B3 | score | 1005 | 1.89 [1.21, 2.93] LOW | 0.10 [0.02, 0.56] LOW |
| B3 | fisher | 1005 | 2.19 [1.45, 3.29] LOW | 0.20 [0.05, 0.72] LOW |
| B5 | wald | 597 | 10.72 [8.48, 13.46] HIGH | 2.18 [1.28, 3.69] HIGH |
| B10 | wald | 827 | 19.11 [16.57, 21.93] HIGH | 1.09 [0.57, 2.06]  |
| B10 | pooled | 827 | 4.59 [3.37, 6.24]  | 1.45 [0.83, 2.52]  |
| B10 | score | 827 | 4.11 [2.96, 5.69]  | 1.33 [0.74, 2.37]  |
| B10 | fisher | 827 | 4.72 [3.47, 6.38]  | 0.97 [0.49, 1.90]  |
| I1 | wald | 153 | 19.61 [14.09, 26.61] HIGH | 0.65 [0.12, 3.61]  |
| I1 | pooled | 153 | 3.27 [1.40, 7.42]  | 1.31 [0.36, 4.64]  |
| I1 | score | 153 | 2.61 [1.02, 6.53]  | 0.65 [0.12, 3.61]  |
| I1 | fisher | 153 | 4.58 [2.23, 9.14]  | 1.31 [0.36, 4.64]  |
| I2 | wald | 674 | 11.57 [9.37, 14.21] HIGH | 2.67 [1.70, 4.18] HIGH |
| I2 | pooled | 674 | 4.01 [2.77, 5.77]  | 0.74 [0.32, 1.72]  |
| I2 | score | 674 | 4.01 [2.77, 5.77]  | 0.45 [0.15, 1.30]  |
| I2 | fisher | 674 | 4.75 [3.38, 6.63]  | 0.74 [0.32, 1.72]  |
| I3 | wald | 1023 | 14.57 [12.54, 16.86] HIGH | 0.29 [0.10, 0.86] LOW |
| I3 | pooled | 1023 | 3.52 [2.55, 4.83] LOW | 0.59 [0.27, 1.27]  |
| I3 | score | 1023 | 1.66 [1.04, 2.65] LOW | 0.20 [0.05, 0.71] LOW |
| I3 | fisher | 1023 | 3.32 [2.39, 4.61] LOW | 0.39 [0.15, 1.00]  |
| I5 | wald | 616 | 15.10 [12.49, 18.14] HIGH | 2.60 [1.61, 4.18] HIGH |
| I10 | wald | 802 | 18.58 [16.04, 21.42] HIGH | 0.87 [0.42, 1.79]  |
| I10 | pooled | 802 | 3.87 [2.74, 5.43]  | 0.62 [0.27, 1.45]  |
| I10 | score | 802 | 3.49 [2.43, 5.00] LOW | 0.87 [0.42, 1.79]  |
| I10 | fisher | 802 | 3.87 [2.74, 5.43]  | 0.75 [0.34, 1.62]  |

## Engineering and performance

- Python audit rerun with .venv/Scripts/python -B -m pytest tests backend/tests -q -ra -p no:cacheprovider returned **202 passed, 0 failed, 0 skipped, 0 errors, 1 warning** in 17.58 s. StarletteDeprecationWarning in FastAPI TestClient concerns httpx usage and recommends httpx2. The earlier rare-tests.log recorded 15.94 s. Five new cases cover four count patterns and a smallest-arm single-event tail. No existing tests changed.
- Production frontend build passed with npm.cmd run build (tsc -b followed by Vite 6.4.6, Node v26.14.0). A temporary copy used the installed node_modules via a junction. Vite processed 1,577 modules in 2.63 s and emitted 186.06 kB JS (56.80 gzip), 11.76 kB CSS (3.34 gzip), 0.59 kB HTML (0.36 gzip). No clean dependency install, browser session or deployment was tested.
- Stored compute totals were 3.0553 s for screening and 19.1694 s for confirmation. Summing once per scenario avoids repeated method and band timings. Zero recorded failures in 17,076 available screening and 134,430 available confirmation method evaluations. These are correlated evaluations on shared trials. No peak memory, per-method latency, exact enumeration cost or production API throughput was measured.
- Git diff inspection showed 10 pre-existing diagnostic additions and 17 warning lines. Tracked whitespace check passed. Untracked files require separate review. No frontend or API code changes. The frontend already renders the omnibus caution and supports optional randomization.

## Risks and incomplete work

1. No calibrated general weak-null solution. Wald remains risky even at full rank. A warning cannot prevent automated consumption of an unreliable p-value. A degenerate p=1 can be mistaken for evidence of equivalence.
2. The grid is selected, not factorial. It excludes many small blocks, additional arm counts, missing outcomes, unbalanced stratum weights, richer weak-null patterns, unusual assignment mechanisms and fixed finite-population potential-outcome schedules. The runner aborts if any arm-stratum count is below two. Validation does not estimate that operational failure probability.
3. Fisher count sampling has a mathematical link to production permutations, but the study did not directly compare the two across the grid. The 399-draw results do not quantify default 9,999-draw behavior. No multi-stratum exhaustive parity test, Monte Carlo sensitivity sweep or independent second implementation of the full estimator was run.
4. Screening and confirmation share code. Raw replicate-level confirmation draws were not archived. Seeded reconstruction depends on the environment and scenario order. The older generated inputs are local artifacts. Preserve them before publishing reproducibility claims. The previous results document describes availability more strongly than the positive-rank implementation warrants.
5. No automatic validation gate, API warning-specific integration test or user-comprehension test was added. Review the dependency deprecation before upgrading. No performance regression baseline exists.

## File inventory

Paths are relative to the repository. The following separates the initial dirty state from milestone additions. Ignored runtime caches and temporary build outputs outside the project are excluded.

### Pre-existing modified or untracked files

- Modified `src/evaluation/multi_arm_design_aware_calibration.py`
- Untracked `patch_rare_event_diagnostics.py`
- Untracked `src/evaluation/analyze_rare_event_bias_covariance.py`
- Untracked `src/evaluation/analyze_rare_event_conditional.py`
- Untracked `src/evaluation/analyze_rare_event_marginal_contrasts.py`
- Untracked `src/evaluation/analyze_rare_event_sweep.py`
- Untracked `src/evaluation/analyze_rare_event_tail_concentration.py`
- Untracked `src/evaluation/analyze_rare_event_wald_distribution.py`
- Untracked `src/evaluation/multi_arm_design_aware_calibration.py.before_rare_event_diagnostics.bak`

### Milestone changes

- Modified `src/statistics/design_aware.py`
- Untracked `docs/rare_event_protocol.md`
- Untracked `docs/rare_event_results.md`
- Untracked `reports/rare_event_final_audit.md`
- Untracked `reports/rare_recalculation.csv`
- Untracked `reports/rare_stage0.csv`
- Untracked `reports/rare_stage1.csv`
- Untracked `src/evaluation/rare_recalculation.py`
- Untracked `src/evaluation/rare_validation.py`
- Untracked `tests/test_rare_validation.py`

Additional files include ignored test output `rare-tests.log` created during the milestone and this audit `reports/rare_event_final_audit.md`. Existing backup and diagnostic files remain in place.

## Research materials

- [Decision protocol](../docs/rare_event_protocol.md) and [study findings](../docs/rare_event_results.md)
- [Recalculation](rare_recalculation.csv), [screening](rare_stage0.csv) and [confirmation](rare_stage1.csv)
- Original inputs under reports/generated/rare-event-baseline-sweep/ and reports/generated/rare-event-wald-reproduction/ named multi_arm_design_aware_calibration_raw.csv.
- [Production design logic](../src/statistics/design_aware.py), [randomization](../src/statistics/multi_arm_randomization.py), [recalculation](../src/evaluation/rare_recalculation.py), [validation](../src/evaluation/rare_validation.py) and [tests](../tests/test_rare_validation.py).

### SHA-256 of audited CSVs before any checkout line-ending conversion

- rare_recalculation.csv `851e0a3d001cdcacbf4ce094b0d10b9b227794e18bcd0f1252a287eae212d092`

- rare_stage0.csv `850fc85d74990e69b2a8b32f3c8851845de328182cb92ec7aa6614f6b57f7500`

- rare_stage1.csv `e4e91caefec63bf42f18a5c195da188f1efc8e5c0c781fa947068d99a2370815`

## Proposed commit

`warn: surface sparse multi-arm Wald limitations and benchmark sharp-null alternatives`

## Proposed pull request

**Title** · Warn about rare-event Wald miscalibration and document independent validation

**Summary** · Surface constant-cell counts and sparse Wald cautions through the existing omnibus response. Preserve existing estimands and p-values. Include a reproducible three-arm benchmark and independent confirmation of the original sparse-event finding. Keep pooled and Pearson approximations research-only and Fisher explicitly opt-in.

**Evidence** · 202 Python tests passed and the production frontend compiled. Confirmation found excess Wald rejection in 8 of 20 null cells at 5%. The weak-null problem remains open. Review the scope of warnings, rank accounting, reproducibility of local inputs and ownership of pre-existing diagnostics before staging. Exclude local logs and backups.

## Resume bullets

- Evaluated three-arm binary inference across 6,000 screening and 48,000 confirmation trials, measuring rejection, power, interval coverage and estimability under two allocation designs.
- Reanalyzed 20,000 archived null trials and identified 15.86% and 16.97% Wald rejection at nominal 5% in the 6–10 event subsets at baseline 0.005.
- Added five regression cases for sparse outcomes and conditional resampling, verified a 202-test Python suite and built the TypeScript frontend.
