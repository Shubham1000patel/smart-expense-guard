# Repository guidance

## Project and stack

Smart Expense Categorizer & Anomaly Detector is a local-first Python project for importing transaction CSVs, suggesting spending categories, and flagging unusual transactions for review.

- Python 3.11 or newer
- Scikit-learn for text categorization and anomaly scoring
- FastAPI for the local HTTP API and dashboard delivery
- SQLite for local transaction storage
- pytest for automated tests
- Ruff for linting and formatting

Use only dependencies declared in `pyproject.toml`. Prefer Python's standard library for CSV parsing and SQLite access unless a focused dependency is justified.

## Intended folder structure

```text
src/
  smart_expense_guard/   # domain logic, CSV normalization, ML, and storage interfaces
app/                     # FastAPI app, request/response schemas, and dashboard assets
  static/
data/                    # local runtime data and generated synthetic files; never commit contents
models/                  # locally generated model artifacts; never commit contents
tests/                   # unit and API tests using synthetic data only
docs/                    # project stages, decisions, and Codex work log
.github/workflows/       # CI for linting and tests
```

Keep core logic in the installable `src/smart_expense_guard/` package. `app/` should wire that logic to HTTP and the dashboard rather than duplicate it. Create directories as the relevant milestone starts; do not add empty placeholder trees without a need.

## Setup and run commands

Once `pyproject.toml` defines runtime and development dependencies and the package entry points, install the project in an isolated environment:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

Use these commands from the repository root:

```text
python -m pytest
ruff check .
ruff format --check .
ruff format .
python -m uvicorn app.main:app --reload
```

The Uvicorn command assumes `app/main.py` exposes `app`. Keep the local service bound to loopback for development. Update this section if the package or entry point changes.

## Coding conventions

- Use type hints on public functions and clear names for domain concepts.
- Keep modules small and separate parsing, normalization, categorization, anomaly scoring, persistence, and HTTP concerns.
- Validate and normalize untrusted CSV input at the boundary. Preserve source values needed to explain a normalized result.
- Represent money consistently as signed integer minor units plus an explicit currency code in storage. Convert to numeric features only at the ML boundary; do not use binary floating point for persisted money.
- Make behavior for missing values, sign interpretation, duplicates, and unknown merchants explicit. Never silently guess when the input is ambiguous.
- Use deterministic random seeds for synthetic data and model evaluation. Keep model fitting out of request handlers.
- Make errors actionable without including sensitive row contents, credentials, or full uploaded files.
- Prefer small, pure functions for transformations and dependency injection for storage/model components where useful.
- Format and lint with Ruff. Write tests with pytest using synthetic fixtures; tests must not depend on a developer's personal files or network services.

## Strict security and privacy rules

- Never commit real bank/UPI exports, real transaction rows, account identifiers, personal data, credentials, API keys, tokens, passwords, or private keys. This applies to source files, fixtures, screenshots, logs, notebooks, PR descriptions, and generated artifacts.
- Use clearly synthetic data for examples and automated tests. Do not copy real rows and merely mask one field; generate synthetic merchants, dates, references, and amounts.
- Keep local databases, uploaded files, exports, `.env` files, and generated model artifacts out of version control. Add specific patterns to `.gitignore` before creating them and check `git status` before committing.
- Do not print or log raw transaction rows, secrets, or uploaded file contents. Redact exception messages and avoid storing unnecessary raw fields.
- Treat uploaded files and request values as untrusted. Enforce file size and row limits, validate types and date/amount formats, use parameterized SQL, and prevent path traversal or arbitrary file writes.
- Never load model artifacts supplied by an untrusted source. Keep locally generated artifacts versioned with metadata or retrain from synthetic/user-approved local data.
- Do not expose debug traces or the service to the public network by default. Keep local-only behavior explicit; any later deployment requires a separate security review.

## PR discipline

- Keep each PR focused on one milestone or one tightly related fix. Avoid combining model, database, API, and unrelated documentation changes without a clear dependency.
- Include the goal, design choice, changed areas, verification commands and results, known limitations, and any data/security impact in the PR description.
- Use synthetic inputs in screenshots and examples. Review the staged diff and `git status` for personal data, local files, secrets, and generated model/database artifacts before opening a PR.
- Do not claim a check passed unless it was run successfully. If a check is unavailable, state that directly.
- Keep changes reviewable; split work when a PR obscures behavior or makes a model/data change hard to inspect. Resolve review comments before merge and do not merge failing required checks.

## Model and effort discipline

- Choose the least capable model and reasoning effort that can do the task reliably; raise effort for ambiguous data semantics, model evaluation, privacy, or security decisions.
- Keep model tasks bounded by milestone and ask for review when outputs affect data interpretation, transaction classification, anomaly thresholds, or security.
- Verify generated code and model outputs with repository checks and synthetic examples. Never treat model confidence or an anomaly score as a financial fact.
- Record the model identifier and reasoning effort in `docs/codex_log.md` when those details are available. If the runtime does not expose an effort setting, record `Not exposed`; do not guess or include private chain-of-thought. Log concise tasks and verification outcomes only.
