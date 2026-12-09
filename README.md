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
docker compose config
docker compose up -d --build
docker compose ps
docker compose logs app
```

Open [Expense Tracker](http://127.0.0.1:5001/) or check [application health](http://127.0.0.1:5001/health).

```text
docker compose restart app
docker compose stop
docker compose up -d
docker compose down
```

`docker compose stop` stops the service and keeps its container. `docker compose down` removes the project container and default network while retaining the named volume. Compose mounts `expense-tracker_sqlite-data` at `/app/instance`. SQLite initializes its database there on first startup. The same data survives service restarts, container recreation, and a normal `down` followed by `up`.

**Data loss warning:** `docker compose down -v` deletes the project's named volume and can permanently delete all expenses and enabled currencies. Use `docker compose stop` or `docker compose down` to keep the data.

## Continuous integration

[![Expense Tracker CI](https://github.com/AhmedAlathwari/expense-tracker/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/AhmedAlathwari/expense-tracker/actions/workflows/ci.yml)

GitHub Actions runs the CI workflow for pushes to `main`, pull requests targeting `main`, and manual runs. It checks and packages each change on Ubuntu in three sequential jobs:

1. **Build** installs the Python dependencies, runs `pip check`, validates source syntax and required files, and checks the Compose configuration.
2. **Test** runs after Build passes. Pytest uses temporary SQLite databases and produces a JUnit XML report, which is uploaded even if completed tests fail.
3. **Package** runs after Test passes. It builds the Dockerfile's runtime target, verifies the container and HTTP endpoints, and uploads the compressed image tagged with the workflow commit.

Open the repository's **Actions** tab, select **Expense Tracker CI**, and open a run. Select a failed job and expand its failed step to inspect the logs. Under **Artifacts** on the run summary, download `pytest-report` or `expense-tracker-image-<commit>` when available. Both are retained for seven days. Extract the image artifact and run `docker load -i expense-tracker-image.tar.gz` to import it locally.

The workflow provides continuous integration and packaging. Image archives are stored with the workflow run, with no registry publishing or automatic production deployment.
