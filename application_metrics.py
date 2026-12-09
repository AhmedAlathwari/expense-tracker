import logging
from time import perf_counter

from flask import Response, g, request
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    ProcessCollector,
    generate_latest,
)

from application_logging import HTTP_METHODS, log_event


def register_metrics(app):
    registry = CollectorRegistry()
    ProcessCollector(registry=registry)

    requests = Counter(
        "expense_tracker_http_requests_total",
        "Completed application HTTP requests.",
        ("method", "route", "status_code"),
        registry=registry,
    )
    duration = Histogram(
        "expense_tracker_http_request_duration_seconds",
        "Application HTTP request duration in seconds.",
        ("method", "route"),
        buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
        registry=registry,
    )

    @app.get("/metrics")
    def metrics():
        return Response(generate_latest(registry), content_type=CONTENT_TYPE_LATEST)

    @app.after_request
    def record_metrics(response):
        if request.endpoint == "static" or request.path in {"/metrics", "/health"}:
            return response

        method = request.method if request.method in HTTP_METHODS else "OTHER"
        route = request.url_rule.rule if request.url_rule else "<unmatched>"
        try:
            requests.labels(method, route, str(response.status_code)).inc()
            started = g.get("request_started")
            if started is not None:
                duration.labels(method, route).observe(perf_counter() - started)
        except Exception:
            log_event(logging.ERROR, "metrics_recording_failed", "Request metrics could not be recorded.")
        return response
