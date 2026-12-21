# Container verification · 2026-12-20

Branch feature/production-readiness at 374171e plus working changes. **Ready for local demonstration** at http://127.0.0.1:8080/. Public release requires review below. No Git publication or cloud deployment.

## Verification

- Docker Engine 29.10.2, Compose 5.8.1, Linux on WSL 2, 12 CPUs and 11.1 GiB available. Both images built. Both services passed health checks after recreation. The earlier 10.50 s restart predates the dashboard update. Only nginx publishes a loopback port. Internal api:8000, proxy health, readiness, root and nginx syntax passed.
- Project .venv pytest — 240 passed, 0 failed or skipped with one Starlette/httpx deprecation warning. Backup tree excluded. Final pytest run took 22.46 s. TypeScript and Vite production build passed (1,577 modules, JS 203.42 kB and CSS 13.39 kB before gzip).
- Edge via Playwright against Compose — 16/16 passed in 13.4 s. Desktop and mobile, keyboard navigation, all six simulated demos, valid and invalid CSVs, A/B and blocked comparisons, allocation/exposure mismatch, missing outcomes, rare sharp-null inference, degenerate and unavailable results, JSON download, loading and simulated upstream failure recovery. See [commands](../README.md#reproduce-locally). Updated the public-mode captures in docs/screenshots/redesign/after. Older JSON timings and pre-redesign captures remain historical. Diagnostic percentages omit trailing zeros. Exported findings matched API data.
- Earlier checkpoint probes for invalid encoding, duplicate columns, invalid binary values and excessive simulation requests returned 422. Oversized row, file and proxy bodies returned 413. Unknown example returned 404. Invalid origin received no CORS grant. Verified no-store and CSP frame restrictions. A short burst of empty audit requests reached 429 under the existing rate-limit state.

## Previous container measurements (before the dataset became opt-in)

| Service | Image ID prefix | Docker bytes | Post-test MiB | Cgroup peak MiB | Limit MiB |
|---|---|---:|---:|---:|---:|
| API | 89185cded1e9 | 593771114 | 182.3 | 337.25 | 1024 |
| nginx | b1586495e3ea | 18149026 | 4.57 | 14.54 | 128 |

Memory includes native library probes. Local HTTPX client through nginx, sequential multipart POST through JSON decode, one warm-up then five observations per example. No concurrency or hosted throughput inference.

| Example | Rows | Median ms | Range ms |
|---|---:|---:|---:|
| Healthy | 200 | 10.01 | 9.29–10.62 |
| Blocked multi-arm | 600 | 135.19 | 125.30–152.13 |
| Rare, 999 draws | 600 | 292.56 | 278.31–541.93 |
| Hillstrom | 64000 | 226.19 | 221.38–235.19 |

## Release review

The image IDs, timing, memory and Scout findings refer to the earlier pre-opt-in checkpoint. Current default Compose passed health and readiness checks with hillstrom_available=false. The optional read-only override passed the 64,000-row browser case separately. The default stack was then restored.

- UID 10001 and 101 respectively, read-only root filesystems, zero effective capabilities, no new privileges. Earlier log checks found no upload filename/content markers, traceback or nginx errors/alerts in sampled final logs. Startup logging now uses stderr.
- Docker Scout found two critical Perl advisories (CVE-2026-151129 and CVE-2026-151128) and one high (CVE-2026-148636) in the rebuilt Debian API. The new multi-stage image copies Python and required libraries into scratch, excluding Perl. Verified application import, TLS CA loading and absence of Perl under /usr. Final API scan indexed 33 packages with one low util-linux finding (CVE-2022-0563, no fix listed). The web scan indexed 25 packages with no findings. Scratch lacks a full Debian package database, limiting scanner visibility. Review native dependencies and dynamically loaded modules on each target architecture before release. On x86-64, 276 of 277 Python shared objects loaded via ctypes. Only optional _tkinter lacked libtk8.6, unused by this headless API. npm audit, pip check and pinned runtime pip-audit passed.
- [Original challenge](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html) did not establish redistribution rights. Local read-only Hillstrom mount only. Local public-mode browser check ran all six simulated audits (HTTP 200), confirmed Hillstrom 404 and found no CSV under /app. See [local validation](../docs/hillstrom_validation_protocol.md#optional-local-data). The index-only removal preserves local data. Earlier history including b310dbc remains exposed. Review licensing and historical remediation separately.
- Lightsail deployment template passed offline SDK parameter validation and local routing checks. Replace image placeholders before deployment. [Hosting assumptions](../docs/production_operations.md) favor Azure Container Apps Consumption at zero minimum replicas for occasional use (potential $0 compute and requests within unused grants, ancillary costs possible). Lightsail Micro offers 1 GiB for $10/month. Test under hosted limits and HTTPS before launch.

## Proposed publication

Commit **Harden the experiment dashboard and make Hillstrom data local-only**

PR **Deliver a six-demo dashboard and decouple CI from the Hillstrom CSV**

Adds bounded CSV audits, responsive results, CI and Docker delivery. Stops tracking the raw CSV, guards against reintroduction and replaces required real-data jobs with synthetic regression coverage. Preserves historical aggregates and the original analysis tools. The default site returns 404 for Hillstrom. An explicit local override enables authorized copies. Historical Git objects remain accessible. Verified 240 Python tests, 16 default browser tests, one separate opt-in browser check and the TypeScript production build. Universal sparse weighted weak-null calibration remains unresolved. The restricted bootstrap is exploratory. Fisher tests the sharp null.

Proposed staging for the whole pending branch. The CSV removal is already staged. Historical screenshots, previous checkpoint files, unrelated scripts and backups are excluded.

~~~powershell
git add -- .github/workflows/hillstrom-validation.yml docker-compose.hillstrom.yml docs/hillstrom_validation_protocol.md
git add -- .dockerignore .env.example .gitignore .github/workflows/ci.yml docker-compose.yml deploy/lightsail.template.json
git add -- backend/Dockerfile backend/app/main.py backend/app/examples.py backend/app/limits.py backend/requirements.runtime.txt backend/tests/test_service_limits.py
git add -- frontend/Dockerfile frontend/default.conf.template frontend/package.json frontend/package-lock.json frontend/playwright.config.ts frontend/e2e/workspace.spec.ts frontend/vite.config.ts frontend/src/App.tsx frontend/src/styles.css
git add -- README.md docs/production_operations.md reports/container_verification.md scripts/measure_api.py
git add -- docs/screenshots/redesign/after/blocked-1440.png docs/screenshots/redesign/after/rare-1440.png
git add -- docs/screenshots/redesign/after/home-1920.png docs/screenshots/redesign/after/home-1440.png docs/screenshots/redesign/after/home-1366.png docs/screenshots/redesign/after/home-1024.png docs/screenshots/redesign/after/home-768.png docs/screenshots/redesign/after/home-390.png
git add -- docs/screenshots/redesign/after/healthy-1920.png docs/screenshots/redesign/after/healthy-1440.png docs/screenshots/redesign/after/healthy-1366.png docs/screenshots/redesign/after/healthy-1024.png docs/screenshots/redesign/after/healthy-768.png docs/screenshots/redesign/after/healthy-390.png
git diff --cached --check
git diff --cached --stat
~~~
