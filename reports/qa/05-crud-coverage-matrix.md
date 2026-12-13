# HUBIYE PRO QA — CRUD and API Coverage Matrix

Audit date: 2026-11-17  
Source: live `/openapi.json` inventory (78 operations), route tests, and read-only HTTP checks.

**Status meanings:** PRESENT = route appears in OpenAPI; VERIFIED = behavior was exercised; PARTIAL = route exists but live authenticated mutation was not executed; NOT PRESENT = no matching route found in the current inventory.

| Area | Observed API coverage | Audit result |
|---|---|---|
| Government authentication | Login, refresh, logout; admin profile and dashboard reads | PRESENT; anonymous access to protected reads returned 401; live admin login NOT TESTED |
| Product management | List, create, detail, update, approval, archive, batch creation/update, image upload/download | PRESENT; unit/API coverage exists; live protected mutations PARTIAL |
| QR and serial management | Product QR list/generate/download/revoke; serial list/download/revoke; batch missing-serial generation | PRESENT; database QR state inspected; live protected mutations PARTIAL |
| Categories | List, create, update, archive | PRESENT; live mutations NOT TESTED |
| Manufacturers/importers | List, create, update | PRESENT; live mutations NOT TESTED |
| Pricing and price reports | Government price list/create/status update; price analytics and price reports/history/receipt; customer price-report list/create/receipt | PRESENT; live mutations NOT TESTED |
| Government scans | Admin scan listing | PRESENT; protected live listing NOT TESTED |
| Customer account | Register, OTP request, login, refresh, logout, profile read/update, password change, session listing/revoke-all | PRESENT; successful live account login NOT TESTED |
| Customer activity | Customer reports, saved products, scan history | PRESENT; unit/API tests exist; authenticated live mutations NOT TESTED |
| Public catalog | Filters, locations, product search/detail/image, latest products, recalls, verification | PRESENT; public product search returned 8 results |
| Notifications | Dedicated notification API and notification table | NOT PRESENT in the inspected route/schema inventory |
| Password reset | Dedicated forgot/reset-password API | NOT PRESENT in the inspected route inventory |
| Google/Apple OAuth | Provider callback or OAuth API | NOT PRESENT; provider login is disabled in the current UI |
| Account deletion | Customer account deletion/request API | NOT PRESENT in the inspected route inventory |

## Route details observed

- Product archive and category archive use `POST` archive actions; customer saved-product removal uses `DELETE`.
- Product and batch endpoints are government-protected. Anonymous requests to admin product listing and dashboard were rejected with HTTP 401.
- Product and price reports expose history/receipt read endpoints; no separate product-price-history table exists.
- The API surface count indicates route availability, not that every operation passed an end-to-end test.
- No live write or deletion was performed during this audit.
