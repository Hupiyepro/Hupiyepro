# HUBIYE PRO — Phase 5 Real Customer UAT Report

Date: 2026-12-08
Environment: Local development (`http://127.0.0.1:5173`, API on local port 8000)

## Important execution note

The supplied customer password was not present in the visible conversation context, so the authenticated customer workflow was not attempted with a guessed or bypassed credential. The report therefore records the authenticated phases as **BLOCKED** pending the development password being supplied again. The password was not written to this report, logs, or source files.

During the public-site run, the browser automation became unresponsive while navigating from the verified public flows to the next page. Remaining pages and responsive viewports are marked **NOT TESTED**, rather than inferred from source code.

## Results summary

| Area | Status | Evidence |
|---|---|---|
| Public homepage | PASS | Loaded real public navigation, search, category area, latest products, and recall area. |
| Product catalogue | PASS | Loaded 9 real published products from the local database. |
| Product search | PASS | Searching `QA_TEST` narrowed the catalog to the matching QA product. |
| Product filters | PASS | Category filter `QA_TEST_GRAINS_20261123` narrowed results correctly. |
| Product details | PASS | Opened `QA_TEST_RICE_20261123`; product code, manufacturer, importer, country, QR availability, and official price state were shown. |
| MFG / EXP display | PASS | Detail page showed Manufactured `2025-11-23` and Expiry `2027-11-23`. |
| Latest products | PASS | Loaded the latest-products-by-city page and real products after the loading state. |
| QR scanner UI | PASS | Verification page exposed camera, image upload, manual token, and serial-number modes. Camera permission/real QR scan was not completed. |
| Invalid serial verification | PASS | `INVALID-UAT-SERIAL-999999` returned a clear no-record result without exposing protected data. |
| Valid serial verification | BLOCKED | No public page exposed a usable test serial, and authenticated access was blocked by the missing password. |
| Customer login/dashboard/profile | BLOCKED | Password required; no bypass attempted. |
| Customer complaints/reports | BLOCKED | Requires authenticated customer session; no unnecessary test complaint was submitted. |
| Notifications | NOT TESTED | Authenticated session required. |
| Logout/session invalidation | BLOCKED | Authenticated session required. |
| Admin-route/API authorization | NOT TESTED | Requires completing the authenticated customer session and then checking protected access through the real UI. |
| Desktop/laptop/tablet/mobile responsiveness | NOT TESTED | Browser automation became unresponsive before viewport coverage could be completed. |

## Public verification evidence

The product detail page correctly displayed:

- Product: `QA_TEST_RICE_20261123`
- Product code: `HP-PRD-000016`
- Manufacturer: `QA_TEST_MILLING_CO_20261123`
- Country of origin: `Somalia`
- Batch: `QA_TEST_LOT_20261123`
- Manufacturing date: `2025-11-23`
- Expiry date: `2027-11-23`
- Public status: Government approved
- Internal inspection records were not exposed.

The serial-number error state showed a government-record check result, a checked timestamp, and no product details for the invalid serial.

## Bugs found

No customer-facing functional bug was confirmed during the completed public workflows. The observed `401 Unauthorized` console events corresponded to an expired remembered sign-in notice; the public catalog and product endpoints subsequently loaded successfully.

## Fixes applied

No code changes were applied during this UAT pass. No issue reached the threshold requiring a fix-and-retest cycle before the authentication/tooling blockers stopped the run.

## Acceptance decision

**NOT DEPLOYMENT-READY / BLOCKED.** This is not a product-quality failure conclusion; the acceptance run is incomplete because authenticated customer testing, authorization testing, complaint workflow testing, real QR scanning, and responsive viewport testing remain outstanding.

