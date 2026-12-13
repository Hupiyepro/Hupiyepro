# HUBIYE PRO QA — Frontend and E2E Report

Audit date: 2026-11-17  
Frontend: `http://localhost:5173`

## Checks

| ID | Preconditions and steps | Expected | Actual | Status |
|---|---|---|---|---|
| FE-01 | GET frontend root | Vite application available | HTTP 200 | RUNNING |
| FE-02 | Inspect public home, catalog, and product detail pages | UI renders live public data | Pages rendered; catalog showed database-backed products | PASSED |
| FE-03 | Inspect customer login/register pages | Forms and customer entry points render | Pages rendered; customer refresh now uses an HttpOnly cookie; no authenticated form submission performed | PARTIAL |
| FE-04 | Inspect admin login page | Government sign-in entry point renders | Page rendered; admin authentication not attempted | PARTIAL |
| FE-05 | Run frontend lint and production build | No lint/build errors | Both passed after the customer cookie-auth changes | PASSED |
| FE-06 | Browser API communication from the login page | Frontend can call the API with credentials enabled | Cross-origin public catalog fetch returned HTTP 200 and 8 products | PASSED |
| FE-07 | Automated browser form, mobile, and camera E2E | End-to-end flows work | No frontend E2E test script or browser-driven form/camera run was available | NOT TESTED |

## Current functional limitations

- Customer registration is disabled because the database has zero configured cities/locations.
- Google and Apple sign-in are visibly disabled; provider credentials and callback configuration are not present.
- No customer login was attempted because no test customer credentials were provided.
- Refresh tokens are no longer persisted or read by the frontend; the live cookie-only refresh endpoint was verified.
- No camera permission or QR-image upload was exercised.
- No notification or account-deletion interface can be validated against a corresponding API/table; neither exists in the inspected backend inventory.

The public product API returned 8 actual products. No mock success response was used in this audit.
