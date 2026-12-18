FROM python:3.14.11-slim-trixie@sha256:4f5e968fa5626f4e8cd05b669f930d985d25643c98017d71e4a013f42c5debe0 AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    FLASK_DEBUG=0

WORKDIR /app

# Upgrade only the installed shadow packages and enforce the security minimum.
RUN set -eu; \
    minimum='1:4.17.4-2+deb13u1'; \
    apt-get update --error-on=any; \
    apt-get install -y --no-install-recommends --only-upgrade passwd login.defs; \
    for package in passwd login.defs; do \
        installed="$(dpkg-query -W -f='${Version}' "$package")"; \
        echo "$package: $installed"; \
        dpkg --compare-versions "$installed" ge "$minimum" || { \
            echo "Required $package >= $minimum, found $installed" >&2; exit 1; \
        }; \
    done; \
    rm -rf /var/lib/apt/lists/*

COPY requirements-bootstrap.txt requirements-runtime.txt ./
RUN python -m pip install --no-cache-dir --only-binary=:all: --require-hashes -r requirements-bootstrap.txt \
    && python -m pip install --no-cache-dir --only-binary=:all: --require-hashes -r requirements-runtime.txt \
    && groupadd --gid 10001 expense-tracker \
    && useradd --uid 10001 --gid 10001 --no-create-home expense-tracker \
    && install -d -o 10001 -g 10001 -m 0750 /app/instance

COPY app.py application_logging.py application_metrics.py application_security.py currencies.py database.py currencies.tsv ./
COPY templates/ templates/
COPY static/ static/

FROM base AS test

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir --only-binary=:all: --require-hashes -r requirements.txt
COPY tests/ tests/
USER 10001:10001
CMD ["python", "-m", "pytest", "-v", "-p", "no:cacheprovider"]

FROM base AS runtime

RUN python -m pip uninstall --yes pip \
    && rm -rf /usr/local/lib/python3.14/ensurepip

USER 10001:10001
EXPOSE 5000
HEALTHCHECK --interval=15s --timeout=4s --start-period=10s --retries=3 \
    CMD ["python", "-c", "from http.client import HTTPConnection\nconnection = HTTPConnection('127.0.0.1', 5000, timeout=2)\nconnection.request('GET', '/health')\nraise SystemExit(connection.getresponse().status != 200)"]
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "4", "--log-level", "warning", "--no-control-socket", "app:app"]
