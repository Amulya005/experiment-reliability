# Operating the experiment audit workspace

## Local and container routes

Use the [README](../README.md#reproduce-locally) for setup, Docker commands and browser tests. A development Vite server proxies /api to loopback port 8000. The production bundle uses relative requests unless VITE_API_URL is explicitly set at build time. Compose publishes only localhost port 8080. The non-root Alpine nginx image serves static files and proxies /api to api:8000. Do not expose the backend directly. Keep API_UPSTREAM under operator control.

The root .dockerignore limits both build contexts. Python 3.14 uses the pinned backend/requirements.runtime.txt closure and binary wheels. The lock was resolved for Linux x86-64. Review and refresh it when changing libraries. The source environment uses broader development requirements and is a separate test target. Node 22 builds via npm ci. Runtime processes use numeric non-root users. Both Compose root filesystems are read-only with separate 64 MiB temporary mounts. The API runs without pip after dependency installation. No database or persistent upload volume is needed. Image tags remain mutable. Pin tested image digests before release.

See [container verification](../reports/container_verification.md) for the measured local run. Before release, repeat the image scans, health checks, resource and browser tests against the exact release digests. Use docker compose exec web nginx -e stderr -t -c /tmp/nginx.conf for the generated proxy configuration.

**Local dataset only.** The API, default Compose stack and CI use six simulated demos. Keep ENABLE_HILLSTROM=0 on any hosted service. The [optional local override](hillstrom_validation_protocol.md#optional-local-data) mounts a separately obtained file read-only. The CSV entered Git history at b310dbc. Removing it from the current tree cannot remove historical copies. Redistribution rights remain unverified.

## Service boundaries

| Setting | Default | Meaning |
|---|---:|---|
| MAX_UPLOAD_BYTES | 10485760 | File bytes, plus a separate 64 KiB multipart allowance |
| MAX_CSV_ROWS | 250000 | Physical data records checked before pandas conversion |
| MAX_ARMS | 12 | Limits pairwise expansion |
| MAX_STRATA | 100 | Maximum groups |
| MAX_CONCURRENT_AUDITS | 2 | Per-process request and worker capacity |
| MAX_RANDOMIZATION_WORK | 120000000 | Proxy for the cost of label permutations |
| REQUEST_TIMEOUT_SECONDS | 60 | Application response deadline |
| CORS_ORIGINS | Local development origins | Comma-separated explicit origins, empty for same-origin deployment |

See [.env.example](../.env.example). Compose interpolates environment values. For direct Uvicorn runs export variables in the shell. The application does not automatically load a dotenv file. Keep the proxy body limit, client deadline, proxy read deadline and API limits aligned. Restrict public inputs further after resource testing.

The randomization guard divides the work allowance by arms times (rows plus ten times groups). It caps enumeration and refuses excessive requested draws. This cost proxy has no statistical interpretation. Auto mode may select Monte Carlo at the lower cap. Check the returned method and resample count. Work that has already entered synchronous statistical code can outlive a 504. The worker keeps its slot until return. A process supervisor and external resource limits are still needed for hard termination.

## Monitoring, security and privacy

- /api/health checks process liveness. /api/ready also checks a worker slot. Neither proves statistical correctness. The browser reads readiness before upload.
- Track structured request duration, status, bytes, operation and request ID. Investigate sustained 5xx, 429, latency, CPU, memory and restart increases. The local timings are observations, not service objectives.
- The API limits streamed bodies and checks UTF-8, quoting, duplicate headers, width and 256-character fields. Validation errors can include labels. Treat labels, filenames and reports as sensitive. Application logs exclude query strings and raw inputs. Start Uvicorn with --no-access-log. Configure load balancer and provider logs separately. Never use personal identifiers in demo inputs.
- Multipart parsers may use temporary files. Request bodies are buffered up to the configured limit. The browser keeps results in memory and downloads JSON only on request. Exported reports can contain analyst-supplied labels, filenames, configuration and a digest. No authentication or persistent history is provided.
- nginx applies a per-connection-address audit rate limit of 30 requests/minute with a burst allowance of 40. A reverse proxy may collapse multiple users onto one address. Validate trusted forwarding rules before changing attribution. Do not trust arbitrary forwarded headers.
- Keep the site private until a review covers provider logging, allowable datasets, upload policy, abuse protection, secrets, dependency and OS scanning, and retention. Prefer public examples only for recruiter demonstrations. Use access controls before accepting confidential data. Do not infer security certification from package scans.

## Hosting options and estimated costs

**Fixed-cost alternative** — use one AWS Lightsail container service with an nginx frontend and private FastAPI container. The [Lightsail price list](https://aws.amazon.com/lightsail/pricing/) lists Micro at USD 10/month per node with 0.25 shared vCPU and 1 GB RAM. Small is USD 15/month with 0.5 shared vCPU and 1 GB. Start with one Micro node only after measuring under that CPU limit. The USD 7/month 512 MB Nano tier leaves less margin for scientific libraries and uploads. The base estimate excludes taxes, excess transfer, domain and optional monitoring. This is a proposed budget, not measured cloud spending or a throughput guarantee.

[Azure Container Apps Consumption](https://azure.microsoft.com/en-us/pricing/details/container-apps/) is the lowest expected hosting cost for infrequent portfolio traffic if unused grants are available and cold starts are acceptable. With minimum replicas zero, a hypothetical 10 active hours at 0.5 vCPU and 1 GiB uses 18,000 vCPU-seconds and 36,000 GiB-seconds. Alongside 10,000 requests that fits the published monthly grants of 180,000 vCPU-seconds, 360,000 GiB-seconds and 2 million requests if fully available to the subscription. Estimated metered compute and request charges in that example are USD 0. Registry, logging, network charges and cold starts still matter. Static frontend hosting is also possible but requires an additional API origin, TLS and CORS configuration. A single gateway keeps the first release simpler.

## Approval-gated Lightsail plan

No public deploy job is enabled. The [Lightsail template](../deploy/lightsail.template.json) is a deployment input for a separately approved existing service. Follow [AWS container deployment documentation](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-container-services-deployments.html). Only the web container is public. The service supplies HTTPS and the containers use localhost internally.

1. Obtain written approval for the account, region, service size, budget, retention period and demo data rights. Verify CI, TLS policy, image scans, upload restrictions and health checks. Set a budget alert and an end date.
2. Build linux/amd64 images using the two Dockerfiles with the repository root as context. Verify the same images in isolation. After approval, publish them to a supported image source. Record immutable release IDs and the previous deployment version.
3. In a private copy of the template replace both image placeholders with the provider image references. Review the lower public workload and concurrency limits. Validate against the installed AWS CLI schema. A future protected release job may use short-lived credentials and a manual environment gate to submit create-container-service-deployment with that file. Never commit tokens.
4. Check health, HTTPS, the examples and a sample JSON export. The default browser suite requires six demos and a 404 for Hillstrom. Do not send private datasets. Test slow requests and recovery under the actual resource limits.
5. On failure restore the last known working deployment, confirm health and inspect sanitized logs. Remove unused billable resources at the end of the approved hosting window through the account owner. No resources have been created by this project cycle.
