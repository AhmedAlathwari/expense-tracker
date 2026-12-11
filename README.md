# Expense Tracker

A university project for tracking personal and family expenses. This phase sets up the project structure and Python environment.

## Windows setup

Use Python 3.10 or newer. Run these commands in PowerShell from the project folder.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
```

## Expense editing

- `GET /expenses/<expense_id>/edit` opens the prefilled form. Cancel returns to the homepage without saving.
- `POST /expenses/<expense_id>/edit` validates and saves changes. Successful edits redirect to the homepage. Invalid fields return HTTP 400 and missing expenses return HTTP 404.

## Currencies

Use **Add Currency** to enable a currency. The offline selector lists current monetary codes from [SIX ISO 4217 List One (2026-09-17)](https://www.six-group.com/dam/download/financial-information/data-center/iso-currrency/lists/list-one.xml), excluding fund, precious-metal, testing, and no-currency codes. `currencies.tsv` contains the English names and minor-unit counts.

- `POST /currencies` enables a supported code. Repeating the request keeps a single enabled currency.
- `POST /currencies/<code>/remove` removes an unused currency. A currency referenced by expenses returns HTTP 409.
- Adding or editing an expense requires an enabled currency. Amounts use integer minor units for storage and totals. The original `amount` column remains for compatibility and is excluded from calculations.

## Migrate an existing database

Stop the existing application and confirm that all legacy expenses are in the same currency. From PowerShell, run the following with the confirmed ISO code in place of `CODE`:

```powershell
.\.venv\Scripts\python.exe -m flask --app app migrate-expenses --legacy-currency CODE
```

The migration adds columns and an enabled-currency table in one SQLite transaction. It preserves expense IDs and existing values. It stops if a legacy amount cannot be represented in the chosen currency without rounding. Running it again leaves migrated expenses unchanged. A new database starts with no enabled currencies.

## Dashboard

- Selecting a currency in the overview, chart, or expense filter opens `/?currency=CODE#expenses`. All currencies returns to the unfiltered list.
- The donut uses the number of expenses in each currency. Monetary totals stay separate.
- A browser cookie remembers the currency of the last successful add for up to 180 days. Editing uses the record's current currency, and removing a currency clears that preference if it was selected.
- The header uses the supplied logo, trimmed and resized as a transparent PNG. The original image is preserved.

## Application logs

Run the local application with `.\.venv\Scripts\python.exe -B app.py`. It writes one JSON object per line to standard output. Request records use normalized route patterns and include the response status and processing time. Successful static asset requests are omitted. Each logged request emits one record, using an operation-specific event when available.

Successful operations are `INFO`, rejected requests are `WARNING`, and server failures are `ERROR`. Exception logs include the type and an application source location when available. Submitted values, financial amounts, cookies, raw URLs, and exception messages are excluded.

## Health endpoint

`GET /health` probes SQLite and the required tables using a read-only connection. It returns JSON with HTTP 200 when ready or HTTP 503 when the database is unavailable or needs migration.

- HTTP 200: `{"status":"healthy","database":"connected"}`
- HTTP 503: `{"status":"unhealthy","database":"unavailable"}`

With the local application running, run `curl.exe -i http://127.0.0.1:5000/health` in PowerShell. Successful probes are omitted from application logs; failed probes emit one structured error event.

## Testing

The Pytest suite covers monetary unit conversion, the dashboard and currency filter, expense and currency operations, input validation, health responses, and structured logs.

Run the suite from the project root:

```text
python -m pytest -v
```

On Windows, run the existing virtual environment directly:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

Each application test configures a separate temporary SQLite database before importing or initializing the Flask application. Fixtures remove the test database after use. Flask's test client runs in-process without a development server, network access, or containers.

## Docker

Use Docker Desktop in Linux-container mode on Windows, or Docker Engine on Linux. Run the commands from the project root.

```text
docker build -t expense-tracker:local .
docker run -d --name expense-tracker-local -p 127.0.0.1:5001:5000 expense-tracker:local
```

Open [Expense Tracker](http://127.0.0.1:5001/) or check [application health](http://127.0.0.1:5001/health). If port 5001 is busy, use another free localhost port and update both URLs.

```text
docker ps -a --filter name=expense-tracker-local
docker inspect --format '{{.State.Health.Status}}' expense-tracker-local
docker logs expense-tracker-local
```

The container initializes its own SQLite database. Stopping and starting the same container preserves its records. Removing the container deletes its database. Use Docker Compose below to preserve data across container replacement.

```text
docker stop expense-tracker-local
docker start expense-tracker-local
```

To discard the container and its data, stop it first, then run `docker rm expense-tracker-local`. The Windows development database is independent.

To run the existing tests in Linux Docker:

```text
docker build --target test -t expense-tracker:tests .
docker run --rm --network none expense-tracker:tests
```

## Docker Compose

Use Docker Desktop with Linux containers or Docker Engine with the Docker Compose plugin. Run the commands from the project root. Compose builds the existing Dockerfile's `runtime` target and uses its Gunicorn command, non-root user, and health check.

If the standalone Expense Tracker container still uses port 5001, stop it with `docker stop expense-tracker-local` before starting Compose.

```text
docker compose config --quiet
docker compose up -d --build app
docker compose ps
docker compose logs app
```

Open [Expense Tracker](http://127.0.0.1:5001/) or check [application health](http://127.0.0.1:5001/health).

```text
docker compose restart app
docker compose stop
docker compose up -d app
docker compose down
```

`docker compose stop` stops the service and keeps its container. `docker compose down` removes the project containers and default network while retaining named volumes. Compose mounts `expense-tracker_sqlite-data` at `/app/instance`. SQLite initializes its database there on first startup. The same data survives service restarts, container recreation, and a normal `down` followed by `up`.

**Data loss warning:** `docker compose down -v` deletes the project's named volume and can permanently delete all expenses and enabled currencies. Use `docker compose stop` or `docker compose down` to keep the data.

## Continuous integration

[![Expense Tracker CI](https://github.com/AhmedAlathwari/expense-tracker/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/AhmedAlathwari/expense-tracker/actions/workflows/ci.yml)

GitHub Actions runs the CI workflow for pushes to `main`, pull requests targeting `main`, and manual runs. It checks and packages each change on Ubuntu in three sequential jobs:

1. **Build** installs the Python dependencies, runs `pip check`, and validates source syntax, required files, Compose, Prometheus rules, and dashboard JSON.
2. **Test** runs after Build passes. Pytest uses temporary SQLite databases and produces a JUnit XML report, which is uploaded even if completed tests fail.
3. **Package** runs after Test passes. It builds the Dockerfile's runtime target, verifies the container and HTTP endpoints, and uploads the compressed image tagged with the workflow commit.

Open the repository's **Actions** tab, select **Expense Tracker CI**, and open a run. Select a failed job and expand its failed step to inspect the logs. Under **Artifacts** on the run summary, download `pytest-report` or `expense-tracker-image-<commit>` when available. Both are retained for seven days. Extract the image artifact and run `docker load -i expense-tracker-image.tar.gz` to import it locally.

The workflow provides continuous integration and packaging. Image archives are stored with the workflow run, with no registry publishing or automatic production deployment.

## Application metrics

Open [the local metrics endpoint](http://127.0.0.1:5001/metrics), or use `/metrics` on port 5000 when running the Windows development server. The official `prometheus-client` package exposes Prometheus text metrics without querying SQLite. Logs describe individual requests and errors. Metrics summarize traffic and latency over time without exposing submitted expense data.

| Metric | Type | What it measures |
| --- | --- | --- |
| `expense_tracker_http_requests_total` | Counter | Counts completed requests by `method`, `route`, and `status_code`. The value increases until the process restarts. |
| `expense_tracker_http_request_duration_seconds` | Histogram | Observes request duration in seconds by `method` and `route`, from Flask's request start to response handling using a monotonic clock. It exports bucket counts, total time, and observation count. |
| `process_start_time_seconds` | Gauge | Start time of the application process as a Unix timestamp, available on Linux. |
| `process_cpu_seconds_total` | Counter | CPU seconds used by the application process on Linux. Its rate is CPU seconds per second, in CPU cores. |
| `process_resident_memory_bytes` | Gauge | Resident memory of the application process on Linux, in bytes. |

Routes use Flask rules such as `/expenses/<expense_id:expense_id>/edit`. Requests without a matching rule use `<unmatched>`, and methods outside the HTTP method allowlist use `OTHER`. Labels never contain expense IDs, currency codes, query strings, or form contents. Requests to `/health`, `/metrics`, and requests matched by Flask's static route are excluded. Successful health checks and scrapes are omitted from application logs.

Gunicorn runs one worker with four threads. The threads share one in-memory registry. Counts reset when the worker restarts, and the Linux process metrics describe that worker. The Windows development server exposes the HTTP metrics. The standard Linux process samples are absent on Windows. Process CPU and memory describe the application worker only. Aggregating metrics from multiple workers would require separate configuration.

Generate ordinary traffic and a rejected submission without creating records:

```powershell
curl.exe -sS http://127.0.0.1:5001/metrics
curl.exe -sS -o NUL http://127.0.0.1:5001/
curl.exe -sS -o NUL -w "%{http_code}`n" -X POST http://127.0.0.1:5001/expenses
curl.exe -sS http://127.0.0.1:5001/metrics
```

## Monitoring

Use monitoring to see whether the application is reachable, how much traffic it serves, and whether errors or response times change. Prometheus scrapes and stores metrics and evaluates alert rules. Grafana queries Prometheus and renders a version-controlled dashboard.

| Service | Inside the Compose network | Open on this computer |
| --- | --- | --- |
| Expense Tracker | `http://app:5000` | [Application](http://127.0.0.1:5001/), [health](http://127.0.0.1:5001/health), [metrics](http://127.0.0.1:5001/metrics) |
| Prometheus 3.13.7 LTS | `http://prometheus:9090` | [Prometheus](http://127.0.0.1:9090/), [targets](http://127.0.0.1:9090/targets), [alerts](http://127.0.0.1:9090/alerts) |
| Grafana OSS 13.4.0 | `http://grafana:3000` | [Grafana](http://127.0.0.1:3000/), [application monitoring dashboard](http://127.0.0.1:3000/d/expense-tracker-monitoring/expense-tracker-e28094-application-monitoring) |

The default Compose network resolves service names. Prometheus requests `http://app:5000/metrics` every 15 seconds with a five-second timeout. It evaluates rules every 15 seconds and scrapes its own metrics to report rule-evaluation freshness in Grafana. Grafana uses the internally reachable Prometheus URL. All host ports bind to IPv4 loopback. The official images use pinned tags. [Prometheus release](https://github.com/prometheus/prometheus/releases/tag/v3.13.7) · [Grafana OSS Docker release](https://grafana.com/grafana/download/13.4.0?edition=oss&platform=docker)

### Start monitoring

Before the first full stack start, make sure ports 3000 and 9090 are free. Save a strong, unique password as a single line of plain UTF-8 in `instance/grafana-admin-password.txt`. The following PowerShell commands prompt for it without echoing it or putting it in shell history. Run them from the project root and keep the file readable by the local Docker runtime.

```powershell
[void][IO.Directory]::CreateDirectory((Join-Path (Get-Location) 'instance'))
$grafanaPassword = Read-Host 'Grafana admin password' -AsSecureString
[IO.File]::WriteAllText(
    (Join-Path (Get-Location) 'instance/grafana-admin-password.txt'),
    [Net.NetworkCredential]::new('', $grafanaPassword).Password
)
Remove-Variable grafanaPassword
docker compose config --quiet
docker compose up -d --build
docker compose ps
```

Sign in to Grafana as `admin` using that password. Grafana reads the file through a Compose secret at initial database creation. Change the password in Grafana for an existing database. Editing the bootstrap file alone leaves the existing password in effect. Anonymous access and public sign-up are disabled. The `instance/` directory is ignored by Git and excluded from the Docker build context.

Grafana loads its Prometheus data source (UID `expense-prometheus`) and dashboard JSON from read-only provisioning directories in `monitoring/grafana/`. Open the dashboard link in the table after signing in. The dashboard uses a dark theme, a 15-minute window, and a 15-second refresh. Edit the JSON in the repository to update the provisioned dashboard.

### Dashboard panels

| Panel | Interpretation |
| --- | --- |
| Application Availability | `up` is 1 after a successful Prometheus scrape and 0 after a failed scrape. An absent series shows unknown. Check `/health` separately for SQLite readiness. |
| Process Uptime | Time since the current Gunicorn worker started. A restart resets it. |
| Total HTTP Requests | Cumulative count since the current worker started. Health, metrics, and static requests are excluded. |
| HTTP Request Rate | Requests per second over a rolling five-minute window. |
| Client Error Rate and Server Error Rate | Separate percentages for HTTP 4xx and 5xx over five minutes. A window with zero traffic has no percentage. |
| HTTP Status Distribution | Estimated request counts grouped by actual HTTP status over the selected dashboard time range. Green is 2xx, blue is 3xx, amber is 4xx, and red is 5xx. |
| Average Latency, P95 Latency and Response Time History | Average and estimated 95th percentile over five minutes in milliseconds. Histogram interpolation estimates P95. Windows with no observations have no latency measurement. |
| Process CPU Usage | Worker CPU as a percentage of one logical core. A multithreaded worker can exceed 100%. |
| Process Resident Memory | Worker resident memory displayed in binary byte units. Both process panels describe the worker. Container and Windows host usage require different metrics. |
| Alert Rule Status | Pending and firing states come from `ALERTS`. A fresh rule-group evaluation is required to display inactive. Missing monitoring data leaves the state unavailable. |

Prometheus' `rate()` and `increase()` account for sampled counter resets. `rate()` estimates per-second changes. `increase()` estimates changes over the selected period and may return fractional results from extrapolation. A new label series needs multiple scrapes before its rate can be calculated.

### PromQL examples

```promql
# Application Availability
up{job="expense-tracker"}

# Server Error Rate
100 * ((sum(rate(expense_tracker_http_requests_total{job="expense-tracker",status_code=~"5.."}[5m])) or (0 * sum(rate(expense_tracker_http_requests_total{job="expense-tracker"}[5m])))) / (sum(rate(expense_tracker_http_requests_total{job="expense-tracker"}[5m])) > 0))

# HTTP Request Rate
sum(rate(expense_tracker_http_requests_total{job="expense-tracker"}[5m]))

# HTTP Status Distribution
sum by (status_code) (increase(expense_tracker_http_requests_total{job="expense-tracker"}[$__range]))

# Average Response Time
1000 * (sum(rate(expense_tracker_http_request_duration_seconds_sum{job="expense-tracker"}[5m])) / (sum(rate(expense_tracker_http_request_duration_seconds_count{job="expense-tracker"}[5m])) > 0))
```

`$__range` is Grafana's selected duration. Substitute `15m` when running the status distribution query in the Prometheus UI.

### Demonstration traffic

Seed the monitored series once, wait at least 15 seconds, then repeat these requests and wait for another scrape. They leave expense records unchanged.

```powershell
curl.exe -sS -o NUL -w "%{http_code}`n" http://127.0.0.1:5001/
curl.exe -sS -o NUL -w "%{http_code}`n" -X POST http://127.0.0.1:5001/expenses
curl.exe -sS -o NUL -w "%{http_code}`n" http://127.0.0.1:5001/task20-demo-not-found
curl.exe -sS -o NUL -w "%{http_code}`n" http://127.0.0.1:5001/expenses
```

Expected responses are 200, 400, 404, and 405, respectively. To demonstrate a 303, run the current application image with a disposable in-memory database and no published port:

```powershell
docker run --detach --rm --name expense-tracker-monitoring-demo --tmpfs /app/instance:rw,uid=10001,gid=10001,mode=0700 expense-tracker:compose
# Wait for this disposable container to report healthy in docker ps.
docker exec expense-tracker-monitoring-demo python -c "import http.client; c=http.client.HTTPConnection('127.0.0.1',5000,timeout=5); c.request('POST','/currencies','currency_code=USD',{'Content-Type':'application/x-www-form-urlencoded'}); print(c.getresponse().status)"
docker exec expense-tracker-monitoring-demo python -c "from urllib.request import urlopen; print(urlopen('http://127.0.0.1:5000/metrics').read().decode())" | Select-String 'status_code="303"'
docker stop expense-tracker-monitoring-demo
```

The main stack continues to scrape its own application. Use the disposable container's metric output to confirm the 303 counter.

### Alerts and availability verification

| Rule | Condition | Severity |
| --- | --- | --- |
| `ApplicationDown` | No successful Expense Tracker scrape for one minute, including an absent target series. | Critical |
| `HighServerErrorRate` | More than 5% 5xx responses for two minutes with at least 20 estimated requests in the rolling five-minute window. The traffic floor prevents a single request in a low-volume window from triggering the alert. | Warning |

Rules evaluate local alert state. There is no Alertmanager or external notification delivery. Use the Prometheus Alerts page to inspect the rule states. For a controlled local availability test, confirm the project, the `app` service and its SQLite mount first. Stop only `app` with `docker compose stop app`. Wait for ApplicationDown to go from inactive to pending to firing. Run `docker compose start app` and confirm that `/health` reports a connected database, the target is UP, and the alert returns to inactive.

Check the configuration and run the deterministic **synthetic** alert-rule tests with the pinned image:

```text
docker compose run --rm --no-deps --entrypoint /bin/promtool prometheus check config /etc/prometheus/prometheus.yml
docker compose run --rm --no-deps --entrypoint /bin/promtool prometheus test rules /etc/prometheus/alerts.test.yml
```

### Persistence and service lifecycle

Prometheus stores samples in `expense-tracker_prometheus-data`. It retains blocks for up to seven days with a 512 MB retention target. The write-ahead log and in-memory head files can add disk usage. Grafana keeps users and settings in `expense-tracker_grafana-data`. Expense Tracker continues to use `expense-tracker_sqlite-data`.

Use `docker compose restart prometheus grafana` to restart monitoring without interrupting the application. Use `docker compose stop prometheus grafana` and `docker compose start prometheus grafana` to pause and resume monitoring. Standard restarts preserve all three volumes. Stop or remove containers without deleting their volumes to keep the data.

Centralized logging with Alloy and Loki is planned for Task 21.
