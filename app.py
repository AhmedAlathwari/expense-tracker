import math
from datetime import date

from flask import Flask, abort, redirect, render_template, request, url_for

from database import (
    add_expense,
    delete_expense,
    get_expense,
    get_expense_summary,
    get_expenses,
    init_db,
    update_expense,
)

app = Flask(__name__)
init_db()


def render_expenses(editing=None, values=None, error=None):
    return render_template(
        "index.html",
        expenses=get_expenses(),
        summary=get_expense_summary(),
        editing=editing,
        values=values if values is not None else {},
        error=error,
    )


@app.get("/")
def home():
    return render_expenses()


def expense_form_values():
    return {
        field: request.form.get(field, "").strip()
        for field in ("title", "amount", "category", "date")
    }


def validate_expense(values):
    if not all(values.values()):
        raise ValueError("Title, amount, category, and date are required.")

    amount_error = "Amount must be a finite number greater than zero."
    try:
        amount = float(values["amount"])
    except ValueError:
        raise ValueError(amount_error) from None
    if not math.isfinite(amount) or amount <= 0:
        raise ValueError(amount_error)

    date_error = "Date must be a valid date in YYYY-MM-DD format."
    try:
        parsed_date = date.fromisoformat(values["date"])
    except ValueError:
        raise ValueError(date_error) from None
    if parsed_date.isoformat() != values["date"]:
        raise ValueError(date_error)

    return {**values, "amount": amount}


@app.post("/expenses")
def create_expense():
    try:
        expense = validate_expense(expense_form_values())
    except ValueError as error:
        abort(400, str(error))

    add_expense(**expense)
    return redirect(url_for("home"), code=303)


@app.route("/expenses/<int:expense_id>/edit", methods=["GET", "POST"])
def edit_expense(expense_id):
    if expense_id >= 2**63:
        abort(404)
    expense = get_expense(expense_id)
    if expense is None:
        abort(404)

    if request.method != "POST":
        return render_expenses(editing=expense, values=expense)

    values = expense_form_values()
    try:
        changes = validate_expense(values)
    except ValueError as error:
        return render_expenses(editing=expense, values=values, error=str(error)), 400

    if not update_expense(expense_id, **changes):
        abort(404)
    return redirect(url_for("home"), code=303)


@app.post("/expenses/<int:expense_id>/delete")
def remove_expense(expense_id):
    if not delete_expense(expense_id):
        abort(404)
    return redirect(url_for("home"), code=303)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
