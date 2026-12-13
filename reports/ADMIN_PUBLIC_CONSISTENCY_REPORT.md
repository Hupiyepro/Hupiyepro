# Admin/Public Consistency Report

## Product data consistency

| Field / behavior | Admin/source evidence | Public/source evidence | Status |
|---|---|---|---|
| Product identity and code | Admin product list/detail schemas and focused API tests | Public list/detail schemas and catalogue tests | **PASSED** in isolated tests |
| Category, manufacturer, importer | Admin detail serializes references; importer is nullable | Public detail exposes names; importer is nullable | **PASSED** in focused tests |
| Approval/public status | Admin approval workflow stores publication status | Public catalogue excludes pending/rejected products and labels suspended/recalled states | **PASSED** in isolated tests |
| Price | Admin detail returns price history | Public detail returns currently effective official prices | **PASSED** in isolated tests |
| Batch/serial/QR | Admin detail includes batches/serials and QR management data | Public detail exposes only public batches and QR availability, not internal QR secrets | **PASSED** in isolated tests |
| Recall/safety | Admin data remains managed by government routes | Public detail returns recall notices and visible suspended/recalled status; prices/batches are suppressed for recalled products in tests | **PASSED** in isolated tests |
| Images | Admin image route is protected; public image access follows publication rules | Approved public product image requests succeeded in tests | **PASSED** in isolated tests |
| Live admin/public parity | No authenticated admin session used | Live detail endpoint omitted new response fields | **PARTIAL / FAILED runtime parity** |

## Live discrepancy

`GET /api/v1/public/products/0298d766-aae5-40a6-baeb-29745b813184` returned HTTP 200 for `HP-PRD-000006`, but did not include `importer`, `qr_verification_available`, `public_status`, or `recall_notices` fields present in the updated source schema. The final UI behavior for missing fields was not rechecked. This is consistent with a stale backend process, but only a reload/restart followed by a repeat request can confirm it.

## Privacy boundary

Public response schemas do not expose admin-only approval history, staff identifiers, reporter phone numbers, or audit details. That boundary is supported by source/schema inspection and isolated tests, not by an authenticated end-to-end production session. Do not publish private uploaded files or government-only details through public endpoints.

## Required follow-up

1. Refresh the API process on the host serving port 8000, then repeat the exact public detail request.
2. Use an authorized government account to fetch the same product from Admin and compare identity, status, related records, price, and image.
3. Recheck the rendered product detail and missing/empty states after the API response is current.

No live product data was altered.
