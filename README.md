# Expense Tracker

<img src="static/images/expense-tracker-logo.png" alt="Expense Tracker logo" width="96">

[![Expense Tracker CI](https://github.com/AhmedAlathwari/expense-tracker/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/AhmedAlathwari/expense-tracker/actions/workflows/ci.yml)

Expense Tracker is a local web application for recording personal or household expenses in multiple currencies. It stores records in SQLite and includes a Docker Compose stack for application metrics, alerts, and structured logs. The project was developed for ESOF401 Software Deployment & Maintenance.

[Quick start](#installation-and-quick-start) · [Usage](#application-usage) · [Routes](#application-routes) · [Docker](#docker-deployment) · [Tests](#automated-testing) · [CI/CD](#cicd-pipeline) · [Monitoring](#prometheus-and-grafana-monitoring) · [Logs](#centralized-logging-with-alloy-and-loki) · [Troubleshooting](#troubleshooting)

**Scope:** Use synthetic expenses on a trusted computer with loopback access only. Anyone who can reach the app can read and change its data. Do not expose the stack publicly or use it in production.

## Features

- Add, edit, and delete expenses with a title, amount, category, date, and currency.
- Enable supported currencies and remove currencies that have no associated expenses. The currency catalog is available offline.
- Filter expenses by currency and see separate monetary totals and expense counts for each currency. The distribution chart shows counts and shares of expenses.
- Store and sum amounts as integer minor units to preserve currency precision. Totals across different currencies stay separate.
- Use the responsive desktop or mobile interface. A browser cookie remembers the currency used in the last successful expense creation for up to 180 days.
- Persist records in SQLite, validate input on the server, and expose structured JSON logs, application health, and Prometheus metrics.

## Technology stack

| Technology | Version | Role |
| --- | --- | --- |
| Python | `3.14.11` pinned in Docker and CI | Application runtime |
| Flask | `3.1.3` pinned | HTTP routes and Jinja templates |
| SQLite | `3.46.1` observed in the Linux runtime, `3.50.4` in the verified Windows Python environment | Embedded database via Python's `sqlite3` module |
| HTML, CSS, vanilla JavaScript | Browser standards | Responsive interface, currency picker, and expense dashboard |
| Pytest | `9.2.0` pinned | Automated application tests |
| Gunicorn | `27.0.1` pinned in requirements-runtime.txt | Linux application server |
| prometheus-client | `0.26.0` pinned | HTTP and worker process metrics |
| Docker Engine and Docker Compose | `29.10.1` and `v5.8.1` observed locally | Container build and local orchestration |
| GitHub Actions | `ubuntu-24.04` runners, action revisions pinned in the workflow | Continuous integration and image packaging |
| Prometheus | `v3.17.0` pinned | Metric collection, storage, and rule evaluation |
| Grafana OSS | `13.4.0` pinned | Monitoring, log dashboards, and Explore |
| Grafana Alloy | `v1.23.0` pinned | Structured log collection and forwarding |
| Grafana Loki | `3.7.11` pinned | Local log storage and querying |

The bootstrap lock pins pip `26.3.1`. The custom Grafana image builds from a pinned Grafana base and applies selected Alpine package updates. The observed SQLite and Docker versions describe the verified environment. SQLite ships with the Python distribution or its system libraries.

## System architecture

```mermaid
flowchart TB
    Browser["Browser"]
    Engine["Docker Engine Fluentd driver"]
    subgraph Default["Compose default network"]
        App["Expense Tracker · app:5000"]
        Prometheus["Prometheus · prometheus:9090"]
        Grafana["Grafana · Monitoring and Logs dashboards"]
    end
    subgraph Logs["Internal log-storage network, shared with Grafana"]
        Alloy["Alloy"]
        Loki["Loki · loki:3100"]
    end
    subgraph Ingress["Internal log-ingress network"]
        Listener["Alloy Fluent Forward listener · 172.30.249.2:24224"]
    end
    SQLite[("sqlite-data")]
    Metrics[("prometheus-data")]
    Dashboards[("grafana-data")]
    LogData[("loki-data")]
    LogWAL[("alloy-data")]

    Browser -->|"HTTP on localhost:5001"| App
    Browser -->|"HTTP on localhost:3000"| Grafana
    App -->|"read and write"| SQLite
    Prometheus -->|"pull GET /metrics"| App
    Prometheus -->|"store metrics"| Metrics
    Grafana -->|"query metrics"| Prometheus
    Grafana -->|"save local Grafana state"| Dashboards
    App -->|"JSON stdout"| Engine
    Engine -->|"Fluent Forward"| Listener
    Listener --> Alloy
    Alloy -->|"push logs"| Loki
    Alloy -->|"write-ahead log"| LogWAL
    Loki -->|"store logs and TSDB index"| LogData
    Grafana -->|"query logs"| Loki
```

The browser loads Flask pages backed by SQLite. Prometheus pulls metrics from Flask, and Grafana queries Prometheus for the monitoring dashboard. For logs, Docker forwards the app's JSON stdout to the internal Alloy listener. Alloy joins the private log-storage network to push logs to Loki, which Grafana queries for the logging dashboard.

## Project structure

```text
.
├── app.py
├── database.py
├── currencies.py
├── currencies.tsv
├── application_logging.py
├── application_security.py
├── application_metrics.py
├── templates/
│   ├── index.html
│   ├── _expense_distribution.html
│   └── _expense_groups.html
├── static/
│   ├── style.css
│   ├── currencies.js
│   ├── dashboard.js
│   └── images/
│       ├── expense-tracker-logo.png
│       └── favicon.png
├── tests/
│   ├── conftest.py
│   ├── test_currencies.py
│   ├── test_expenses.py
│   ├── test_health_and_logging.py
│   ├── test_metrics.py
│   └── test_request_security.py
├── monitoring/
│   ├── alloy/config.alloy
│   ├── loki/loki.yml
│   ├── prometheus/
│   │   ├── prometheus.yml
│   │   ├── alerts.yml
│   │   └── alerts.test.yml
│   └── grafana/
│       ├── image/Dockerfile
│       ├── dashboards/
│       │   ├── expense-tracker.json
│       │   └── expense-tracker-logs.json
│       └── provisioning/
│           ├── dashboards/dashboards.yml
│           └── datasources/
│               ├── prometheus.yml
│               └── loki.yml
├── .github/workflows/ci.yml
├── Dockerfile
├── compose.yaml
├── .dockerignore
├── .gitignore
├── .python-version
├── pytest.ini
├── requirements-bootstrap.txt
├── requirements-runtime.txt
├── requirements.txt
└── README.md
```

`app.py` defines routes, validation, and dashboard data. `database.py` manages SQLite queries, health checks, and schema migration. `currencies.py` loads the catalog and handles exact minor-unit conversion. `application_security.py` handles signing keys and request protection. The two observability modules define structured logging and Prometheus metrics. Templates and static assets render the UI. Tests exercise routes and instrumentation with temporary data. The Docker and workflow files define the build and validation steps, and `monitoring/` holds service configuration and dashboard provisioning. The ignored `instance/` directory is used for local runtime data and the Grafana bootstrap secret.

## Prerequisites

- Git and a browser.
- Docker Desktop using Linux containers, or Docker Engine with the Compose plugin, for the full stack. The initial build needs access to the container registries, PyPI and the Debian and Alpine package repositories.
- Free loopback ports `5001`, `9090`, and `3000`, and an available Docker subnet `172.30.249.0/29` for log ingress.
- Python `3.14.11` for matching local development and Windows tests. Docker provides Python when running the stack or Linux test image.

## Installation and quick start

### Clone and prepare the Grafana secret

The clone command retrieves the published branch. For this revision, verify that `application_security.py`, `requirements-bootstrap.txt` and `monitoring/grafana/image/Dockerfile` are present before continuing. Keep the default Compose project name `expense-tracker` because Alloy filters by project label.

```sh
git clone https://github.com/AhmedAlathwari/expense-tracker.git
cd expense-tracker
```

Create your own strong, unique Grafana password. Use one of the following methods from the repository root. Both prompt without echoing the password and keep an existing secret file in place.

**Windows PowerShell**

```powershell
if (-not (Test-Path -LiteralPath instance/grafana-admin-password.txt)) {
    New-Item -ItemType Directory -Force instance | Out-Null
    $grafanaPassword = Read-Host 'New Grafana administrator password' -AsSecureString
    if ($grafanaPassword.Length -eq 0) { throw 'Enter a nonempty password.' }
    $secretPath = Join-Path (Get-Location) 'instance/grafana-admin-password.txt'
    New-Item -ItemType File -Path $secretPath -ErrorAction Stop | Out-Null
    $owner = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    icacls $secretPath /inheritance:r /grant:r "*${owner}:(F)" "*S-1-5-18:(F)" "*S-1-5-32-544:(F)"
    if ($LASTEXITCODE) { throw 'Review permissions before writing any secret.' }
    [IO.File]::WriteAllText($secretPath, [Net.NetworkCredential]::new('', $grafanaPassword).Password)
    Remove-Variable grafanaPassword, secretPath
}
```

**Native Linux with Bash and POSIX ACL support**

```bash
if [ ! -f instance/grafana-admin-password.txt ]; then
    mkdir -p instance
    chmod 700 instance
    IFS= read -r -s -p 'New Grafana administrator password: ' grafana_password
    printf '\n'
    if [ -n "$grafana_password" ]; then
        (umask 077; printf '%s' "$grafana_password" > instance/grafana-admin-password.txt)
        # Native Linux bind mount, grant read access to Grafana only.
        setfacl -m u:472:r instance/grafana-admin-password.txt || exit 1
    else
        printf '%s\n' 'Enter a nonempty password before starting Grafana.' >&2
    fi
    unset grafana_password
fi
```

Stop if the file is missing, empty or unreadable. On native Linux install the ACL tools (`setfacl`) first and verify that container UID 472 maps to the intended host identity first. Adapt the ACL to the mapped UID on remapped engines. On Docker Desktop check file sharing and verify that Grafana can read the mount without making the host file public. Grafana initializes the `admin` account from the file when it creates its database. The persistent Grafana volume holds the current password after initialization. For an existing volume, changing the bootstrap file alone leaves the current login password in effect.

### Existing volume upgrade

Before recreating an older root-run Alloy container, check the owner of `/var/lib/alloy/loki.write.local/wal` and its children. A root-owned WAL can block UID 473. Schedule downtime, confirm the project and volume, stop the app and Alloy after logs have drained, and take a verified volume backup. Only for this legacy case, the owner can then run the following from the project root. The one-off container mounts the existing Alloy volume and changes ownership of its contents. Skip this step for a fresh stack.

```sh
docker compose run --rm --no-deps --user 0:0 --cap-add CHOWN --entrypoint find alloy /var/lib/alloy -xdev -depth -uid 0 -gid 0 -exec chown -h 473:473 {} +
```

After startup, verify Alloy readiness and a new app event in Grafana. Keep the old backup until verification succeeds.

### Start and check the stack

```sh
docker compose config --quiet
docker compose up -d --build
docker compose ps
docker compose exec -T grafana wget -q -O - http://alloy:12345/-/ready
docker compose exec -T grafana wget -q -O - http://loki:3100/ready
```

Allow time for startup, then retry the readiness probes if needed. Check that `app`, `prometheus`, `grafana`, and `alloy` are healthy in Compose and that Loki returns `ready` from its internal endpoint.

| Open | Local URL |
| --- | --- |
| Expense Tracker | [Application](http://127.0.0.1:5001/) |
| Health and metrics | [Health](http://127.0.0.1:5001/health) · [Metrics](http://127.0.0.1:5001/metrics) |
| Prometheus | [Prometheus](http://127.0.0.1:9090/) · [Targets](http://127.0.0.1:9090/targets) · [Alerts](http://127.0.0.1:9090/alerts) |
| Grafana and dashboards | [Grafana](http://127.0.0.1:3000/) · [Application Monitoring](http://127.0.0.1:3000/d/expense-tracker-monitoring/expense-tracker-e28094-application-monitoring) · [Application Logs](http://127.0.0.1:3000/d/expense-tracker-logs/expense-tracker-e28094-application-logs) |

Sign in to Grafana as `admin` with the password you chose. Use `docker compose stop` to pause the stack, `docker compose start` to resume it, or `docker compose restart` to restart its existing containers. A plain `docker compose down` removes the project's containers and networks and keeps its named volumes. **Avoid `docker compose down -v` for normal shutdown. It deletes the project's named volumes, including its SQLite data.**

### Run Flask locally for development

Start with a fresh virtual environment. Use a private `instance` directory before the first launch. On Windows, restrict its permissions to your account, SYSTEM and Administrators. On POSIX, use `mkdir -p instance && chmod 700 instance`. The app creates its signing key automatically. Docker keeps a separate key and database in the `sqlite-data` volume.

These commands start only the standalone Flask application. It listens at [port 5000 on loopback](http://127.0.0.1:5000/) and uses the local `instance/expenses.db`. Install `requirements.txt` if you also want the test tools.

**Windows PowerShell**

```powershell
# For a fresh checkout with the approved interpreter available
py -3.14 -c "import sys; sys.exit(sys.version_info[:3] != (3, 14, 11))"
if ($LASTEXITCODE) { throw 'Choose the project-specific Python 3.14.11 interpreter.' }
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: --require-hashes -r requirements-bootstrap.txt
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: --require-hashes -r requirements-runtime.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -B app.py
```

**POSIX shell**

```sh
python3.14 -c 'import sys; sys.exit(sys.version_info[:3] != (3, 14, 11))' || exit 1
python3.14 -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: --require-hashes -r requirements-bootstrap.txt
.venv/bin/python -m pip install --only-binary=:all: --require-hashes -r requirements-runtime.txt
.venv/bin/python -m pip check
.venv/bin/python -B app.py
```

## Application usage

1. Open Expense Tracker and choose **Add Currency**. Search by ISO code or name and enable the currency you need. A new database starts with no enabled currencies.
2. Enter a title, positive amount, enabled currency, category, and date. The server validates currency precision and the `YYYY-MM-DD` date format.
3. Use **Edit** to update an expense or **Delete** to remove it. The currency picker can remove an enabled currency after all expenses using it are removed or changed to another enabled currency.
4. Select a currency card, chart segment, or expense-list filter to see that currency's records. Select **All currencies** to clear the filter.
5. Read the currency cards for amounts and record counts. The donut chart shows each currency's share of expense **counts**, while the monetary totals remain separate.

The offline catalog comes from [SIX ISO 4217 List One](https://www.six-group.com/dam/download/financial-information/data-center/iso-currrency/lists/list-one.xml). The checked-in snapshot dated 2026-09-17 excludes fund, precious-metal, testing, and no-currency codes. A successful add remembers the currency for the next add form. Editing starts with the record's own currency.

### Migrate a legacy database

Only an older database with expenses saved before multi-currency support needs this step. Stop other writers, back up the database, and confirm all legacy records use the same currency. Substitute the confirmed ISO code for `CODE`. Run the command in the environment that owns the database.

```powershell
.\.venv\Scripts\python.exe -m flask --app app migrate-expenses --legacy-currency CODE
```

On POSIX use `.venv/bin/python`. The migration runs in a SQLite transaction, preserves expense IDs, and rejects an amount that would require rounding. Rerunning a completed migration leaves records unchanged. Restart the application after migrating.

## Application routes

There are eight explicit Flask route patterns, including six user-facing patterns and two operational endpoints. Flask also adds its built-in static-file route. The table shows the methods declared in the application, plus the static asset method.

| Method | Route | Purpose | Usual responses |
| --- | --- | --- | --- |
| `GET` | `/` | Dashboard and expenses, with optional `?currency=CODE` | `200` |
| `POST` | `/currencies` | Enable a supported currency | `303` redirect, `400` invalid code |
| `POST` | `/currencies/<code>/remove` | Remove an unused enabled currency | `303` redirect, `404` unknown or not enabled, `409` in use |
| `POST` | `/expenses` | Add an expense | `303` redirect, `400` validation error |
| `GET` | `/expenses/<expense_id>/edit` | Load the prefilled edit form | `200`, `404` unknown or invalid ID |
| `POST` | `/expenses/<expense_id>/edit` | Update an expense | `303` redirect, `400` validation error, `404` unknown or invalid ID |
| `POST` | `/expenses/<expense_id>/delete` | Delete an expense | `303` redirect, `404` unknown or invalid ID |
| `GET` | `/health` | Probe application and SQLite readiness | `200` ready, `503` unavailable or migration pending |
| `GET` | `/metrics` | Export metrics in Prometheus format | `200` |
| `GET` | `/static/<path:filename>` | Serve static assets through Flask | `200`, `404` missing asset |

POST requests without a valid session token return `403`. Oversized requests can return `413`. Unsupported methods return `405`. A pending legacy migration returns `503` for application routes. Successful writes redirect with `303 See Other`.

## Docker deployment

Compose builds the application and a Grafana 13.4.0 image from the official digest in monitoring/grafana/image/Dockerfile. The latter installs security revisions of BusyBox, OpenSSL and zlib from Alpine and returns to UID 472. The application base installs Debian security revisions of passwd and login.defs. Grafana uses minimum package versions from the stable Alpine repositories configured in the base image. A clean build can pick up newer revisions, so installed versions may vary even with a pinned base digest. Record the installed versions and rescan after rebuilding. The application still pins exact Debian revisions, which may need review if the repository retires them. The CI build job checks the Grafana build. The packaged artifact remains the application image.

The [Dockerfile](Dockerfile) uses `python:3.14.11-slim-trixie`. The **base** stage installs runtime dependencies and Gunicorn and copies the application. The **test** stage adds the test requirements and suite. The **runtime** stage runs Gunicorn as UID and GID `10001` on container port `5000` with one worker and four threads. It checks `/health` every 15 seconds. The [.dockerignore](.dockerignore) allowlist keeps the build context limited to the files needed by those stages.

| Compose service | Role | Data volume | Published port |
| --- | --- | --- | --- |
| `app` | Flask via Gunicorn | `expense-tracker_sqlite-data` at `/app/instance` | `127.0.0.1:5001` |
| `prometheus` | Scrape metrics and evaluate alerts | `expense-tracker_prometheus-data` | `127.0.0.1:9090` |
| `grafana` | Dashboards, Explore, and local login | `expense-tracker_grafana-data` | `127.0.0.1:3000` |
| `alloy` | Receive, filter, and forward logs | `expense-tracker_alloy-data` | None |
| `loki` | Store and query logs | `expense-tracker_loki-data` | None |

All five services use `restart: unless-stopped`. The default network connects only the app, Prometheus and Grafana. Only Grafana, Alloy and Loki join the internal `log-storage` network. The `log-ingress` network isolates the Docker driver's Fluent Forward connection to Alloy. The app uses the `fluentd` logging driver asynchronously with a 1,024-record buffer and a readable local Docker log cache of three 10 MB files. Other services use the `json-file` driver with the same rotation limits. Named volumes preserve data across normal restarts and container recreation.

### Backup and recovery

Before an upgrade, stop writers and take a private, consistent backup of the database with its signing key. Include any SQLite sidecar files when copying stopped storage. Back up the Grafana secret separately and preserve all five named volumes for stack recovery. Protect backups like the originals. Restore into an isolated environment first and check SQLite integrity, application health, Grafana login, dashboards and fresh log delivery. Full recovery of the entire stack has not been tested.

## Automated testing

The suite covers request security, expense operations, currency operations and arithmetic, input validation, health checks, structured logging, and Prometheus metrics. Fixtures use a temporary SQLite database, and tests use Flask's in-process client. The suite leaves the application's SQLite records untouched.

**Windows PowerShell**

```powershell
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: --require-hashes -r requirements-bootstrap.txt
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: --require-hashes -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -v
```

Use `.venv/bin/python` with a POSIX virtual environment. To run the same suite in Linux Docker:

```sh
docker build --target test -t expense-tracker:test .
docker run --rm expense-tracker:test
```

Local verification passed **81 tests on Windows** and **81 tests in Linux Docker** using Python 3.14.11.

## CI/CD pipeline

The [GitHub Actions workflow](.github/workflows/ci.yml) runs on pushes to `main`, pull requests targeting `main`, and manual dispatch. Jobs run sequentially on `ubuntu-24.04`.

| Job | What it verifies and produces |
| --- | --- |
| Build | Installs test and runtime dependencies, runs `pip check`, checks required files, compiles Python sources, validates Compose, builds the custom Grafana image, checks Prometheus configuration and synthetic alert tests, validates Loki and Alloy, and parses both dashboard JSON files. |
| Test | Runs Pytest and generates `reports/pytest.xml`. The `pytest-report` artifact is uploaded on test success or failure if the workflow is not cancelled. |
| Package | Builds the runtime image, starts a smoke-test container on a temporary loopback port, checks Docker health and HTTP responses for `/`, `/health`, and `/metrics`, and verifies UID and GID `10001`. It exports a gzip-compressed Docker image as `expense-tracker-image-<commit>`. |

Both artifacts are retained for seven days. The workflow provides continuous integration and image packaging. Production deployment and registry publication are outside the current workflow. The badge reflects the published branch. Remote CI for this security revision is pending until its commit is pushed and Build, Test and Package all pass for that SHA.

## Health checks and application metrics

`GET /health` uses a read-only SQLite connection to check the required tables. It returns `200` with `{"status":"healthy","database":"connected"}`, or `503` with `{"status":"unhealthy","database":"unavailable"}` for unavailable SQLite or a pending migration. `GET /metrics` exports metrics independently of the database probe. Prometheus `up` represents scrape success. Use `/health` to check database readiness.

| Metric | Meaning |
| --- | --- |
| `expense_tracker_http_requests_total` | Completed requests labeled by `method`, normalized `route`, and `status_code`. |
| `expense_tracker_http_request_duration_seconds` | Histogram in seconds labeled by `method` and `route`, with `_bucket`, `_sum`, and `_count` series. |
| `process_start_time_seconds` | Linux worker start timestamp. Subtract it from current time for uptime. |
| `process_cpu_seconds_total` | Cumulative worker CPU seconds. Its rate × 100 gives percent of one logical CPU core. |
| `process_resident_memory_bytes` | Linux worker resident memory, in bytes. |

The HTTP metrics exclude `/health`, `/metrics`, and requests matched to Flask's static route. Unmatched routes use `<unmatched>`, and methods outside the allowlist use `OTHER`. Process metrics describe the Gunicorn worker. Counters restart with that worker, and range functions handle sampled counter resets.

```promql
up{job="expense-tracker"}

sum(rate(expense_tracker_http_requests_total{job="expense-tracker"}[5m]))

sum by (status_code) (increase(expense_tracker_http_requests_total{job="expense-tracker"}[15m]))

histogram_quantile(0.95, sum by (le) (rate(expense_tracker_http_request_duration_seconds_bucket{job="expense-tracker"}[5m])))
  and (sum(rate(expense_tracker_http_request_duration_seconds_count{job="expense-tracker"}[5m])) > 0)
```

## Prometheus and Grafana monitoring

Prometheus scrapes `http://app:5000/metrics` and evaluates alert rules every 15 seconds with a five-second scrape timeout. The configuration retains metrics for seven days with a `512MB` block retention target. Grafana provisions the `expense-prometheus` source and the [Application Monitoring dashboard](monitoring/grafana/dashboards/expense-tracker.json) from repository files. The dashboard opens on **Last 15 minutes** and refreshes every **15 seconds**.

- **Availability and workload.** Application scrape availability, worker uptime, total requests since worker start, requests per second, and estimated status counts in the selected time range.
- **Errors and latency.** Client `4xx` and server `5xx` percentages are separate. Average response time uses histogram sum and count rates. P95 estimates the 95th percentile from histogram buckets. Both use milliseconds and have a response-time history chart.
- **Worker resources and alert state.** Process CPU usage, resident memory, and the current rules' states.

**UP** means Prometheus successfully scraped the application. In the four error and latency cards, **No recent traffic** means valid samples established zero activity in the five-minute window. **Data unavailable** means the scrape failed, is missing, or lacks enough samples. An idle interval has no latency measurement. Recent traffic with zero errors can produce a real `0%` error rate.

Generate a few successful and rejected requests without creating records. In Windows PowerShell, use `curl.exe` where `curl` is an alias.

```sh
curl -sS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:5001/
curl -sS -o /dev/null -w '%{http_code}\n' -X POST http://127.0.0.1:5001/expenses
curl -sS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:5001/example-not-found
```

In Windows PowerShell, use `NUL` in place of `/dev/null`. Repeat after a scrape interval and allow another scrape so Prometheus can observe the counter change.

## Alert rules

| Rule | Condition | Hold time | Severity |
| --- | --- | --- | --- |
| `ApplicationDown` | The Expense Tracker scrape is failing or its `up` series is absent | `1m` | Critical |
| `HighServerErrorRate` | The five-minute rate of `5xx` responses exceeds 5% of measured requests, with at least 20 estimated requests in that window | `2m` | Warning |

**Inactive** means the rule condition is clear. **Pending** means it is true and the hold time has not elapsed. **Firing** means the condition persisted for the hold time. The dashboard only reports inactive from a recently evaluated rule group.

The development verification stopped and restarted the app service to observe `ApplicationDown` firing and then recovering. The `HighServerErrorRate` thresholds and state transitions were checked with synthetic `promtool` tests. The stack evaluates alerts locally without email, SMS, or other external delivery.

```sh
docker compose exec -T prometheus /bin/promtool check config /etc/prometheus/prometheus.yml
docker compose exec -T prometheus /bin/promtool test rules /etc/prometheus/alerts.test.yml
```

## Centralized logging with Alloy and Loki

The application writes one JSON object per log event to stdout. `INFO` covers successful operations, `WARNING` covers rejected requests, and `ERROR` covers server failures. Successful health, metrics, and static requests are omitted from request logs. Entries can contain `timestamp`, `level`, `service`, `event`, `message`, `method`, `path`, `status_code`, and `duration_ms`. Exception logs can have an exception type and application source location.

The Docker engine sends Fluent Forward to Alloy at `172.30.249.2:24224` on the internal bridge. Alloy checks both Compose labels for project `expense-tracker` and service `app`, accepts stdout, drops malformed JSON and unsupported levels, preserves the original JSON body, and uses the application timestamp when parseable. It pushes to `http://loki:3100/loki/api/v1/push`. Loki indexes bounded labels such as `service="expense-tracker"`, `environment="local"`, `level`, and the constant `exporter="OTLP"`. Request-specific fields remain in the body. Grafana provisions its Loki source `expense-loki` and the [Application Logs dashboard](monitoring/grafana/dashboards/expense-tracker-logs.json) automatically.

The log dashboard opens on the last 15 minutes and refreshes every 15 seconds. The level filter affects **Application Log Explorer**. Summary cards and charts retain their selected time range. Expand a row to inspect its JSON and labels, or use **Search logs in Explore** to search line text. Explore can also run a server-side LogQL line filter across the selected interval.

```logql
{service="expense-tracker",environment="local"}
{service="expense-tracker",environment="local",level="INFO"}
{service="expense-tracker",environment="local",level="WARNING"}
{service="expense-tracker",environment="local",level="ERROR"}
{service="expense-tracker",environment="local"} |= "invalid_expense_input"
{service="expense-tracker",environment="local"} | json | __error__="" | event="request_completed"
{service="expense-tracker",environment="local"} | json | __error__="" | status_code=400
```

Loki stores a daily `TSDB v13` index, filesystem chunks, and its write-ahead log on its named volume. The compactor is configured for seven-day retention and asynchronous deletion with a filesystem delete-request store. Alloy persists its write-ahead log on its own volume and resumes after a normal restart. Docker's local cache is not backfilled when the forwarding pipeline resumes.

The demo requests above produce real primary-stream `INFO` and `WARNING` entries. A local verification used a separate disposable application and SQLite database with a controlled failing read. It produced HTTP `500` and a genuine `database_error` in the isolated Loki stream with `environment="isolated"`. The primary application exposes no failure-generation route.

## Security and privacy

Use fictional data on a trusted local computer. CSRF protects browser writes. Any reachable client can still obtain its own session and read or modify data. Keep all three published ports on loopback. Docker administrators and peers on the logging network can access Loki.

- Open the form before each write. The five POST operations require one session-bound CSRF token. Missing or invalid tokens, cross-site requests and mismatched Origin headers return 403. Unknown hosts return 400. Use localhost or loopback. The internal app hostname is for health and metrics. Bodies are limited to 16 KiB and multipart forms to 16 parts.
- The app creates a random 32-byte `instance/app-signing-key` once in its data directory. Preserve it across restarts. Alternatively set `EXPENSE_SIGNING_KEY_FILE` to a private file of exactly 32 random bytes. On Windows use a private directory before first launch and apply the same owner, SYSTEM and Administrators ACL as above to the key. Never print or commit either file.
- Sessions use HttpOnly, SameSite=Lax and an eight-hour signature lifetime. Financial responses use no-store. CSP restricts assets and forms to the same origin and disallows framing. For HTTPS configure trusted origins and TLS termination, set `EXPENSE_SECURE_COOKIES=1` in the app environment, verify both cookies and only then consider HSTS. Shared access also requires authorization and authentication.
- All services use non-root users, read-only roots, dropped capabilities, no-new-privileges and memory, CPU and process limits. Persistent volumes still need free-space monitoring.
- Review advisories monthly and on security releases. Verify vendor release digests, match each permitted wheel hash to the versioned PyPI metadata, update the three requirements files together and run both suites plus `python -m pytest tests/test_request_security.py`. Recheck image CVEs, configuration and dashboards before rollout. The final image removes pip and ensurepip from the runtime filesystem.

- The server validates submitted fields and uses parameters for user-supplied SQLite query values. Database health and unexpected error responses avoid exposing raw exception text.
- Gunicorn runs in the application container as a non-root user. The Compose stack publishes only loopback ports, uses no privileged container or Docker API socket mount, and restricts the app image build context.
- Grafana requires login and disables anonymous access and public registration. Its bootstrap password is loaded through a file-backed Compose secret. The local secret file and runtime data are ignored by Git.
- Request logs use normalized routes and exclude expense titles, expense categories, amounts, submitted form contents, raw query strings, cookies, authorization headers, and raw exception messages. New events omit expense IDs and currency values. Older records retain their original fields. Metric and log labels have bounded values.

The stack is intended for local academic demonstration. Expense Tracker has no application-level user authentication. Loki is single-tenant with authentication disabled on the internal Docker network. Containers with access to that network can query Loki directly.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Docker commands cannot contact the engine | Start Docker Desktop in Linux-container mode, or start Docker Engine. Confirm with `docker version` and `docker compose version`. |
| Compose fails to start | Run `docker compose config --quiet`, `docker compose ps -a`, and `docker compose logs --tail 80 app grafana alloy loki`. Check for a missing secret, port binding error, or overlap with the log-ingress subnet. |
| A required local port is occupied | Identify the owner with `Get-NetTCPConnection -State Listen -LocalPort 5001,9090,3000` in PowerShell, or `ss -ltn` on Linux. Free the intended project port or use a deliberate local configuration override and update the access URL. |
| Grafana secret is missing or login fails | Create the bootstrap file before first startup. Sign in as `admin` using the password associated with the existing Grafana volume. Editing the bootstrap file does not update a previously initialized account. |
| PowerShell blocks virtual environment activation | Run `.\.venv\Scripts\python.exe` directly. Activation is optional. |
| The application health check fails | Check `/health` and `docker compose logs --tail 80 app`. Confirm that the SQLite volume is mounted and any required legacy migration has been completed. |
| The Prometheus target is down | Open [Prometheus Targets](http://127.0.0.1:9090/targets), inspect the scrape error, and check the app's `/metrics` response and container health. |
| Grafana shows **No recent traffic** or **Data unavailable** | For idle traffic, issue the safe requests above and allow two scrapes for a new series. For unavailable data, check the Prometheus target and source before interpreting the cards. |
| The log explorer shows **No data** | Clear the level and text filters, extend the selected time range, and check `docker compose logs --tail 80 app` and the Alloy readiness probe. Generate a safe request if no logs are recent. |
| Loki is temporarily unavailable | Retry `docker compose exec -T grafana wget -q -O - http://loki:3100/ready` and inspect `docker compose logs --tail 80 loki alloy`. Allow startup or WAL recovery to finish. |
| CI validation or tests fail | Open the failing job's log and inspect the JUnit artifact when present. Re-run the matching [test command](#automated-testing) or configuration check locally. |

## Known limitations

- The application is a local, single-user demonstration with SQLite, no application login, and no automatic exchange-rate conversion.
- Gunicorn uses one worker. Process metrics cover that worker's CPU, memory, and uptime.
- CI builds and packages an image. Production deployment, publishing to a container registry, and external alert notification integrations are outside the workflow.
- Loki uses single-node filesystem storage and internal single-tenant access without authentication. Seven-day retention is configured, with elapsed-time deletion still unverified.
- The socket-free log path uses Alloy's experimental Fluent Forward receiver and write-ahead log. Bounded buffers and retries can lose or duplicate records during long outages. Delivery is not guaranteed exactly once.
- The owner accepted residual risks for this local demo only. Scans identified remaining container and SQLite findings. The dashboard loads every expense into memory and storage can grow.
- Session expiry and concurrent requests have limited test coverage. Branch protection is deferred and access to older CI artifacts was restricted.

## AI assistance disclosure

ChatGPT and Codex assisted with planning, implementation, debugging, testing, documentation, and review. The student specified requirements and approved changes. Commit and push operations remained under the student's control. Test and deployment results in this README describe observed runs.

## Student and academic information

| Item | Details |
| --- | --- |
| Project | Expense Tracker |
| Student | AHMED ADNAN AL-ATHWARİ |
| Student ID | 20232022097 |
| Department | Software Engineering |
| University | Istanbul Nişantaşı University |
| Course | ESOF401 Software Deployment & Maintenance |
| Instructor | Volkan Abur |

## References

- [Python documentation](https://docs.python.org/3/) · [Flask documentation](https://flask.palletsprojects.com/en/stable/) · [SQLite documentation](https://sqlite.org/docs.html)
- [Pytest documentation](https://docs.pytest.org/en/stable/) · [Gunicorn documentation](https://gunicorn.org/reference/settings/)
- [Docker Compose documentation](https://docs.docker.com/compose/) · [Docker Fluentd logging driver](https://docs.docker.com/engine/logging/drivers/fluentd/) · [GitHub Actions documentation](https://docs.github.com/en/actions)
- [Prometheus documentation](https://prometheus.io/docs/) · [Prometheus Python client](https://prometheus.github.io/client_python/)
- [Grafana documentation](https://grafana.com/docs/grafana/latest/) · [Grafana Alloy documentation](https://grafana.com/docs/alloy/latest/) · [Grafana Loki documentation](https://grafana.com/docs/loki/latest/)
- [SIX currency data standards and ISO 4217 maintenance](https://www.six-group.com/en/products-services/financial-information/market-reference-data/data-standards.html)
