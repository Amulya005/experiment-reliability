# Experiment Reliability

Audit an A/B or multi-arm experiment before interpreting a conversion difference. Check whether the assigned groups match the plan, whether participants received their assignment, and how missing outcomes could change the conclusion.

![Experiment audit workspace with example datasets](docs/screenshots/redesign/after/home-1440.png)

## Try it locally

From the repository root with Docker Desktop running, start the two services.

~~~sh
docker compose up --build --wait -d
~~~

Open **[http://127.0.0.1:8080](http://127.0.0.1:8080)**. Select **Try Live Demo** to run a simulated A/B audit, then export the JSON report. Compare the allocation and exposure examples, vary missing-outcome assumptions, and inspect blocked comparisons or rare-event warnings. These six simulated datasets use the same API as uploads.

[Optional Hillstrom validation](docs/hillstrom_validation_protocol.md#optional-local-data) uses a separately obtained local CSV. [Historical aggregate results](reports/hillstrom_real_data_results.md) are available without the dataset.

[A/B results](docs/screenshots/redesign/after/healthy-1440.png) · [Blocked analysis](docs/screenshots/redesign/after/blocked-1440.png) · [Rare outcomes](docs/screenshots/redesign/after/rare-1440.png) · [Mobile](docs/screenshots/redesign/after/healthy-390.png)

## Engineering and statistical scope

- **React + TypeScript** displays effect estimates, confidence intervals, diagnostic severity and reliability warnings. Exports include the dataset digest, configuration and software versions.
- **nginx → FastAPI → pandas, SciPy and statsmodels** handles bounded CSV requests, design-aware inference, Holm-adjusted comparisons, and missing-outcome sensitivity. The app has no persistent dataset store. Temporary disk use is possible. Use de-identified inputs.
- **48,000 confirmation trials** across 24 settings identified excess Wald rejection in 8 of 20 null settings at nominal 5% using pointwise Wilson intervals. [Study results](docs/rare_event_results.md) · [Reproduction](docs/rare_event_reproduction.md)

**Universal sparse weighted weak-null calibration remains unresolved.** The restricted bootstrap is exploratory and is not a production correction. Fisher randomization tests the stronger sharp null of no individual effects. A clean diagnostic screen cannot establish valid inference or equivalence.

## Reproduce locally

For source development use a Python virtual environment and Node.js 22. From PowerShell, with Compose running for the browser tests:

~~~powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-core.txt -r backend/requirements.txt
python -m pytest -q
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
$env:E2E_URL = "http://127.0.0.1:8080"
npm.cmd --prefix frontend run e2e
~~~

Windows tests use Microsoft Edge. On Linux, install Chromium with `npx playwright install --with-deps chromium` in `frontend` and export the same URL. To run without Docker, use `python -m uvicorn backend.app.main:app --no-access-log` and `npm --prefix frontend run dev` in separate terminals. Omit E2E_URL to let Playwright start its own servers after a build.

[Container verification](reports/container_verification.md) · [Operations and hosting](docs/production_operations.md) · [Design assumptions](docs/randomization_designs.md) · [Multi-arm methods](docs/multi_arm_analysis.md) · [Statistical limitations](reports/rare_event_hardening.md)

## License

License to be determined.
