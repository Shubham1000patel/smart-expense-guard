"""SQLite helpers for locally stored, categorized transactions."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "expenses.db"
DEFAULT_CURRENCY = "INR"


@contextmanager
def _connect(db_path: Path = DEFAULT_DB_PATH) -> Iterator[sqlite3.Connection]:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_db(db_path: Path = DEFAULT_DB_PATH) -> None:
    """Create the transaction table and exact-duplicate index if needed."""
    with _connect(db_path) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                description TEXT NOT NULL,
                amount INTEGER NOT NULL,
                type TEXT NOT NULL CHECK (type IN ('debit', 'credit')),
                category TEXT NOT NULL,
                confidence REAL NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
                is_anomaly INTEGER NOT NULL DEFAULT 0 CHECK (is_anomaly IN (0, 1)),
                anomaly_reason TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                currency TEXT NOT NULL DEFAULT 'INR'
            )
            """
        )
        connection.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS uq_transactions_exact
            ON transactions (date, description, amount, type, currency)
            """
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS ix_transactions_category_date "
            "ON transactions (category, date)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS ix_transactions_anomaly "
            "ON transactions (is_anomaly, date)"
        )


def insert_transactions(
    transactions: list[dict[str, Any]],
    db_path: Path = DEFAULT_DB_PATH,
) -> int:
    """Insert normalized rows and return the count, ignoring exact duplicates.

    ``amount`` is stored as signed integer minor units (paise for INR).
    """
    if not transactions:
        return 0

    initialize_db(db_path)
    with _connect(db_path) as connection:
        before = connection.total_changes
        connection.executemany(
            """
            INSERT INTO transactions (
                date, description, amount, type, category, confidence,
                is_anomaly, anomaly_reason, currency
            ) VALUES (
                :date, :description, :amount, :type, :category, :confidence,
                :is_anomaly, :anomaly_reason, :currency
            )
            ON CONFLICT(date, description, amount, type, currency) DO NOTHING
            """,
            transactions,
        )
        return connection.total_changes - before


def _serialize_transaction(row: sqlite3.Row) -> dict[str, Any]:
    amount_minor = int(row["amount"])
    transaction = dict(row)
    transaction["amount_minor"] = amount_minor
    transaction["amount"] = round(amount_minor / 100, 2)
    transaction["is_anomaly"] = bool(transaction["is_anomaly"])
    return transaction


def list_transactions(
    category: str | None = None,
    anomaly_only: bool = False,
    limit: int = 500,
    offset: int = 0,
    db_path: Path = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    """List recent transactions with optional category/anomaly filters."""
    initialize_db(db_path)
    clauses: list[str] = []
    parameters: list[Any] = []
    if category:
        clauses.append("category = ?")
        parameters.append(category)
    if anomaly_only:
        clauses.append("is_anomaly = 1")

    where_clause = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    parameters.extend([limit, offset])
    with _connect(db_path) as connection:
        rows = connection.execute(
            f"""
            SELECT id, date, description, amount, type, category, confidence,
                   is_anomaly, anomaly_reason, created_at, currency
            FROM transactions
            {where_clause}
            ORDER BY date DESC, id DESC
            LIMIT ? OFFSET ?
            """,
            parameters,
        ).fetchall()
    return [_serialize_transaction(row) for row in rows]


def fetch_summary_stats(db_path: Path = DEFAULT_DB_PATH) -> dict[str, Any]:
    """Return total outflow, category outflows, transaction count, and flags."""
    initialize_db(db_path)
    with _connect(db_path) as connection:
        totals = connection.execute(
            """
            SELECT COALESCE(SUM(-amount), 0) AS total_minor,
                   COUNT(*) AS transaction_count,
                   COALESCE(SUM(is_anomaly), 0) AS anomaly_count
            FROM transactions
            WHERE amount < 0 AND type = 'debit' AND lower(category) <> 'income'
            """
        ).fetchone()
        category_rows = connection.execute(
            """
            SELECT category, SUM(-amount) AS total_minor
            FROM transactions
            WHERE amount < 0 AND type = 'debit' AND lower(category) <> 'income'
            GROUP BY category
            ORDER BY total_minor DESC, category ASC
            """
        ).fetchall()
        all_count = connection.execute(
            "SELECT COUNT(*) AS transaction_count FROM transactions"
        ).fetchone()["transaction_count"]

    return {
        "currency": DEFAULT_CURRENCY,
        "total_spend": round(int(totals["total_minor"]) / 100, 2),
        "category_totals": {
            str(row["category"]): round(int(row["total_minor"]) / 100, 2)
            for row in category_rows
        },
        "anomaly_count": int(totals["anomaly_count"]),
        "transaction_count": int(all_count),
    }


def list_flagged_anomalies(
    limit: int = 100,
    db_path: Path = DEFAULT_DB_PATH,
) -> list[dict[str, Any]]:
    """Return the most recent transactions flagged for review."""
    return list_transactions(anomaly_only=True, limit=limit, db_path=db_path)
