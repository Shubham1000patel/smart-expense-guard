# Smart Expense Guard

Smart Expense Guard is a local-first project that turns bank and UPI CSV exports into a transaction list with reviewable category suggestions and unusual-spend flags.

**Live demo:** [smart-expense-guard-fkip.onrender.com](https://smart-expense-guard-fkip.onrender.com/)

## Problem and audience

People who manage spending from bank and UPI exports often have to clean inconsistent CSV files, categorize transactions by hand, and scan long statements for unusual purchases. Smart Expense Guard helps an individual review those transactions in one place. It does not connect to financial accounts or make fraud decisions.

## Features

- **CSV import:** Upload a CSV with `date`, `description`, `amount`, and `type` columns. Supported debit/credit rows are normalized, and invalid rows are reported without printing their contents to logs.
- **Automatic categories:** A Scikit-learn pipeline uses TF-IDF text features and Logistic Regression to suggest a category. Low-confidence descriptions remain `Uncategorized` for review.
- **Spending anomaly flags:** A per-category robust Z-score looks for unusually large debit amounts and gives a short reason. It requires at least 12 eligible rows in that category in the current upload; smaller groups are not scored.
- **Local SQLite storage:** Transactions are stored locally with signed integer minor-unit amounts, currency, category confidence, and anomaly details.
- **Responsive dashboard:** Upload a CSV, view spend totals and category breakdowns, inspect flagged rows, or load the generated synthetic demo.
- **Reviewable API:** FastAPI exposes transaction, summary, health, upload, and demo routes.

## Architecture

```mermaid
flowchart LR
    A[CSV upload] --> B[Validate and normalize]
    B --> C[TF-IDF and Logistic Regression]
    C --> D[Per-category robust Z-score]
    D --> E[SQLite]
    E --> F[FastAPI endpoints and dashboard]
```

The API validates dates, amounts, signs, and row counts before storage. The dashboard reads its KPIs, category totals, and anomaly table from the API. Uploads are processed locally; the app has no bank connection or cloud sync.

### Project layout

```text
app/
  database.py            # SQLite schema and query helpers
  main.py                # FastAPI routes and CSV ingestion
  templates/index.html   # Responsive dashboard
src/
  generate_data.py       # Deterministic synthetic CSV generator
  train.py               # Categorization training and prediction helpers
  anomaly.py             # Per-category robust Z-score detector
tests/
  conftest.py            # Synthetic model and isolated test fixtures
  test_api.py            # FastAPI and SQLite tests
  test_ml.py             # Generator, model, and anomaly tests
requirements.txt         # Runtime and development dependencies
pytest.ini               # Test discovery and import path
data/                    # Local CSV and SQLite database; ignored by Git
models/                  # Local trained model; ignored by Git
docs/                    # Project stages, plan, review, and work log
```

## Tech stack

- Python 3.11+
- Scikit-learn: TF-IDF and Logistic Regression
- FastAPI and Uvicorn: local API and dashboard
- SQLite: local persistence
- pandas and NumPy: CSV processing and anomaly calculations
- joblib: local model artifact
- pytest and Ruff: automated checks and linting

## Local setup and run

From the repository root, create and activate a virtual environment. On Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

On macOS or Linux:

```sh
python3.11 -m venv .venv
source .venv/bin/activate
```

Then install dependencies, generate the synthetic sample, train the model, and start the local server:

```sh
pip install -r requirements.txt
python src/generate_data.py
python src/train.py
uvicorn app.main:app --reload
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) for the dashboard or [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs) for the interactive API documentation. Uvicorn's default host is loopback, so the development server is local to this machine.

The generator writes about 500 rows to `data/sample_transactions.csv`. Training saves `models/categorizer.joblib`. The app creates `data/expenses.db` on startup. These files are local runtime artifacts and are ignored by Git.

## Tests and lint

Run the automated suite and linter from the repository root:

```sh
pytest -v
ruff check .
```

The API tests use a temporary SQLite database. The model fixture uses the generated local artifact when present, or trains a synthetic fallback in a temporary directory.

## API endpoints

| Method and route | Purpose |
| --- | --- |
| `GET /` | Serves the dashboard HTML. |
| `POST /upload` | Accepts a multipart CSV file under the `file` field, categorizes rows, flags anomalies, stores valid transactions, and returns an import summary. |
| `GET /api/transactions` | Lists stored transactions; supports `category`, `anomaly_only`, `limit`, and `offset` query parameters. |
| `GET /api/summary` | Returns total spend, category totals, stored transaction count, and anomaly count. |
| `GET /health` | Returns `{"status":"ok"}` when the API is available. |
| `POST /demo` | Loads the repository's generated synthetic CSV for a quick demonstration. |

## Safety and MVP limits

The repository's sample transaction data is synthetic. **No real bank or UPI data is included.** Local databases, uploaded files, and generated model artifacts are excluded from version control. If you upload a real statement while running the app, it is stored in the local SQLite database on this machine.

The first version assumes INR and uses the current upload as the anomaly baseline; it does not combine older database history into the score. Duplicate suppression currently keys on date, description, amount, type, and currency, so two legitimate same-day transactions with identical details can be treated as duplicates. An anomaly is a prompt to review a transaction, not a fraud finding.
