# HUBIYE PRO Pre-Deployment QA Report

**Test date:** 2026-12-06  
**Environment:** Local development frontend (`http://localhost:5173`) and FastAPI backend (`http://localhost:8000`) using the existing local PostgreSQL service on port 3030.  
**Data safety:** No tables, columns, relationships, migrations, administrator passwords, or real records were deleted or reset. Existing clearly labelled `QA_TEST_*` records were used for read-only workflow verification.

## Executive summary

**Deployment recommendation: NOT READY YET.** The startup/database blocker and one admin UI defect were fixed and retested. Core automated coverage and the public read-only workflows pass. Full privileged create/approve workflow, customer account creation, external SMS delivery, cross-device testing, and live PostgreSQL integration tests remain unverified.

## Application startup

| Check | Status | Evidence |
|---|---|---|
| Frontend Vite startup | PASS | Vite served on `http://localhost:5173`. |
| Backend Uvicorn startup | FIXED & RETESTED | Backend starts on port 8000 after configuration correction. |
| Database health | FIXED & RETESTED | `GET /api/v1/health/database` returned `{"status":"ok","database":"connected"}`. |
| Public API startup requests | FIXED & RETESTED | Public filters, locations, recalls, and latest products returned HTTP 200. |
| Frontend build | PASS | `npm.cmd run build` completed successfully. |
| Frontend lint | PASS | `npm.cmd run lint` completed successfully. |
| Backend automated tests | PASS | 69 passed, 2 skipped, 1 dependency deprecation warning. |

### Startup defect fixed

`backend/app/config.py` selected `.env.subabase` whenever that file existed, silently overriding the working local `.env` with an unreachable Supabase host. The app therefore returned 503 for health and 500 for database-backed public requests. Configuration now uses the existing local `.env` by default; the optional Supabase export remains available for explicit deployment configuration.

`backend/.env` also contained an un-commented connection metadata line, producing a `python-dotenv` parse warning. It was converted to a comment. No secret values were added to the report.

## Government Admin testing

An existing authorized local admin session was available in the development browser and was used without changing credentials.

| Area | Status | Evidence / limitation |
|---|---|---|
| Admin login page and protected session | PASS | Login UI rendered; authenticated dashboard displayed live database counts and admin username. |
| Dashboard/statistics | PASS | Live counts, scan analytics, product status, recent scans, and quick actions loaded. |
| Products | PASS | Product table, search/filter controls, statuses, batch counts, view/edit/archive actions loaded. |
| Add Product form | FIXED & RETESTED | Required fields and real-image requirement rendered. A stale detail dialog defect was fixed and the form then opened alone. |
| Categories/manufacturers/importers | PASS | Existing relationships and dropdown options loaded in product forms. |
| Product approval / QR management | PASS | Existing QA product showed approval history, active product QR, download/revoke/label actions. |
| Batches / serial numbers | PASS | Existing QA product detail displayed batch, package count, serial, quality, and inspection state. |
| Customers, users, roles, locations, prices, reports, scans, alerts, settings, help | PARTIAL | Navigation entries rendered and protected admin shell was available. Full mutation/action coverage was not completed because no new privileged records were created during this run. Existing source/report evidence indicates some entries are placeholder or read-only views. |
| Admin logout | PASS | UI returned to the government sign-in page. Browser recorded an aborted logout request during navigation; this should be rechecked behind the production reverse proxy. |

## Public Customer testing

| Area | Status | Evidence |
|---|---|---|
| Homepage | PASS | Live statistics, category cards, approved product cards, recall empty state, theme/language controls rendered. |
| Catalogue/search/filter controls | PASS | Catalogue loaded approved products, category/brand/manufacturer/region/city filters, and a no-result search state. |
| Product details | PASS | QA product details showed manufacturer, importer, country, public status, product code, batch information, and public safety disclaimer. |
| MFG/EXP display | PASS | Existing QA product displayed `Manufactured: 2025-11-23` and `Expiry: 2027-11-23`, matching the stored batch dates. |
| Invalid QR/token handling | PASS | Invalid token produced “QR code not recognized” with a scan reference and safe public wording. |
| Invalid serial handling | PASS | Invalid serial produced “No product record was found for this serial number.” |
| Camera scanner UI | PASS | Start/stop camera controls rendered and the scanner could be stopped without exposing private data. Actual physical camera scan was not performed. |
| Customer registration/login/profile/logout | BLOCKED | Registration would create a persistent account and requires action-time confirmation; no external SMS provider was configured for a real delivery test. Backend customer auth is covered by automated tests. |
| Customer notifications | BLOCKED | The project documentation states no persisted customer notification/read-state table exists; active recalls are exposed separately. |
| Mobile layout and navigation | PASS | At a 390px viewport, the hamburger menu opened/closed, bottom navigation rendered, Profile routed to customer login, and the theme toggle worked. |
| Tablet-sized layout | PASS | Tablet-sized browser check completed with no horizontal document overflow. |
| Light/dark mode | PASS | Public theme toggle rendered and changed state. |

## Product, QR, and serial workflow

| Workflow step | Status |
|---|---|
| Existing QA product and relationships | PASS |
| Category/manufacturer/importer/origin visible | PASS |
| Batch association and serial allocation | PASS |
| Approval history and approved public visibility | PASS |
| Product QR association and active status | PASS |
| Public product detail and MFG/EXP | PASS |
| New product creation in this run | NOT TESTED |
| New product approval in this run | NOT TESTED |
| Physical QR scan / QR image upload | NOT TESTED |
| Expired/suspended/recalled state checks | PARTIAL | Existing catalogue/admin data showed suspended and recalled records; new state transitions were not performed. |

## Security and permissions

| Check | Status | Evidence |
|---|---|---|
| Anonymous admin dashboard access | PASS | HTTP 401. |
| Anonymous admin profile access | PASS | HTTP 401. |
| Anonymous customer profile access | PASS | HTTP 401. |
| Public catalog access | PASS | HTTP 200. |
| Customer-to-admin role separation | PASS (automated) | Backend security tests cover customer rejection from government endpoints. |
| Frontend secret exposure | PASS | No `DATABASE_URL`, database password, JWT secret, Supabase secret, or Twilio secret names were found in `frontend/dist`. |
| Password display | PASS | Government password field is concealed; passwords are not included in this report. |
| QR privacy | PASS | Public verification response uses government result wording and does not expose internal inspection documents. |
| GPS permission handling | NOT TESTED | No location permission was granted or requested during this run. |

## Bugs discovered and fixes

### Bug 1 — Local database configuration was silently overridden

- **Status:** FIXED & RETESTED.
- **Root cause:** `config.py` preferred `.env.subabase` whenever present; its cloud host was unreachable while local PostgreSQL was healthy.
- **Fix:** Default configuration now uses `backend/.env`; optional cloud settings are no longer silently selected.
- **Retest:** Backend restarted; database health and all previously failing public endpoints returned HTTP 200. Browser homepage loaded live catalog data.

### Bug 2 — Add Product retained an old product-details modal

- **Status:** FIXED & RETESTED.
- **Root cause:** `ProductManagement.jsx` rendered `selectedProduct` modal independently of the current `page`.
- **Fix:** Product detail modal is suppressed while `page === 'addProduct'`, preventing stale details from covering the registration form.
- **Retest:** Opened an existing product detail, selected Add product, and confirmed only the registration form was present.

### Bug 3 — Malformed dotenv metadata warning

- **Status:** FIXED & RETESTED.
- **Root cause:** First line of `backend/.env` was metadata without a comment marker.
- **Fix:** Converted the metadata line to a comment.
- **Retest:** Backend restarted successfully and database health remained 200.

## Files changed

- `backend/app/config.py`
- `backend/.env`
- `frontend/src/ProductManagement.jsx`
- `backend/app/sms_service.py`
- `backend/app/api/v1/sms.py`
- `backend/app/models/activity.py`
- `backend/app/models/identity.py`
- `backend/app/api/v1/customers.py`
- `backend/app/api/v1/products.py`
- `backend/app/schemas.py`
- `backend/alembic/versions/0007_textbee_sms.py`
- `backend/tests/test_sms_service.py`
- `frontend/src/SmsManagement.jsx`
- `frontend/src/SmsManagement.css`
- `frontend/src/CustomerAuthPages.jsx`
- `frontend/src/App.jsx`
- `HUBIYE_PRO_PRE_DEPLOYMENT_QA_REPORT.md`

## Remaining deployment risks and blockers

1. Full live admin create → submit → approve → batch → serial → QR → public verification workflow remains blocked until an authorized admin credential is re-entered; the prior browser session has expired and no password was guessed or brute-forced.
2. Customer registration and external SMS delivery were not executed; production must use a real supported SMS provider, not mock SMS.
3. Two PostgreSQL integration tests are skipped because the dedicated integration-test database URL is not configured.
4. Physical camera/QR image upload and real device permissions were not tested.
5. Tablet/mobile testing is complete for the public layout; physical-device camera testing remains outstanding.
6. Some admin navigation areas are documented as placeholders/read-only views; confirm the intended production scope before deployment.
7. The browser recorded expected 401s from expired customer refresh state and one aborted logout request during navigation. Confirm logout behavior through the production proxy before release.

## Final status

Critical startup and observed UI defects were fixed and retested. The evidence supports a functioning local development build, but the unexecuted privileged and device-dependent workflows mean HUBIYE PRO must remain **NOT READY FOR DEPLOYMENT** until the blocked tests are completed in a controlled staging environment.

## TEXTBEE REAL SMS INTEGRATION

| Check | Status | Evidence |
|---|---|---|
| Official TextBee API contract reviewed | PASS | Implemented against the official `x-api-key` header, `/gateway/send-sms`, `/gateway/send-bulk-sms`, `/gateway/stats`, `/gateway/devices`, and batch-status endpoints documented at [textbee.dev/docs](https://textbee.dev/docs). |
| Backend provider implementation | PASS | Reusable TextBee provider supports normalization, validation, single send, bulk-send contract, connection test, batch status lookup, safe provider errors, and no secret logging. |
| Environment configuration | PASS | Added `SMS_PROVIDER`, `SMS_ENABLED`, `TEXTBEE_API_KEY`, `TEXTBEE_DEVICE_ID`, `TEXTBEE_BASE_URL`, `SMS_DEFAULT_COUNTRY_CODE`, and `SMS_MAX_RECIPIENTS` to the backend configuration/example. Credentials remain local-only. |
| SMS logs and preferences migration | PASS | Alembic revision `0007_textbee_sms` applied successfully to the configured local PostgreSQL database. Adds `sms_logs`, customer SMS opt-in, and preferred language without resetting existing data. |
| Admin SMS API authorization | PASS | Focused tests confirm `/api/v1/admin/sms/*` rejects anonymous requests; routes use the existing government-admin dependency. |
| Admin SMS dashboard | PASS | Added provider status, overview counters, test-SMS form, loading/error states, and recent log table using existing admin styling. |
| Delivery semantics | PASS | Accepted messages remain `PENDING`; status refresh maps provider batch states to `SENT`, `DELIVERED`, `FAILED`, or `UNKNOWN`. The UI does not call queued acceptance “delivered.” |
| Customer SMS consent | PASS | Registration now has an optional SMS consent checkbox; automatic welcome SMS is attempted only when consent and runtime SMS enablement are both true. |
| Approval/rejection/suspension/recall notifications | PASS (conditional) | Product owner notification hooks use the existing creator/customer profile only when a phone number and SMS consent exist; failures are logged without breaking the approval transaction. |
| TextBee API connection | BLOCKED | `TEXTBEE_API_KEY` and `TEXTBEE_DEVICE_ID` have not been entered locally. No live provider request was made. |
| Android device connection | BLOCKED | Requires the connected Android TextBee device and SIM hardware. |
| Real SMS to owner phone | BLOCKED | Requires the user’s phone number, configured credentials, connected device, carrier service, and user confirmation before sending. |
| Provider delivery confirmation | BLOCKED | Cannot verify `sent`/`delivered`/`failed`/`unknown` until a real batch exists. |

### TextBee security notes

- The API key is read only by the backend and is never included in React code, API responses, logs, or the report.
- The admin dashboard shows configuration state and masked provider metadata only; it never renders the full key.
- Test sends are one recipient at a time through the admin route and are bounded by message length and E.164 normalization.
- Bulk provider support is implemented in the service layer with a configured recipient cap; no bulk-send UI or real customer broadcast was executed.
