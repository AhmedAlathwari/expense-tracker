import json
import sqlite3

from prometheus_client import CONTENT_TYPE_LATEST, Counter
from prometheus_client.parser import text_string_to_metric_families

REQUESTS = "expense_tracker_http_requests_total"
DURATION = "expense_tracker_http_request_duration_seconds"


def scrape(client):
    response = client.get("/metrics")
    assert response.status_code == 200
    return response.get_data(as_text=True)


def samples(text):
    values = {}
    for family in text_string_to_metric_families(text):
        for sample in family.samples:
            key = sample.name, frozenset(sample.labels.items())
            assert key not in values, f"Duplicate sample: {key}"
            values[key] = sample.value
    return values


def value(values, name, **labels):
    return values.get((name, frozenset(labels.items())), 0)


def test_metrics_exposition_format(client):
    response = client.get("/metrics")
    assert response.status_code == 200
    assert response.mimetype == "text/plain"
    assert response.content_type == CONTENT_TYPE_LATEST

    families = {family.name: family.type for family in text_string_to_metric_families(response.get_data(as_text=True))}
    assert families["expense_tracker_http_requests"] == "counter"
    assert families[DURATION] == "histogram"
    assert "up" not in families


def test_successes_increment_counter_and_histogram_once_per_request(client):
    labels = {"method": "GET", "route": "/"}
    before = samples(scrape(client))

    for _ in range(3):
        assert client.get("/?currency=USD").status_code == 200

    after = samples(scrape(client))
    for name, dimensions in (
        (REQUESTS, {**labels, "status_code": "200"}),
        (DURATION + "_count", labels),
        (DURATION + "_bucket", {**labels, "le": "+Inf"}),
    ):
        assert value(after, name, **dimensions) - value(before, name, **dimensions) == 3
    assert value(after, DURATION + "_sum", **labels) > value(before, DURATION + "_sum", **labels)


def test_redirect_validation_and_currency_conflict_are_counted(usd_client, expense_data):
    before = samples(scrape(usd_client))
    assert usd_client.post("/expenses", data=expense_data).status_code == 303
    assert usd_client.post("/expenses", data={**expense_data, "amount": "0"}).status_code == 400
    assert usd_client.post("/currencies/USD/remove").status_code == 409

    after = samples(scrape(usd_client))
    for route, status in (("/expenses", "303"), ("/expenses", "400"), ("/currencies/<code>/remove", "409")):
        labels = {"method": "POST", "route": route, "status_code": status}
        assert value(after, REQUESTS, **labels) - value(before, REQUESTS, **labels) == 1
    assert value(after, DURATION + "_count", method="POST", route="/expenses") - value(
        before, DURATION + "_count", method="POST", route="/expenses"
    ) == 2


def test_routes_and_methods_use_only_bounded_labels(client):
    before = samples(scrape(client))
    assert client.get("/expenses/918273645/edit?currency=PRIVATE_QUERY").status_code == 404
    assert client.get("/private-path-value").status_code == 404
    assert client.open("/expenses", method="PRIVATE_METHOD").status_code == 405
    assert client.put("/expenses").status_code == 405

    text = scrape(client)
    after = samples(text)
    for method, route, status in (
        ("GET", "/expenses/<expense_id:expense_id>/edit", "404"),
        ("GET", "<unmatched>", "404"),
        ("OTHER", "<unmatched>", "405"),
        ("PUT", "<unmatched>", "405"),
    ):
        labels = {"method": method, "route": route, "status_code": status}
        assert value(after, REQUESTS, **labels) - value(before, REQUESTS, **labels) == 1
    for forbidden in ("918273645", "PRIVATE_QUERY", "private-path-value", "PRIVATE_METHOD"):
        assert forbidden not in text


def test_monitoring_and_static_requests_do_not_change_application_metrics(client, log_stream, monkeypatch):
    import app as app_module

    before = scrape(client)
    assert client.get("/health").status_code == 200
    assert client.get("/static/style.css").status_code == 200
    assert client.get("/static/missing-metrics-fixture.png").status_code == 404

    def unavailable():
        raise sqlite3.OperationalError("synthetic failure")

    monkeypatch.setattr(app_module, "check_database_health", unavailable)
    assert client.get("/health").status_code == 503
    assert client.post("/metrics").status_code == 405
    after = scrape(client)
    before_http = {key: count for key, count in samples(before).items() if key[0].startswith("expense_tracker_http_")}
    after_http = {key: count for key, count in samples(after).items() if key[0].startswith("expense_tracker_http_")}
    assert before_http == after_http
    entries = [json.loads(line) for line in log_stream.getvalue().splitlines()]
    assert not any(event.get("path") == "/metrics" and event["level"] == "INFO" for event in entries)
    assert any(event["event"] == "health_check_failed" and event["status_code"] == 503 for event in entries)


def test_metrics_remain_available_during_migration(client, app, monkeypatch):
    monkeypatch.setitem(app.config, "CURRENCY_MIGRATION_PENDING", True)
    assert client.get("/health").status_code == 503
    assert client.get("/").status_code == 503
    assert "expense_tracker_http_requests_total" in scrape(client)


def test_metrics_never_contain_expense_fields(usd_client, expense_data):
    private_fields = {"title": "SyntheticPrivateTitle", "category": "SyntheticPrivateCategory", "amount": "1837.92"}
    assert usd_client.post("/expenses", data={**expense_data, **private_fields}).status_code == 303
    text = scrape(usd_client)
    for field in (*private_fields.values(), expense_data["currency_code"], expense_data["date"]):
        assert field not in text


def test_simulated_server_error_counts_and_logs_once(client, app, monkeypatch, log_stream):
    import app as app_module

    def fail():
        raise sqlite3.OperationalError("synthetic private failure")

    monkeypatch.setattr(app_module, "get_expense_data", fail)
    monkeypatch.setitem(app.config, "PROPAGATE_EXCEPTIONS", False)
    before = samples(scrape(client))
    assert client.get("/").status_code == 500
    after = samples(scrape(client))

    labels = {"method": "GET", "route": "/"}
    assert value(after, REQUESTS, **labels, status_code="500") - value(before, REQUESTS, **labels, status_code="500") == 1
    assert value(after, DURATION + "_count", **labels) - value(before, DURATION + "_count", **labels) == 1
    events = [json.loads(line) for line in log_stream.getvalue().splitlines()]
    errors = [event for event in events if event["event"] == "database_error"]
    assert len(errors) == 1
    assert errors[0]["status_code"] == 500
    assert "synthetic private failure" not in log_stream.getvalue()


def test_metric_recording_failure_preserves_http_response(client, monkeypatch, log_stream):
    def fail(_counter):
        raise RuntimeError("synthetic metric failure")

    monkeypatch.setattr(Counter, "inc", fail)
    assert client.get("/").status_code == 200
    entries = [json.loads(line) for line in log_stream.getvalue().splitlines()]
    assert {entry["event"] for entry in entries} >= {"metrics_recording_failed", "request_completed"}
    assert "synthetic metric failure" not in log_stream.getvalue()
