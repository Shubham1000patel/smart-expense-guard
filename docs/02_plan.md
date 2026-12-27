# Plan: Smart Expense Categorizer & Anomaly Detector

This plan follows the Understand stage: local CSV imports, explicit handling of ambiguous values, editable category suggestions, cautious duplicate handling, and anomaly flags that invite review. Each milestone should leave a small, testable increment. Use synthetic data only in development and tests.

## Milestone A — Synthetic data generator

**Goal:** Create repeatable, clearly synthetic transaction data that exercises the expected workflow without exposing personal financial data.

**Work:**
- Define a compact transaction schema: date, signed amount, currency, description/merchant, optional reference, and category label.
- Generate multiple CSV variants with different headers, order, date styles, merchant aliases, and debit/credit sign conventions.
- Include controlled cases such as missing values, unknown merchants, likely duplicates, refunds, and injected amount outliers.
- Use a fixed seed, configurable row count, and an explicit output path under ignored local `data/`.

**Done when:** The generator produces deterministic data, documents which fields are intentionally messy, and supports small fixtures for tests. Generated output is not committed.

## Milestone B — ML categorization pipeline (TF-IDF + Logistic Regression)

**Goal:** Turn merchant/description text into a reviewable category suggestion.

**Work:**
- Normalize text conservatively (case/whitespace and obvious noise); preserve the original description.
- Build a Scikit-learn pipeline using `TfidfVectorizer` and `LogisticRegression`.
- Train and evaluate with a deterministic, stratified holdout where synthetic class counts permit. Report per-class results and macro F1; do not treat synthetic scores as evidence of real-world accuracy.
- Return the predicted category plus a confidence indicator. Keep low-confidence and unseen merchant cases uncategorized or clearly marked for review.
- Support corrected labels as future training examples without silently overwriting user choices. Save any locally generated artifacts under ignored `models/` with version/label metadata.

**Done when:** Training and prediction have small unit tests, unknown/low-confidence inputs are handled explicitly, and outputs are reproducible. Never load untrusted serialized model files.

## Milestone C — Anomaly detector (Z-score baseline, Isolation Forest evaluation)

**Goal:** Flag unusual transaction amounts with enough context for the user to review them.

**Work:**
- Start with an interpretable Z-score baseline over expense magnitudes, preferably within a suitable category when there is enough history. Define a minimum sample count and guard zero-variance/sparse groups.
- Evaluate Scikit-learn `IsolationForest` on synthetic data with amount-derived features and injected anomalies. Use a fixed random seed and document contamination/threshold choices.
- Keep the simplest reliable method as the MVP default; expose score, method, and a short reason rather than a fraud label. If history is too sparse, return unavailable/low-confidence instead of a misleading result.
- Ensure refunds, income, transfers, and missing amounts are not blindly treated as ordinary expense outliers.

**Done when:** Tests cover ordinary values, injected outliers, sparse history, and constant values. A score is deterministic for a fixed input and configuration.

## Milestone D — SQLite storage layer

**Goal:** Persist normalized transactions and user corrections locally with cautious re-import behavior.

**Work:**
- Define a small schema for imports and transactions, including source/import identity, normalized fields, category, and review state.
- Store signed money consistently as integer minor units and currency code; preserve only source fields needed for traceability.
- Use parameterized SQL, transactions, indexes for common filters, and a small repository interface.
- Detect duplicates using a reliable reference when present and a cautious date/amount/description fallback. Surface candidates; do not automatically erase distinct-looking transactions.
- Keep the database in ignored local `data/`; use synthetic fixtures and temporary test databases.

**Done when:** Repository tests cover create/list/update, rollback on failure, duplicate candidates, and repeat imports. Tests leave no personal or persistent database files in the repository.

## Milestone E — FastAPI endpoints and simple web dashboard

**Goal:** Make the import, review, and summary workflow usable through a local API and a small dashboard.

**Work:**
- Add health and transaction endpoints, CSV preview/validation, explicit import confirmation, category correction, anomaly listing, and a category/date summary.
- Keep parsing and model/storage logic in the package; FastAPI handlers validate requests and call those components.
- Build a minimal server-rendered or static HTML dashboard for upload preview, issue review, transaction filtering, category correction, and anomaly review.
- Apply upload limits, safe validation, parameterized storage, and loopback-only local development. Do not expose raw rows in logs or errors.
- Show amount sign interpretation, unknown/low-confidence categories, and anomaly reasons plainly.

**Done when:** API tests use synthetic uploads and a temporary database; a manual local walkthrough can preview and confirm an import, correct a category, view a summary, and inspect/dismiss an anomaly. Document the run command and known limitations.

## Suggested sequencing and review points

1. Finish A before training B or evaluating C so every model check has repeatable synthetic inputs.
2. Build B and C as independent modules, with documented interfaces and deterministic tests.
3. Implement D against the normalized transaction contract, then wire B/C into it through E.
4. Review data-sign, duplicate, sparse-history, and privacy behavior at each milestone; update `docs/codex_log.md` when a stage is completed.

Do not add bank integrations, account login, cloud sync, multi-currency support, or fraud claims to these milestones. Revisit the scope only after the local MVP is usable.
