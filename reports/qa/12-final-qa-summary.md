# HUBIYE PRO QA — Final Summary

Audit date: 2026-11-17  
Environment: local development; PostgreSQL inspected read-only.

## Overall status

| Area | Status | Evidence |
|---|---|---|
| Backend service | RUNNING | `/docs`, `/openapi.json`, health endpoint returned HTTP 200 |
| Frontend service | RUNNING | `http://localhost:5173/` returned HTTP 200 |
| PostgreSQL | CONNECTED | Health endpoint reports `database=connected` |
| Schema preservation | PASSED | No DDL, migrations, or structural changes |
| Data preservation | PASSED | No live inserts, updates, or deletes |
| Backend tests | PASSED | 57 passed, 2 deselected |
| Backend lint | PASSED | Ruff clean |
| Relationship tests | PASSED | 2 focused tests passed; PostgreSQL integration tests skipped |
| Frontend lint/build | PASSED | Passed after customer cookie-auth changes |
| Database integrity | PASSED | 50 FK constraints; zero orphan and duplicate groups in checked identifiers |
| Authenticated admin workflows | NOT TESTED | No admin credentials/session supplied |
| Performance/load tests | NOT TESTED | No load or query-plan run |

## Data snapshot

The database contains 12 products, 13 batches, 1,033 package serials, 11 product QR rows, and 42 approval-history rows. Eight products are approved and active; one is pending and inactive; two are recalled and inactive; one is suspended and active.

P10 currently contains 10 RAASHIN products, 10 batches, 10 unique product codes, 10 unique product serial identifiers, 10 package serials, and 10 product QR rows. Eight P10 product/serial QR codes are active and two are inactive. One P10 record is pending and one is recalled.

## Remaining blockers and manual prerequisites

1. Provide an authorized admin test account/session to test privileged live workflows; no protected write operation was attempted.
2. Configure `HUBIYE_TEST_DATABASE_URL` to a dedicated non-production PostgreSQL database with `test`, `qa`, or `integration` in its name before enabling the PostgreSQL integration tests.
3. Configure Google/Apple provider credentials and callback settings before enabling social login.
4. Configure an email OTP provider to enable verified email password recovery and email verification.
5. Notifications, OAuth callbacks, and account deletion are not present in the inspected API/schema inventory.
6. Mobile responsiveness, camera scanning, QR upload, load testing, and query profiling remain untested.
7. Keep frontend and API origins same-site for the `SameSite=Lax` refresh cookie; cross-site deployment needs an explicit CSRF design.
8. The workspace is not a Git repository, so no commit was created.

## Changes made for QA reliability

- SQLite test fixtures now enforce foreign keys and safely tear down their isolated schema.
- PostgreSQL integration tests now use the explicitly configured test database engine/session and FastAPI dependency override instead of the application's global database session.
- Added an isolated ORM relationship/FK regression test.
- Customer refresh tokens are now kept in HttpOnly cookies, and customer login endpoints have shared source-IP throttling. These auth changes do not add database structures.

The QA harness and security controls were updated. No production schema or live data was modified. Review [09-security-review.md](./09-security-review.md) for findings and remediation details.
