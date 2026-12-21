# Hillstrom real-data validation protocol

## Why this dataset

Use the Hillstrom MineThatData E-Mail Analytics Challenge: 64,000 customers were assigned to three campaign arms (Mens E-Mail, Womens E-Mail, No E-Mail control), with outcomes tracked after the campaign. The original author published the challenge in March 2008. References:

- Kevin Hillstrom, [MineThatData E-Mail Analytics and Data Mining Challenge](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html)
- [TensorFlow Datasets Hillstrom catalog](https://www.tensorflow.org/datasets/catalog/hillstrom)
- [scikit-uplift Hillstrom dataset documentation](https://www.uplift-modeling.com/en/latest/api/datasets/fetch_hillstrom.html)

### Optional local data

Follow the dataset download link on [Kevin Hillstrom’s MineThatData post](https://blog.minethatdata.com/2008/05/best-answer-e-mail-analytics-challenge.html). Check the publisher’s terms first. If the link is unavailable, request access directly from the publisher. Save your authorized CSV as `data/raw/hillstrom.csv` locally. Never commit or mirror it. Default tests use synthetic fixtures. The [historical aggregate report](../reports/hillstrom_real_data_results.md) remains available without the CSV.

For an optional loopback-only browser check, run these commands at the repository root in PowerShell. The final command restores the six simulated demos.

~~~powershell
docker compose -f docker-compose.yml -f docker-compose.hillstrom.yml up -d --build --force-recreate --wait
$env:E2E_URL = "http://127.0.0.1:8080"
$env:E2E_HILLSTROM = "1"
try { npm.cmd --prefix frontend run e2e } finally {
  Remove-Item Env:E2E_HILLSTROM
  docker compose up -d --force-recreate --wait
}
~~~


## What counts as messy in this source

The checked-in source has no native missing cells, but it includes exact repeated rows, no stable customer identifier, a three-arm assignment structure, categorical values that should be checked rather than silently normalized, and spend with a very large zero mass and a long positive tail. These are real-data integrity and modeling constraints. The duplicate rows cannot be classified as duplicate customers without an identifier, so all raw rows remain in the primary analysis.

The script reports missingness by column, exact duplicate count, category values, binary-domain violations, logical consistency checks, zero/positive/negative spend counts, and spend quantiles. It never mutates the original frame.

## Primary validation

Run two separate binary contrasts: Mens E-Mail vs No E-Mail and Womens E-Mail vs No E-Mail. This matches the app's two-arm interface without pooling two different creatives into one treatment. `segment` is mapped to `assigned_treatment`; `conversion` is mapped to `converted`. The source has no observed exposure field, so exposure matching must not be inferred from assignment.

For each contrast:

1. Run the project's existing complete-case binary inference and Newcombe interval.
2. Independently recompute the pooled two-proportion z statistic and p-value using the closed-form pooled standard error.
3. Compute a two-sided Fisher exact p-value as a robustness comparison.
4. Apply Holm correction to the two planned treatment-vs-control conversion p-values.
5. Repeat the effect estimate after dropping exact duplicate rows only as a sensitivity analysis. Do not make the deduplicated result primary.

## Controlled MNAR software stress test

The real source has fully observed `conversion`, so real missing-outcome behavior cannot be inferred from this dataset. To validate the MNAR implementation, the script copies each binary contrast and hides outcomes using an outcome-dependent mechanism: 70% missing probability for converters and 8% for non-converters. The original outcome values are retained by the benchmark only as known ground truth.

The script calculates the realized conversion fraction among masked records in each arm and passes those oracle values to `run_mnar_sensitivity`. Recovery of the full-data risk difference checks the arithmetic and integration. These oracle rates are not available in real missing-data problems. In practice, users must provide defensible assumptions and inspect a range of values rather than relying on an unobservable true rate.

The script also verifies the default 121-point (11 × 11) grid and reports the treatment tipping point conditional on the realized control-arm assumption.

## Reproduce

```powershell
python -m src.evaluation.hillstrom_validation --data data/raw/hillstrom.csv --output-dir reports/generated
python -m src.evaluation.analyze_hillstrom_multi_arm --data data/raw/hillstrom.csv --output-dir reports/generated
python -m pytest -q tests/test_hillstrom_validation.py tests/test_hillstrom_multi_arm.py
```

Outputs:

- `reports/generated/hillstrom_validation_results.json`
- `reports/generated/hillstrom_validation_results.md`

The generated report is intended to be inspected alongside the code and source data, not treated as a production benchmark.

## Limitations

- The original assignment design and whether allocation was Bernoulli, fixed-size, or otherwise constrained should be confirmed before interpreting an SRM p-value.
- The source has no exposure column, so assignment/exposure mismatch is not testable.
- Identical rows may be distinct customers with identical observed fields; no customer ID exists to settle this.
- MNAR masking is an explicit simulation on the real rows, not a naturally occurring missingness pattern in the raw source.
- Spend is profiled but not modeled as profit. No margin, campaign cost, lifetime value, or follow-up-period economics are available here.
- Two-week dataset results do not establish present-day campaign performance or external validity.
- The challenge CSV has no machine-readable license statement. Keep visible attribution and verify the original terms before redistributing the raw file.
