# Customer Reports Fix Report

## Status: PARTIAL

Government Customer Reports now reads the existing `customer_reports` records. The API uses the existing schema; no tables, columns, credentials, or business data were changed.

### Changes

- Added `GET /api/v1/admin/customer-reports` with page, page-size, search, status, and report-type parameters.
- Protected the endpoint with government-admin authorization.
- Used outer joins for optional product, reporter, and customer-profile relationships so missing related rows remain nullable.
- Returned readable product/customer labels and report type, description, status, submission time, and resolution time. Customer contact information is limited to the government-admin response.
- Added the admin page with latest-first rows, filters, pagination, loading/empty/error states, and retry.
- Routed the existing Customer Reports navigation item to that page and kept customer price complaints in the separate Price Reports module.

### Verification

| Requirement | Status | Evidence |
|---|---|---|
| Admin authorization | PASSED | API test verifies anonymous `401`, customer `403`, and government admin `200`. |
| Latest-first, pagination, search, and status/type filters | PASSED | Isolated-fixture API test verifies page order, second page, description search, and combined filters. |
| Null product/customer relationships | PASSED | Test verifies general reports serialize with nullable product and customer fields. |
| Invalid pagination | PASSED | `page_size=101` returns `422`. |
| Live PostgreSQL records and customer data | BLOCKED | No live endpoint was exercised. A prior read-only inspection recorded zero rows; the repeat query was blocked because `ALLOYDB_POSTGRES_DATABASE` is unavailable. |
| Browser rendering, empty state, API-failure display, and retry | NOT TESTED | Frontend lint/build passed, but no browser-driven test was run. |

### Test command

`backend\.venv\Scripts\python.exe -m pytest tests\test_admin_customer_reports_api.py`

Result: **1 passed** (included in the Phase 12 focused test run).

