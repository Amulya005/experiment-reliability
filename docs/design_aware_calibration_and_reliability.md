# Design-aware calibration and reliability workbench

## Purpose

This extension evaluates the repository's stratified and blocked binary inference procedures under controlled Monte Carlo mechanisms and exposes independent data-integrity/provenance evidence in the API response.

It does not claim to reproduce the algorithms of Eppo, Statsig, or Optimizely. The pooled reference in this benchmark is the repository's own crude pooled risk difference, not a commercial product's output.

## Calibration design

The binary benchmark and the companion three-arm benchmark cross:

- `stratified_independent` assignment, where treatment is assigned independently within fixed strata using the declared share;
- `blocked_fixed_size` assignment, where arm counts are fixed within each stratum using deterministic largest-remainder apportionment;
- four strata with population shares 10%, 20%, 30%, and 40%, and different baseline conversion probabilities;
- configurable total sample sizes, baseline conversion parameters, overall treatment allocation shares, balanced or varying-by-stratum allocation patterns, repetitions, alpha, and seed;
- a global sharp null, a homogeneous positive effect, and a heterogeneous effect vector with a zero weighted average;
- complete outcomes, 10% MCAR outcomes, and outcome-dependent missingness with `P(missing|Y=0)=0.05` and `P(missing|Y=1)=0.30` in both arms.

## Estimand and inference

The effect estimator is the sample-population-standardized complete-case risk difference, with stratum weights equal to the assigned-population shares `N_h/N`. Its confidence interval uses the same separate stratified weighted Wald variance as the production implementation.

The p-value is a two-sided Cochran-Mantel-Haenszel score test of no within-stratum arm/outcome association. Under effect heterogeneity, that null is not equivalent to a zero weighted-average risk difference. In the heterogeneous zero-average scenario, the CMH rejection rate is descriptive and must not be labelled Type I error or power.

The pooled crude risk difference is reported as a descriptive reference. The varying-by-stratum scenario preserves the configured overall treatment share but changes each stratum's allocation share, so the crude pooled contrast can weight stratum effects differently from the prespecified assigned-population-standardized estimand. It is not a head-to-head commercial-platform benchmark.

## Metrics

For each scenario, the output reports the CMH operating characteristic where its null is aligned with the data-generating process, Monte Carlo Wilson intervals, weighted-risk-difference confidence-interval coverage, interval estimability, bias, RMSE, and pooled crude-reference bias/RMSE.

Outcome-dependent missingness is intentionally used to measure how complete-case estimation can be biased. It is not a correction method. The existing analyst-specified missing-outcome sensitivity workflow remains separate.

## Reproduction

```powershell
python -m src.evaluation.design_aware_calibration --repetitions 500 --sample-sizes 1200 6000 --baselines 0.01 0.10 --allocation-shares 0.50 0.70 --allocation-patterns balanced varying_by_stratum --seed 20261210 --output-dir reports/generated/design-aware-calibration
```

Retain the raw replicate CSV, summary CSV, metadata JSON, and report. The metadata records the scenario seeds and data-generating assumptions. Increase repetitions until Monte Carlo intervals are sufficiently narrow for the claim being made.

## Multi-arm calibration

The companion `src.evaluation.multi_arm_design_aware_calibration` runner evaluates the covariance-aware global Wald test for the vector of two weighted standardized treatment-versus-control effects, the two planned pairwise CMH tests, Holm adjustment, pairwise weighted-Wald coverage, covariance rank/estimability, and effect bias/RMSE. It uses three arms under the same stratified-independent and blocked-fixed-size designs, balanced or varying-by-stratum assignment shares, and the same missingness mechanisms. The global Wald test is assessed against the zero vector of weighted standardized risk differences. The pairwise Holm any-rejection rate is labelled a family-wise error rate only under the complete global null; under alternatives it is descriptive, not FWER.

Run it with:

```powershell
python -m src.evaluation.multi_arm_design_aware_calibration --repetitions 500 --sample-sizes 1200 6000 --baselines 0.01 0.10 --treatment-shares 0.50 0.70 --allocation-patterns balanced varying_by_stratum --seed 20261210 --output-dir reports/generated/multi-arm-design-aware-calibration
```

## Observed multi-arm calibration limitation (December 10, 2026)

A 2,000-repetition follow-up under a rare-event scenario found that the current covariance-aware asymptotic global Wald test was anti-conservative in this part of the design grid. With total N=1,200, a 1% baseline, 50% overall treatment allocation varying by stratum, and complete outcomes, its empirical rejection rate under the global zero-effect null was 11.10% for stratified-independent assignment (Monte Carlo Wilson 95% interval 9.80%–12.55%) and 11.15% for blocked fixed-size assignment (9.84%–12.60%). In the same scenarios, the pairwise Holm any-rejection rate was 4.35% and 4.70%, respectively.

This is a measured limitation, not evidence of superiority. The current multi-arm global Wald p-value should be interpreted cautiously for sparse/rare-event strata. The implementation reports sparse expected cells, but further work is needed on small-sample calibration (for example, a pre-specified randomization-based or other design-valid alternative) before treating the global test as reliably calibrated across the full parameter space. Do not report the global Wald test as uniformly 5%-calibrated.

Reproduction settings: `repetitions=2000`, `sample_sizes=(1200,)`, `baselines=(0.01,)`, `treatment_shares=(0.50,)`, `allocation_patterns=("varying_by_stratum",)`, `missingness_scenarios=("complete_outcomes",)`, `seed=20261210`. The matching raw replicates, summary, metadata, and report are retained in the accompanying `rare_event_followup_2000` evidence folder.

## Independent audit evidence

If the uploaded CSV contains `participant_id`, the API checks for repeated identifiers, identifiers that appear under multiple assigned arms, and identifiers that occur in multiple strata when a `stratum` column is present. The column must represent the actual randomized unit. The API never returns identifier values and does not silently deduplicate rows.

For binary stratified/blocked audits, `expected_allocation_by_stratum` may be supplied as a JSON object mapping every exact stratum label to its planned treatment share (for example `{"East":0.75,"West":0.25}`). This overrides the single overall allocation ratio for the allocation diagnostic. The keys must exactly match the observed strata.

The reproducibility manifest contains a SHA-256 hash of the exact uploaded file bytes, row/column metadata, analysis configuration, and core software versions. The API does not persist the uploaded CSV. Retain the original file to reproduce the run and verify the hash.

For stratified and blocked analyses, the API also presents crude arm-rate differences beside the design-standardized effects. These values can differ because they use different stratum weighting. This is a descriptive second opinion, not a formal test that one estimator is universally better.

## Claim boundaries

Do not claim that this project is more efficient or more statistically accurate than a commercial product without a controlled, fair, reproducible, like-for-like benchmark using access to comparable outputs and matching estimands. The work can be described as an independent statistical audit and validation workbench, not a replacement experimentation platform.
