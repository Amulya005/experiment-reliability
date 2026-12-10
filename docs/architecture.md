# Architecture

```mermaid
flowchart TD
    U[CSV upload] --> V[Schema validation and row / size limits]
    V --> I[Inference core]
    V --> A[Allocation and data-quality diagnostics]
    I --> R[Structured audit report]
    A --> R
    R --> UI[React + TypeScript results]
    R --> J[JSON export]
    SIM[Controlled generators] --> CAL[Calibration harness]
    CAL --> RAW[Raw replicate CSV]
    CAL --> SUM[Metrics and Monte Carlo intervals]
    HILL[Hillstrom source] --> PROF[Profiling and validation]
    PROF --> HREP[Real-data reports]
```

## Runtime path

1. React sends an uploaded CSV and explicit analysis parameters to FastAPI.
2. FastAPI validates the schema, row count, file size, labels, and binary outcome.
3. The inference layer analyzes outcomes by randomized assignment; exposure is diagnostic metadata and does not replace assignment for the primary comparison.
4. The audit layer evaluates only checks whose required design information is supplied.
5. The API serializes a structured report. The app does not persist the uploaded CSV in a database.

## Research path

The simulation generators retain known ground truth for evaluation. The analysis and audit routines receive only observed data. Separate scripts run simulation performance benchmarks and Hillstrom real-data validation. Generated reports retain seeds and configuration so numerical results can be reproduced.

## Trust boundaries

- Ground truth and fault-injection metadata must never be passed into the audit routines.
- Planned allocation and randomization design are analyst-supplied configuration, not inferred from observed assignment counts.
- Missing-outcome conversion assumptions are analyst inputs and must be labeled as scenarios.
- Audit findings are not a composite validity score or automatic ship/no-ship decision.

## Design-aware inference path

For stratified-independent and blocked-fixed-size uploads, the inference layer computes within-stratum complete-case rates, standardizes them to the assigned-population stratum distribution, and returns CMH pairwise score tests, stratified weighted-risk-difference intervals, and a covariance-aware multi-arm Wald test. It requires at least two observed outcomes per arm in every stratum and reports the p-value and interval procedures separately. Pooled independent and fixed-size modes retain the pooled estimator.

## Non-estimable design-adjusted inference

When a valid stratum column has inadequate arm-by-stratum support, the inference function reports a not-estimable condition. The audit layer still returns allocation diagnostics and a clearly labeled pooled fallback with `design_inference_status=not_estimable`; the fallback is context only, not design-adjusted inference. Missing or blank strata remain validation errors.
