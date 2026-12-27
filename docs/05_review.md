# Review Summary

## Scope

Reviewed branch `test/add-pytest-suite` against `main`, including the current working-tree changes. The committed branch delta adds the test suite and log updates; `app/main.py`, `app/database.py`, and `src/anomaly.py` also have uncommitted working-tree changes, which are included below.

## Findings

### P1 — Exact-match deduplication can silently lose legitimate transactions

**Files:** `app/database.py:53-54`, `app/database.py:90`

The unique key is `(date, description, amount, type, currency)`, and inserts use `ON CONFLICT ... DO NOTHING`. A bank export can contain two distinct purchases on the same day with the same merchant description and amount. Since there is no transaction/reference ID in the key, the second purchase is dropped as a duplicate, reducing stored spend without warning. This conflicts with the Understand-stage note that identical-looking purchases can both be valid.

### P1 — Anomaly detection only sees the current upload, not stored history

**Files:** `app/main.py:206-228`

`_ingest_frame` scores only `valid_rows` from the current CSV. It never combines those rows with prior transactions in SQLite. The detector requires at least 12 transactions in a category, so an anomalous transaction uploaded in a small or monthly file is left unflagged even when the database contains enough history to establish a baseline. Existing rows are also never rescored as new history arrives.

### P2 — Zero-MAD fallback flags lower amounts as unusually large spends

**File:** `src/anomaly.py:69-72`

When a category has zero MAD, the fallback flags every value that differs from the median. That includes a lower-than-usual amount. For example, twelve $250 expenses and one $50 expense will mark the $50 row as an anomaly and describe it as an “unusually large” spend. The fallback should only flag high-side deviations or mark the category baseline as insufficient.

### P2 — ML tests depend on an ignored local model artifact when one exists

**File:** `tests/conftest.py:16-22`

The fixture uses `models/categorizer.joblib` whenever that ignored file exists and only trains a temporary model when it does not. A stale, incompatible, or locally altered artifact therefore changes test behavior or makes the suite fail before the fallback is used. This conflicts with the repository guidance that tests should not depend on local files. Build the test model in `tmp_path_factory` every time, or validate the artifact and fall back when loading fails.

### P3 — Upload validation edge cases are implemented but not covered by API tests

**File:** `tests/test_api.py:80-101`

The API tests cover missing columns and a valid repeated upload, but not malformed or ambiguous dates, missing descriptions/amounts, invalid debit/credit signs, ambiguous amount separators, non-CSV uploads, or the upload byte/row limits. These are security and data-interpretation boundaries called out in `AGENTS.md`; regressions in those paths would currently go unnoticed.

## Review notes

The added tests passed in the prior run (`pytest -v`: 6 passed), and Ruff passed. They do not cover the findings above. No implementation files were changed as part of this review.
