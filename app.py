from datetime import date
from math import cos, radians, sin

import click
from flask import Flask, abort, redirect, render_template, request, url_for
from werkzeug.routing import IntegerConverter

from currencies import CURRENCIES, MAX_MINOR_UNITS, format_minor_amount, parse_minor_amount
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

TITLE_MAX_LENGTH = 100
CATEGORY_MAX_LENGTH = 50


class ExpenseIDConverter(IntegerConverter):
    # Bound the digit count before Werkzeug attempts an integer conversion.
    regex = r"[0-9]{1,19}"

    def __init__(self, url_map):
        super().__init__(url_map, min=1, max=2**63 - 1)


app = Flask(__name__)
app.url_map.converters["expense_id"] = ExpenseIDConverter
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


LAST_CURRENCY_COOKIE = "last_expense_currency"


def chart_segments(counts, total_count):
    segments = []
    start = -90
    for code, count in counts.items():
        if not count:
            continue
        share = count / total_count
        sweep = 360 * share
        path = None
        if count != total_count:
            gap = min(1.7, sweep / 4)
            begin, end = radians(start + gap / 2), radians(start + sweep - gap / 2)
            x1, y1 = 90 + 65 * cos(begin), 90 + 65 * sin(begin)
            x2, y2 = 90 + 65 * cos(end), 90 + 65 * sin(end)
            large_arc = int(sweep - gap > 180)
            path = f"M {x1:.4f} {y1:.4f} A 65 65 0 {large_arc} 1 {x2:.4f} {y2:.4f}"

        segments.append({
            "code": code,
            "count": count,
            "percent": f"{share * 100:.1f}".removesuffix(".0"),
            "path": path,
            "tone": len(segments) % 8 + 1,
        })
        start += sweep
    return segments


def render_expenses(editing=None, values=None, error=None, picker_error=None):
    enabled, expenses = get_expense_data()
    groups = {code: [] for code in enabled}
    # Python integers keep currency totals exact even above SQLite's integer range.
    totals = dict.fromkeys(enabled, 0)
    for expense in expenses:
        code = expense["currency_code"]
        groups[code].append(expense)
        totals[code] += expense["amount_minor"]
    counts = {code: len(group) for code, group in groups.items()}

    requested = request.args.get("currency")
    selected_currency = requested if requested in groups else None
    if values is None:
        remembered = request.cookies.get(LAST_CURRENCY_COOKIE)
        default_currency = remembered if remembered in groups else next(iter(groups), "")
        values = {"currency_code": default_currency}

    return render_template(
        "index.html",
        groups=groups,
        totals=totals,
        counts=counts,
        total_count=len(expenses),
        segments=chart_segments(counts, len(expenses)),
        selected_currency=selected_currency,
        currency_options=CURRENCY_OPTIONS,
        currencies=CURRENCIES,
        max_minor_units=MAX_MINOR_UNITS,
        title_max_length=TITLE_MAX_LENGTH,
        category_max_length=CATEGORY_MAX_LENGTH,
        editing=editing,
        values=values,
        error=error,
        picker_error=picker_error,
    )


def redirect_home(removed_currency=None):
    currency = request.args.get("currency")
    if currency not in CURRENCIES or currency == removed_currency:
        currency = None
    return redirect(url_for("home", currency=currency), code=303)

@app.get("/")
def home():
    return render_expenses()


def submitted_currency():
    codes = request.form.getlist("currency_code")
    if len(codes) > 1:
        return None
    return codes[0].strip() if codes else ""


@app.post("/currencies")
def add_currency():
    code = submitted_currency()
    if code and code.isascii():
        code = code.upper()
    if code not in CURRENCIES:
        return render_expenses(picker_error="Select a supported ISO currency."), 400
    enable_currency(code)
    return redirect_home()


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
    response = redirect_home(removed_currency=code)
    if request.cookies.get(LAST_CURRENCY_COOKIE) == code:
        response.delete_cookie(LAST_CURRENCY_COOKIE, httponly=True, samesite="Lax")
    return response


def expense_form_values():
    values = {
        field: request.form.get(field, "").strip()
        for field in ("title", "amount", "category", "date")
    }
    values["currency_code"] = submitted_currency()
    return values


def validate_expense(values):
    title, amount, category, expense_date, code = (
        values[field] for field in ("title", "amount", "category", "date", "currency_code")
    )
    if code is None:
        raise ValueError("Select exactly one currency.")
    if not all((title, amount, category, expense_date, code)):
        raise ValueError("Title, amount, category, date, and currency are required.")
    # HTML maxlength measures UTF-16 code units, including two units for some characters.
    if len(title.encode("utf-16-le")) // 2 > TITLE_MAX_LENGTH:
        raise ValueError(f"Title must be at most {TITLE_MAX_LENGTH} characters.")
    if len(category.encode("utf-16-le")) // 2 > CATEGORY_MAX_LENGTH:
        raise ValueError(f"Category must be at most {CATEGORY_MAX_LENGTH} characters.")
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
    response = redirect_home()
    response.set_cookie(
        LAST_CURRENCY_COOKIE,
        values["currency_code"],
        max_age=180 * 24 * 60 * 60,
        httponly=True,
        samesite="Lax",
        secure=request.is_secure,
    )
    return response


@app.route("/expenses/<expense_id:expense_id>/edit", methods=["GET", "POST"])
def edit_expense(expense_id):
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
    return redirect_home()


@app.post("/expenses/<expense_id:expense_id>/delete")
def remove_expense(expense_id):
    if not delete_expense(expense_id):
        abort(404)
    return redirect_home()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
