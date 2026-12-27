"""FastAPI application for local transaction imports and review."""

from __future__ import annotations

import io
import pickle
import re
import zlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any
from zipfile import BadZipFile

import joblib
import pandas as pd
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

from app.database import (
    DEFAULT_CURRENCY,
    DEFAULT_DB_PATH,
    fetch_summary_stats,
    initialize_db,
    insert_transactions,
    list_flagged_anomalies,
    list_transactions,
)
from src.anomaly import detect_anomalies
from src.train import predict_categories

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = PROJECT_ROOT / "app" / "templates" / "index.html"
MODEL_PATH = PROJECT_ROOT / "models" / "categorizer.joblib"
DEMO_CSV_PATH = PROJECT_ROOT / "data" / "sample_transactions.csv"
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_UPLOAD_ROWS = 10_000
MAX_ERROR_DETAILS = 25
REQUIRED_COLUMNS = {"date", "description", "amount", "type"}
CENT = Decimal("0.01")
_MODEL_LOAD_ERRORS = (
    AttributeError,
    BadZipFile,
    EOFError,
    ImportError,
    IndexError,
    KeyError,
    OSError,
    pickle.UnpicklingError,
    TypeError,
    ValueError,
    zlib.error,
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    initialize_db(DEFAULT_DB_PATH)
    yield


app = FastAPI(title="Smart Expense Categorizer", version="0.1.0", lifespan=lifespan)


@lru_cache(maxsize=1)
def _load_categorizer() -> Any:
    """Load only the locally generated model artifact."""
    if not MODEL_PATH.is_file():
        raise HTTPException(
            status_code=503,
            detail="Categorizer model is unavailable. Run `python src/train.py` first.",
        )
    try:
        return joblib.load(MODEL_PATH)
    except _MODEL_LOAD_ERRORS:
        # Deserialization failures vary by model/library version; keep details private.
        raise HTTPException(
            status_code=503, detail="Categorizer model could not be loaded."
        ) from None


def _parse_date(value: str) -> str:
    text = value.strip()
    if not text:
        raise ValueError("date is blank")

    try:
        iso_text = f"{text[:-1]}+00:00" if text.endswith("Z") else text
        parsed = datetime.fromisoformat(iso_text).date()
        return parsed.isoformat()
    except ValueError:
        pass

    year_first = re.fullmatch(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", text)
    if year_first:
        try:
            return date(
                int(year_first[1]), int(year_first[2]), int(year_first[3])
            ).isoformat()
        except ValueError as exc:
            raise ValueError("date is invalid") from exc

    day_month_year = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", text)
    if day_month_year:
        first, second, year = map(int, day_month_year.groups())
        if first <= 12 and second <= 12 and first != second:
            raise ValueError("date is ambiguous; use YYYY-MM-DD")
        if first > 12 and second <= 12:
            day, month = first, second
        else:
            month, day = first, second
        try:
            return date(year, month, day).isoformat()
        except ValueError as exc:
            raise ValueError("date is invalid") from exc

    raise ValueError("date format is unsupported; use YYYY-MM-DD")


def _parse_amount(value: str) -> Decimal:
    text = value.strip().replace("₹", "")
    text = re.sub(r"(?i)\b(?:INR|RS\.?)\s*", "", text).strip()
    if not text:
        raise ValueError("amount is blank")
    if len(text) > 64:
        raise ValueError("amount format is too long")

    if "," in text:
        western_grouping = r"[+-]?\d{1,3}(,\d{3})+(\.\d+)?"
        indian_grouping = r"[+-]?\d{1,2}(,\d{2})*,\d{3}(\.\d+)?"
        if "." in text:
            if not (
                re.fullmatch(western_grouping, text)
                or re.fullmatch(indian_grouping, text)
            ):
                raise ValueError("amount separators are ambiguous or invalid")
        elif re.fullmatch(western_grouping, text) or re.fullmatch(
            indian_grouping, text
        ):
            pass
        else:
            raise ValueError("comma decimal amounts are ambiguous")
        text = text.replace(",", "")

    try:
        amount = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError("amount is not numeric") from exc
    if not amount.is_finite():
        raise ValueError("amount must be finite")
    if abs(amount) > Decimal(1_000_000_000):
        raise ValueError("amount exceeds the supported range")
    try:
        rounded_amount = amount.quantize(CENT)
    except InvalidOperation as exc:
        raise ValueError("amount precision is unsupported") from exc
    if amount != rounded_amount:
        raise ValueError("amount must have no more than two decimal places")
    return amount


def _normalize_type_and_amount(
    amount: Decimal, transaction_type: str
) -> tuple[str, Decimal]:
    normalized_type = transaction_type.strip().casefold()
    if normalized_type in {"debit", "expense", "dr", "withdrawal"}:
        return "debit", -abs(amount)
    if normalized_type in {"credit", "income", "cr", "deposit"}:
        if amount < 0:
            raise ValueError("credit amounts cannot be negative")
        return "credit", amount
    raise ValueError("type must identify a debit or credit")


def _ingest_frame(frame: pd.DataFrame) -> dict[str, Any]:
    missing_columns = REQUIRED_COLUMNS.difference(frame.columns)
    if missing_columns:
        missing = ", ".join(sorted(missing_columns))
        raise HTTPException(
            status_code=400, detail=f"CSV is missing required columns: {missing}"
        )
    if len(frame) > MAX_UPLOAD_ROWS:
        raise HTTPException(
            status_code=413, detail=f"CSV exceeds the {MAX_UPLOAD_ROWS} row limit"
        )

    categorizer = _load_categorizer()
    valid_rows: list[dict[str, Any]] = []
    invalid_details: list[dict[str, Any]] = []
    for row_number, row in enumerate(frame.to_dict(orient="records"), start=2):
        try:
            description = str(row.get("description", "")).strip()
            if not description:
                raise ValueError("description is blank")
            if len(description) > 500:
                raise ValueError("description exceeds 500 characters")
            transaction_date = _parse_date(str(row.get("date", "")))
            amount = _parse_amount(str(row.get("amount", "")))
            transaction_type, amount = _normalize_type_and_amount(
                amount,
                str(row.get("type", "")),
            )
        except ValueError as exc:
            if len(invalid_details) < MAX_ERROR_DETAILS:
                invalid_details.append({"row": row_number, "reason": str(exc)})
            continue

        valid_rows.append(
            {
                "date": transaction_date,
                "description": description,
                "amount": float(amount),
                "amount_minor": int(amount * 100),
                "type": transaction_type,
                "currency": DEFAULT_CURRENCY,
            }
        )

    if valid_rows:
        predictions = predict_categories(
            categorizer,
            [row["description"] for row in valid_rows],
        )
        for row, (category, confidence) in zip(valid_rows, predictions):
            row["category"] = category
            row["confidence"] = confidence

        anomaly_frame = pd.DataFrame(
            [
                {
                    "amount": row["amount"],
                    "type": row["type"],
                    "category": row["category"],
                }
                for row in valid_rows
            ]
        )
        scored_rows = detect_anomalies(anomaly_frame)
        for index, scored in scored_rows.iterrows():
            valid_rows[index]["is_anomaly"] = bool(scored["is_anomaly"])
            valid_rows[index]["anomaly_reason"] = str(scored["anomaly_reason"])
    storage_rows = [
        {
            "date": row["date"],
            "description": row["description"],
            "amount": row["amount_minor"],
            "type": row["type"],
            "category": row["category"],
            "confidence": row["confidence"],
            "is_anomaly": int(row.get("is_anomaly", False)),
            "anomaly_reason": row.get("anomaly_reason", ""),
            "currency": row["currency"],
        }
        for row in valid_rows
    ]
    inserted_count = insert_transactions(storage_rows, DEFAULT_DB_PATH)
    summary = fetch_summary_stats(DEFAULT_DB_PATH)
    invalid_count = len(frame) - len(valid_rows)
    return {
        "inserted": inserted_count,
        "duplicates_skipped": len(valid_rows) - inserted_count,
        "invalid_rows": invalid_count,
        "invalid_details": invalid_details,
        "summary": summary,
    }


@app.get("/", response_class=FileResponse)
def dashboard() -> FileResponse:
    if not TEMPLATE_PATH.is_file():
        raise HTTPException(status_code=500, detail="Dashboard template is unavailable")
    return FileResponse(TEMPLATE_PATH, media_type="text/html; charset=utf-8")


@app.post("/upload")
async def upload_csv(file: Annotated[UploadFile, File()]) -> dict[str, Any]:
    if not (file.filename or "").lower().endswith(".csv"):
        raise HTTPException(status_code=415, detail="Upload a CSV file")
    contents = await file.read(MAX_UPLOAD_BYTES + 1)
    await file.close()
    if len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413, detail="CSV exceeds the 5 MiB upload limit"
        )
    try:
        frame = pd.read_csv(
            io.BytesIO(contents), dtype=str, keep_default_na=False, encoding="utf-8-sig"
        )
    except (
        UnicodeDecodeError,
        pd.errors.ParserError,
        pd.errors.EmptyDataError,
        ValueError,
    ) as exc:
        raise HTTPException(
            status_code=400, detail="CSV could not be parsed as UTF-8"
        ) from exc
    return _ingest_frame(frame)


@app.post("/demo")
def load_demo_csv() -> dict[str, Any]:
    """Load only the repository's ignored synthetic demo CSV."""
    if not DEMO_CSV_PATH.is_file():
        raise HTTPException(status_code=404, detail="Synthetic demo CSV is unavailable")
    try:
        frame = pd.read_csv(
            DEMO_CSV_PATH, dtype=str, keep_default_na=False, encoding="utf-8-sig"
        )
    except (
        UnicodeDecodeError,
        pd.errors.ParserError,
        pd.errors.EmptyDataError,
        ValueError,
    ) as exc:
        raise HTTPException(
            status_code=400, detail="Synthetic demo CSV could not be read"
        ) from exc
    return _ingest_frame(frame)


@app.get("/api/transactions")
def get_transactions(
    category: str | None = None,
    anomaly_only: bool = False,
    limit: int = Query(default=500, ge=1, le=5_000),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    return list_transactions(
        category=category,
        anomaly_only=anomaly_only,
        limit=limit,
        offset=offset,
        db_path=DEFAULT_DB_PATH,
    )


@app.get("/api/summary")
def get_summary() -> dict[str, Any]:
    return fetch_summary_stats(DEFAULT_DB_PATH)


@app.get("/api/anomalies")
def get_anomalies(
    limit: int = Query(default=100, ge=1, le=1_000),
) -> list[dict[str, Any]]:
    return list_flagged_anomalies(limit=limit, db_path=DEFAULT_DB_PATH)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
