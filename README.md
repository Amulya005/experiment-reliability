# Experiment Reliability

A reproducible research and engineering project for analyzing randomized experiments, auditing data-quality and allocation assumptions, and evaluating statistical procedures under controlled simulation.

> **Research prototype, not a production decision engine.** Diagnostic findings are evidence for investigation, not proof that an experiment is valid or invalid. Synthetic benchmark results are not production performance or measured business impact.

## What the project does

- **Two-arm analysis:** binary conversion inference by randomized assignment, two-proportion z-test or Fisher exact test under a documented expected-cell screening rule, Newcombe risk-difference interval, and worst-/best-case missing-outcome identification bounds.
- **Three-arm and multi-arm analysis:** Pearson omnibus test for pooled designs, planned treatment-versus-control contrasts, a separate secondary all-pairwise family, and Holm multiplicity adjustment within each family. Supported stratified/blocked designs use design-standardized arm rates, CMH pairwise tests, weighted Wald intervals, and a covariance-aware global Wald test.
- **Experiment diagnostics:** assignment allocation, assignment/exposure differences, and differential outcome missingness. Allocation checks are selected according to the declared randomization design; the project does not infer the design from observed counts.
- **Missing-data sensitivity:** explicit analyst-specified pattern-mixture scenarios and tipping-point analysis; assumptions are shown and are not presented as estimated facts.
- **Real-data validation:** reproducible Hillstrom profiling, independent inference comparison, duplicate sensitivity, and controlled outcome-dependent missingness stress tests on a copy of the data.
- **Simulation evaluation:** controlled failure scenarios, repeated-peeking demonstration, a pooled two-/three-arm benchmark, and a separate stratified/blocked binary calibration study reporting CMH operating characteristics, confidence-interval coverage, estimability, bias, RMSE, and Monte Carlo intervals.
- **Full-stack interface:** FastAPI API and React + TypeScript upload/results UI. Uploaded CSVs are processed in memory by the API and are not persisted by the application code.

## Independent reliability and research validation

The project is positioned as an **independent experiment audit and statistical reliability workbench**, not a replacement feature-flag or experiment-delivery platform.

- **Independent unit-integrity audit:** if `participant_id` is supplied and represents the randomized unit, repeated identifiers, cross-stratum reuse and conflicting assignments are flagged. Identifier values are never returned and rows are never silently deduplicated. Binary stratified/blocked allocation checks can use a separate planned treatment share for each stratum.
- **Crude-versus-standardized second opinion:** for supported stratified and blocked analyses, the API shows crude arm-rate differences beside effects standardized to the assigned-population stratum distribution. This is a descriptive comparison, not a claim that one result is universally superior.
- **Reproducibility manifest:** each analysis response includes a SHA-256 digest of the exact uploaded file bytes, row/column metadata, analysis configuration, and core software versions. Uploaded CSV contents are not persisted.
- **Design-aware calibration:** separate Monte Carlo benchmarks evaluate the stratified/blocked binary estimator and three-arm covariance-aware estimator. They report aligned-null Type I error/power, pairwise Holm error where applicable, confidence-interval coverage, estimability/rank, bias, RMSE, and comparison with a crude pooled reference. They test complete outcomes, MCAR, and outcome-dependent missingness.

See [docs/design_aware_calibration_and_reliability.md](docs/design_aware_calibration_and_reliability.md) for the method, assumptions, reproduction command, and claim boundaries.

## Rare-event multi-arm inference

**The universal sparse weighted weak-null calibration problem remains unresolved.** In a three-arm experiment the weighted weak null allows treatment effects to cancel across strata. Fisher's sharp null requires no change in any unit's outcome under any assignment. The optional [design-preserving randomization test](docs/multi_arm_randomization_inference.md) answers the sharp-null question under exchangeable assignment conditional on the declared margins. It cannot replace the weighted Wald test when cancellation is allowed.

The API reports a [reliability object](docs/multi_arm_analysis.md#machine-readable-reliability) with the target, reference, reason codes and a nullable inferential p-value. The UI suppresses unavailable and degenerate test results. A legacy p-value of one does not establish equivalence. An asymptotic status only means that no configured warning fired.

The [confirmation study](reports/rare_stage1.csv) used 2,000 trials in each of 24 settings, including four supplemental settings. At N = 1,200, baseline risk 1%, unequal allocation and heterogeneous stratum risks, the following results use a nominal 5% level.

| Simulation setting and test | Blocked | Stratified independent |
|---|---:|---:|
| Common risks within each stratum, Wald | 10.95% | 9.20% |
| Common risks within each stratum, Fisher with 399 draws | 4.35% | 4.80% |
| Zero weighted effects with cancellation, Wald | 8.20% | 11.35% |

These are simulated rejection rates. The [historical audit](reports/rare_event_final_audit.md) includes pointwise Wilson intervals, coverage, power and failed checks. In the [subsequent study](reports/rare_event_hardening.md), independent exact calculations matched production enumeration for five tiny experiments under each of two designs. The restricted bootstrap remains **exploratory** and is not a production correction. Conservative bounds missed every modest-lift alternative in the tested N = 1,200 setting.

[Reproduce the studies](docs/rare_event_reproduction.md) or read the [portfolio summary](docs/rare_event_portfolio.md). Local publication checks passed 225 Python tests with one dependency warning and built the TypeScript frontend. CI and deployment are separate checks.

## Architecture

```mermaid
flowchart TD
    A[CSV upload] --> B[Schema and row validation]
    B --> C[Statistical inference]
    B --> D[Design-aware diagnostics]
    C --> E[Audit report]
    D --> E
    E --> F[React results and JSON export]
    G[Controlled simulation generator] --> H[Calibration benchmark]
    H --> I[Raw replicates, summaries, Monte Carlo intervals]
    J[Hillstrom real dataset] --> K[Real-data validation protocol]
    K --> C
    K --> D
```

## Reproduce locally

Python 3.11 or 3.12 and Node.js 20 are used in CI.

```powershell
git clone https://github.com/Amulya005/experiment-reliability.git
cd experiment-reliability
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-core.txt -r backend/requirements.txt
python -m pytest -q
```

### Run the API and frontend

Terminal 1, from the repository root:

```powershell
python -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

Terminal 2:

```powershell
cd frontend
npm ci
npm run dev
```

Open `http://localhost:5173`; API health is at `http://localhost:8000/api/health` and interactive API docs at `http://localhost:8000/docs`.

### Reproduce the Hillstrom real-data analysis

The source file is expected at `data/raw/hillstrom.csv`.

```powershell
python -m src.evaluation.hillstrom_validation --data data/raw/hillstrom.csv --output-dir reports/generated
python -m src.evaluation.analyze_hillstrom_multi_arm --data data/raw/hillstrom.csv --output-dir reports/generated
```

The Hillstrom source has three assignment groups and a conversion outcome. The application-level CSV for three-arm mode uses `assigned_arm` and `converted`; actual exposure is not present in the source and must not be inferred.

**Observed dataset run (64,000 rows):** No E-Mail had 122/21,306 conversions (0.57%); Women's E-Mail had 189/21,387 (0.88%); Men's E-Mail had 267/21,307 (1.25%). Versus No E-Mail, the observed risk differences were +0.31 percentage points for Women's E-Mail (Newcombe 95% CI +0.15 to +0.47; Holm-adjusted p=0.000157) and +0.68 points for Men's E-Mail (95% CI +0.50 to +0.86; Holm-adjusted p=3.05e-13). These are conversion comparisons, not revenue or profit effects. The observed source contains no missing conversion outcomes; the allocation diagnostic requires the original planned allocation protocol, and the exposure diagnostic cannot run without exposure records.

### Run the calibration benchmark

Quick reproducibility smoke run:

```powershell
python -m src.evaluation.calibration_benchmark --repetitions 10 --sample-sizes 400 --baselines 0.10 --seed 20261209 --output-dir reports/generated/calibration-smoke
```

Broader research run:

```powershell
python -m src.evaluation.calibration_benchmark --repetitions 500 --sample-sizes 1200 6000 --baselines 0.01 0.10 --seed 20261209 --output-dir reports/generated/calibration
```

The runner writes raw comparison-level replicates, a scenario summary, JSON configuration metadata, and a Markdown report. Reported power is directional (significant in the true-effect direction). A manual GitHub Actions workflow can generate the same artifact. Monte Carlo intervals quantify simulation uncertainty under the configured data-generating process; they do not prove universal method performance.

## Randomization-design-aware allocation diagnostics

The two-arm and multi-arm APIs support four explicit allocation designs:

| Design | Diagnostic | Requires `stratum` column | p-value |
|---|---|---:|---:|
| `independent` | Exact binomial (two-arm); multinomial Pearson (multi-arm) | No | Yes |
| `fixed_size` | Exact comparison with planned total arm counts derived from declared shares | No | No |
| `stratified_independent` | Fisher-combined exact binomial tests (two-arm); summed Pearson statistics (multi-arm) | Yes | Yes |
| `blocked_fixed_size` | Exact planned arm-count check within each block | Yes | No |

For two-arm uploads, `expected_allocation_ratio` is the planned treatment share. For multi-arm uploads, supply `expected_arm_allocation` with every exact arm label and planned share. Fixed-size checks derive planned counts using documented deterministic largest-remainder apportionment; confirm that this matches the actual count plan before interpreting a discrepancy. Exact-count checks intentionally do not fabricate a stochastic p-value. Blocked/stratified checks require a nonblank `stratum` column. These methods encode explicit assumptions; select the one matching the actual randomization protocol.

See [docs/randomization_designs.md](docs/randomization_designs.md) and [docs/multi_arm_analysis.md](docs/multi_arm_analysis.md).

## Research and engineering documentation

- [Research design and current scope](docs/experiment_design.md)
- [Statistical calibration protocol](docs/calibration_benchmark_protocol.md)
- [Design-aware calibration and independent reliability evidence](docs/design_aware_calibration_and_reliability.md)
- [Existing simulation benchmark methodology](docs/benchmark_methodology.md)
- [Randomization designs and assumptions](docs/randomization_designs.md)
- [Hillstrom real-data validation protocol](docs/hillstrom_validation_protocol.md)
- [Multi-arm statistical procedure](docs/multi_arm_analysis.md)
- [Architecture](docs/architecture.md)
- [Portfolio / demonstration guide](docs/portfolio_guide.md)

## Important limitations

- Complete-case conversion comparisons exclude missing outcomes; the project separately reports missingness and identification bounds. Scenario-based MNAR outputs depend on analyst-entered assumptions and do not create p-values or confidence intervals.
- The Pearson omnibus and independent-allocation tests are asymptotic; sparse expected counts are flagged. Fixed-size checks are deterministic comparisons, not hypothesis tests.
- Blocked/stratified diagnostics need the actual stratum/block variable and the correct design configuration. Unequal arm shares are supported. Clustered, covariate-adaptive, rerandomized and time-varying designs, and individual assignment propensities varying within a stratum, are outside this analysis.
- Fixed-size count checks derive expected counts from the observed frame size and supplied shares; they cannot identify entirely missing assignment records without an external planned total or roster.
- The Hillstrom source does not supply an exposure field or proof of the exact allocation procedure in the upload; those diagnostics must remain not run unless supported by source documentation.
- No authentication, saved history, database, deployment, rate limiting, or production observability is configured. The API code does not persist CSV uploads, but real hosting infrastructure may log request metadata.
- No causal, financial, or business-impact claim should be made without a design-valid estimand and the relevant outcome/cost data.

## License

License to be determined.
