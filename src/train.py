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
    return predict_categories(
        model,
        [description],
        minimum_confidence=minimum_confidence,
    )[0]


def predict_categories(
    model: Pipeline,
    descriptions: list[str],
    *,
    minimum_confidence: float = 0.55,
) -> list[tuple[str, float]]:
    """Predict a batch of descriptions with an uncategorized confidence fallback."""
    if not 0 <= minimum_confidence <= 1:
        raise ValueError("minimum_confidence must be between 0 and 1")

    texts = [str(description or "").strip() for description in descriptions]
    results = [("Uncategorized", 0.0) for _ in texts]
    candidate_indices = [index for index, text in enumerate(texts) if text]
    if not candidate_indices:
        return results

    vectorizer = model.named_steps["tfidf"]
    features = vectorizer.transform([texts[index] for index in candidate_indices])
    nonempty_rows = features.getnnz(axis=1) > 0
    supported_indices = [
        source_index
        for source_index, has_features in zip(candidate_indices, nonempty_rows)
        if has_features
    ]
    if not supported_indices:
        return results

    supported_features = features[nonempty_rows]
    probabilities = model.named_steps["classifier"].predict_proba(supported_features)
    classes = model.named_steps["classifier"].classes_
    for source_index, row_probabilities in zip(supported_indices, probabilities):
        best_index = int(row_probabilities.argmax())
        confidence = float(row_probabilities[best_index])
        category = (
            str(classes[best_index])
            if confidence >= minimum_confidence
            else "Uncategorized"
        )
        results[source_index] = (category, confidence)
    return results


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
    parser.add_argument(
        "--input", type=Path, default=DEFAULT_INPUT, help="training CSV path"
    )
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
