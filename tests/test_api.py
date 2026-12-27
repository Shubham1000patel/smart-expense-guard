"""FastAPI integration tests backed by an isolated temporary SQLite database."""

from __future__ import annotations

import csv
import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main


@pytest.fixture
def api_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    trained_model_path: Path,
):
    database_path = tmp_path / "expenses.db"
    monkeypatch.setattr(main, "DEFAULT_DB_PATH", database_path)
    monkeypatch.setattr(main, "MODEL_PATH", trained_model_path)
    main._load_categorizer.cache_clear()
    try:
        with TestClient(main.app) as client:
            yield client
    finally:
        main._load_categorizer.cache_clear()


def _csv_bytes(rows: list[dict[str, str]], columns: list[str] | None = None) -> bytes:
    fieldnames = columns or ["date", "description", "amount", "type"]
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode("utf-8")


def _spending_csv() -> bytes:
    rows = [
        {
            "date": f"2025-02-{day:02d}",
            "description": "UPI payment to FreshMart Groceries",
            "amount": "-250.00",
            "type": "debit",
        }
        for day in range(1, 13)
    ]
    rows.append(
        {
            "date": "2025-02-13",
            "description": "UPI payment to FreshMart Groceries",
            "amount": "-15000.00",
            "type": "debit",
        }
    )
    return _csv_bytes(rows)


def _upload(client: TestClient, content: bytes):
    return client.post(
        "/upload",
        files={"file": ("synthetic_transactions.csv", content, "text/csv")},
    )


def test_health_and_dashboard_render(api_client: TestClient) -> None:
    health = api_client.get("/health")
    dashboard = api_client.get("/")

    assert health.status_code == 200
    assert health.json() == {"status": "ok"}
    assert dashboard.status_code == 200
    assert "text/html" in dashboard.headers["content-type"]
    assert "Smart Expense Guard" in dashboard.text
    assert "Load synthetic demo" in dashboard.text


def test_upload_deduplicates_and_rejects_missing_columns(
    api_client: TestClient,
) -> None:
    content = _spending_csv()
    first_upload = _upload(api_client, content)
    second_upload = _upload(api_client, content)
    invalid_upload = _upload(
        api_client,
        _csv_bytes(
            [{"date": "2025-02-01", "description": "Test", "amount": "-5.00"}],
            columns=["date", "description", "amount"],
        ),
    )

    assert first_upload.status_code == 200, first_upload.text
    assert first_upload.json()["inserted"] == 13
    assert second_upload.status_code == 200, second_upload.text
    assert second_upload.json()["inserted"] == 0
    assert second_upload.json()["duplicates_skipped"] == 13
    assert invalid_upload.status_code == 400
    assert "type" in invalid_upload.json()["detail"]


def test_transaction_filters_and_summary_totals(api_client: TestClient) -> None:
    upload = _upload(api_client, _spending_csv())
    assert upload.status_code == 200, upload.text

    food_transactions = api_client.get("/api/transactions", params={"category": "Food"})
    income_transactions = api_client.get(
        "/api/transactions", params={"category": "Income"}
    )
    anomalies = api_client.get("/api/transactions", params={"anomaly_only": "true"})
    food_anomalies = api_client.get(
        "/api/transactions",
        params={"category": "Food", "anomaly_only": "true"},
    )
    summary = api_client.get("/api/summary")

    assert len(food_transactions.json()) == 13
    assert income_transactions.json() == []
    assert len(anomalies.json()) == 1
    assert anomalies.json()[0]["is_anomaly"] is True
    assert anomalies.json()[0]["anomaly_reason"]
    assert len(food_anomalies.json()) == 1
    assert summary.json()["total_spend"] == 18_000.0
    assert summary.json()["category_totals"] == {"Food": 18_000.0}
    assert summary.json()["anomaly_count"] == 1
    assert summary.json()["transaction_count"] == 13
