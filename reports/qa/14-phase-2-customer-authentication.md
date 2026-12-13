# HUBIYE PRO QA — Phase 2 Customer Authentication

Audit date: 2026-11-18

## Implemented backend

| Requirement | Implementation | Status |
|---|---|---|
| Registration with email or phone | `/api/v1/auth/customer/register` requires at least one valid contact, validates confirmation/password/acceptance, and creates the customer profile | PASSED |
| Duplicate contact prevention | Existing phone and email indexes/queries reject duplicate phone/email | PASSED |
| CUSTOMER role | The registration flow uses the existing `CUSTOMER` role only | PASSED |
| Government role isolation | No public registration field can select or add `ADMIN_GOVERNMENT` | PASSED |
| Password hashing | Argon2-compatible `pwdlib` hashing remains in `app.security.hash_password` | PASSED |
| Login email or phone | `/api/v1/auth/customer/login` accepts either identifier type | PASSED |
| Remember me | The existing HttpOnly customer refresh cookie is persisted only when requested | PASSED |
| Logout | `/api/v1/auth/customer/logout` revokes the active auth session and refresh tokens | PASSED |
| Password change | `/api/v1/customer/password` remains protected and revokes other sessions | PASSED |
| Password recovery | Request and confirm endpoints use the existing SMS OTP challenge record | PASSED |
| Account protection | Customer endpoints still require customer role, active session, and profile rules | PASSED |

## Password recovery design

- `POST /api/v1/auth/customer/password-reset/request`
- `POST /api/v1/auth/customer/password-reset/confirm`
- Requests accept email or phone.
- Email recovery is resolved to an existing associated phone number because no email OTP provider is configured.
- The existing `PhoneOtpChallenge` table and `CUSTOMER_REGISTRATION` purpose are reused without changing schema or constraints.
- Responses for unknown accounts do not disclose account existence.
- A successful reset changes the existing password hash and revokes all existing auth sessions and refresh tokens.
- Email-only accounts cannot receive SMS password recovery unless an associated phone is later configured.

## Public UI

The existing public register/login components and CSS/layout are preserved. The existing forms were connected to the real APIs and the forgot/reset pages now use the existing auth-page layout instead of the unavailable placeholder.

Email-or-phone registration behavior:
- Phone plus city/OTP follows the existing SMS verification flow.
- Email-only registration is supported by the backend and UI; city and phone remain optional in the profile.
- Email login is allowed for an account with a matching email; phone login requires phone verification.

## Missing or blocked requirements

| Item | Status | Exact limitation |
|---|---|---|
| Email OTP verification | BLOCKED | No email provider or email verification column exists; the existing schema has phone verification only |
| Google/Apple OAuth | BLOCKED | Provider credentials and verified callbacks are not configured |
| Account deletion | BLOCKED | No account-deletion policy/API exists |
| City-dependent registration | NOT REQUIRED | City is nullable in the existing schema and backend now permits city-less profiles |

## Database protection

No database table, column, foreign key, relationship, constraint, sequence, migration, or administrator credential was created or changed. Unit tests use isolated SQLite and no live PostgreSQL records were inserted or deleted.

## Validation

- Focused auth/customer tests: 29 passed.
- Complete non-integration backend suite: 52 passed, 2 integration tests deselected.
- Backend Ruff: passed.
- Frontend lint: passed.
- Frontend production build: passed.
- Live backend restarted successfully.
- Live OpenAPI contains register, login, refresh, logout, password-reset request/confirm routes.
- Live database health: `status=ok`, `database=connected`.
- Live CORS preflight and credentialed-origin settings passed.
- Browser rendered registration, forgot-password, and reset-password pages.
- Anonymous admin/customer private routes returned HTTP 401.
