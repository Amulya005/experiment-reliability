# Validation run report — 2026-12-10

## Scope

This report records checks executed against the uploaded source snapshot. It distinguishes automated tests, real-data analysis, smoke benchmarks, and checks that could not be completed in this environment.

## Changes made in this validation pass

- Randomization inference now rejects negative seeds explicitly, with a clear `ValueError`, rather than allowing the NumPy random generator to fail later.
- The API query parameter validates `randomization_seed >= 0` at the request boundary.
- Added a unit test for negative and boolean seeds.
- Added an API test proving a negative seed receives HTTP 422.
- Added an independent brute-force reference test for the exact conditional randomization p-value. The reference enumerates unique arm-label permutations and independently computes the Pearson statistic; it is not a second call to the production implementation.

## Automated test results

Command:

```powershell
python -m pytest -q
```

Result: **197 passed in 17.20 seconds**.

The test suite covers core inference, diagnostics, missingness, design-aware methods, multi-arm inference, randomization inference, API adversarial cases, and calibration utilities.

## Real-data validation

Dataset: `data/raw/hillstrom.csv`

- Rows: 64,000
- Columns: 12
- Assignment groups: No E-Mail 21,306; Mens E-Mail 21,307; Womens E-Mail 21,387.
- No E-Mail conversions: 122 (0.57%)
- Mens E-Mail conversions: 267 (1.25%)
- Womens E-Mail conversions: 189 (0.88%)

Reproduced estimates:

- Mens E-Mail vs No E-Mail: risk difference +0.006805 (about +0.68 percentage points), Holm-adjusted p = 3.046447e-13.
- Womens E-Mail vs No E-Mail: risk difference +0.003111 (about +0.31 percentage points), Holm-adjusted p = 0.000157105.
- Three-arm omnibus p-value: 1.0020032e-12.
- The validation runner reported zero recovery error for its known-assumption MNAR sensitivity recovery checks.

These are observed conversion comparisons in this dataset. They are not revenue, profit, or generalizable business-impact estimates. The source does not contain actual exposure records or proof of the original randomization protocol, so no such facts should be inferred from the assignment labels.

Generated reports and JSON results are retained under `reports/generated/hillstrom-validation/`.

## Calibration smoke tests

All three smoke commands completed successfully:

1. Pooled two-/three-arm calibration: 10 repetitions, total N=400, baseline 10%.
2. Stratified/blocked binary calibration: 5 repetitions, N=240, baseline 10%, balanced allocation, complete outcomes.
3. Multi-arm design-aware calibration: 5 repetitions, N=1,200, baseline 10%, balanced and varying-by-stratum allocations, complete outcomes.

These are pipeline smoke tests only. Their small repetition counts are not adequate to make precise claims about Type I error, power, or coverage. They confirm that the runners execute and emit their expected output artifacts.

Generated smoke outputs are under `reports/generated/`.

## Frontend build status

**Not verified.** `npm ci` did not complete within the available execution window. An offline retry failed because required package tarballs were not present in the local npm cache (`ENOTCACHED`). Therefore, no claim is made that `npm run build` passes for this snapshot.

Run locally from `frontend/`:

```powershell
npm ci
npm run build
```

If `npm ci` fails because of registry/network access, resolve that separately and rerun both commands.

## Known statistical limitation retained

The existing `docs/design_aware_calibration_and_reliability.md` records a rare-event calibration failure for the covariance-aware multi-arm global Wald test: in a specific 1% baseline, N=1,200 varying-allocation null scenario, the empirical rejection rate was approximately 11.1%, above the nominal 5%.

This pass does not claim to have fixed that method. The randomization test is a distinct Fisher sharp-null procedure and must not be presented as a drop-in test of the zero-average-effect null. The rare-event Wald limitation remains a priority for a dedicated method-development and high-repetition calibration study.

## Reproducibility and claim boundaries

- Randomization inference uses assigned arm (intention-to-treat), not actual exposure.
- Exact randomization inference conditions on the observed arm counts (overall or within stratum).
- For fixed-size and blocked designs, the user must verify that observed margins match the actual protocol's planned counts.
- Missing outcomes are rejected by the randomization test; they are not silently imputed or dropped.
- Monte Carlo calibration smoke runs are not evidence of production performance.
- The uploaded snapshot did not include `.git`, so this deliverable is a source snapshot, not a Git commit or pull request.
