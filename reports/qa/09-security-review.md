# HUBIYE PRO QA — Security Review

Audit date: 2026-11-17  
Scope: source inspection, existing automated tests, anonymous route checks, and configuration review. This is not a penetration test.

## Findings

| # | Severity | File | Lines | Vulnerability | Confidence |
|---|----------|------|-------|---------------|------------|
| 1 | 🟡 MEDIUM | [PublicApp.jsx](../../frontend/src/PublicApp.jsx) | 36, 70-80 | Original issue: “remember me” persisted the refresh token in `localStorage`, where same-origin scripts could read it. **FIXED:** customer refresh tokens now use an HttpOnly cookie and the legacy localStorage path has been removed. | 9/10 |
| 2 | 🟡 MEDIUM | [auth.py](../../backend/app/api/v1/auth.py), [customers.py](../../backend/app/api/v1/customers.py) | 66-82, 159; 519 | Original issue: login protection was account-only. **FIXED:** both handlers now enforce a shared limit of 20 failed attempts per source IP in 15 minutes, in addition to account lockout. | 8/10 |

## Controls observed

- Passwords use `pwdlib`’s recommended password hashing implementation.
- Access and refresh JWTs are signed with a configured secret, carry issuer/audience/type/expiry claims, and are checked against persisted sessions.
- Refresh-token hashes are stored server-side; logout and session revocation are supported.
- CORS is restricted to configured origins; credentialed requests are enabled only for those configured origins.
- Anonymous admin product/dashboard and customer profile reads returned HTTP 401.
- No `dangerouslySetInnerHTML` or `eval` matches were found in the inspected frontend.
- OTP request rate-limiting logic is present; Google and Apple login remain disabled without provider configuration.

## Follow-up remediation applied

- Customer refresh tokens are now set in an `HttpOnly`, `SameSite=Lax` cookie, with `Secure` enabled in production. Customer auth responses no longer return the refresh token in JSON, and the frontend no longer persists or reads refresh tokens in localStorage.
- Customer login/register requests carry the “remember me” choice to the backend; persistent cookie lifetime is used only when requested.
- Admin and customer login handlers now share a limit of 20 failed attempts per source IP in a rolling 15-minute window, using existing audit rows. Account lockout remains in place. No database structure was added.
- Focused tests cover cookie attributes/rotation, token omission, refresh reuse, and throttling across both login handlers. Backend tests and frontend lint/build pass.
- The IP check uses `request.client.host`. Deployments behind a reverse proxy must configure a trusted proxy/source-IP strategy; arbitrary forwarded headers are not trusted.
- The refresh cookie is `SameSite=Lax`; the frontend and API must be same-site. A cross-site deployment needs an explicit CSRF design before changing the cookie policy.

## Limits

- No authenticated administrator credentials were available; no live privileged action or login attempt was performed.
- OAuth provider validation, camera permissions, mobile behavior, and session theft scenarios were not dynamically tested.
- The review did not exercise attacks against the running service and should not be treated as a complete penetration test.
- Cookie issuance was tested with the isolated SQLite backend test client; a live customer sign-in was not attempted because no test customer was available and live database writes were prohibited.
