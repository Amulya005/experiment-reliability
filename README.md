
# Experiment Reliability Core

A Python research project for evaluating A/B test inference and auditing common experiment-data quality problems using controlled, reproducible simulations.

## Current Implementation

The repository currently includes:

- Intention-to-treat (ITT) analysis of binary conversion outcomes using assignment as the analysis group.
- Two-sided two-proportion testing for adequately populated 2x2 tables and Fisher's exact testing when any expected cell count is below five.
- Newcombe confidence intervals for the absolute conversion-rate difference.
- Diagnostics for sample-ratio mismatch (SRM), assignment/exposure mismatch, and differential outcome missingness.
- Controlled clean, SRM, exposure-leakage, differential-missingness, and compound simulation scenarios.
- Evaluation of Type I error, directional power, bias, RMSE, confidence-interval coverage, and diagnostic detection metrics.
- A repeated-peeking demonstration showing the risk of unadjusted repeated fixed-sample testing.
- Hillstrom email-campaign analysis using a real-world dataset.
- Dataset profiling and logical consistency checks.
- Automated unit and reproducibility tests.

This is a research prototype. Diagnostic alerts are evidence for investigation, not automatic proof that an experiment is invalid. Synthetic benchmark results must not be described as production performance or measured business impact.

## Research Question

Can an automated experiment-auditing workflow identify common data and design anomalies and communicate evidence that helps analysts assess the reliability of A/B test conclusions?

## Repository Structure

```text
experiment-reliability/
├── data/
├── notebooks/
├── src/
│   ├── data/
│   ├── statistics/
│   ├── experiments/
│   ├── auditing/
│   └── evaluation/
├── tests/
├── reports/
├── docs/
├── dashboard/
├── api/
├── requirements.txt
├── requirements-core.txt
└── README.md
```

## Setup

Python 3.11 or newer is recommended.

```powershell
git clone https://github.com/Amulya005/experiment-reliability.git
cd experiment-reliability
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-core.txt
```

## Run the Tests

```powershell
python -m pytest -q
```

## Run the Benchmark

```powershell
python -m src.experiments.run_benchmark
```

## Run the Repeated-Peeking Demonstration

```powershell
python -m src.experiments.run_peeking --repetitions 1000 --n-users 10000
```

## Run the Hillstrom Real-Data Analysis

The Hillstrom dataset must be available at `data/raw/hillstrom.csv`.

Run the statistical analysis:

```powershell
python -m src.statistics.analyze_hillstrom
```

Run the dataset profiler and consistency investigation:

```powershell
python -m src.data.profile_hillstrom
```

The profiler reports:

- Dataset shape and data types.
- Exact duplicate rows.
- Missing values.
- Categorical distributions.
- Numeric distributions.
- Binary column values.
- Assignment group counts.
- Spending distributions.
- Conversion and visit consistency.
- Spending by conversion and experiment group.
- Logical validation checks.

See [reports/hillstrom_real_data_results.md](reports/hillstrom_real_data_results.md) for the recorded results, data-quality notes, statistical methods, and limitations.

## Documentation

- [INSTALL_GUIDE.md](INSTALL_GUIDE.md): Additional commands and output descriptions.
- [docs/benchmark_methodology.md](docs/benchmark_methodology.md): Simulation assumptions and evaluation design.
- [reports/hillstrom_real_data_results.md](reports/hillstrom_real_data_results.md): Hillstrom dataset analysis.

## Interpreting Results

The checked-in benchmark reports are reproducible outputs from the documented synthetic data-generating mechanisms. They quantify behavior under those assumptions only.

Monte Carlo intervals describe simulation uncertainty; they do not establish whether the simulation mechanisms represent a real experimentation platform.

The SRM diagnostic assumes independent Bernoulli assignment at the configured allocation probability. Experiments using fixed-size, blocked, clustered, or stratified randomization require design-matched diagnostics.

The primary analysis excludes missing outcomes from complete-case conversion rates and reports missingness separately. Complete-case estimates can be biased when missingness depends on treatment or outcome; the current implementation flags this risk but does not correct it.

## Current Limitations and Next Research Steps

- Evaluate test calibration over a broader grid of sample sizes, baseline rates, and effect sizes, including sparse outcomes.
- Compare the current screening-based test-selection policy with randomization-based and other inferential procedures.
- Add sensitivity analyses for missing-not-at-random outcomes.
- Extend randomization diagnostics for blocked, stratified, and fixed-size assignment.
- Evaluate diagnostic thresholds on additional fault mechanisms and independent simulation scenarios.
- Add runtime and scalability measurements before making performance claims.

## Reproducibility

Simulation functions accept explicit random seeds. Tests cover core calculations, validation, controlled scenarios, diagnostics, and deterministic benchmark smoke runs.

The full benchmark reports are generated by:

```powershell
python -m src.experiments.run_benchmark
```

## License

License to be determined.
