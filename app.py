from datetime import date

import click
from flask import Flask, abort, redirect, render_template, request, url_for

from currencies import CURRENCIES, format_minor_amount, parse_minor_amount
from database import (
    CurrencyDisabled,
    CurrencyInUse,
    LegacyCurrencyRequired,
    add_expense,
    delete_expense,
    disable_currency,
    enable_currency,
    get_expense,
    get_expense_data,
    init_db,
    update_expense,
)

app = Flask(__name__)
try:
    init_db()
except LegacyCurrencyRequired:
    app.config["CURRENCY_MIGRATION_PENDING"] = True

CURRENCY_OPTIONS = sorted(CURRENCIES.items(), key=lambda entry: (entry[1].name.casefold(), entry[0]))


@app.cli.command("migrate-expenses")
@click.option("--legacy-currency", required=True, help="Confirmed ISO currency code of all legacy expenses.")
def migrate_expenses_command(legacy_currency):
    try:
        migrated = init_db(legacy_currency.strip().upper())
    except ValueError as error:
        raise click.ClickException(str(error)) from error
    app.config["CURRENCY_MIGRATION_PENDING"] = False
    click.echo(f"Migrated {migrated} expense(s).")


@app.before_request
def require_currency_migration():
    if app.config.get("CURRENCY_MIGRATION_PENDING") and request.endpoint != "static":
        return render_template("index.html", migration_pending=True), 503


@app.template_filter("currency_amount")
def currency_amount(amount_minor, code):
    return format_minor_amount(amount_minor, CURRENCIES[code].minor_units)


def render_expenses(editing=None, values=None, error=None, picker_error=None):
    enabled, expenses = get_expense_data()
    totals = {code: 0 for code in enabled}
    counts = dict.fromkeys(enabled, 0)
    for expense in expenses:
        code = expense["currency_code"]
        totals[code] += expense["amount_minor"]
        counts[code] += 1

    if values is None:
        values = {"currency_code": enabled[0]} if len(enabled) == 1 else {}

    return render_template(
        "index.html",
        expenses=expenses,
        totals=totals,
        counts=counts,
        currency_options=CURRENCY_OPTIONS,
        currencies=CURRENCIES,
        editing=editing,
        values=values,
        error=error,
        picker_error=picker_error,
    )


@app.get("/")
def home():
    return render_expenses()


@app.post("/currencies")
def add_currency():
    code = request.form.get("currency_code", "").strip().upper()
    if code not in CURRENCIES:
        return render_expenses(picker_error="Select a supported ISO currency."), 400
    enable_currency(code)
    return redirect(url_for("home"), code=303)


@app.post("/currencies/<code>/remove")
def remove_currency(code):
    if code not in CURRENCIES:
        abort(404)
    try:
        removed = disable_currency(code)
    except CurrencyInUse:
        return render_expenses(picker_error="This currency has expenses and cannot be removed."), 409
    if not removed:
        abort(404)
    return redirect(url_for("home"), code=303)


def expense_form_values():
    return {
        field: request.form.get(field, "").strip()
        for field in ("title", "amount", "category", "date", "currency_code")
    }


def validate_expense(values):
    title, amount, category, expense_date, code = (
        values[field] for field in ("title", "amount", "category", "date", "currency_code")
    )
    if not all((title, amount, category, expense_date, code)):
        raise ValueError("Title, amount, category, date, and currency are required.")
    if code not in CURRENCIES:
        raise ValueError("Select a supported ISO currency.")

    amount_minor = parse_minor_amount(amount, CURRENCIES[code].minor_units)

    date_error = "Date must be a valid date in YYYY-MM-DD format."
    try:
        parsed_date = date.fromisoformat(expense_date)
    except ValueError:
        raise ValueError(date_error) from None
    if parsed_date.isoformat() != expense_date:
        raise ValueError(date_error)

    return {
        "title": title,
        "amount_minor": amount_minor,
        "category": category,
        "date": expense_date,
        "currency_code": code,
    }


@app.post("/expenses")
def create_expense():
    values = expense_form_values()
    try:
        add_expense(**validate_expense(values))
    except CurrencyDisabled:
        return render_expenses(values=values, error="Select an enabled currency."), 400
    except ValueError as error:
        return render_expenses(values=values, error=str(error)), 400
    return redirect(url_for("home"), code=303)


@app.route("/expenses/<int:expense_id>/edit", methods=["GET", "POST"])
def edit_expense(expense_id):
    if expense_id >= 2**63:
        abort(404)
    expense = get_expense(expense_id)
    if expense is None:
        abort(404)

    if request.method != "POST":
        values = dict(expense)
        values["amount"] = currency_amount(expense["amount_minor"], expense["currency_code"])
        return render_expenses(editing=expense, values=values)

    values = expense_form_values()
    try:
        updated = update_expense(expense_id, **validate_expense(values))
    except CurrencyDisabled:
        return render_expenses(editing=expense, values=values, error="Select an enabled currency."), 400
    except ValueError as error:
        return render_expenses(editing=expense, values=values, error=str(error)), 400

    if not updated:
        abort(404)
    return redirect(url_for("home"), code=303)


@app.post("/expenses/<int:expense_id>/delete")
def remove_expense(expense_id):
    if not delete_expense(expense_id):
        abort(404)
    return redirect(url_for("home"), code=303)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
