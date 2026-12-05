# Experiment Reliability Core — Installation and Use

This is a complete, runnable core implementation for the existing
`Amulya005/experiment-reliability` repository. It is an overlay: copy these
folders and files into the root of your existing clone. It does not include or
replace the existing Hillstrom CSV, Hillstrom analysis, or the existing Git
history.

## 1. Back up and install

From PowerShell, open your existing project directory:

```powershell
cd C:\DataScienceProjects\experiment-reliability
```

Create a backup before replacing files:

```powershell
Copy-Item . ..\experiment-reliability-backup -Recurse -Force
```

Extract the ZIP somewhere convenient. Copy the ZIP's `src`, `tests`, and
`docs` folders into the existing repository root, allowing these new/updated
files to be merged. Copy `requirements-core.txt` and `INSTALL_GUIDE.md` too.
Do not delete `data/raw/hillstrom.csv`, `src/data/profile_hillstrom.py`,
`src/statistics/analyze_hillstrom.py`, or your existing reports.

## 2. Install dependencies

Activate your existing environment and install the core requirements:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-core.txt
```

The core requires NumPy, pandas, SciPy, Statsmodels, and pytest.

## 3. Run all tests

From the repository root:

```powershell
python -m pytest tests -v
```

## 4. Run the benchmark

A development run uses 250 repetitions per scenario and 5,000 users per
experiment by default:

```powershell
python -m src.experiments.run_benchmark
```

For a smaller quick check:

```powershell
python -m src.experiments.run_benchmark --repetitions 50 --n-users 3000
```

For a more stable evaluation (more compute time):

```powershell
python -m src.experiments.run_benchmark --repetitions 5000 --n-users 10000
```

The benchmark writes:

- `reports/benchmark_simulation_results.csv` — one row per simulation.
- `reports/benchmark_summary.csv` — power or Type I error, bias, RMSE, CI
  coverage, and Wilson Monte Carlo intervals.
- `reports/diagnostic_detection_summary.json` — detection metrics for the
  injected anomalies. These are not measures of experiment validity.

## 5. Run the repeated-peeking demonstration

```powershell
python -m src.experiments.run_peeking --repetitions 1000 --n-users 10000
```

This compares ordinary unadjusted p-value checks at 25%, 50%, 75%, and 100%
completion with a single fixed-horizon test. It deliberately demonstrates an
invalid repeated-testing workflow. It is not a sequential-testing solution.

## 6. Interpret the outputs carefully

- The primary treatment effect is an intention-to-treat (ITT) risk difference:
  conversion rate among users assigned treatment minus conversion rate among
  users assigned control.
- The test is a two-sided two-proportion z-test; the interval is a Newcombe
  interval for a difference in proportions. They are related but distinct
  procedures, so near the alpha boundary their conclusions need not match
  exactly.
- Missing outcomes are excluded from the complete-case rate calculation and
  are reported by arm. When missingness depends on treatment or conversion,
  complete-case estimates can be biased. The diagnostic is a warning, not a
  correction for missing data.
- SRM uses an exact two-sided binomial test and assumes independent Bernoulli
  assignment at the configured allocation probability. A blocked or fixed-size
  randomization design needs a design-matched check instead.
- Exposure mismatch is reported as a direct data discrepancy. Assignment,
  not exposure, remains the primary analysis grouping.
- A diagnostic alert is evidence to investigate. It does not prove the cause,
  prove the effect estimate is biased, or automatically make an experiment
  invalid.
- For the simulated exposure-leakage scenario, exposure is flipped
  symmetrically with probability q. The known ITT effect is therefore
  `(1 - 2q) * exposure_effect`. The code evaluates bias and RMSE against this
  assignment-based estimand.
- Monte Carlo Wilson intervals quantify simulation uncertainty in an estimated
  rate. They do not account for uncertainty or misspecification in the chosen
  data-generating mechanisms.
- The real Hillstrom analysis remains a separate observationally documented
  dataset analysis; synthetic benchmark results must not be presented as
  measured Hillstrom results or business impact.

## 7. Git workflow

After testing, inspect the exact changes:

```powershell
git status
git diff --stat
git diff
```

Then stage only the intended files. Do not use `git add .` without reviewing
what it stages.
