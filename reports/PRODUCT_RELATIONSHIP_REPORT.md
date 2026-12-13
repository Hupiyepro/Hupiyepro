# Product Relationship Report

## Verified structure

The live database and ORM metadata agree on the product-related FK targets:

| Relationship | Cardinality / rule | Evidence |
|---|---|---|
| Product → category | Required many-products-to-one-category; delete restricted | `products.category_id → product_categories.id` |
| Product → manufacturer | Required many-products-to-one-manufacturer; delete restricted | `products.manufacturer_id → manufacturers.id` |
| Product → importer | Optional many-products-to-one-importer; delete restricted | `products.importer_id → importers.id` |
| Product → batches | One-to-many; batch delete restricted by product reference | `product_batches.product_id → products.id` |
| Batch → serials | One-to-many; batch delete restricted | `product_serials.batch_id → product_batches.id` |
| Product ↔ city | Many-to-many association | `product_cities.product_id/city_id` |
| Product → QR | One-to-one by unique product ID; QR row cascades with product | `product_qr_codes.product_id → products.id` |
| Product → approval history | One-to-many, product deletion restricted | `product_approval_history.product_id → products.id` |
| Product → prices | One-to-many, product deletion restricted | `product_prices.product_id → products.id` |
| Product → quality inspections | One-to-many; inspection also has optional batch FK | `quality_inspections.product_id/batch_id` |
| Product → recalls | One-to-many; product deletion restricted | `product_recalls.product_id → products.id` |
| Scan → product/batch/serial | Separate nullable FKs; delete sets reference null | `product_scans` FK set |

## Read and serialization behavior

The admin detail response composes typed category/manufacturer/importer references, batches and serials, QR state, approval history, price rows, and inspection rows. The public detail response exposes only public-safe product information, public batches, official prices, QR availability, and recall notices. Some activity relationships are loaded through explicit joins rather than direct ORM navigation properties; their FK targets are nevertheless verified.

The physical database field `products.publication_status` is mapped as `Product.approval_status`. Country of origin is stored as a string. There is no separate countries table.

## Integrity and tests

- Live FK orphan count: **0 across 50 FKs**.
- Semantic product/batch inspection mismatch count: **0**.
- Scan product/batch mismatch count: **0**.
- Scan product/serial product mismatch count: **0**.
- Scan serial/batch mismatch count: **0**.
- Active QR associated with a non-approved or inactive product: **0**.
- Focused product, customer, relationship, and QR tests: **35 passed** (historical focused run); the full current backend suite is reported in the final audit.

## Remaining verification

**PARTIAL:** an authenticated live Admin product detail could not be compared to the same live public detail. The current public service response was HTTP 200 but omitted importer, QR-availability, public-status, and recall-notice fields present in source response models. Restart/reload and authenticated recheck are required. No database or schema change is indicated by the available relationship evidence.
