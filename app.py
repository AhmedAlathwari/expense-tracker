import math
from datetime import date

from flask import Flask, abort, redirect, render_template, request, url_for

from database import add_expense, delete_expense, get_expense_summary, get_expenses, init_db

app = Flask(__name__)
init_db()


@app.get("/")
def home():
    expenses = get_expenses()
    summary = get_expense_summary()
    return render_template("index.html", expenses=expenses, summary=summary)


@app.post("/expenses")
def create_expense():
    title = request.form.get("title", "").strip()
    amount_text = request.form.get("amount", "").strip()
    category = request.form.get("category", "").strip()
    expense_date = request.form.get("date", "").strip()

    if not all((title, amount_text, category, expense_date)):
        abort(400, "Title, amount, category, and date are required.")

    amount_error = "Amount must be a finite number greater than zero."
    try:
        amount = float(amount_text)
    except ValueError:
        abort(400, amount_error)
    if not math.isfinite(amount) or amount <= 0:
        abort(400, amount_error)

    date_error = "Date must be a valid date in YYYY-MM-DD format."
    try:
        parsed_date = date.fromisoformat(expense_date)
    except ValueError:
        abort(400, date_error)
    if parsed_date.isoformat() != expense_date:
        abort(400, date_error)

    add_expense(title, amount, category, expense_date)
    return redirect(url_for("home"), code=303)


@app.post("/expenses/<int:expense_id>/delete")
def remove_expense(expense_id):
    if not delete_expense(expense_id):
        abort(404)
    return redirect(url_for("home"), code=303)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
