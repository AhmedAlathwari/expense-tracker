import json
import logging
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from traceback import walk_tb

from flask import Flask, g, request

SERVICE = "expense-tracker"
HTTP_METHODS = frozenset({"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "CONNECT", "TRACE"})
EXPENSE_PATH = re.compile(r"/expenses/[^/]+/(edit|delete)")


class JSONFormatter(logging.Formatter):
    def format(self, record):
        return json.dumps(
            {
                "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
                "level": record.levelname,
                "service": SERVICE,
                "event": record.event,
                "message": record.getMessage(),
                **record.fields,
            },
            separators=(",", ":"),
            allow_nan=False,
        )


def configure_logging():
    logger = logging.getLogger(SERVICE)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(JSONFormatter())
        logger.addHandler(handler)

    # Request logging below replaces Werkzeug's access log, which can include a raw URL.
    logging.getLogger("werkzeug").disabled = True
    return logger


logger = configure_logging()


def log_event(level, event, message, **fields):
    logger.log(level, message, extra={"event": event, "fields": fields})


def mark_request(event, message, **fields):
    g.application_event = event, message, fields


def mark_request_error(event, message, **fields):
    g.application_error = event, message, fields


def exception_event(error_type, traceback):
    details = {"exception_type": error_type.__name__}
    for frame, line in walk_tb(traceback):
        module = frame.f_globals.get("__name__")
        filename = Path(frame.f_code.co_filename).name
        if module in {"app", "database", "currencies"} or (module == "__main__" and filename == "app.py"):
            details["source"] = f"{filename}:{line}"

    # Exception messages, source lines and local variables can contain submitted data.
    if issubclass(error_type, sqlite3.Error):
        return "database_error", "An unexpected SQLite operation failed.", details
    return "unexpected_exception", "An unexpected application exception occurred.", details


class LoggedFlask(Flask):
    def log_exception(self, exc_info):
        error_type, _, traceback = exc_info
        event, message, fields = exception_event(error_type, traceback)
        mark_request_error(event, message, **fields)


def start_request_timer():
    g.request_started = perf_counter()


def log_response(response):
    status = response.status_code
    if request.endpoint in {"static", "health", "metrics"} and status < 400:
        return response

    matched_expense = EXPENSE_PATH.fullmatch(request.path) if request.url_rule is None else None
    path = request.url_rule.rule if request.url_rule else "<unmatched>"
    if matched_expense:
        path = f"/expenses/<expense_id:expense_id>/{matched_expense[1]}"

    event_fields = g.get("application_event")
    if status >= 500:
        level = logging.ERROR
        event, message, details = g.get(
            "application_error", ("http_server_error", "Request completed with a server error.", {})
        )
    elif status >= 400:
        level = logging.WARNING
        if event_fields:
            event, message, details = event_fields
        elif status == 404 and request.endpoint in {"edit_expense", "remove_expense"}:
            event, message, details = (
                "expense_not_found", "Expense was not found.", {"expense_id": request.view_args["expense_id"]}
            )
        elif status == 404 and matched_expense:
            event, message, details = "invalid_expense_id", "Expense ID was invalid.", {}
        else:
            event, message, details = "http_client_error", "Request was rejected.", {}
    else:
        level = logging.INFO
        event, message, details = event_fields or ("request_completed", "Request completed.", {})

    fields = {
        "method": request.method if request.method in HTTP_METHODS else "OTHER",
        "path": path,
        "status_code": status,
    }
    started = g.get("request_started")
    if started is not None:
        fields["duration_ms"] = round((perf_counter() - started) * 1000, 3)
    log_event(level, event, message, **fields, **details)
    return response
