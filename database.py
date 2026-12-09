import sqlite3
from contextlib import closing
from pathlib import Path

from currencies import CURRENCIES, parse_minor_amount

DATABASE_PATH = Path(__file__).resolve().parent / "instance" / "expenses.db"
EXPENSE_COLUMNS = "id, title, amount_minor, currency_code, category, date"


class LegacyCurrencyRequired(ValueError):
    pass


class CurrencyDisabled(ValueError):
    pass


class CurrencyInUse(ValueError):
    pass


def get_connection():
    DATABASE_PATH.parent.mkdir(exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def check_database_health():
    uri = DATABASE_PATH.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=1.0)) as connection:
        connection.execute(
            """
            SELECT (SELECT 1 FROM expenses LIMIT 1),
                   (SELECT 1 FROM enabled_currencies LIMIT 1)
            """
        ).fetchone()


def init_db(legacy_currency=None):
    if legacy_currency is not None and legacy_currency not in CURRENCIES:
        raise ValueError("Select a supported ISO currency code.")

    with closing(get_connection()) as connection, connection:
        # Lock writes before inspecting the legacy schema or converting any rows.
        connection.execute("BEGIN IMMEDIATE")
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(expenses)")}
        if {"currency_code", "amount_minor"} <= columns:
            return 0
        if columns & {"currency_code", "amount_minor"}:
            raise ValueError("The expense database has an incomplete currency migration.")

        legacy_rows = connection.execute("SELECT id, amount FROM expenses").fetchall() if columns else []
        if legacy_rows and legacy_currency is None:
            raise LegacyCurrencyRequired("Confirm the currency of the existing expenses before migration.")

        converted = []
        if legacy_rows:
            minor_units = CURRENCIES[legacy_currency].minor_units
            for row in legacy_rows:
                try:
                    amount = parse_minor_amount(str(row["amount"]), minor_units)
                except ValueError as error:
                    raise ValueError(f"Expense {row['id']} cannot be migrated to {legacy_currency}: {error}") from None
                converted.append((legacy_currency, amount, row["id"]))

        connection.execute("CREATE TABLE enabled_currencies (code TEXT PRIMARY KEY NOT NULL)")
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
        connection.execute(
            "ALTER TABLE expenses ADD COLUMN currency_code TEXT REFERENCES enabled_currencies(code)"
        )
        connection.execute(
            "ALTER TABLE expenses ADD COLUMN amount_minor INTEGER CHECK("
            "amount_minor IS NULL OR (typeof(amount_minor) = 'integer' AND amount_minor > 0))"
        )
        if converted:
            connection.execute("INSERT INTO enabled_currencies (code) VALUES (?)", (legacy_currency,))
            connection.executemany(
                "UPDATE expenses SET currency_code = ?, amount_minor = ? WHERE id = ?",
                converted,
            )
        connection.execute("CREATE INDEX expenses_currency_code ON expenses (currency_code)")
        connection.execute(
            """
            CREATE TRIGGER expenses_require_currency_on_insert
            BEFORE INSERT ON expenses
            WHEN NEW.currency_code IS NULL OR NEW.amount_minor IS NULL
            BEGIN
                SELECT RAISE(ABORT, 'An expense requires a currency and a minor-unit amount');
            END
            """
        )
        connection.execute(
            """
            CREATE TRIGGER expenses_require_currency_on_update
            BEFORE UPDATE OF currency_code, amount_minor ON expenses
            WHEN NEW.currency_code IS NULL OR NEW.amount_minor IS NULL
            BEGIN
                SELECT RAISE(ABORT, 'An expense requires a currency and a minor-unit amount');
            END
            """
        )
        return len(converted)


def get_expense_data():
    with closing(get_connection()) as connection, connection:
        connection.execute("BEGIN")
        enabled = [row["code"] for row in connection.execute("SELECT code FROM enabled_currencies ORDER BY code")]
        expenses = connection.execute(
            f"SELECT {EXPENSE_COLUMNS} FROM expenses ORDER BY date DESC, id DESC"
        ).fetchall()
        return enabled, expenses


def get_expense(expense_id):
    with closing(get_connection()) as connection:
        return connection.execute(
            f"SELECT {EXPENSE_COLUMNS} FROM expenses WHERE id = ?", (expense_id,)
        ).fetchone()


def enable_currency(code):
    if code not in CURRENCIES:
        raise ValueError("Select a supported ISO currency code.")
    with closing(get_connection()) as connection, connection:
        connection.execute("INSERT INTO enabled_currencies (code) VALUES (?) ON CONFLICT DO NOTHING", (code,))


def disable_currency(code):
    with closing(get_connection()) as connection, connection:
        result = connection.execute(
            """
            DELETE FROM enabled_currencies
            WHERE code = ? AND NOT EXISTS (SELECT 1 FROM expenses WHERE currency_code = ?)
            """,
            (code, code),
        )
        if not result.rowcount and _is_currency_enabled(connection, code):
            raise CurrencyInUse()
        return result.rowcount == 1


def _is_currency_enabled(connection, code):
    return connection.execute("SELECT 1 FROM enabled_currencies WHERE code = ?", (code,)).fetchone() is not None


def _expense_fields(title, amount_minor, category, date, currency_code):
    # The original non-null REAL column remains for compatibility. Calculations use amount_minor.
    legacy_amount = amount_minor / 10**CURRENCIES[currency_code].minor_units
    return title, legacy_amount, category, date, currency_code, amount_minor


def add_expense(title, amount_minor, category, date, currency_code):
    with closing(get_connection()) as connection, connection:
        result = connection.execute(
            """
            INSERT INTO expenses (title, amount, category, date, currency_code, amount_minor)
            SELECT ?, ?, ?, ?, ?, ? WHERE EXISTS (SELECT 1 FROM enabled_currencies WHERE code = ?)
            """,
            (*_expense_fields(title, amount_minor, category, date, currency_code), currency_code),
        )
        if not result.rowcount:
            raise CurrencyDisabled()
        return result.lastrowid


def update_expense(expense_id, title, amount_minor, category, date, currency_code):
    with closing(get_connection()) as connection, connection:
        result = connection.execute(
            """
            UPDATE expenses
            SET title = ?, amount = ?, category = ?, date = ?, currency_code = ?, amount_minor = ?
            WHERE id = ? AND EXISTS (SELECT 1 FROM enabled_currencies WHERE code = ?)
            """,
            (*_expense_fields(title, amount_minor, category, date, currency_code), expense_id, currency_code),
        )
        if not result.rowcount and connection.execute("SELECT 1 FROM expenses WHERE id = ?", (expense_id,)).fetchone():
            raise CurrencyDisabled()
        return result.rowcount == 1


def delete_expense(expense_id):
    if not -(2**63) <= expense_id < 2**63:
        return False

    with closing(get_connection()) as connection, connection:
        cursor = connection.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
        return cursor.rowcount > 0
