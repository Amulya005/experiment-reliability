## Independent reliability and research validation

The project is positioned as an **independent experiment audit and statistical reliability workbench**, not a replacement feature-flag or experiment-delivery platform.

- **Independent unit-integrity audit:** if `participant_id` is supplied and represents the randomized unit, repeated identifiers, cross-stratum reuse and conflicting assignments are flagged. Identifier values are never returned and rows are never silently deduplicated. Binary stratified/blocked allocation checks can use a separate planned treatment share for each stratum.
- **Crude-versus-standardized second opinion:** for supported stratified and blocked analyses, the API shows crude arm-rate differences beside effects standardized to the assigned-population stratum distribution. This is a descriptive comparison, not a claim that one result is universally superior.
- **Reproducibility manifest:** each analysis response includes a SHA-256 digest of the exact uploaded file bytes, row/column metadata, analysis configuration, and core software versions. Uploaded CSV contents are not persisted.
- **Design-aware calibration:** separate Monte Carlo benchmarks evaluate the stratified/blocked binary estimator and three-arm covariance-aware estimator. They report aligned-null Type I error/power, pairwise Holm error where applicable, confidence-interval coverage, estimability/rank, bias, RMSE, and comparison with a crude pooled reference. They test complete outcomes, MCAR, and outcome-dependent missingness.

See [docs/design_aware_calibration_and_reliability.md](docs/design_aware_calibration_and_reliability.md) for the method, assumptions, reproduction command, and claim boundaries.
