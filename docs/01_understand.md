# Understand: Smart Expense Categorizer & Anomaly Detector

## Core user problem

People with transactions spread across bank and UPI exports have to clean inconsistent CSV files, label spending one row at a time, and spot unusual transactions manually. This project should turn a supported CSV export into a reviewable, consistently categorized transaction list and highlight transactions that deserve a closer look.

The tool is decision support: a category suggestion can be wrong, and an anomaly is a review signal rather than a fraud finding.

## Target user and working assumptions

- The first user is the project owner or another individual managing their own transaction exports locally.
- Input is a CSV file exported by a bank or UPI app. The MVP does not connect to accounts or fetch transactions online.
- Export layouts vary. Column names, order, delimiter, encoding, date format, amount representation, and description fields may differ between providers and exports.
- Users can identify or map the needed columns when automatic recognition is insufficient.
- A useful normalized transaction has a date, amount, and some description or merchant context. Optional fields may include a transaction/reference ID, debit/credit indicator, account, currency, and balance.
- The user's export is the source of truth. Preserve the original row values for traceability and do not silently reinterpret ambiguous data.
- Initially, assume one currency and one user's data per import/workspace unless a later requirement says otherwise.
- Merchant strings may include UPI handles, payment app labels, reference numbers, truncated names, inconsistent casing, and extra whitespace. A merchant name may need basic normalization but cannot always be inferred reliably.
- Categories are a small, user-visible set. A suggested category should be editable, and unknown/low-confidence cases should remain reviewable.
- Anomaly detection can only compare transactions against available data. With little history, results may be weak; it must not imply certainty or fraud.

## Messy CSV assumptions and edge cases

| Case | MVP interpretation and handling |
| --- | --- |
| Different headers, column order, or extra columns | Detect common headers where possible; allow explicit column mapping. Ignore unrelated columns for analysis while retaining the source row for traceability. |
| Delimiter, encoding, or malformed CSV rows | Try common CSV conventions where safe. Show a clear import error or row-level issue when parsing is ambiguous; do not silently drop malformed records. |
| Dates in multiple formats or locales | Parse supported, unambiguous formats. Flag ambiguous or invalid dates for correction or exclusion from analysis. Keep the original date text. |
| Amount with currency symbols, grouping separators, or decimal commas | Normalize only when interpretation is clear. Flag ambiguous values rather than guessing. Store a consistent numeric amount and retain the source value. |
| Debit/credit signs differ by provider | Keep a consistent internal convention after column mapping: expense/debit is negative and income/credit is positive. If all values are positive, use a debit/credit field when available; otherwise require the user to choose or confirm the interpretation. Never silently invert a file. |
| Refunds, reversals, transfers, and cash withdrawals | Preserve their signed amount and description. They may be categorized separately or left for review; do not treat every negative amount as ordinary spending. Transfers and reversals should not automatically count as new merchant spending. |
| Missing amount or unparseable amount | The row cannot participate in categorization or anomaly scoring. Report it as an import issue for correction or exclusion. |
| Missing/unknown merchant or description | Keep the transaction. Use an unknown/uncategorized label and allow manual review; do not fabricate a merchant identity. |
| Duplicate rows | Detect likely duplicates using a transaction/reference ID when present, with a cautious fallback based on date, amount, and description. Report candidates and avoid deleting automatically: two legitimate purchases can be identical. Re-imports should not create unintended duplicates if identity is reliable. |
| Repeated merchant aliases | Normalize obvious superficial differences such as case and whitespace, but retain original text. Avoid merging distinct merchants based only on similar text. |
| Very large files or unexpected columns | Fail clearly or process within an explicit MVP size limit; do not silently truncate the import. |
| Sparse history or very unusual amount ranges | Mark anomaly results as unavailable or low-confidence when there is not enough usable history. Avoid presenting a score as a definitive explanation. |

## MVP feature boundary

### Include

1. Import one local CSV at a time and preview its rows before saving.
2. Map or confirm date, amount, and description/merchant columns, plus debit/credit when available.
3. Normalize supported values, preserve source values, and show row-level validation issues with a way to exclude invalid rows.
4. Store accepted transactions in SQLite, with enough source/import information to identify where a row came from.
5. Suggest a category for a transaction using a modest, explainable baseline (for example, merchant/description text and user-corrected examples). Permit manual correction and retain an uncategorized option.
6. Flag a small number of unusually large or otherwise atypical transactions using available transaction history. Show the reason or context for review and allow the user to dismiss a flag.
7. Provide a basic searchable/filterable transaction list and a summary of spending by category and date range.
8. Keep the workflow local and expose it through a small FastAPI service and a simple usable interface or API client, depending on the first implementation target.

### Exclude from the first MVP

- Direct bank, card, or UPI integrations; credential handling; automatic synchronization.
- Payment initiation, financial advice, tax preparation, accounting reconciliation, or claims that an anomaly is fraud.
- Multi-user accounts, cloud hosting, shared workspaces, and role-based access.
- Guaranteed support for every provider's CSV variant, every locale, multiple currencies, or statement PDFs/images.
- Automatic deletion or merging of duplicate-looking transactions.
- Fully automatic merchant identity resolution or a large prebuilt merchant/category knowledge base.
- Complex forecasting, budgets, recurring-payment management, real-time alerts, or model training infrastructure.

## MVP success checks

- A user can import a supported CSV and see what will be accepted, excluded, or needs attention before saving.
- The user can tell how the amount sign was interpreted and can correct a mistaken category.
- Re-importing the same identifiable transactions does not silently multiply them.
- Category suggestions and anomaly flags are reviewable; uncertain cases are explicit.
- The user can inspect their saved transactions and a basic category/date summary without editing the database directly.

## Questions to settle during design

- Which bank/UPI export examples define the initial supported formats?
- Should the first usable interface be a small web UI or API endpoints with a sample client?
- What minimum history should be required before anomaly scoring is shown?
- Which default category set and treatment of transfers/refunds best fit the first user's workflow?
