"""Generate deterministic synthetic bank/UPI transaction data."""

from __future__ import annotations

import argparse
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "sample_transactions.csv"
CATEGORIES = (
    "Food",
    "Transport",
    "Shopping",
    "Bills",
    "Subscriptions",
    "Health",
    "Income",
)
CATEGORY_WEIGHTS = np.array([0.19, 0.15, 0.16, 0.15, 0.11, 0.10, 0.14])

MERCHANTS = {
    "Food": (
        "FreshMart Groceries",
        "Daily Basket Market",
        "Cafe Monsoon",
        "Tiffin House",
        "Spice Route Kitchen",
        "Bluebird Coffee",
        "Green Leaf Produce",
        "Corner Bakery",
    ),
    "Transport": (
        "City Metro",
        "Rapid Cab",
        "Highway Fuel Stop",
        "Central Bus Pass",
        "Quick Auto Ride",
        "Metro Parking",
        "Rail Tickets Online",
    ),
    "Shopping": (
        "Urban Outfit Store",
        "HomeWorks Market",
        "Gadget Grove",
        "Paper Trail Books",
        "Everyday Essentials",
        "Craft Corner",
        "StyleHub Online",
    ),
    "Bills": (
        "City Electricity Board",
        "Water Utility Services",
        "FiberNet Broadband",
        "Mobile Network Bill",
        "Gas Utility Payment",
        "Apartment Maintenance",
    ),
    "Subscriptions": (
        "StreamBox Monthly",
        "TuneCloud Membership",
        "ReadMore Digital",
        "FitTrack Plan",
        "NewsPlus Subscription",
    ),
    "Health": (
        "Wellness Pharmacy",
        "Green Cross Clinic",
        "CarePoint Diagnostics",
        "Family Dental Center",
        "HealthFirst Store",
        "City Medical Lab",
    ),
    "Income": (
        "Brightwave Labs Salary",
        "Oak Studio Freelance",
        "Savings Interest Credit",
        "Northstar Payroll",
        "Client Payment Credit",
    ),
}

DESCRIPTION_TEMPLATES = (
    "UPI payment to {merchant}",
    "Card purchase at {merchant}",
    "IMPS transfer to {merchant}",
    "AutoPay debit - {merchant}",
)
INCOME_TEMPLATES = (
    "NEFT credit - {merchant}",
    "Salary credit from {merchant}",
    "UPI credit - {merchant}",
)
AMOUNT_PARAMETERS = {
    "Food": (450.0, 0.30),
    "Transport": (220.0, 0.35),
    "Shopping": (1_400.0, 0.40),
    "Bills": (1_800.0, 0.28),
    "Subscriptions": (450.0, 0.12),
    "Health": (850.0, 0.35),
    "Income": (42_000.0, 0.35),
}
ANOMALY_AMOUNTS = {
    "Food": 18_000.0,
    "Transport": 24_000.0,
    "Shopping": 85_000.0,
    "Bills": 48_000.0,
    "Subscriptions": 12_000.0,
    "Health": 72_000.0,
}


def _category_labels(row_count: int) -> list[str]:
    """Allocate category counts deterministically from the configured weights."""
    if row_count < len(CATEGORIES):
        raise ValueError(f"row_count must be at least {len(CATEGORIES)}")

    raw_counts = CATEGORY_WEIGHTS * row_count
    counts = np.floor(raw_counts).astype(int)
    counts[: len(CATEGORIES)] = np.maximum(counts, 1)
    remainder = row_count - int(counts.sum())
    fractional_order = np.argsort(raw_counts - np.floor(raw_counts))[::-1]

    if remainder > 0:
        for index in fractional_order[:remainder]:
            counts[index] += 1
    elif remainder < 0:
        for index in fractional_order[::-1]:
            if remainder == 0:
                break
            if counts[index] > 1:
                counts[index] -= 1
                remainder += 1

    labels = [category for category, count in zip(CATEGORIES, counts) for _ in range(count)]
    return labels


def generate_transactions(row_count: int = 500, seed: int = 42) -> pd.DataFrame:
    """Return a seeded CSV-shaped dataset with synthetic outlier spends."""
    rng = np.random.default_rng(seed)
    categories = np.array(_category_labels(row_count), dtype=object)
    rng.shuffle(categories)

    start_date = date(2025, 1, 1)
    rows: list[dict[str, str | float]] = []
    category_indices: dict[str, list[int]] = {category: [] for category in CATEGORIES}

    for category in categories:
        merchant = str(rng.choice(MERCHANTS[str(category)]))
        if category == "Income":
            template = str(rng.choice(INCOME_TEMPLATES))
            transaction_type = "credit"
        else:
            template = str(rng.choice(DESCRIPTION_TEMPLATES))
            transaction_type = "debit"

        median, sigma = AMOUNT_PARAMETERS[str(category)]
        magnitude = round(float(rng.lognormal(np.log(median), sigma)), 2)
        amount = magnitude if category == "Income" else -magnitude
        transaction_date = start_date + timedelta(days=int(rng.integers(0, 365)))

        category_indices[str(category)].append(len(rows))
        rows.append(
            {
                "date": transaction_date.isoformat(),
                "description": template.format(merchant=merchant),
                "amount": amount,
                "type": transaction_type,
                "category": str(category),
            }
        )

    # Inject two unusually large expense amounts in each spending category.
    injected_anomaly_indices: set[int] = set()
    for category, anomaly_amount in ANOMALY_AMOUNTS.items():
        indices = category_indices[category]
        for index in rng.choice(indices, size=min(2, len(indices)), replace=False):
            rows[int(index)]["amount"] = -anomaly_amount
            injected_anomaly_indices.add(int(index))

    # Add a few controlled import edge cases without changing the CSV schema.
    # The default 500-row dataset has enough normal rows for each case.
    reserved_indices = set(injected_anomaly_indices)

    def reserve_index(category: str | None = None) -> int | None:
        for index, row in enumerate(rows):
            if index in reserved_indices:
                continue
            if category is None or row["category"] == category:
                reserved_indices.add(index)
                return index
        return None

    unknown_merchant_index = reserve_index("Food")
    if unknown_merchant_index is not None:
        rows[unknown_merchant_index]["description"] = "UPI payment to Unknown Merchant QZ-204"

    refund_index = reserve_index("Food")
    if refund_index is not None:
        rows[refund_index]["description"] = "UPI refund reversal from Corner Shop"
        rows[refund_index]["amount"] = abs(float(rows[refund_index]["amount"]))
        rows[refund_index]["type"] = "credit"

    missing_description_index = reserve_index()
    if missing_description_index is not None:
        rows[missing_description_index]["description"] = ""

    missing_amount_index = reserve_index()
    if missing_amount_index is not None:
        rows[missing_amount_index]["amount"] = float("nan")

    duplicate_source_index = reserve_index("Income")
    duplicate_target_index = reserve_index("Income")
    if duplicate_source_index is not None and duplicate_target_index is not None:
        rows[duplicate_target_index] = dict(rows[duplicate_source_index])

    frame = pd.DataFrame(rows, columns=["date", "description", "amount", "type", "category"])
    return frame.sort_values("date", kind="stable").reset_index(drop=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=500, help="number of synthetic transactions")
    parser.add_argument("--seed", type=int, default=42, help="random seed")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="CSV output path")
    args = parser.parse_args()

    transactions = generate_transactions(row_count=args.rows, seed=args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    transactions.to_csv(args.output, index=False, encoding="utf-8")
    print(f"Generated {len(transactions)} synthetic transactions at {args.output}")


if __name__ == "__main__":
    main()
