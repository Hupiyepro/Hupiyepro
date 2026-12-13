# Product Data Consistency Report

Audit date: 2026-11-19

## Cross-surface consistency

| Surface / workflow | Evidence | Result |
|---|---|---|
| Admin product list and details | Existing admin product tests plus `GET /api/v1/admin/products/{product_id}` serialization test | **PASSED** in isolated tests |
| Admin product details and batches/serials/QR/approval | Existing eager-load and product/QR/approval tests; ORM relationship tests | **PASSED** in isolated tests |
| Admin product details and price/inspection tables | New isolated test creates a product price and batch inspection, then reads them through admin detail | **PASSED** |
| Public list and detail | Public listing/detail tests verify approved status, price, batch filtering, importer and QR credential availability | **PASSED** in isolated tests |
| Public suspended/recalled information | Recall test verifies explicit state, public recall reason, and suppression of prices/batches | **PASSED** in isolated tests |
| QR verification and invalid/revoked credential handling | Existing `tests/test_verification_api.py` and QR tests included in focused run | **PASSED** |
| Product image retrieval and access | Isolated test covers 401 anonymous admin image request, 200 admin image retrieval, 404 unpublished public image, and 200 approved public image | **PASSED** |
| Live admin/public parity for one authenticated product | No valid admin session available; public server response did not reflect the updated schemas | **PARTIAL** |

## Live API discrepancy

Exact request:

```text
GET http://127.0.0.1:8000/api/v1/public/products/0298d766-aae5-40a6-baeb-29745b813184
```

Observed result: HTTP 200 for `HP-PRD-000006`, with an image URL, but the live response did not expose the importer, QR-availability, public-status, or recall-notice fields present in the updated response schema. The browser's final rendered fallback for these missing fields was not revalidated, so no UI fallback behavior is claimed. The discrepancy is consistent with a stale running backend, but a restart/reload and repeat request are still required to establish that.

The related public image request previously returned HTTP 200 with `image/png`, and the browser observed all 8 catalogue images loaded. The admin image endpoint was verified in isolated tests only.

## Commands and outcomes

| Command/check | Outcome |
|---|---|
| `.\.venv\Scripts\python.exe -m pytest -q tests/test_products_api.py tests/test_customer_api.py tests/test_relationships.py tests/test_verification_api.py` | **PASSED** — 35 passed; 1 existing Starlette/httpx deprecation warning |
| `.\.venv\Scripts\python.exe -m ruff check app\api\v1\products.py app\api\v1\customers.py app\schemas.py tests\test_products_api.py tests\test_customer_api.py` | **PASSED** |
| `npm.cmd run lint` | **PASSED** |
| `npm.cmd run build` | **PASSED** |
| Live admin CRUD against existing records | **NOT TESTED** — no admin credentials; tests used isolated fixtures |
| Live authenticated detail UI and true 390px mobile viewport | **PARTIAL** — expired customer session/browser viewport emulation limited the probe |

## Recommended follow-up

1. Restart/reload the backend service serving port 8000 so it imports the updated response schemas and route logic.
2. Recheck the public detail endpoint for `public_status`, importer, `qr_verification_available`, and `recall_notices`.
3. Use an authorized government account to verify the admin product detail modal shows prices and inspections; no credentials were changed or exposed during this audit.
4. Repeat the product detail responsive check at a true 390 CSS-pixel viewport.

No production records, credentials, or database objects were modified.

## Overall

**PARTIAL.** Updated-code API behavior, relationship reads, visibility rules, image permissions, lint, and build are verified. Live service synchronization and authenticated admin UI remain outstanding.
