from io import StringIO
import secrets

import pytest
from flask.testing import FlaskClient
from werkzeug.datastructures import MultiDict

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
    monkeypatch.setitem(app.config, "SECRET_KEY", secrets.token_bytes(32))
    return app


@pytest.fixture
def client(app, monkeypatch):
    monkeypatch.setattr(app, "test_client_class", FormClient)
    return app.test_client()


class FormClient(FlaskClient):
    def post(self, *args, data=None, **kwargs):
        if data is not None and not isinstance(data, (dict, MultiDict)):
            return super().post(*args, data=data, **kwargs)
        with self.session_transaction() as session:
            token = session.setdefault("csrf_token", secrets.token_urlsafe(32))
        data = MultiDict(data)
        data.add("csrf_token", token)
        return super().post(*args, data=data, **kwargs)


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
