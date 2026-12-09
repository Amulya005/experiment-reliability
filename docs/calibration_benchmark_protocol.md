# Statistical calibration benchmark protocol

## Objective

Measure how the project's binary two-arm and three-arm inference procedures behave under known Bernoulli data-generating mechanisms. The benchmark evaluates statistical operating characteristics; it does not claim that the simulation mechanisms represent every production experimentation system.

## Design grid

The runner crosses:

- Total sample sizes: 1,200 and 6,000 by default (CLI-overridable).
- Baseline conversion rates: 1% and 10% by default (CLI-overridable).
- Two-arm allocation shares: 50/50 and 70/30.
- Three-arm allocation shares: one-third per arm and 50/25/25.
- Two-arm true risk differences: zero, positive, and negative; nonzero magnitudes are bounded by the baseline so probabilities remain valid.
- Three-arm true risk-difference vectors versus control: global null, positive effects on one or both treatment arms, negative effects on each treatment arm in separate scenarios, and mixed positive/negative treatment effects.
- Repetitions: 500 per scenario by default; seed recorded in metadata.

The fixed group sizes are allocated from total N with deterministic largest-remainder apportionment. Outcomes are generated independently as Bernoulli conversions within each assigned arm. Treatment-effect parameters are absolute risk differences, not relative lifts.

## Inference evaluated

Each treatment arm is compared with the control using a two-sided pooled two-proportion z-test unless an expected 2×2 cell is below five, in which case the harness uses a two-sided Fisher exact test. The risk-difference interval is the Newcombe score interval as implemented by `statsmodels`. For three-arm scenarios, Holm adjustment is applied across the planned treatment-versus-control contrasts within each replicate. A Pearson chi-square omnibus statistic is also evaluated and sparse expected cells are recorded.

## Metrics

For each contrast:

- Type I error rate when the true risk difference is zero.
- Directional power when the true risk difference is nonzero (Holm-adjusted rejection in the true-effect direction).
- Newcombe interval coverage.
- Bias and RMSE of the estimated risk difference.
- Share of replicates using the Fisher exact fallback.

For each scenario:

- Family-wise Type I error rate across its true-null planned contrasts, when at least one null contrast exists.
- Three-arm omnibus rejection rate and share of replicates with sparse expected cells.

Wilson 95% Monte Carlo intervals accompany rejection and coverage rates. They quantify uncertainty from finite Monte Carlo repetitions, not uncertainty in any single experiment.

## Reproduction

```powershell
python -m src.evaluation.calibration_benchmark --repetitions 500 --sample-sizes 1200 6000 --baselines 0.01 0.10 --seed 20261209 --output-dir reports/generated/calibration
```

Outputs are raw contrast-level replicates, a summary CSV, configuration metadata JSON, and a Markdown report. A low-repetition smoke run is part of automated CI; it tests reproducibility and output structure, not final statistical precision. For final reporting, inspect Monte Carlo interval width and increase repetitions as needed. Do not claim 10,000 repetitions unless the generated metadata confirms it.

## Fairness and limitations

- Simulation ground truth is not supplied to the inferential functions.
- The same per-scenario generated outcomes are used for the planned comparisons within that replicate.
- The design covers fixed planned sample sizes and independent Bernoulli outcomes; it does not validate cluster dependence, covariate adjustment, sequential stopping, interference, or noncompliance.
- The sparse-cell test-selection policy is evaluated as currently implemented; this is not proof that the rule is optimal.
- Calibration under a simulation grid does not prove causal validity or guarantee error control in a different platform or randomization design.
- Report observed numerical results only after executing the benchmark and retaining its raw output and metadata.
