import pytest
from werkzeug.datastructures import MultiDict

import database


def test_homepage_with_empty_database(client):
    response = client.get("/")

    assert response.status_code == 200
    assert b"Currency Overview" in response.data
    assert b"No currencies enabled." in response.data
    assert b"No expenses to chart yet." in response.data
    assert b"Enable a currency to start tracking expenses." in response.data
    assert b"data-expense-group=" not in response.data


def test_homepage_displays_and_filters_expenses(usd_client, expense_data, expense_id):
    assert usd_client.post("/currencies", data={"currency_code": "TRY"}).status_code == 303
    lira = {**expense_data, "title": "Campus lunch", "currency_code": "TRY", "amount": "40.50"}
    assert usd_client.post("/expenses", data=lira).status_code == 303

    home = usd_client.get("/")
    assert b"Train ticket" in home.data
    assert b"Campus lunch" in home.data
    assert b"USD: 1 expense (50%)" in home.data
    assert b"TRY: 1 expense (50%)" in home.data

    filtered = usd_client.get("/?currency=TRY")
    assert filtered.status_code == 200
    assert b"Campus lunch" in filtered.data
    assert b"Train ticket" not in filtered.data
    assert b'data-expense-group="TRY"' in filtered.data
    assert b'data-expense-group="USD"' not in filtered.data


def test_create_expense_persists_trimmed_fields(usd_client, expense_data):
    response = usd_client.post(
        "/expenses", data={**expense_data, "title": "  Rail pass  ", "category": " Travel "}
    )

    assert (response.status_code, response.location) == (303, "/")
    expense, = database.get_expense_data()[1]
    assert dict(expense) == {
        "id": expense["id"],
        "title": "Rail pass",
        "category": "Travel",
        "amount_minor": 1250,
        "currency_code": "USD",
        "date": "2026-01-15",
    }
    assert b"Rail pass" in usd_client.get("/").data


def test_edit_expense_prefills_and_persists_changes(usd_client, expense_data, expense_id):
    path = f"/expenses/{expense_id}/edit"
    form = usd_client.get(path)
    assert form.status_code == 200
    assert b'value="Train ticket"' in form.data
    assert b'value="12.50"' in form.data

    updated = {
        **expense_data,
        "title": "Coach ticket",
        "amount": "7.25",
        "category": "Transit",
        "date": "2024-02-29",
    }
    response = usd_client.post(path, data=updated)

    assert (response.status_code, response.location) == (303, "/")
    expense, = database.get_expense_data()[1]
    assert dict(expense) == {
        "id": expense_id,
        "title": "Coach ticket",
        "amount_minor": 725,
        "category": "Transit",
        "date": "2024-02-29",
        "currency_code": "USD",
    }


def test_delete_requires_post_and_persists(usd_client, expense_id):
    path = f"/expenses/{expense_id}/delete"
    assert usd_client.get(path).status_code == 405
    assert database.get_expense(expense_id) is not None

    response = usd_client.post(path)

    assert (response.status_code, response.location) == (303, "/")
    assert database.get_expense(expense_id) is None
    assert b"No expenses yet." in usd_client.get("/").data


@pytest.mark.parametrize(
    "expense_id_text",
    ["999", "0", "-1", "1.5", "not-an-id", "9223372036854775808", "9" * 100],
    ids=["nonexistent", "zero", "negative", "fraction", "text", "out-of-range", "too-many-digits"],
)
def test_invalid_expense_ids_return_404(usd_client, expense_data, expense_id, expense_id_text):
    edit = f"/expenses/{expense_id_text}/edit"
    delete = f"/expenses/{expense_id_text}/delete"

    assert usd_client.get(edit).status_code == 404
    assert usd_client.post(edit, data=expense_data).status_code == 404
    assert usd_client.post(delete).status_code == 404
    assert [row["id"] for row in database.get_expense_data()[1]] == [expense_id]


@pytest.mark.parametrize("field", ["title", "category", "amount", "currency_code", "date"])
def test_missing_required_field_is_rejected(usd_client, expense_data, expense_id, field):
    del expense_data[field]
    assert_rejected_without_changes(usd_client, expense_id, expense_data, b"are required.")


@pytest.mark.parametrize(
    ("changes", "error"),
    [
        pytest.param({"title": ""}, b"are required.", id="empty-title"),
        pytest.param({"category": " \t "}, b"are required.", id="whitespace-category"),
        pytest.param({"amount": " \t "}, b"are required.", id="whitespace-amount"),
        pytest.param({"title": "x" * 101}, b"at most 100 characters", id="long-title"),
        pytest.param({"category": "x" * 51}, b"at most 50 characters", id="long-category"),
        pytest.param({"amount": "0"}, b"positive amount", id="zero-amount"),
        pytest.param({"amount": "-0.01"}, b"positive amount", id="negative-amount"),
        pytest.param({"amount": "NaN"}, b"valid number", id="nan"),
        pytest.param({"amount": "Infinity"}, b"valid number", id="infinity"),
        pytest.param({"amount": "12.3.4"}, b"valid number", id="malformed-amount"),
        pytest.param({"amount": "92233720368547758.08"}, b"supported range", id="storage-overflow"),
        pytest.param({"amount": "0.001"}, b"2 decimal places", id="invalid-precision"),
        pytest.param({"currency_code": "XXX"}, b"supported ISO currency", id="unsupported-currency"),
        pytest.param({"currency_code": "TRY"}, b"enabled currency", id="disabled-currency"),
        pytest.param({"date": "20260115"}, b"YYYY-MM-DD", id="malformed-date"),
        pytest.param({"date": "2025-02-29"}, b"YYYY-MM-DD", id="impossible-date"),
    ],
)
def test_invalid_input_is_rejected_by_create_and_edit(usd_client, expense_data, expense_id, changes, error):
    assert_rejected_without_changes(usd_client, expense_id, {**expense_data, **changes}, error)


def test_duplicate_currency_fields_are_rejected(usd_client, expense_data, expense_id):
    duplicate = MultiDict([*expense_data.items(), ("currency_code", "JPY")])
    assert_rejected_without_changes(usd_client, expense_id, duplicate, b"Select exactly one currency.")


def assert_rejected_without_changes(client, expense_id, data, error):
    before = [dict(row) for row in database.get_expense_data()[1]]
    for path in ("/expenses", f"/expenses/{expense_id}/edit"):
        response = client.post(path, data=data)
        assert response.status_code == 400
        assert error in response.data
        assert "Set-Cookie" not in response.headers
        assert [dict(row) for row in database.get_expense_data()[1]] == before
