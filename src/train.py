"""Train and save a TF-IDF plus Logistic Regression category model."""

from __future__ import annotations

import argparse
from pathlib import Path

import joblib
import pandas as pd
from sklearn.base import clone
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INPUT = PROJECT_ROOT / "data" / "sample_transactions.csv"
DEFAULT_MODEL_OUTPUT = PROJECT_ROOT / "models" / "categorizer.joblib"
REQUIRED_COLUMNS = {"description", "category"}


def make_pipeline(random_state: int = 42) -> Pipeline:
    """Construct the text categorization pipeline."""
    return Pipeline(
        steps=[
            (
                "tfidf",
                TfidfVectorizer(
                    lowercase=True,
                    strip_accents="unicode",
                    ngram_range=(1, 2),
                ),
            ),
            (
                "classifier",
                LogisticRegression(max_iter=1_000, random_state=random_state),
            ),
        ]
    )


def predict_category(
    model: Pipeline,
    description: str,
    *,
    minimum_confidence: float = 0.55,
) -> tuple[str, float]:
    """Return a category and confidence, or ``Uncategorized`` when uncertain."""
    if not 0 <= minimum_confidence <= 1:
        raise ValueError("minimum_confidence must be between 0 and 1")

    text = description.strip()
    if not text:
        return "Uncategorized", 0.0

    vectorizer = model.named_steps["tfidf"]
    if vectorizer.transform([text]).nnz == 0:
        return "Uncategorized", 0.0

    probabilities = model.predict_proba([text])[0]
    best_index = int(probabilities.argmax())
    confidence = float(probabilities[best_index])
    classes = model.named_steps["classifier"].classes_
    if confidence < minimum_confidence:
        return "Uncategorized", confidence
    return str(classes[best_index]), confidence


def train_and_save(
    input_path: Path = DEFAULT_INPUT,
    model_output: Path = DEFAULT_MODEL_OUTPUT,
    *,
    test_size: float = 0.2,
    random_state: int = 42,
) -> tuple[float, str, int]:
    """Evaluate on a stratified holdout, then fit the saved pipeline on usable rows."""
    if not 0 < test_size < 1:
        raise ValueError("test_size must be between 0 and 1")

    transactions = pd.read_csv(input_path)
    missing_columns = REQUIRED_COLUMNS.difference(transactions.columns)
    if missing_columns:
        missing = ", ".join(sorted(missing_columns))
        raise ValueError(f"Input CSV is missing required columns: {missing}")
    descriptions = transactions["description"].fillna("").astype(str).str.strip()
    categories = transactions["category"].fillna("").astype(str).str.strip()
    usable_rows = descriptions.ne("") & categories.ne("")
    excluded_rows = int((~usable_rows).sum())
    descriptions = descriptions.loc[usable_rows]
    categories = categories.loc[usable_rows]
    class_counts = categories.value_counts()
    if len(class_counts) < 2 or int(class_counts.min()) < 2:
        raise ValueError("Each category needs at least two rows for a stratified split")

    x_train, x_test, y_train, y_test = train_test_split(
        descriptions,
        categories,
        test_size=test_size,
        random_state=random_state,
        stratify=categories,
    )

    evaluation_model = make_pipeline(random_state=random_state)
    evaluation_model.fit(x_train, y_train)
    predictions = evaluation_model.predict(x_test)
    accuracy = float(accuracy_score(y_test, predictions))
    report = classification_report(y_test, predictions, zero_division=0)

    # Keep the saved model useful for future predictions by fitting on all rows
    # after its holdout metrics have been measured.
    final_model = clone(make_pipeline(random_state=random_state))
    final_model.fit(descriptions, categories)
    model_output.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(final_model, model_output)
    return accuracy, report, excluded_rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="training CSV path")
    parser.add_argument("--model-output", type=Path, default=DEFAULT_MODEL_OUTPUT)
    parser.add_argument("--test-size", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    accuracy, report, excluded_rows = train_and_save(
        input_path=args.input,
        model_output=args.model_output,
        test_size=args.test_size,
        random_state=args.seed,
    )
    print(f"Holdout accuracy: {accuracy:.3f}")
    print(f"Excluded rows with missing/blank descriptions or labels: {excluded_rows}")
    print("Classification report:")
    print(report)
    print(f"Saved local model artifact to {args.model_output}")


if __name__ == "__main__":
    main()
