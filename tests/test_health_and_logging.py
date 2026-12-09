import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta

import pytest

import database


def test_health_returns_json_without_logging_successes_or_changing_data(
    usd_client, database_path, expense_id, log_stream
):
    before = database_path.read_bytes()
    log_start = log_stream.getvalue()

    for _ in range(5):
        response = usd_client.get("/health")
        assert response.status_code == 200
        assert response.mimetype == "application/json"
        assert response.get_json() == {"status": "healthy", "database": "connected"}

    assert database_path.read_bytes() == before
    assert database.get_expense(expense_id) is not None
    assert log_stream.getvalue() == log_start


def test_health_missing_file_does_not_create_database(client, tmp_path, monkeypatch):
    missing = tmp_path / "absent" / "expenses.sqlite"
    monkeypatch.setattr(database, "DATABASE_PATH", missing)

    assert_health_unavailable(client.get("/health"))
    assert not missing.exists()
    assert not missing.parent.exists()


@pytest.mark.parametrize("table", ["expenses", "enabled_currencies"])
def test_health_requires_both_tables(client, database_path, table):
    with closing(sqlite3.connect(database_path)) as connection, connection:
        connection.execute(f'DROP TABLE "{table}"')
    before = database_path.read_bytes()

    assert_health_unavailable(client.get("/health"))
    assert database_path.read_bytes() == before


def test_health_failure_is_generic_and_logged_once(client, log_stream, monkeypatch):
    import app as app_module

    def failing_probe():
        raise sqlite3.OperationalError("PRIVATE_TEST_SQL and PRIVATE_TEST_PATH")

    monkeypatch.setattr(app_module, "check_database_health", failing_probe)
    offset = log_stream.tell()
    response = client.get("/health?token=PRIVATE_QUERY_TEST")

    assert_health_unavailable(response)
    event, = read_events(log_stream, offset)
    assert_request_event(event, "ERROR", "health_check_failed", "GET", "/health", 503)
    assert event["exception_type"] == "OperationalError"
    for private in ("PRIVATE_TEST_SQL", "PRIVATE_TEST_PATH", "PRIVATE_QUERY_TEST"):
        assert private not in response.get_data(as_text=True)
        assert private not in log_stream.getvalue()


def test_expense_logging_records_outcomes_without_sensitive_values(usd_client, expense_data, log_stream):
    from application_logging import JSONFormatter, configure_logging

    logger = configure_logging()
    handlers = logger.handlers.copy()
    assert configure_logging() is logger
    assert logger.handlers == handlers
    assert sum(isinstance(handler.formatter, JSONFormatter) for handler in handlers) == 1

    payload = {
        **expense_data,
        "title": 'PRIVATE_TITLE_TEST "quoted"\nSecond line',
        "category": "PRIVATE_CATEGORY_TEST",
        "amount": "4721.09",
    }
    usd_client.set_cookie("test_cookie", "PRIVATE_COOKIE_TEST")
    offset = log_stream.tell()
    created = usd_client.post(
        "/expenses?ref=PRIVATE_QUERY_TEST",
        data=payload,
        headers={"Authorization": "Bearer PRIVATE_AUTH_TEST"},
    )
    rejected = usd_client.post("/expenses", data={**payload, "amount": "NaN"})
    expense, = database.get_expense_data()[1]
    expense_id = expense["id"]
    edited = usd_client.post(f"/expenses/{expense_id}/edit", data=payload)
    deleted = usd_client.post(f"/expenses/{expense_id}/delete")

    assert [r.status_code for r in (created, rejected, edited, deleted)] == [303, 400, 303, 303]
    success, warning, edit_event, delete_event = read_events(log_stream, offset)
    assert_request_event(success, "INFO", "expense_created", "POST", "/expenses", 303)
    assert_request_event(warning, "WARNING", "invalid_expense_input", "POST", "/expenses", 400)
    assert_request_event(edit_event, "INFO", "expense_updated", "POST", "/expenses/<expense_id:expense_id>/edit", 303)
    assert_request_event(delete_event, "INFO", "expense_deleted", "POST", "/expenses/<expense_id:expense_id>/delete", 303)
    assert success["expense_id"] == edit_event["expense_id"] == delete_event["expense_id"] == expense_id
    assert success["currency"] == edit_event["currency"] == "USD"
    recorded = log_stream.getvalue()
    for private in ("PRIVATE_TITLE_TEST", "PRIVATE_CATEGORY_TEST", "4721.09", "PRIVATE_COOKIE_TEST",
                    "PRIVATE_AUTH_TEST", "PRIVATE_QUERY_TEST", "NaN"):
        assert private not in recorded


def test_expense_database_error_is_logged_once_and_hides_details(
    app, usd_client, expense_data, log_stream, monkeypatch
):
    import app as app_module

    def failing_write(**values):
        raise sqlite3.OperationalError("PRIVATE_DATABASE_DETAIL")

    monkeypatch.setattr(app_module, "add_expense", failing_write)
    monkeypatch.setitem(app.config, "PROPAGATE_EXCEPTIONS", False)
    offset = log_stream.tell()
    response = usd_client.post("/expenses", data=expense_data)

    assert response.status_code == 500
    assert b"PRIVATE_DATABASE_DETAIL" not in response.data
    assert "PRIVATE_DATABASE_DETAIL" not in log_stream.getvalue()
    assert database.get_expense_data()[1] == []
    event, = read_events(log_stream, offset)
    assert_request_event(event, "ERROR", "database_error", "POST", "/expenses", 500)
    assert event["exception_type"] == "OperationalError"


def assert_health_unavailable(response):
    assert response.status_code == 503
    assert response.mimetype == "application/json"
    assert response.get_json() == {"status": "unhealthy", "database": "unavailable"}


def read_events(stream, offset):
    return [json.loads(line) for line in stream.getvalue()[offset:].splitlines()]


def assert_request_event(record, level, event, method, path, status):
    assert (record["level"], record["event"], record["method"], record["path"], record["status_code"]) == (
        level, event, method, path, status
    )
    assert record["service"] == "expense-tracker"
    assert datetime.fromisoformat(record["timestamp"]).utcoffset() == timedelta(0)
    assert record["duration_ms"] >= 0
