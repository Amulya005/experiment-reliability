
# Experiment Reliability Core

A Python research project for evaluating A/B test inference and auditing common experiment-data quality problems using controlled, reproducible simulations.

## Current implementation

The repository currently includes:

- Assignment-based complete-case analysis of binary conversion outcomes. Conversion rates, tests, and Newcombe confidence intervals use observed outcomes only.
- Two-sided two-proportion testing for adequately populated 2x2 tables and Fisher's exact testing when any expected cell count is below five.
- Newcombe confidence intervals for the absolute conversion-rate difference.
- Worst-case and best-case identification bounds for the treatment-minus-control risk difference using all randomized participants. These are not confidence intervals.
- Diagnostics for sample-ratio mismatch (SRM), assignment/exposure mismatch, and differential outcome missingness.
- Controlled clean, SRM, exposure-leakage, differential-missingness, and compound simulation scenarios.
- Evaluation of Type I error, directional power, bias, RMSE, confidence-interval coverage, and diagnostic detection metrics.
- A repeated-peeking demonstration showing the risk of unadjusted repeated fixed-sample testing.
- Automated unit and reproducibility tests.

This is a research prototype. Diagnostic alerts are evidence for investigation, not automatic proof that an experiment is invalid. Synthetic benchmark results must not be described as production performance or measured business impact.

## Research question

Can an automated experiment-auditing workflow identify common data and design anomalies and communicate evidence that helps analysts assess the reliability of A/B test conclusions?

## Repository structure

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

Run the tests:

```powershell
python -m pytest -q
```

Run the benchmark:

```powershell
python -m src.experiments.run_benchmark
```

Run the repeated-peeking demonstration:

```powershell
python -m src.experiments.run_peeking --repetitions 1000 --n-users 10000
```

See [INSTALL_GUIDE.md](INSTALL_GUIDE.md) for additional commands and output descriptions, and [docs/benchmark_methodology.md](docs/benchmark_methodology.md) for assumptions and evaluation design.
## Hillstrom Real-Data Analysis

The Hillstrom dataset must be available at `data/raw/hillstrom.csv`.

Run the statistical analysis:

```powershell
python -m src.statistics.analyze_hillstrom
```

## Dataset Profiling

Run the dataset profiler and consistency investigation:

```powershell
python -m src.data.profile_hillstrom
```

## Interpreting results

The checked-in reports are reproducible outputs from the documented synthetic data-generating mechanisms. They quantify behavior under those assumptions only. Monte Carlo intervals describe simulation uncertainty; they do not establish whether the simulation mechanisms represent a real experimentation platform.

The SRM diagnostic assumes independent Bernoulli assignment at the configured allocation probability. Experiments using fixed-size, blocked, clustered, or stratified randomization require design-matched diagnostics.

The primary binary-outcome comparison is a complete-case analysis by randomized assignment. Missing outcomes are excluded from conversion rates, tests, and Newcombe confidence intervals but remain in assigned-population counts. Complete-case results are not automatically unbiased ITT estimates, particularly when missingness is related to treatment assignment or outcome. Worst-/best-case identification bounds use all randomized participants by assigning missing binary outcomes to opposing extremes. These are identification bounds, not confidence intervals or a correction for missingness; they do not establish which missing-outcome scenario is true.

## Current limitations and next research steps

- Evaluate test calibration over a broader grid of sample sizes, baseline rates, and effect sizes, including sparse outcomes.
- Compare the current screening-based test-selection policy with randomization-based and other inferential procedures.
- Extend beyond worst-/best-case identification bounds with parameterized missing-not-at-random and tipping-point analyses.
- Extend randomization diagnostics for blocked, stratified, and fixed-size assignment.
- Evaluate diagnostic thresholds on additional fault mechanisms and independent simulation scenarios.
- Add runtime and scalability measurements before making performance claims.

## Reproducibility

Simulation functions accept explicit random seeds. Tests cover core calculations, validation, controlled scenarios, diagnostics, and deterministic benchmark smoke runs. The full benchmark reports are generated by the command above.

## License

License to be determined.

## Web Application (API + React UI)

The repository now includes an initial full-stack application around the research core:

- FastAPI API for health checks and in-memory CSV auditing.
- CSV schema validation, upload-size and row limits, and clear client errors.
- React + TypeScript interface for CSV upload, audit configuration, inference results, diagnostic findings, and JSON report export.
- No database or file persistence: uploaded CSV content is processed in memory and discarded after the request.
- GitHub Actions test workflow for Python 3.11 and 3.12.

### 1. Start the API (PowerShell, from repository root)

```powershell
python -m pip install -r requirements-core.txt -r backend/requirements.txt
uvicorn backend.app.main:app --reload --port 8000
```

API health: `http://localhost:8000/api/health`
Interactive API docs: `http://localhost:8000/docs`

### 2. Start the React frontend (second terminal)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. The UI expects the API at `http://localhost:8000`; set `VITE_API_URL` before starting Vite if the API runs elsewhere.

### 3. CSV contract

Required columns:

- `assigned_treatment`: 0 for control, 1 for treatment.
- `converted`: 0 or 1; blank values are treated as missing outcomes.

Optional column:

- `exposed_treatment`: 0 or 1; used to compare observed exposure with randomized assignment.

Other columns are rejected in this first API release so the accepted analysis schema is explicit. The API defaults to a 50/50 allocation and alpha 0.05. Both can be changed in the UI/API request.

### 4. Run API and core tests

```powershell
python -m pytest -q
```

### 5. Docker Compose

From the repository root, if Docker Desktop is installed:

```powershell
docker compose up --build
```

Frontend: `http://localhost:8080`
API docs: `http://localhost:8000/docs`

### Product limitations (initial MVP)

- No accounts, authentication, saved experiment history, database, or multi-user isolation.
- CSVs are limited to 10 MB and 250,000 rows by default; configure through environment variables.
- No cloud deployment is configured. Deploy only after adding authentication, rate limiting, HTTPS, operational logging, and a privacy/data-retention review.
- The current diagnostics are screening rules, not proof of validity. SRM currently assumes independent Bernoulli assignment; blocked, clustered, or fixed-size designs need design-matched methods.
- The API does not store uploaded data. Reverse proxies and hosting platforms may still maintain request metadata/logs; production privacy claims require infrastructure review.

## Hillstrom Real-Data Validation (Reproducible Extension)

Run a full real-data validation of the checked-in Hillstrom randomized email experiment. The workflow profiles source quality, compares both campaign arms with an independent inferential baseline, reports exact-duplicate sensitivity without automatically deleting records, and runs a clearly labeled outcome-dependent missingness stress test on a copy.

```powershell
python -m src.evaluation.hillstrom_validation --data data/raw/hillstrom.csv --output-dir reports/generated
python -m pytest -q tests/test_hillstrom_validation.py
```

See [docs/hillstrom_validation_protocol.md](docs/hillstrom_validation_protocol.md). Generated JSON and Markdown reports are written under `reports/generated/` and are not committed by default. The raw source has no native missing outcomes in the current profile; MNAR masking is injected only for controlled software validation, with original outcomes retained as ground truth.


## Native Three-Arm / Multi-Arm Experiments

The API and React interface support categorical randomized assignments through `assigned_arm` (three or more distinct labels) and binary outcomes through `converted`. Optional `exposed_arm` records observed campaign delivery and may contain a label different from assignment (for example, `Not Delivered`). This categorical schema is mutually exclusive with the legacy `assigned_treatment` / `exposed_treatment` schema; existing two-arm uploads remain supported.

Multi-arm analysis reports a Pearson omnibus chi-square test, arm-level observed conversion rates, Newcombe risk-difference intervals for pairwise contrasts, Holm-adjusted planned treatment-versus-control comparisons, and a separately adjusted secondary all-pairwise family. The omnibus asymptotic p-value is flagged when expected cells are sparse. Multi-category allocation diagnostics require the planned allocation map; the API never infers the design from observed counts.

Optional multi-arm MNAR sensitivity uses `missing_conversion_rates` as a JSON object mapping every arm label to a probability in [0, 1]. It reports arm-adjusted conversion rates, treatment-versus-control tipping points, and one 11 × 11 pairwise control grid per treatment arm.

Example CSV:

```csv
assigned_arm,exposed_arm,converted
No E-Mail,No E-Mail,0
Mens E-Mail,Mens E-Mail,1
Womens E-Mail,Womens E-Mail,0
```

Example API parameters: `control_arm=No E-Mail`, `expected_arm_allocation={"No E-Mail":0.3333,"Mens E-Mail":0.3333,"Womens E-Mail":0.3334}`. The allocation shares must sum to 1. If no planned allocation is supplied, the SRM-style allocation check is marked not run.

The omnibus test assesses any conversion-rate difference across arms; it does not identify the differing arms. Pairwise comparisons require multiplicity correction and should be interpreted with the randomization design in mind. Complete-case tests exclude missing outcomes; arm-level missingness and scenario-based MNAR assumptions are reported separately. The sensitivity assumptions do not create p-values or confidence intervals.

Run the native three-arm Hillstrom report with:

```powershell
python -m src.evaluation.analyze_hillstrom_multi_arm --data data/raw/hillstrom.csv --output-dir reports/generated
```

See [docs/multi_arm_analysis.md](docs/multi_arm_analysis.md) for the estimands, test families, assumptions, and API contract.
