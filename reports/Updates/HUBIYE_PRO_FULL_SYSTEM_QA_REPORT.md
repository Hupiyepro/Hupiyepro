# HUBIYE PRO — Full System UI, Functionality & User QA Report

**Test date:** 23 November 2026  
**Environment:** Local frontend (`127.0.0.1:5173`) and local API (`127.0.0.1:8000`)  
**Data safety:** QA records were clearly prefixed `QA_TEST_`. No schema changes, table/column changes, resets, deletes, or edits to pre-existing records were made.

## Executive summary

The public top navigation now keeps only account actions (Login when signed out; My account and Sign out when signed in), while preserving the existing bottom navigation and application routes. Public customer registration, login, dashboard, report submission, catalog search, theme toggle, invalid-token verification, and the camera-start control were exercised through the browser UI. Admin login and major modules were visited; a connected QA product was created, submitted for review, approved, and given a batch/package serial through the admin UI. The local backend suite passed **66 tests, skipped 2**, and frontend lint and production build succeeded.

This was not a complete pass of every CRUD action, device size, or QR condition: a physical QR code was not available, browser viewport/device emulation was constrained, and the current API/schema does not provide every requested public detail. Readiness is therefore **conditionally ready for further staging QA**, not production sign-off.

## Phase 1 — UI and navigation

- Updated the existing public header navigation in `frontend/src/PublicApp.jsx` to remove the menu links/hamburger surface and present a visible Login action for signed-out visitors. Signed-in visitors get My account and Sign out.
- Preserved the existing bottom five-item navigation and routes; retained the footer links and the government portal route.
- Added responsive glass-style account action treatments and a reduced-motion-aware transition in `frontend/src/PublicApp.css`.
- Visually verified the public homepage and catalog in the integrated browser. At the available 585 px-wide viewport, the header, account action and five-item bottom navigation rendered. Theme toggle changed its accessible action label between light and dark. Full iPhone/tablet/desktop device-matrix validation was not available, so this is not claimed as complete.
- Public pages rendered in light and dark mode. Contrast was reviewed functionally, but no automated contrast audit or screenshot comparison was run.

## Phase 2 — Admin UI and connected QA data

### Admin pages visited

Admin login/dashboard, Products, Add product, Categories, Manufacturers, Importers, Registered customers, Government users, Roles & permissions, Locations, Product batches, Serial numbers, QR management, Product approval, Price control, Price reports, Scans & registrations, Alerts, Customer reports, Settings, Help, and Mobile Preview / QR Testing.

### QA records created through the UI

- Category: `QA_TEST_GRAINS_20261123`
- Manufacturer: `QA_TEST_MILLING_CO_20261123` (Somalia)
- Importer: `QA_TEST_IMPORTER_CO_20261123` (Somalia)
- Product: `QA_TEST_RICE_20261123` (`HP-PRD-000016`), linked to the QA category, manufacturer and importer. Product creation and approval state were confirmed in the UI.
- Workflow: product was submitted for review, then approved using the UI confirmation. The approval screen showed `APPROVED` and QR status `Active`.
- Batch: `QA_TEST_LOT_20261123`, quantity 1, linked to the QA product; MFG `2025-11-23`, EXP `2027-11-23`, quality `PASSED`, inspection `PASSED`. The batch table confirmed the stored dates and one package serial.

The product image requirement was satisfied with an existing local test image labelled as local test data. The QA product is explicitly described as not for sale/public consumption.

### Admin results and boundaries

- The dashboard loaded after authorized admin login. Existing counts and records were left intact.
- Category/manufacturer/importer/product/batch creation and product review/approval were exercised and confirmed by UI rows/status, not inferred from toast text alone.
- Batch creation before product approval was blocked by the UI because no active product existed; after approval, the same QA batch workflow succeeded. This is expected workflow gating, not a defect.
- Serial and QR management displayed large tables (at least 200 serial rows and 216 QR rows in the rendered page). Search/pagination/sorting and every row action were not exhaustively exercised; verify whether pagination is available for these large lists.
- Price control forms and reports, customer reports, location management, and the remaining admin modules were visited, but full create/update/delete/approval/price-history coverage was not completed for every module. No price record, recall, alert, government user, or customer record was added as admin QA data.
- Alerts page states that detailed alert review is not available there; dashboard only exposes open-alert counts. Settings exposes theme preference only. Help resources were unavailable.
- Locations page reports two regions and explains country/activation limitations; no schema changes were attempted.

## Phase 3 — Public customer UI

- Homepage and public product catalog loaded. The approved QA product and connected category/manufacturer appeared in the public catalog.
- Searched the catalog for `QA_TEST_RICE_20261123`; the result narrowed to the QA product.
- Registered a QA-only customer (`qa_test_customer_20261123@example.test`) through the form, accepted the displayed Terms and Privacy checkboxes, and confirmed the customer dashboard rendered with the entered QA email/phone.
- Submitted a clearly labelled QA-only general product-quality report. The dashboard confirmed submission and displayed the report with status `OPEN`.
- Independently signed in with that QA customer account and used Sign out. The UI returned to the home page and switched the top header back to Login. A browser event logged the logout POST as aborted during navigation; local UI sign-out completed. Recheck server-side session invalidation if this event recurs.
- Customer dashboard showed no saved products or scan history. It explicitly says personal notifications are unavailable because no notification records exist.
- Customer-facing copy says social sign-in is unavailable until provider credentials and verified backend callbacks are configured.
- Public `/admin` navigation is linked as “Government portal”; actual unauthenticated privileged API access was covered by the existing backend security tests, not by a full adversarial endpoint-by-endpoint browser audit in this run.

## Phase 4 — QR, product details and dates

- Opened the public verification page and activated its Start camera control. The UI switched to Stop camera and displayed the live scanner preview. No physical QR was presented; a successful camera decode is therefore **not verified**.
- Submitted `QA_TEST_INVALID_TOKEN_20261123` through the public manual verification form. The backend/UI returned “QR code not recognized,” with a scan reference and check time.
- The QA batch data was confirmed in Admin with manufacturing and expiry dates. The invalid-token result correctly did not invent product/batch dates.
- Product verification response currently does not expose the batch manufacturing date, although the batch record contains it. As a result, a successful public verification cannot yet be confirmed to show MFG using the existing response shape. The existing scanner displays only fields supported by the response and uses “Not Available” when dates are absent; no date was fabricated.
- The batch expiry in the QA record is 23 November 2027, later than the test date (23 November 2026). A valid package token was not available in this UI session to confirm the rendered remaining-time calculation against that specific QA batch.
- Expired, recalled, suspended, unapproved, invalid, and unknown-product tokens were not all independently exercised through the public UI. Backend automated tests include verification/security coverage, but they do not replace those missing real-world UI scenarios.

## Phase 5 — Automated checks and retest

- Frontend `npm run lint`: passed with no lint output.
- Frontend `npm run build`: passed; Vite produced the production bundle.
- Backend `python -m pytest tests -q`: **66 passed, 2 skipped**, one Starlette/httpx deprecation warning, 122.97 seconds.
- Retested the public homepage after a transient browser `ERR_NETWORK_IO_SUSPENDED`; the app loaded successfully on reload. The transient was not reproduced as an application runtime failure.
- Final verification in this run did not repeat every admin workflow or every QR scenario after changes. Do not interpret the suite result as a full UI end-to-end pass.

## Bugs, limitations and follow-up

### Fixed in this work

- Removed the public hamburger/top route-link list as requested, while preserving the bottom navigation and routes; replaced it with a clear Login/account action. Browser confirmation showed the expected signed-out/signed-in header states.
- No application runtime or build errors remained in the final frontend lint/build checks.

### Remaining issues / constraints

1. Public verification response lacks MFG/manufacturing date even though batch records have it. The API/schema must expose the existing field before the public screen can show it accurately; schema changes were prohibited by the task, so it was not changed.
2. Expiry-date behavior for a valid QR and expired product needs a UI-level retest with known active tokens and actual stored expiry dates.
3. Camera control started in browser, but camera decode was not tested against a physical/displayed QR. Permissions, device selection, and scan result remain unverified.
4. Detailed admin alert review and customer notifications are not supported by the current screens/data as reported by the app itself.
5. Admin CRUD/actions, including pricing, recalls, suspensions, security alerts, serial regeneration/revocation, filters, sorting, pagination, and reports, were not all run end-to-end. No unsupported functionality should be assumed.
6. Browser emitted an expired remembered-session notice and 401 event during public navigation. This was associated with a prior expired session and did not prevent public browsing; investigate if it appears for fresh signed-out customers.
7. Device-matrix checks at phone/tablet/desktop widths and independent light/dark contrast measurements remain outstanding.

## Files changed

- `frontend/src/PublicApp.jsx` — public top-navigation behavior.
- `frontend/src/PublicApp.css` — public top-navigation appearance and transitions.
- `frontend/src/ProductScanner.jsx` and `frontend/src/ProductScanner.css` — verification result/date presentation present in the working tree and exercised for invalid QR; valid-token MFG remains API-limited.
- `HUBIYE_PRO_FULL_SYSTEM_QA_REPORT.md` — this report.

## Readiness assessment

**Conditional staging readiness only.** Core public registration/login/report submission, catalog search, admin product approval and QA batch creation worked in the observed UI flows. The backend test suite and frontend build pass. Production approval should wait for valid/expired QR UI coverage, API support for MFG in verification output, a camera decode on a real QR/device, complete admin transaction coverage, and a responsive/accessibility pass across the target device matrix.
