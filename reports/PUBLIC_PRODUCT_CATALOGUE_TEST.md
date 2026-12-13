# Public Product Catalogue Test

Audit date: 2026-11-19

## Visibility and response rules

| Product state | Public list | Public detail | User-facing status |
|---|---|---|---|
| Active `APPROVED` | Included | HTTP 200 | Government-approved badge |
| Active `SUSPENDED` | Excluded | HTTP 200 | Explicit suspended / not currently approved warning |
| Active `RECALLED` | Excluded | HTTP 200 | Prominent recall warning and announced public notices |
| `DRAFT`, `PENDING_REVIEW`, `REJECTED` | Excluded | HTTP 404 | No approval claim or unpublished data |
| Inactive product | Excluded | HTTP 404 | No public record |

The list remains limited to active approved products. Suspended/recalled products are reachable only by their known product detail URL to communicate the safety state; they are not returned as approved catalogue entries. Detail prices and eligible batches are suppressed for those states. Recall reasons are returned only when the recall is `ACTIVE` and has an announcing government user, matching the existing public recall feed.

Approved details return only batches with both quality and inspection states `PASSED`. Internal inspection notes, customer details, QR token hashes, and private image paths are excluded from public responses. `qr_verification_available` reports only active credential availability; actual verification still requires the QR verification API.

## API/UI checks

| Endpoint or component | Check | Result |
|---|---|---|
| `GET /api/v1/public/products` | Approved/active filtering, pagination, price, category and product data | **PASSED** in isolated tests |
| `GET /api/v1/public/products/{product_id}` | Approved details, eligible batches, importer, QR availability; draft hidden | **PASSED** in isolated tests |
| `GET /api/v1/public/products/{product_id}` | Suspended/recalled statuses, warning data, and no active prices/batches; draft remains 404 | **PASSED** in isolated tests |
| `GET /api/v1/public/recalls` | Only active, officially announced recalls | **PASSED** in isolated tests |
| `GET /api/v1/public/products/{product_id}/image` | Approved image access and unpublished-image denial | **PASSED** in isolated tests |
| `frontend/src/PublicApp.jsx` | Product detail fields, explicit status warning, and public recall section | **PASSED** — frontend lint/build |
| `frontend/src/publicTranslations.js` | Somali copy for importer, QR state, suspension, and recall warnings; English uses source text | **PASSED** — direct translation-function check |

## Live observations

- Public catalog request: HTTP 200 with 8 products.
- Browser: 8 public product cards rendered; all 8 product images loaded; observed desktop product detail image loaded.
- Public detail request for product code `HP-PRD-000006`: HTTP 200 and image URL present.
- The running API on port 8000 returned an older response shape with importer/QR fields absent (null when queried). New status/recall behavior is verified through isolated tests, not the stale process.
- Browser emitted HTTP 401 for an expired customer-session request; this did not prevent public catalogue rendering.

## Overall

**PARTIAL.** Visibility and warning logic pass against the updated application in isolated tests. Live verification is incomplete until the backend serving port 8000 is refreshed and the public detail response is rechecked.
