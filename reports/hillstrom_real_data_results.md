
# Hillstrom Email Campaign: Real-Data Analysis

## Executive Summary

This analysis compares customer conversion in the Hillstrom email-marketing experiment across three groups:

- Men's email
- Women's email
- No email (control)

Both email groups have higher observed conversion rates than the no-email group in this dataset. The men's email comparison has the larger observed lift.

The analysis uses two planned treatment-versus-control comparisons and applies a Holm correction to the two p-values. Both comparisons remain statistically significant at a family-wise alpha of 0.05.

These are dataset-specific results. Causal interpretation depends on the validity of the supplied assignment field and original experiment design.

## Dataset and Quality Checks

- Observations: **64,000**
- Columns: **12**
- Assignment groups:
  - 21,307 Mens E-Mail
  - 21,387 Womens E-Mail
  - 21,306 No E-Mail
- Missing values: **0** across the 12 columns
- Exact duplicate rows: **6,562 (10.25%)**
- Negative spending values: **0**
- Conversion recorded without a visit: **0**
- Positive spending recorded without conversion: **0**
- Conversion recorded with zero spend: **0**

The exact-duplicate count is a data-quality flag, not proof of duplicate customers or erroneous records. The available table does not establish whether repeated rows represent distinct customers with identical attributes or duplicated records. No rows were removed.

A stable customer identifier and original data documentation would be needed to resolve this question.

## Conversion Results

The primary outcome is the binary `conversion` field.

Conversion rate is conversions divided by records in the assigned group.

Absolute lift is treatment conversion rate minus control conversion rate.

Relative lift is absolute lift divided by the control conversion rate.

| Comparison | Treatment n | Conversions | Treatment rate | Control n | Control conversions | Control rate | Absolute lift | Relative lift | 95% CI for absolute lift | Raw p-value | Holm-adjusted p-value |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Mens E-Mail vs No E-Mail | 21,307 | 267 | 1.2531% | 21,306 | 122 | 0.5726% | +0.6805 pp | +118.84% | [+0.5014, +0.8641] pp | 1.5232e-13 | 3.0464e-13 |
| Womens E-Mail vs No E-Mail | 21,387 | 189 | 0.8837% | 21,306 | 122 | 0.5726% | +0.3111 pp | +54.33% | [+0.1502, +0.4745] pp | 0.0001571 | 0.0001571 |

Both comparisons are statistically significant after Holm correction at alpha = 0.05.

The confidence intervals are Newcombe-style intervals for the difference in independent proportions, reported separately from the two-sided pooled two-proportion z-tests.

## Additional Descriptive Findings

| Group | Visit rate | Mean spend per record | Total spend |
|---|---:|---:|---:|
| No E-Mail | 10.62% | $0.65 | $13,908.33 |
| Mens E-Mail | 18.28% | $1.42 | $30,311.69 |
| Womens E-Mail | 15.14% | $1.08 | $23,038.11 |

Mean spend includes zero-spend records.

These figures are descriptive, not a profitability analysis. Campaign costs, margins, customer lifetime value, and longer-term effects are not evaluated.

## Interpretation

1. The men's email group has an observed conversion rate about 0.68 percentage points above the no-email group.
2. The women's email group has an observed conversion rate about 0.31 percentage points above the no-email group.
3. Both differences remain statistically significant after correcting for the two comparisons.
4. The men's email group also has higher descriptive visit rate and mean spend in this dataset.

The secondary visit and spending outcomes are not hypothesis-tested or multiplicity-adjusted here.

## Statistical Method

- Comparisons: `Mens E-Mail` versus `No E-Mail`; `Womens E-Mail` versus `No E-Mail`.
- Primary outcome: binary `conversion`.
- Test: two-sided pooled two-proportion z-test using `statsmodels.stats.proportion.proportions_ztest`.
- Effect sizes: absolute difference in conversion rates and relative lift against the no-email rate.
- Interval: Newcombe confidence interval for the independent-proportion difference.
- Multiplicity: Holm adjustment across the two p-values at family-wise alpha 0.05.
- Analysis population: all rows in each assigned segment; no rows were removed.

## Limitations

- The available file has no stable customer identifier, so the 6,562 exact duplicate rows cannot be classified as duplicate customers or repeated records.
- The analysis assumes the supplied `segment` field represents randomized assignment and that records are independent. Verify the original randomization and data-generation documentation before making causal claims.
- Only the two conversion comparisons are adjusted here. Visit and spend summaries are descriptive.
- Statistical significance does not establish practical or economic significance. Campaign costs, margins, and longer-term outcomes are not evaluated.
- These results describe this dataset and do not establish performance for another business, customer population, or campaign.

## Reproduction

From the repository root, with dependencies installed and `data/raw/hillstrom.csv` present:

```powershell
python -m src.statistics.analyze_hillstrom
python -m src.data.profile_hillstrom
```

The analysis command prints both treatment comparisons and Holm-adjusted p-values.

The profiling command prints the dataset overview and consistency checks.
