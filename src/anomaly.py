"""Flag unusually large expense amounts with a per-category robust Z-score."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = PROJECT_ROOT / "data" / "sample_transactions.csv"
DEFAULT_THRESHOLD = 4.5
DEFAULT_MIN_GROUP_SIZE = 12
REQUIRED_COLUMNS = {"amount", "category"}


def detect_anomalies(
    transactions: pd.DataFrame,
    *,
    threshold: float = DEFAULT_THRESHOLD,
    min_group_size: int = DEFAULT_MIN_GROUP_SIZE,
) -> pd.DataFrame:
    """Return a copy with ``is_anomaly`` and ``anomaly_reason`` columns added.

    Expense magnitudes are compared within each category using the median and
    median absolute deviation (MAD). Income/credit rows are excluded. A blank
    reason means no spike was flagged or there was not enough history.
    """
    missing_columns = REQUIRED_COLUMNS.difference(transactions.columns)
    if missing_columns:
        missing = ", ".join(sorted(missing_columns))
        raise ValueError(f"Transactions are missing required columns: {missing}")
    if threshold <= 0:
        raise ValueError("threshold must be greater than zero")
    if min_group_size < 3:
        raise ValueError("min_group_size must be at least 3")

    result = transactions.copy()
    amounts = pd.to_numeric(result["amount"], errors="coerce")
    categories = result["category"].fillna("Unknown").astype(str)
    is_expense = categories.str.casefold() != "income"

    if "type" in result.columns:
        transaction_types = (
            result["type"].fillna("").astype(str).str.casefold().str.strip()
        )
        is_expense &= ~transaction_types.isin({"credit", "income"})

    result["is_anomaly"] = False
    result["anomaly_reason"] = ""

    for category in categories[is_expense].unique():
        category_mask = (
            categories.eq(category) & is_expense & amounts.notna() & amounts.ne(0)
        )
        indices = result.index[category_mask]
        values = amounts.loc[indices].abs().to_numpy(dtype=float)
        if len(values) < min_group_size:
            continue

        median = float(np.median(values))
        deviations = np.abs(values - median)
        mad = float(np.median(deviations))
        if mad > np.finfo(float).eps:
            robust_z_scores = 0.6745 * (values - median) / mad
            flagged = robust_z_scores >= threshold
        else:
            # If almost all transactions are identical, any non-median value
            # is a spike; if all are identical, there is no useful signal.
            flagged = deviations > np.finfo(float).eps
            robust_z_scores = np.full(values.shape, np.inf)

        for index, score, should_flag in zip(indices, robust_z_scores, flagged):
            if should_flag:
                result.at[index, "is_anomaly"] = True
                if np.isfinite(score):
                    score_text = f"robust Z-score {score:.1f}"
                else:
                    score_text = "amount differs from a constant category baseline"
                result.at[index, "anomaly_reason"] = (
                    f"Unusually large {category} spend ({score_text}; threshold {threshold:g})."
                )

    result["is_anomaly"] = result["is_anomaly"].astype(bool)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input", type=Path, default=DEFAULT_INPUT, help="transaction CSV path"
    )
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    parser.add_argument("--min-group-size", type=int, default=DEFAULT_MIN_GROUP_SIZE)
    args = parser.parse_args()

    transactions = pd.read_csv(args.input)
    scored = detect_anomalies(
        transactions,
        threshold=args.threshold,
        min_group_size=args.min_group_size,
    )
    flagged = scored.loc[scored["is_anomaly"]]
    counts = flagged["category"].value_counts().sort_index()
    print(f"Flagged {len(flagged)} unusual spending spike(s).")
    for category, count in counts.items():
        print(f"{category}: {count}")


if __name__ == "__main__":
    main()
