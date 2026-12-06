# API adversarial test coverage

These tests exercise the CSV upload boundary and the full audit endpoint, not just internal Python functions.

## Injected data-quality faults

| Scenario | Construction | Expected result |
|---|---|---|
| Clean balanced experiment | Equal randomized arms, matching exposure, no missing outcomes | `no_major_issues_detected` |
| Sample-ratio mismatch | 150 treatment / 50 control while expected allocation is 50/50 | SRM `detected`; `review_required` |
| Assignment/exposure mismatch | Flip exposure for 20 of 200 records | Exposure mismatch `detected`; `review_required` |
| Differential missingness | 40% treatment outcomes missing, none missing in control | Missingness `detected`; `review_required` |
| Exposure column absent | Omit exposure data | Exposure check `not_run`; `incomplete_checks` |

## Invalid and boundary inputs

The suite also checks invalid assignment and conversion values, an arm with no observed outcomes, unsupported extra columns, non-CSV file extensions, empty uploads, configured row and byte limits, and aggregate-only API responses (no row-level records returned).

## Run

From the repository root:

```powershell
python -m pytest -q backend/tests tests
```

The generated scenario datasets are deterministic and are built in test code. They are test fixtures, not production observations.

## Interpretation

These tests show that the API behaves as expected for the listed constructed examples. They do not establish universal diagnostic sensitivity, statistical validity for every randomization design, or production readiness.
