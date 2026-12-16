# Rare-event inference hardening

This supplements the [checkpoint](rare_event_final_audit.md). The original screening, confirmation and recalculation CSVs were retained. The study below uses new scenarios. It is exploratory and provides no independent confirmatory holdout for the new bootstrap.

**The universal sparse weighted weak-null calibration problem remains unresolved. The restricted bootstrap is exploratory and is not a production correction.** See the [reproduction guide](../docs/rare_event_reproduction.md) for commands that preserve the archived outputs.

## Decision and API contract

Keep the existing weighted Wald inference and explicitly optional sharp-null randomization. No automatic replacement or event cutoff was added. The [API contract](../docs/multi_arm_analysis.md#machine-readable-reliability) separates the requested target, reference, reasons and usable p-value. The UI suppresses degenerate and fallback p-values and fallback intervals. Legacy fields remain readable, so consumers that ignore reliability can still misinterpret them. Treat missing metadata from old servers as unknown. No status is a calibration certificate.

Direct design-aware estimators retain their typed exception for insufficient support. The audit endpoint returns diagnostic-only pooled summaries for an empty or singleton arm-stratum where each arm still has an observation overall. A globally unobserved arm remains a validation error. Missing outcomes trigger complete-case caution and are rejected for Fisher inference. API tests exercise both outcomes, unequal support, constant outcomes, out-of-space effects and a positive variance p=1. Missingness was evaluated as an operational input, without simulating selection mechanisms or demonstrating unbiased complete-case inference.

## Weak-null extension

[Full results](rare_weak_extension.csv) contain 40 method rows with all-trial rejection rates, pointwise Wilson limits, availability and method seconds. Run python -m src.evaluation.rare_weak_extension. The experiment has 20,000 new trials, 2,000 per setting and design. The independent binomial model conditions on observed counts. Stratum weights are (.2,.3,.5). Arm shares by stratum are (.5,.3,.2), (.2,.4,.4), (.4,.2,.4), fixed or independently multinomial. All realized cells had at least two units. NumPy SeedSequence([593817, design, index]).spawn(2) separates sampling from the bootstrap. Design 0 denotes blocked and 1 denotes independent.

Multiply the baseline by (.5,1,1.2), (1.5,1,.8) and (.5,2,.6) for control, A and B across strata. Each weighted multiplier is one. A positive lift adds the specified amount to all A risks. The zero-lift null allows within-stratum differences. No sharp-null test is used for this comparison.

| Index | N | Baseline | Lift | Wald | Projected box | Hoeffding | Restricted bootstrap |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0 | 600 | .003 | 0 | .20 / .25 | 0 / 0 | 0 / 0 | .05 / 0 |
| 1 | 1200 | .010 | 0 | 8.05 / 7.35 | 0 / 0 | 0 / 0 | 3.50 / 3.50 |
| 2 | 5000 | .050 | 0 | 4.75 / 5.55 | 0 / 0 | 0 / 0 | 4.10 / 5.25 |
| 3 | 1200 | .010 | .012 | 20.20 / 20.25 | 0 / 0 | 0 / 0 | 24.15 / 24.85 |
| 4 | 5000 | .003 | .040 | 100 / 100 | 91.45 / 89.60 | .55 / .50 | 100 / 100 |

Entries give blocked / independent rejection percentages at 5%. Unavailable trials count as non-rejections. At index 1 the 95% intervals for Wald were 6.94-9.32% and 6.29-8.58%, and for bootstrap 2.78-4.40% in both designs. At nominal 1% Wald rejected 1.75% and 2.45% versus .15% in both bootstrap runs. At index 3 bootstrap power at 1% was 7.95% and 7.55%. The conservative projection had 45.85% and 47.40% power at 1% in the large-lift setting. A zero count among 2,000 has a Wilson upper limit near .19%.

### Why these methods

1. **Constrained feasibility over nuisance risks.** For K binomial arm-stratum cells form equal-tail Clopper-Pearson intervals with tail probability alpha/(2K). The union bound gives simultaneous coverage at least 1-alpha conditional on counts. Each arm's feasible weighted mean is the weighted sum interval because weights are nonnegative and the box is convex. Reject only if the largest lower endpoint exceeds the smallest upper endpoint. Under the weighted null the true common risk belongs to every projected interval whenever the box covers. This gives a conservative finite-sample test for the stated model even with boundary probabilities. It does not claim exact coverage for arbitrary fixed potential outcomes. Maximizing exact tail probabilities over the full constrained nuisance space would need certified global optimization. A local optimizer could underestimate the supremum.
2. **Hoeffding bound.** Conditional on independent bounded responses let S_j be the sum of squared weights times (1/n_jh + 1/n_0h). A two-sided bound for contrast j is 2 exp(-2 b_j squared / S_j). Multiply the minimum bound by the number of contrasts and cap at one. Dependence through the shared control does not invalidate the union bound. A boundary regression test caught use of the maximum bound in an initial calculation. Only this method was recomputed with the corrected minimum. The saved CSV contains the corrected values.
3. **Restricted parametric bootstrap.** Let each empirical weighted risk be m_j and their mean be m. Move the vector of arm risks toward all zeros when m_j exceeds m, or all ones when below, by the fraction needed to reach m. This feasible null estimate allows heterogeneity and is consistent under a fixed interior null as cell sizes grow. Simulate independent binomial counts there and compare the range of weighted arm means using 999 draws, inclusive ties and (hits+1)/1000. At fixed interior risks, the centered vector has a Gaussian limit and the restricted fit consistently estimates its covariance. The range is invariant to the common mean. These arguments can fail when expected events stay bounded, fitted cells approach boundaries or support vanishes. The plus-one convention cannot confer exactness on plug-in resampling.
4. **Studentized permutation.** Permuting labels without a sharp null changes the nuisance distribution. Studentization could yield a pivotal large-sample reference with consistent full-rank covariance both before and after permutation. Constant cells and random rank undermine that justification here. No sparse finite-sample guarantee or additional studentized permutation experiment is claimed.

The bounds have defensible scope but little power for modest effects. The restricted bootstrap shows substantial conservatism in sparse settings and lacks uniform validation. None of the new weak-null candidates was promoted to production. The general weighted weak-null calibration problem remains open.

## Exact and Monte Carlo parity

Run python -m src.evaluation.rare_parity. The [parity report](rare_randomization_parity.csv) contains seeds, inclusive hits, exact rational tails, tie mass, elapsed time and Wilson intervals for the underlying sampled tail. The independent reference enumerates unique arm-label strings with equal probability within each group, placing successes first by symmetry. A second enumeration weights event vectors by the product of binomial coefficients choose(n_j,x_j) divided by choose(N,E). Convolving local rational Pearson distributions gave identical laws. Production exact enumeration matched inclusive tail counts and ties under both supported designs on all five cases. The reference is deliberately limited to tiny groups. The assignment laws require independent exchangeable groups conditional on counts.

| Case | Joint assignments | Exact tail | Tie probability |
|---|---:|---:|---:|
| Unequal groups | 1800 | 1/25 | 2/75 |
| Empty cell | 12 | 1/4 | 1/6 |
| All statistics tied | 540 | 1 | 1 |
| Constant outcomes within groups | 144 | 1 | 1 |
| Rare tail | 8100 | 1/25 | 1/25 |

Production Monte Carlo shuffles labels. The count sampler allocates events sequentially by the hypergeometric law. Both use (hits+1)/(draws+1) and count ties. Independent streams need not agree draw by draw. All 30 pointwise Wilson intervals for hits/draws included the exact tail. One stream per case, method and draw count assesses sensitivity, without certifying a repeated-run coverage rate.

| Draws | Largest absolute error, labels | Largest absolute error, counts |
|---:|---:|---:|
| 399 | .0175 | .0075 |
| 999 | .0190 | .0100 |
| 9999 | .0035 | .0021 |

For the unequal case, label estimates .0400, .0510 and .0415 crossed the strict .05 decision boundary. The label runs took 6.89 s total and count runs .022 s on these small inputs. This excludes exact reference construction. The count path remains a research implementation. Timings do not establish production throughput.

## Small-support stress

The [support CSV](rare_small_support.csv) uses scenario(2, 2000, design, 0, 12, .1, True, True, "sharp") from src.evaluation.rare_validation for design 0 and 1. Root seed 859712 and stage 2 separate these streams from the checkpoint. Each trial has two groups of six. The unsupported column counts trials with at least one cell below two. Empty_cells counts trials with any absent arm-stratum. Deficient counts supported trials with Wald rank below two. Outside_space records projection failures separately from numerical failures.

All 2,000 blocked trials and 1,983 independent trials lacked Wald support. Of the latter, 1,336 had empty cells. Only 11 independent and zero blocked Wald tests were available. These zeros in rejection rates cannot establish calibration. Pearson rejection at 5% was 8.10% and 7.95% versus Fisher .40% and .30%. During stress testing score availability incorrectly inherited pooled availability. The corrected calculation uses informative local margins and reports 1,461 independent score tests versus 499 pooled tests. No recorded numerical failures occurred. The checkpoint grid was left untouched.

## Verification

225 Python tests passed with no failures or skips and one existing Starlette TestClient deprecation warning in 20.65 s. Production TypeScript and Vite build passed using installed dependencies in a temporary copy. Vite processed 1,577 modules in 2.60 s. No browser interaction, deployment or independent confirmation of the new weak-null candidates was performed.
