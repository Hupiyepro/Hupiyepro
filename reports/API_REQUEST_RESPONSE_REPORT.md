# API Request/Response Report

## Endpoint discovery

The live application OpenAPI document exposed **80 paths / 92 operations**. The route inventory includes admin product/category/manufacturer/importer CRUD-like operations, batch and serial/QR workflows, customer authentication/profile/report operations, public catalogue/detail/image endpoints, and QR verification. Operations were not invented or added for this audit.

## Tested request/response evidence

| Request or route family | Test evidence | Status |
|---|---|---|
| `GET /api/v1/admin/products/{product_id}` | Isolated product detail API test validates typed product fields and related batches, approvals, prices, and inspections | **PASSED** in tests |
| Admin product create/update/archive/image/approval and batch/QR operations | Focused `test_products_api.py` coverage, including validation and access checks | **PASSED** for covered cases |
| `GET /api/v1/public/products` and `GET /api/v1/public/products/{product_id}` | Focused customer API tests check publication visibility, related data, importer, price, recall/suspension behavior | **PASSED** in tests |
| Public image retrieval and admin image authorization | Isolated tests cover published/unpublished public image and anonymous/admin access behavior | **PASSED** in tests |
| `POST /api/v1/public/verify` | QR verification API tests cover valid and invalid/revoked credential flows | **PASSED** for covered cases |
| `GET /api/v1/customer/scans` | Customer scan-history response schema and focused verification/customer tests | **PARTIAL** |
| Anonymous admin profile/dashboard/products requests | Live probes returned HTTP 401 | **PASSED** for these unauthorized requests |
| Live public product detail | HTTP 200, but omitted recently added importer/QR-availability/public-status/recall-notice fields | **FAILED** for source/runtime parity |
| Every one of the 92 OpenAPI operations | No request/response execution evidence for each operation | **NOT TESTED** |

## Request and response shape

The response schemas in `backend/app/schemas.py` define UUID, date, datetime, Decimal, nullable, enum/literal, and pagination types. Product list/detail and public catalog response arrays are typed rather than unstructured JSON. Request models apply explicit string bounds, regexes, numeric bounds, date ordering, required identifiers, and extra-field rejection on applicable write models.

## Error behavior and sensitive output

The focused tests verify selected 401/404/validation and QR errors. The full matrix requested for invalid UUIDs, bad foreign keys, duplicates, database failure, malformed types, and unexpected exceptions was not run against every route. No credentials or token values are included in these reports. A live privileged admin session was not used.

## Results

**PARTIAL overall.** Route discovery and covered API tests pass, but there is a confirmed live/source response mismatch and no exhaustive operation-by-operation run. Do not interpret the 59 passing backend tests as proof that all 92 operations are correct.
