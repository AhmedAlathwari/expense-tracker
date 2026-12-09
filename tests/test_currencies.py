import pytest

import database
from currencies import CURRENCIES, MAX_MINOR_UNITS, format_minor_amount, parse_minor_amount


@pytest.mark.parametrize(
    ("code", "amount", "stored", "formatted"),
    [
        ("USD", "0.10", 10, "0.10"),
        ("TRY", "12.30", 1230, "12.30"),
        ("JPY", "42", 42, "42"),
        ("KWD", "1.125", 1125, "1.125"),
        ("USD", "92233720368547758.07", MAX_MINOR_UNITS, "92233720368547758.07"),
        ("JPY", "9223372036854775807", MAX_MINOR_UNITS, "9223372036854775807"),
    ],
)
def test_money_converts_and_formats_exactly(code, amount, stored, formatted):
    places = CURRENCIES[code].minor_units

    assert parse_minor_amount(amount, places) == stored
    assert format_minor_amount(stored, places) == formatted


@pytest.mark.parametrize(
    ("code", "amount"),
    [
        ("USD", "0.001"),
        ("TRY", "1.001"),
        ("JPY", "1.1"),
        ("KWD", "1.0001"),
        ("USD", "92233720368547758.08"),
        ("JPY", "9223372036854775808"),
    ],
)
def test_money_rejects_extra_precision_or_storage_overflow(code, amount):
    with pytest.raises(ValueError):
        parse_minor_amount(amount, CURRENCIES[code].minor_units)


def test_currency_enable_is_idempotent_and_rejects_unsupported_codes(client):
    for code in ("USD", " usd "):
        response = client.post("/currencies", data={"currency_code": code})
        assert (response.status_code, response.location) == (303, "/")

    response = client.post("/currencies", data={"currency_code": "XXX"})
    assert response.status_code == 400
    assert database.get_expense_data()[0] == ["USD"]


def test_currency_removal_requires_no_associated_expenses(usd_client, expense_id):
    assert usd_client.post("/currencies", data={"currency_code": "TRY"}).status_code == 303

    blocked = usd_client.post("/currencies/USD/remove")
    assert blocked.status_code == 409
    assert database.get_expense(expense_id)["currency_code"] == "USD"

    removed = usd_client.post("/currencies/TRY/remove")
    assert (removed.status_code, removed.location) == (303, "/")
    assert database.get_expense_data()[0] == ["USD"]
    assert usd_client.post("/currencies/TRY/remove").status_code == 404


def test_totals_stay_exact_and_separate_when_expense_changes_currency(usd_client, expense_data):
    assert usd_client.post("/currencies", data={"currency_code": "KWD"}).status_code == 303
    for amount, code in (("0.10", "USD"), ("0.20", "USD"), ("1.125", "KWD")):
        payload = {**expense_data, "amount": amount, "currency_code": code}
        assert usd_client.post("/expenses", data=payload).status_code == 303

    page = usd_client.get("/").get_data(as_text=True)
    assert_card(page, "USD", "0.30", "2 expenses")
    assert_card(page, "KWD", "1.125", "1 expense")

    moved, = [row for row in database.get_expense_data()[1] if row["amount_minor"] == 10]
    response = usd_client.post(
        f"/expenses/{moved['id']}/edit",
        data={**expense_data, "currency_code": "KWD", "amount": "2.125"},
    )
    assert response.status_code == 303
    assert database.get_expense(moved["id"])["currency_code"] == "KWD"

    page = usd_client.get("/").get_data(as_text=True)
    assert_card(page, "USD", "0.20", "1 expense")
    assert_card(page, "KWD", "3.250", "2 expenses")


def test_currency_total_can_exceed_sqlite_integer_limit(usd_client, expense_data):
    for _ in range(2):
        response = usd_client.post("/expenses", data={**expense_data, "amount": "92233720368547758.07"})
        assert response.status_code == 303

    page = usd_client.get("/").get_data(as_text=True)
    assert_card(page, "USD", "184467440737095516.14", "2 expenses")


def assert_card(page, code, amount, count):
    card = page.split(f'data-currency-card="{code}"', 1)[1].split("</a>", 1)[0]
    assert f'class="currency-card-total">{amount}</strong>' in card
    assert f'class="currency-card-count">{count}</span>' in card
