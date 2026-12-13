# Product Reading Audit

Audit date: 2026-11-19

## Scope and database protection

Inspected the existing SQLAlchemy catalog/activity models, admin product API, public catalog API, response schemas, and product detail components. No database tables, columns, foreign keys, relationships, records, credentials, or migrations were changed. New fields are API response fields only.

The database uses `products.publication_status`, exposed in the ORM as `Product.approval_status`. Existing relations cover product category, manufacturer, optional importer, batches, batch serials, one product QR record, approval history, and product prices. Quality inspections use their existing `product_id` and optional `batch_id` foreign keys; no new ORM relationship was introduced.

## Read paths and findings

| Read path | Actual behavior and result |
|---|---|
| `GET /api/v1/admin/products` | Government-protected listing eager-loads category, manufacturer, importer, QR, batches, and serials. Related product API tests pass. |
| `GET /api/v1/admin/products/{product_id}` | Returns product identity, category, manufacturer, importer, image availability, QR state, batches/serials, approval history, dates, and description. Added existing product price history and quality inspections to the detail response. |
| `GET /api/v1/public/products` | Returns only active `APPROVED` products; includes official published prices, importer when present, and whether an active product QR credential exists. |
| `GET /api/v1/public/products/{product_id}` | Returns active approved, suspended, or recalled products. Status is explicit; only approved records include current prices and passed batches. Suspended/recalled records receive warning data instead. Draft, pending, rejected, and inactive records remain unavailable (404). |
| `GET /api/v1/public/recalls` | Returns only active recall records with a non-null announcing administrator and a recalled product status. Detail responses now expose the matching public reasons only. |
| `GET /api/v1/public/products/{product_id}/image` | Serves active approved, suspended, or recalled product images; unpublished/inactive images remain unavailable. |

Admin detail uses read-only queries equivalent to:

```text
select ProductPrice
where ProductPrice.product_id == product.id
order by effective_from desc, created_at desc

select QualityInspection, ProductBatch.batch_code
outer join ProductBatch on ProductBatch.id == QualityInspection.batch_id
where QualityInspection.product_id == product.id
order by inspected_at desc
```

No SQL query failed in the isolated API suite. Optional importer, QR, batch, price, and inspection relationships serialize without fabricated records; absent optional relationships produce null/false or empty arrays.

## Verification evidence

| Check | Result |
|---|---|
| Product, public-catalog, relationship, and QR API tests | **PASSED** — 35 passed; one existing Starlette/httpx deprecation warning |
| Admin product read authorization | **PASSED** in tests — anonymous requests return 401 and customer requests return 403 |
| Public approved-only listing/detail and hidden draft behavior | **PASSED** in tests |
| Relationship serialization, including price and inspection details | **PASSED** in tests |
| Database schema preservation | **PASSED** — no migration or database-object edits |
| Live authenticated admin read | **NOT TESTED** — no government admin credentials were supplied |
| Live API after source changes | **PARTIAL** — port 8000 returned HTTP 200 for a public detail request but omitted the newly added response fields; the running service is serving an older response shape |

## Overall

**PARTIAL.** Updated-code behavior passes isolated tests, but authenticated live admin verification and a live backend refresh/recheck remain outstanding.
