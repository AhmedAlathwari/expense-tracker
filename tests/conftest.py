from io import StringIO

import pytest

import database


@pytest.fixture
def database_path(tmp_path, monkeypatch):
    path = tmp_path / "expenses.sqlite"
    monkeypatch.setattr(database, "DATABASE_PATH", path)
    database.init_db()
    try:
        yield path
    finally:
        path.unlink(missing_ok=True)


@pytest.fixture
def log_stream(monkeypatch):
    from application_logging import JSONFormatter, configure_logging

    stream = StringIO()
    handler, = [
        handler for handler in configure_logging().handlers
        if isinstance(handler.formatter, JSONFormatter)
    ]
    monkeypatch.setattr(handler, "stream", stream)
    return stream


@pytest.fixture
def app(database_path, log_stream, monkeypatch):
    # Importing the app initializes SQLite, so the database fixture must run first.
    from app import app

    monkeypatch.setitem(app.config, "TESTING", True)
    return app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def usd_client(client):
    response = client.post("/currencies", data={"currency_code": "USD"})
    assert response.status_code == 303
    return client


@pytest.fixture
def expense_data():
    return {
        "title": "Train ticket",
        "category": "Travel",
        "amount": "12.50",
        "date": "2026-01-15",
        "currency_code": "USD",
    }


@pytest.fixture
def expense_id(usd_client, expense_data):
    response = usd_client.post("/expenses", data=expense_data)
    assert response.status_code == 303
    expense, = database.get_expense_data()[1]
    return expense["id"]
