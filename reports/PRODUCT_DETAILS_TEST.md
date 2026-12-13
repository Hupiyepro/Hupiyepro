# Product Details Test

Audit date: 2026-11-19

## Government Admin product details

`GET /api/v1/admin/products/{product_id}` is protected by the existing government-admin dependency. The detail response includes:

- Product code, serial, name, brand, description, status, active state, origin, image URL/availability, and created/updated dates.
- Category, manufacturer, and optional importer.
- Product QR state, batches, package serials, and approval history.
- Existing price history: type, amount, currency, effective dates, and active/inactive status.
- Existing quality-inspection events: batch code when linked, result, notes, and inspection date.

Inspection notes are exposed only on the government-protected product detail API; they are not added to public response schemas. Missing prices and inspections serialize as empty arrays.

The admin details UI is `frontend/src/ProductManagement.jsx` (`selectedProduct` modal). It now renders separate price-history and quality-inspection sections with empty states. Existing batch, serial, QR, and approval-history sections remain intact.

## Public product details

`GET /api/v1/public/products/{product_id}` includes importer, category, manufacturer, origin, image URL, official prices when the product is approved, eligible batch information, public status, and a boolean indicating whether an active product QR credential is available. The QR field describes credential availability only; it does not claim that a particular scanned unit is authentic.

The public detail UI in `frontend/src/PublicApp.jsx` renders importer and QR availability through the centralized `frontend/src/publicTranslations.js` system. Missing importer/QR fields from an older response are shown as unavailable rather than asserted absent.

Suspended products display a non-approved warning. Recalled products display a prominent warning and only active, officially announced recall reasons. Prices and batches are omitted for suspended/recalled products. The existing “Government approved” badge appears only when the explicit public status is `APPROVED`.

## Image checks

| Check | Result |
|---|---|
| Invalid upload type rejected | **PASSED** — isolated API test expects HTTP 415 |
| Valid PNG upload stored in test media directory | **PASSED** |
| Admin image read requires government authorization | **PASSED** — anonymous read returns 401 |
| Admin image retrieval | **PASSED** — HTTP 200, `image/png` |
| Unpublished public image access | **PASSED** — HTTP 404 |
| Approved public image retrieval | **PASSED** — HTTP 200, `image/png` |
| Public catalogue images in browser | **PASSED** — 8 cards rendered and all 8 images loaded in the observed browser run |
| Private image-path disclosure | **PASSED** in public response assertions — `image_path` is not serialized |

## Limitations

- The live browser session reported an expired customer sign-in and an unrelated 401 for a customer-authenticated request; public product listing/details and images still rendered.
- The running API service on port 8000 returned HTTP 200 but did not include newly added importer/QR/status fields. No live admin modal check was possible without valid admin authentication.
- A 390px mobile viewport request was emulated at a wider effective browser width; a true 390 CSS-pixel layout check is **PARTIAL**.

## Overall

**PARTIAL.** Updated API response/display behavior is covered by isolated tests and the build; the live API process must be refreshed before a complete end-to-end confirmation.
