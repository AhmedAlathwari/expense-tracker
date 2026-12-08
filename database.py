import sqlite3
from contextlib import closing
from pathlib import Path

DATABASE_PATH = Path(__file__).resolve().parent / "instance" / "expenses.db"


def get_connection():
    DATABASE_PATH.parent.mkdir(exist_ok=True)
    return sqlite3.connect(DATABASE_PATH)


def init_db():
    with closing(get_connection()) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                amount REAL NOT NULL,
                category TEXT NOT NULL,
                date TEXT NOT NULL
            )
            """
        )
        connection.commit()


def get_expenses():
    with closing(get_connection()) as connection:
        connection.row_factory = sqlite3.Row
        return connection.execute(
            """
            SELECT id, title, amount, category, date
            FROM expenses
            ORDER BY date DESC, id DESC
            """
        ).fetchall()


def get_expense(expense_id):
    with closing(get_connection()) as connection:
        connection.row_factory = sqlite3.Row
        return connection.execute(
            "SELECT id, title, amount, category, date FROM expenses WHERE id = ?",
            (expense_id,),
        ).fetchone()


def get_expense_summary():
    with closing(get_connection()) as connection:
        total_amount, expense_count = connection.execute(
            "SELECT COALESCE(SUM(amount), 0), COUNT(*) FROM expenses"
        ).fetchone()
    return {"total_amount": total_amount, "expense_count": expense_count}


def add_expense(title, amount, category, date):
    with closing(get_connection()) as connection:
        connection.execute(
            """
            INSERT INTO expenses (title, amount, category, date)
            VALUES (?, ?, ?, ?)
            """,
            (title, amount, category, date),
        )
        connection.commit()


def update_expense(expense_id, title, amount, category, date):
    with closing(get_connection()) as connection:
        cursor = connection.execute(
            """
            UPDATE expenses
            SET title = ?, amount = ?, category = ?, date = ?
            WHERE id = ?
            """,
            (title, amount, category, date, expense_id),
        )
        connection.commit()
        return cursor.rowcount > 0


def delete_expense(expense_id):
    if not -(2**63) <= expense_id < 2**63:
        return False

    with closing(get_connection()) as connection:
        cursor = connection.execute(
            "DELETE FROM expenses WHERE id = ?",
            (expense_id,),
        )
        connection.commit()
        return cursor.rowcount > 0
