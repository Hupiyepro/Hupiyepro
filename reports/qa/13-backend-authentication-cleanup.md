# HUBIYE PRO QA — Backend Authentication Cleanup

Audit date: 2026-11-18

## Current backend authentication inventory

| Area | Existing implementation | Status |
|---|---|---|
| Government login | `POST /api/v1/auth/login` in `backend/app/api/v1/auth.py` | ACTIVE |
| Government refresh | `POST /api/v1/auth/refresh` using a JSON refresh token | ACTIVE |
| Government logout | `POST /api/v1/auth/logout` | ACTIVE |
| Customer OTP | `POST /api/v1/auth/customer/otp` | ACTIVE |
| Customer registration | `POST /api/v1/auth/customer/register` | ACTIVE |
| Customer login | `POST /api/v1/auth/customer/login` | ACTIVE |
| Customer refresh | `POST /api/v1/auth/customer/refresh` using an HttpOnly cookie | ACTIVE |
| Customer logout | `POST /api/v1/auth/customer/logout` | ACTIVE |
| Customer password change | `POST /api/v1/customer/password` | ACTIVE |
| Password reset/forgot-password API | No existing route | NOT PRESENT |
| Google/Apple OAuth | No existing route or backend callback | NOT CONFIGURED |

The OTP challenge model supports only the `CUSTOMER_REGISTRATION` purpose. It cannot safely support password recovery without a schema constraint change, which was outside this phase and was not performed.

## Cleanup changes

- Removed the customer refresh-token JSON fallback. Customer refresh now requires the `hubiye_customer_refresh` HttpOnly cookie.
- Removed refresh-token reads/writes from public-website JavaScript localStorage.
- Preserved existing register/login page components, styling, route paths, and layout.
- Centralized UTC datetime comparison and auth-session revocation for government and customer flows.
- Government and customer account lockouts remain in place.
- A shared 20-failed-attempt-per-IP/15-minute audit-row limit remains in both login handlers.
- Password hashes remain in the existing `users.password_hash` column.
- Administrator credentials and customer/profile records were not changed.

## Database protection

No database table, column, foreign key, relationship, constraint, sequence, or migration was added or changed. Live database writes were not used for this cleanup. PostgreSQL remained the active application database and its health endpoint reported connected.

## Validation

| Check | Actual | Status |
|---|---|---|
| Focused authentication tests | 27 passed | PASSED |
| Full non-integration backend suite | 50 passed, 2 deselected | PASSED |
| Backend Ruff | All checks passed | PASSED |
| Frontend lint | Passed | PASSED |
| Frontend production build | Passed | PASSED |
| Live database health | `status=ok`, `database=connected` | PASSED |
| Live customer refresh OpenAPI | No refresh-token request body | PASSED |
| Live credentialed CORS | Allow-origin and allow-credentials active | PASSED |
| Anonymous government/customer profile | HTTP 401 | PASSED |
| Browser cookie/localStorage check | No legacy refresh key; unauthenticated refresh returned 401 | PASSED |

## Phase 2 addendum

Password recovery was not implemented in Phase 1 and is now implemented in Phase 2 using the existing SMS OTP challenge record:

- `POST /api/v1/auth/customer/password-reset/request`
- `POST /api/v1/auth/customer/password-reset/confirm`

No reset table or reset-column migration was added. See [14-phase-2-customer-authentication.md](./14-phase-2-customer-authentication.md).
