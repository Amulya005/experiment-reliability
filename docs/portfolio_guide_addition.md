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
