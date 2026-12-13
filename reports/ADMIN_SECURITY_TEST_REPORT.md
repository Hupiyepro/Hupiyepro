# HUBIYE PRO - Admin Security Test Report

Audit date: 2026-11-19  
Scope: authentication, authorization, session/token lifecycle, role isolation, sensitive response fields, and safe anonymous live checks. This is a functional security control audit, not a penetration test.

## Findings and caveats

| ID | Severity | Finding | Status |
|---|---|---|---|
| SEC-01 | MEDIUM (operational configuration) | Backend settings import reports that `python-dotenv` cannot parse line 1 of `backend/.env`; a redacted check confirms it is not recognized as `KEY=value`. The live health endpoint is connected, but reliance on `.env` values cannot be confirmed from this run. | PARTIAL; environment file not changed and values withheld |
| SEC-02 | INFO | Live administrator login/logout and privileged UI actions could not be exercised without an authorized administrator account. | NOT TESTED; no credential guessing or account changes attempted |
| SEC-03 | INFO | PostgreSQL integration/authentication tests require `HUBIYE_TEST_DATABASE_URL`; it is not configured. | BLOCKED; the two integration tests were skipped |
| SEC-04 | INFO | General audit-log review is unavailable: actions write audit events, but no admin audit-log listing route or UI is present. | PARTIAL |

No exploitable vulnerability was established by the checks run. The limited scope does not establish that the system is free of vulnerabilities.

## Executed checks

| Control | Evidence | Result |
|---|---|---|
| Anonymous access to admin profile/dashboard/products | Live `GET /api/v1/admin/me`, `/api/v1/admin/dashboard`, and `/api/v1/admin/products` each returned HTTP 401 | PASSED |
| Anonymous access through test client | `test_admin_endpoint_rejects_anonymous_and_customer_accounts`, product and scan route tests | PASSED |
| Customer-to-government access isolation | Customer tokens receive HTTP 403 for admin user/role and product administration routes | PASSED |
| Customer account cannot obtain government login | `test_customer_cannot_obtain_government_login_tokens` returns HTTP 401 | PASSED |
| Token claims and server-side session checks | Access tokens include expiring identity claims and protected routes check active persisted sessions | PASSED in unit/API tests |
| Refresh rotation and reuse | Refresh token changes on use; reuse is rejected and session invalidated | PASSED: `test_refresh_rotates_tokens_and_detects_reuse` |
| Logout revocation | Logout returns 204 and subsequent use of the access token returns 401 | PASSED: `test_logout_revokes_the_active_session` |
| Password-failure lockout | Five failed admin attempts lock the test account and successful-password login remains denied during lock | PASSED: `test_login_failures_are_audited_and_lock_the_account` |
| IP login rate limit | Both admin and customer routes return 429 at the configured shared limit; Retry-After is asserted | PASSED: `test_login_ip_rate_limit_covers_admin_and_customer_routes` |
| Role escalation safeguards | Tests reject removal of the current protected administrator's government role and suspension of that administrator; customer creation does not assign government role | PASSED |
| Sensitive account fields | Customer list/detail responses exclude password, password hash, and refresh token | PASSED: `test_admin_customer_directory_and_details_do_not_expose_passwords` |
| Duplicate government user creation | Duplicate username returns 409 | PASSED |
| Admin UI credential handling | `/admin` renders required username/password inputs; password input type is `password`; no login was submitted | PASSED for unauthenticated form behavior |
| Live database connectivity | `GET /api/v1/health/database` returned HTTP 200 | PASSED for connectivity only |

## Controls observed in source

- Admin routes use `require_government_admin`; customer routes use customer-role checks.
- Passwords are hashed through the shared security module; failed login events are audited.
- Access and refresh JWTs use issuer, audience, type, expiry, and session identity claims.
- Refresh-token hashes are persisted; refresh rotation, reuse detection, and logout revocation are implemented.
- Customer and government authentication have separate login handlers.
- Admin customer serializers intentionally omit password and token fields.
- Product and QR operations record audit events; raw QR tokens are stored as hashes.

## Test environment and database protection

The command `.\.venv\Scripts\python.exe -m pytest -q` completed with **59 passed, 2 skipped**. The skipped tests are PostgreSQL integration tests because `HUBIYE_TEST_DATABASE_URL` is unset. The standard tests use temporary SQLite fixtures; no live administrator credential was used, and no existing account or persistent database record was modified.

## Overall result

Automated security controls for authentication, token lifecycle, role isolation, account lockout, rate limiting, and sensitive response serialization passed. Live privileged authentication and PostgreSQL-backed security checks remain NOT TESTED. The `.env` parser warning should be resolved by the environment owner before relying on file-based settings.
