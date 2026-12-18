import re

import pytest
from werkzeug.datastructures import MultiDict


def csrf_token(client):
    page = client.get("/")
    return re.search(rb'name="csrf_token" value="([^"]+)"', page.data).group(1).decode("ascii")


@pytest.mark.parametrize("route", [
    "/currencies", "/currencies/USD/remove", "/expenses",
    "/expenses/1/edit", "/expenses/1/delete",
])
def test_missing_token_is_rejected_without_side_effects(app, database_path, route):
    client = app.test_client()
    before = database_path.read_bytes()
    response = client.post(route, data={"currency_code": "USD"})
    assert response.status_code == 403
    assert not response.headers.getlist("Set-Cookie")
    assert database_path.read_bytes() == before


@pytest.mark.parametrize("condition", ["invalid", "duplicate", "other session", "origin", "fetch metadata"])
def test_invalid_request_context_is_rejected(app, database_path, log_stream, condition):
    client = app.test_client()
    token = csrf_token(client)
    values = MultiDict([("currency_code", "USD"), ("csrf_token", token)])
    headers = {}
    if condition == "invalid":
        values["csrf_token"] = "PRIVATE_INVALID_TOKEN"
    elif condition == "duplicate":
        values.add("csrf_token", token)
    elif condition == "other session":
        client = app.test_client()
        assert csrf_token(client) != token
    elif condition == "origin":
        headers["Origin"] = "https://other.example"
    else:
        headers["Sec-Fetch-Site"] = "cross-site"

    before = database_path.read_bytes()
    response = client.post("/currencies", data=values, headers=headers)
    assert response.status_code == 403
    assert not response.headers.getlist("Set-Cookie")
    assert database_path.read_bytes() == before
    assert "request_rejected" in log_stream.getvalue()
    for private in (token, "PRIVATE_INVALID_TOKEN", "other.example"):
        assert private not in log_stream.getvalue()
        assert private.encode() not in response.data


def test_trusted_hosts_and_internal_scrape(app, database_path):
    client = app.test_client()
    before = database_path.read_bytes()
    assert client.get("/", base_url="http://other.example").status_code == 400
    assert client.post("/expenses", base_url="http://other.example").status_code == 400
    assert client.get("/", base_url="http://app:5000").status_code == 403
    assert client.get("/metrics", base_url="http://app:5000").status_code == 200
    assert database_path.read_bytes() == before


def test_request_body_limit(app, database_path):
    client = app.test_client()
    token = csrf_token(client)
    before = database_path.read_bytes()
    response = client.post("/currencies", data={"csrf_token": token, "currency_code": "x" * 65536})
    assert response.status_code == 413
    assert database_path.read_bytes() == before


def test_browser_session_headers_and_safe_title(app, expense_data):
    client = app.test_client()
    token = csrf_token(client)
    response = client.get("/")
    policy = response.headers["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in policy
    assert "'unsafe-inline'" not in policy
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "same-origin"
    assert "camera=()" in response.headers["Permissions-Policy"]
    assert "no-store" in response.headers["Cache-Control"]
    assert "Strict-Transport-Security" not in response.headers
    cookie = client.get_cookie("session")
    assert cookie.http_only and cookie.same_site == "Lax"
    assert not cookie.secure

    headers = {"Origin": "http://localhost", "Sec-Fetch-Site": "same-origin"}
    assert client.post("/currencies", headers=headers, data={"csrf_token": token, "currency_code": "USD"}).status_code == 303
    title = "<em>Kid's notebook</em>"
    created = client.post("/expenses", headers=headers, data={**expense_data, "csrf_token": token, "title": title})
    assert created.status_code == 303
    page = client.get("/")
    assert b"&lt;em&gt;Kid&#39;s notebook&lt;/em&gt;" in page.data
    assert title.encode() not in page.data
    assert client.get("/expenses/1/delete").status_code == 405

def test_non_form_body_limit(app, database_path):
    before = database_path.read_bytes()
    response = app.test_client().post("/expenses", data=b"x" * 16385, content_type="text/plain")
    assert response.status_code == 413
    assert database_path.read_bytes() == before


def test_private_multiline_submission(usd_client, expense_data, log_stream):
    import json

    title = "O'Connor" + chr(10) + "SyntheticPrivate"
    response = usd_client.post("/expenses", data={**expense_data, "title": title})
    assert response.status_code == 303
    assert b"O&#39;Connor" in usd_client.get("/").data
    logs = log_stream.getvalue()
    assert "SyntheticPrivate" not in logs
    assert "SyntheticPrivate" not in usd_client.get("/metrics").get_data(as_text=True)
    assert sum(json.loads(line)["event"] == "expense_created" for line in logs.splitlines()) == 1
