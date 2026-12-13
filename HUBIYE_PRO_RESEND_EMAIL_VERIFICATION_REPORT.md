# HUBIYE PRO Resend Email Verification Report

## Implementation

- Added the official `resend` Python SDK to the backend dependencies and lockfile.
- Configured `RESEND_API_KEY` as a `SecretStr` loaded from the ignored `backend/.env`. The sample `.env.example` contains only an empty key placeholder. The key is not included in frontend code, logs, or this report.
- Added a HUBIYE PRO HTML verification email with an inline CID logo, six-digit code, 10-minute expiry text, and ignore-if-unrequested notice.
- Customer registration creates an unverified profile and sends no authentication session. Customer login is blocked until the email is verified.
- Added `/auth/customer/email-verification/verify` and `/auth/customer/email-verification/resend` endpoints. OTPs are cryptographically random, HMAC-hashed in storage, expire in 10 minutes, are single-use, have a 60-second resend cooldown, a per-hour send limit, and a maximum verification-attempt limit.
- Registration/resend responses are generic for unknown, duplicate, and already-verified emails. Duplicate registrations do not create duplicate records.
- Resend failures are handled without marking the account verified; failed challenges are consumed and the user can retry after cooldown.
- Added a public email-verification page with loading, error, resend countdown, and success states. Unverified customer login routes to the verification page.

## Database

- Migration `0008_customer_email_verification` adds nullable `customer_profiles.email_verified_at` and an `email_verification_challenges` table with a cascading user foreign key, attempt-count constraint, and indexes including a unique active challenge per user.
- Migration was applied to the local development database. Existing relationships remain intact.

## Files changed

- `backend/pyproject.toml`, `backend/uv.lock`, `backend/.env`, `backend/.env.example`
- `backend/app/config.py`, `backend/app/email_service.py`
- `backend/app/api/v1/customers.py`, `backend/app/models/customer.py`, `backend/app/models/identity.py`, `backend/app/models/__init__.py`, `backend/app/schemas.py`
- `backend/alembic/versions/0008_customer_email_verification.py`
- `backend/app/assets/hubiye-pro-logo-dark-transparent.png`
- `frontend/src/PublicApp.jsx`, `frontend/src/CustomerAuthPages.jsx`, `frontend/src/publicTranslations.js`
- `backend/tests/conftest.py`, `backend/tests/test_customer_api.py`, `backend/tests/test_email_verification.py`, `backend/tests/test_admin_user_management_api.py`, `backend/tests/test_postgres_integration.py`

## Test results

- Backend tests: **76 passed, 2 skipped**. The skipped tests are PostgreSQL integration tests gated on a dedicated `HUBIYE_TEST_DATABASE_URL`.
- Ruff: **passed**.
- Frontend build: **passed**.
- Frontend lint: exit code 0 with one existing warning in `SmsManagement.jsx` (`react(set-state-in-effect`).
- Resend SDK API test email to the documented `delivered@resend.dev` test inbox: **accepted**. No customer inbox was used.
- Live `/verify-email` page: rendered with email/code fields, Verify, and Resend controls. No customer registration or verification was submitted in the shared browser.
- Regression tests cover valid/invalid/expired OTPs, attempt limits, resend cooldown, single-use, already-verified accounts, non-enumerating responses, duplicate-account prevention, and Resend failure leaving email unverified.

## Delivery failure investigation (2026-12-10)

- Runtime settings loaded successfully from `backend/.env`: development environment, Resend key present, sender `onboarding@resend.dev`, and 600-second OTP expiry. The secret value was not printed.
- A live Resend API domain check authenticated successfully. The configured `hubiyepro.com` domain exists, but Resend reports status `not_started`; it is not yet eligible as a production sender.
- A live SDK send to Resend's documented `delivered@resend.dev` test mailbox was accepted. This proves the key, SDK request shape, HTML template, and inline logo attachment are valid, but does not prove delivery to an arbitrary customer inbox.
- No code-side OTP defect was reproduced: the focused verification and customer API suite passed (**24 passed**), covering valid, invalid, expired, cooldown, attempt-limit, single-use, duplicate-account, and provider-failure behavior.

### External action still required

Verify the DNS records for `hubiyepro.com` in Resend, then set `RESEND_FROM_EMAIL` to a verified address such as `HUBIYE PRO <no-reply@hubiyepro.com>`. For a real end-to-end check, provide an authorized test recipient mailbox (or use the Resend account owner's mailbox while using `onboarding@resend.dev`). Until one of those is supplied, claiming actual customer inbox delivery would be false.

## Remaining configuration and testing notes

- The local `.env` uses `onboarding@resend.dev` for initial testing. Production must configure `RESEND_FROM_EMAIL` to a verified HUBIYE PRO domain; startup validation rejects the Resend test sender in production when a Resend key is configured.
- Actual customer delivery and end-to-end OTP entry were not tested because no test recipient/account was specified. The only external email was sent to Resend’s test inbox.
