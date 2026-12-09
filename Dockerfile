FROM python:3.14.3-slim-trixie AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    FLASK_DEBUG=0

WORKDIR /app

COPY requirements-runtime.txt ./
RUN python -m pip install --no-cache-dir -r requirements-runtime.txt gunicorn==27.0.1 \
    && groupadd --gid 10001 expense-tracker \
    && useradd --uid 10001 --gid 10001 --no-create-home expense-tracker \
    && install -d -o 10001 -g 10001 -m 0750 /app/instance

COPY app.py application_logging.py application_metrics.py currencies.py database.py currencies.tsv ./
COPY templates/ templates/
COPY static/ static/

FROM base AS test

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY tests/ tests/
USER 10001:10001
CMD ["python", "-m", "pytest", "-v", "-p", "no:cacheprovider"]

FROM base AS runtime

USER 10001:10001
EXPOSE 5000
HEALTHCHECK --interval=15s --timeout=4s --start-period=10s --retries=3 \
    CMD ["python", "-c", "from http.client import HTTPConnection\nconnection = HTTPConnection('127.0.0.1', 5000, timeout=2)\nconnection.request('GET', '/health')\nraise SystemExit(connection.getresponse().status != 200)"]
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "1", "--threads", "4", "--log-level", "warning", "--no-control-socket", "app:app"]
