# Experiment Reliability: research design and current scope

## Research question

How do the project's binary two-arm and multi-arm inference procedures behave under known data-generating mechanisms, and what allocation/data-collection anomalies can be surfaced when the actual randomization design is explicitly specified?

This repository is a research prototype. It does not automatically determine whether an experiment is valid, estimate business profitability, or provide a production experimentation service.

## Current inference and audit scope

- Two-arm binary conversion comparisons by randomized assignment, with two-proportion z or Fisher exact testing under the documented expected-cell rule, Newcombe risk-difference intervals, and worst-/best-case missing-outcome identification bounds.
- Three-arm and multi-arm binary conversion comparisons with an omnibus Pearson test, planned treatment-versus-control comparisons, a separate secondary all-pairwise family, and Holm adjustment within each family.
- Diagnostics for sample allocation, assignment/exposure differences, and differential outcome missingness.
- Analyst-specified pattern-mixture missing-outcome scenarios and tipping points; assumptions are not estimated from the observed CSV.
- Reproducible Hillstrom real-data profiling and validation, with source-quality limitations and sensitivity checks documented.

## Randomization design is a required assumption

Allocation checks support `independent`, `fixed_size`, `stratified_independent`, and `blocked_fixed_size`. The caller must choose the option that matches the experiment protocol and supply the planned share or shares. Stratified and blocked modes require a nonblank `stratum` column. Fixed-size modes compare counts and deliberately return no stochastic p-value. Clustered, covariate-adaptive, rerandomized, unequal-probability, adaptive, and time-varying assignment mechanisms are outside the current implementation.

## Calibration benchmark

The dedicated benchmark crosses total sample sizes, baseline conversion rates, balanced/unbalanced allocations, null effects, positive effects, and negative effects for two-arm and three-arm scenarios. Outcomes are generated independently as Bernoulli conversions within preassigned groups. The inference functions receive only generated observed counts; ground truth remains in the benchmark harness.

Reported metrics include Type I error, directional power, Holm family-wise error for true-null planned contrasts, Newcombe confidence-interval coverage, bias, RMSE, Fisher fallback share, three-arm omnibus rejection, sparse omnibus-cell frequency, and Wilson Monte Carlo intervals. A short CI smoke run verifies code execution and output structure. Final research claims must use the retained full-run metadata and raw replicate outputs, not smoke-run percentages.

## Real-data validation

The Hillstrom campaign dataset provides a real randomized three-arm conversion example. The current uploaded source has 64,000 rows and no missing conversion outcomes. The application upload does not include a separate exposure field or authoritative proof of the exact allocation mechanism; related diagnostics must remain not run unless supported by the source protocol and data.

## Evaluation guardrails

- Keep assignment as the primary analysis grouping; exposure is diagnostic metadata.
- Never pass injected-fault labels or simulation truth into inference/audit functions.
- Preserve raw simulation replicates, seeds, configuration, and generated reports.
- Separate statistical significance from business impact; revenue, costs, and profit are not established by conversion-rate differences alone.
- Treat diagnostic alerts as investigation evidence rather than proof of root cause or experiment invalidity.
- Document methods not supported by the current code rather than approximating them with a mismatched test.
