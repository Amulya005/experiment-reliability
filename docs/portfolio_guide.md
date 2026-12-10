# Portfolio guide: Experiment Reliability

## 30-second project summary

Built a research-oriented experiment reliability workbench combining binary and multi-arm inference, design-aware treatment-effect estimation for supported stratified/blocked experiments, allocation and data-quality diagnostics, missing-outcome sensitivity, Hillstrom real-data validation, and reproducible Monte Carlo calibration. The API also returns privacy-preserving randomized-unit integrity evidence, crude-versus-standardized comparisons, and a SHA-256 reproducibility manifest. It includes FastAPI and React + TypeScript.

## Demonstration flow

1. Open the local React app and upload the Hillstrom three-arm CSV.
2. Select `No E-Mail` as control and confirm the randomization protocol before selecting an allocation design.
3. Review the omnibus test, planned Holm-adjusted treatment-versus-control contrasts, secondary pairwise contrasts, and confidence intervals.
4. Review diagnostic statuses; missing source metadata must remain `not_run`, not be fabricated.
5. Export the JSON audit report.
6. Run the calibration benchmark and inspect the raw replicates, summary CSV, metadata, and Markdown report.

## Evidence that can be stated from the current Hillstrom run

- 64,000 assigned records across three groups.
- No missing conversion outcomes in the uploaded source extract.
- Control conversion was 122/21,306 (0.57%); Women's E-Mail was 189/21,387 (0.88%); Men's E-Mail was 267/21,307 (1.25%).
- Observed risk differences versus control were +0.31 percentage points for Women's E-Mail and +0.68 points for Men's E-Mail. Both planned treatment-versus-control comparisons remained significant after Holm adjustment in the observed analysis.
- The source upload did not contain actual exposure records. The exact planned allocation protocol was not included in the uploaded CSV; allocation and exposure checks should not be described as completed for this file.

These are descriptive and inferential results for conversion in this dataset. Do not describe them as revenue lift, profit lift, personalized treatment effects, or guaranteed campaign impact.

## Evidence to retain for a strong portfolio

- Git commit and pull request links for each substantive feature.
- CI check results and local test logs.
- Exact benchmark metadata: seed, repetitions, alpha, sample-size grid, baseline-rate grid, and output files.
- Raw benchmark replicate CSV and aggregated summary.
- Hillstrom raw-data provenance and validation protocol.
- Screenshots of the app and the JSON report with any sensitive data excluded.
- A concise limitations section explaining which randomization designs are not implemented.

## Independent reliability evidence

The current API response also provides:

- a participant-unit integrity check when `participant_id` is supplied (identifier values are never returned);
- a descriptive crude-versus-stratum-standardized comparison for supported stratified and blocked designs;
- a SHA-256 file fingerprint, analysis configuration, and package-version manifest.

The new design-aware calibration runner evaluates the stratified and blocked binary estimator under global-null, homogeneous-effect, heterogeneous-zero-average, MCAR, and outcome-dependent missingness scenarios. It reports Type I error/power only when the CMH null matches the simulated null; in the heterogeneous zero-average scenario, CMH rejection is descriptive because its null is not the zero weighted-average risk difference.

Do not describe this work as a proven improvement over Eppo, Statsig, or Optimizely. The calibration benchmark is an internal methodological evaluation, not a commercial-platform head-to-head.

## Reproduce the design-aware calibration

```powershell
python -m src.evaluation.design_aware_calibration --repetitions 500 --sample-sizes 1200 6000 --baselines 0.01 0.10 --allocation-shares 0.50 0.70 --allocation-patterns balanced varying_by_stratum --seed 20261210 --output-dir reports/generated/design-aware-calibration
```

Retain `design_aware_calibration_raw.csv`, `design_aware_calibration_summary.csv`, `design_aware_calibration_metadata.json`, and `design_aware_calibration_report.md` before reporting numerical performance.



The separate three-arm calibration runner evaluates the covariance-aware global Wald test, pairwise CMH tests, Holm adjustment, and interval coverage under the same stratified and blocked assignment scenarios:

```powershell
python -m src.evaluation.multi_arm_design_aware_calibration --repetitions 500 --sample-sizes 1200 6000 --baselines 0.01 0.10 --treatment-shares 0.50 0.70 --allocation-patterns balanced varying_by_stratum --seed 20261210 --output-dir reports/generated/multi-arm-design-aware-calibration
```

## Resume bullet template

Use only after retaining the supporting artifacts, and do not add performance claims that the benchmark does not support:

- Developed a Python/FastAPI and React-based experimentation analysis platform with two-arm and multi-arm inference, Holm-adjusted comparisons, missing-outcome sensitivity, and design-aware allocation checks.
- Built reproducible Monte Carlo evaluation across configurable sample sizes, baseline conversion rates, and arm-allocation schemes; reported Type I error, power, interval coverage, bias, RMSE, and family-wise error with Monte Carlo uncertainty intervals.
- Validated the workflow against a 64,000-row public randomized email-campaign dataset, documented data-quality limitations, and reproduced arm-level conversion comparisons.

## What not to claim

- Do not claim production deployment, production-scale latency, financial impact, or a generic experiment-validity classifier.
- Do not say the allocation or exposure diagnostic passed on Hillstrom when its required design/exposure data were absent.
- Do not report benchmark metrics until the full configured run has been executed and its metadata and raw outputs retained.
- Do not interpret an audit status as an automatic ship/no-ship decision.

## Design-aware inference capability

For stratified-independent and blocked-fixed-size experiments, the platform estimates stratum-standardized risk differences using assigned-population stratum weights, CMH pairwise score tests, stratified Wald intervals, and a covariance-aware global multi-arm test. The implementation rejects missing arm-by-stratum support rather than silently changing the target population. Pooled arm-level MNAR scenarios remain explicitly separate from this design-adjusted inference.

## Limits of design-aware inference

When arm-by-stratum support is inadequate, the audit reports `design_inference_status=not_estimable`, preserves allocation diagnostics, and labels pooled fallback summaries as context only. Do not present those pooled estimates as design-adjusted inference. Keep the limitations visible in demonstrations and portfolio claims.
