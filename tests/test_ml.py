"""Tests for synthetic data, category predictions, and anomaly scoring."""

from __future__ import annotations

import pandas as pd

from src.anomaly import detect_anomalies
from src.generate_data import CATEGORIES, generate_transactions
from src.train import predict_category


def test_synthetic_generator_has_required_columns_and_descriptions() -> None:
    transactions = generate_transactions(row_count=500, seed=17)

    assert list(transactions.columns) == [
        "date",
        "description",
        "amount",
        "type",
        "category",
    ]
    assert transactions["description"].notna().all()
    assert transactions["description"].str.strip().ne("").all()
    assert set(transactions["category"]) == set(CATEGORIES)


def test_trained_model_predicts_valid_categories_and_confidence(trained_model) -> None:
    descriptions = [
        "UPI payment to FreshMart Groceries",
        "Card purchase at City Metro",
        "NEFT credit - Brightwave Labs Salary",
    ]

    for description in descriptions:
        category, confidence = predict_category(trained_model, description)
        assert category in set(CATEGORIES)
        assert 0.0 <= confidence <= 1.0


def test_anomaly_detector_flags_spike_and_keeps_normal_spend() -> None:
    transactions = pd.DataFrame(
        {
            "amount": [-250.0] * 12 + [-15_000.0],
            "type": ["debit"] * 13,
            "category": ["Food"] * 13,
        }
    )

    result = detect_anomalies(transactions)

    assert bool(result.loc[12, "is_anomaly"])
    assert result.loc[12, "anomaly_reason"]
    assert not result.loc[:11, "is_anomaly"].any()
