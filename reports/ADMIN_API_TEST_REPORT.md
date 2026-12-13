# HUBIYE PRO - Admin API Test Report

Audit date: 2026-11-19

## API discovery

FastAPI OpenAPI currently lists **80 paths / 92 HTTP operations** across admin, customer, public, auth, and health APIs. The Alembic migration head is `0006_hubiye_pro`; no migration was applied. SQLAlchemy metadata contains 28 application tables.

| API group | Representative existing operations | Test result |
|---|---|---|
| Admin identity/dashboard | `GET /admin/me`, `GET /admin/dashboard` | Dashboard data/empty states pass in isolated tests; anonymous live calls return 401 |
| Product catalog administration | `/admin/products` list/create/detail/update/archive, category/manufacturer/importer CRUD | Product tests pass; additional category/manufacturer/importer probes pass in memory |
| Approval, batches, serials, QR | `/admin/products/{id}/approval`, batches, serials, QR list/generate/revoke/download/labels | Product/QR/approval tests pass; batch status update probe passes |
| Admin people and roles | `/admin/users`, `/admin/users/customers`, `/admin/users/government-staff`, `/admin/roles`, user role/status changes | Tests cover customer directory, staff creation, duplicate prevention, status and role changes |
| Locations | `/admin/locations`, region/city create/update | Create/read/update, duplicate and invalid-region tests pass |
| Pricing and customer reports | `/admin/prices`, `/admin/price-reports`, report history/receipt, `/admin/price-analytics` | Price history, report transitions, access isolation and analytics tests pass |
| Scan review | `GET /admin/scans` | Authorization and scan records/filter behavior covered in isolated API tests |
| Database health | `GET /health/database` | Live HTTP 200; returns connected |
| Dedicated inspection, notification, audit-log read APIs | No matching OpenAPI paths | NOT IMPLEMENTED |

## Live, non-mutating API checks

| Request | Expected | Actual | Result |
|---|---|---|---|
| `GET /api/v1/health/database` | Database connectivity response | HTTP 200 | PASSED |
| Anonymous `GET /api/v1/admin/me` | Reject unauthenticated caller | HTTP 401 | PASSED |
| Anonymous `GET /api/v1/admin/dashboard` | Reject unauthenticated caller | HTTP 401 | PASSED |
| Anonymous `GET /api/v1/admin/products` | Reject unauthenticated caller | HTTP 401 | PASSED |

No authenticated live request was made.

## Automated and isolated API results

| Command/check | Actual | Result |
|---|---|---|
| `.\.venv\Scripts\python.exe -m pytest -q` from `backend/` | 59 passed, 2 skipped; one Starlette/httpx deprecation warning | PASSED |
| `.\.venv\Scripts\python.exe -m ruff check app tests` | All checks passed | PASSED |
| In-memory category/org/batch probe | Create/read/update/archive, duplicate, reference guard, and batch flag updates passed | PASSED |
| Backend OpenAPI inspection | 80 paths, 92 operations | PASSED |
| Alembic head inspection | `0006_hubiye_pro` | PASSED; read-only |

The two skipped tests require a dedicated PostgreSQL database configured by `HUBIYE_TEST_DATABASE_URL`. They create a synthetic admin record and clean up their own test-created records, so they were not run without an explicitly configured dedicated test database.

## Error, validation, and response checks

- Duplicate category/manufacturer/importer names and government usernames are rejected with HTTP 409 in tested paths.
- Invalid/missing product image and invalid product updates are rejected by the product API tests.
- Duplicate batch serials, invalid approval transitions, and non-current-price report cases are covered by existing tests.
- Customer callers receive HTTP 403 on protected government routes.
- Sensitive customer response fields are excluded by serialization tests.

## Not tested / limitations

- Live authenticated government requests and end-to-end admin writes were not run; no administrator credentials were supplied.
- PostgreSQL integration, current live schema-to-migration comparison, and record-level CRUD against the configured live database were not run.
- A production database migration, schema change, record deletion, or credential update was not performed.
- `python-dotenv` emitted a parse warning for line 1 of `backend/.env`; live health nevertheless returned HTTP 200. No environment values are included here.
