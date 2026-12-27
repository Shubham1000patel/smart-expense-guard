"""Shared fixtures use synthetic data and isolated local artifacts only."""

from __future__ import annotations

from pathlib import Path

import joblib
import pytest

from src.generate_data import generate_transactions
from src.train import train_and_save

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROJECT_MODEL_PATH = PROJECT_ROOT / "models" / "categorizer.joblib"


@pytest.fixture(scope="session")
def trained_model_path(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Use the project artifact, or train a synthetic temporary fallback."""
    if PROJECT_MODEL_PATH.is_file():
        return PROJECT_MODEL_PATH

    artifact_dir = tmp_path_factory.mktemp("categorizer")
    csv_path = artifact_dir / "synthetic_transactions.csv"
    model_path = artifact_dir / "categorizer.joblib"
    generate_transactions(seed=42).to_csv(csv_path, index=False)
    train_and_save(csv_path, model_path)
    return model_path


@pytest.fixture(scope="session")
def trained_model(trained_model_path: Path):
    """Load only the locally generated synthetic model used by this suite."""
    return joblib.load(trained_model_path)
