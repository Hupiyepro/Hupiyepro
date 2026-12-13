# HUBIYE PRO QA — API Test Report

Audit date: 2026-11-17  
Base URL: `http://127.0.0.1:8000`

## Live HTTP checks

| ID | Preconditions and steps | Expected | Actual | Status |
|---|---|---|---|---|
| API-01 | GET `/docs` | Swagger UI available | HTTP 200 | PASSED |
| API-02 | GET `/openapi.json` | OpenAPI document available | HTTP 200; 78 operations enumerated | PASSED |
| API-03 | GET `/api/v1/health/database` | Backend and PostgreSQL healthy | HTTP 200; `status=ok`, `database=connected` | CONNECTED |
| API-04 | GET `/api/v1/public/products` | Public catalog response | HTTP 200; 8 products returned | PASSED |
| API-05 | OPTIONS `/api/v1/public/products` from `http://localhost:5173` | CORS preflight accepted for frontend origin | HTTP 200; allow-origin is `http://localhost:5173` | PASSED |
| API-06 | Anonymous GET `/api/v1/admin/products` and `/api/v1/admin/dashboard` | Government endpoints require authentication | Both returned HTTP 401 | PASSED |
| API-07 | Anonymous GET `/api/v1/customer/me` | Customer endpoint requires authentication | HTTP 401 | PASSED |
| API-08 | Read live OpenAPI after backend restart | Customer auth response excludes refresh tokens | Fields are `access_token`, `token_type`, `expires_in`, `profile` | PASSED |
| API-09 | Credentialed CORS preflight after backend restart | Allow only configured frontend origin and credentials | HTTP 200; allow-origin `http://localhost:5173`; allow-credentials `true` | PASSED |

## Automated backend checks

| Command | Actual | Status |
|---|---|---|
| `python -m pytest -q -m 'not integration'` | 50 passed, 2 deselected | PASSED |
| `ruff check app tests` | All checks passed | PASSED |
| `python -m pytest -q tests/test_relationships.py tests/test_postgres_integration.py` | 2 passed, 2 skipped | PASSED; integration tests skipped |

One Starlette/httpx deprecation warning remains in the test environment. It did not cause test failures.

## Not tested

- Authenticated live admin actions were not run because no admin credentials/session were supplied.
- PostgreSQL integration tests require a dedicated `HUBIYE_TEST_DATABASE_URL` whose database name includes `test`, `qa`, or `integration`; none was configured, so they were not run against PostgreSQL.
- Live mutation endpoints were not invoked to avoid changing existing database records.
- No endpoint was added or invented for health checks; the existing database health endpoint was used.
- Customer login and cookie issuance were verified in isolated backend tests, not against a real customer account in the live database.
