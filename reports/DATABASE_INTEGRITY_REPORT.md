# Database Integrity Report

## Results

| Check | Result | Evidence |
|---|---|---|
| Live table and column names vs ORM | **PASSED** | 28 application tables and 217 application columns match; the live-only `alembic_version` table accounts for the additional table/column |
| Foreign-key definitions | **PASSED** | 50 FK targets and delete actions fingerprint-match ORM metadata; all live constraints are validated |
| FK orphan scan | **PASSED** | Zero orphan references across all 50 FK relationships |
| Cross-field product/batch/serial consistency | **PASSED** | Zero mismatches in the checks below |
| Active QR eligibility | **PASSED** | Zero active product/serial QR rows attached to a non-approved or inactive product |
| City/region pairing in price reports | **PASSED** | Zero reports whose city belongs to a different supplied region |
| Current active maximum price ambiguity | **PASSED** | Zero products with multiple currently effective active `MAXIMUM_RETAIL` rows |
| Migration revision | **PASSED** | Live Alembic revision is `0006_hubiye_pro`, matching the observed migration head |
| PostgreSQL integration test suite | **PARTIAL** | Two isolated PostgreSQL tests were skipped because `HUBIYE_TEST_DATABASE_URL` was not set |

## Semantic checks

Read-only checks returned `0` for each of the following:

1. `quality_inspections.product_id` vs the product referenced by `batch_id`.
2. `product_scans.product_id` vs the product referenced by `batch_id`.
3. `product_scans.product_id` vs the product referenced by `product_serial_id`.
4. `product_scans.batch_id` vs the serial's batch.
5. `customer_price_reports.city_id` vs the supplied `region_id`.
6. Active product QR attached to a non-`APPROVED` or inactive product.
7. Active serial QR attached to a non-`APPROVED` or inactive product.
8. Multiple currently effective active maximum-retail prices for one product.

These are point-in-time database observations. They do not prove that all write paths preserve the same invariants under concurrent requests.

## Constraint and index inventory

The live schema reported 29 primary keys, 17 unique constraints, 29 check constraints, and 88 indexes. Index usage statistics included 42 indexes with no recorded scans at the time queried. That metric is cumulative/reset-sensitive and is not sufficient reason to remove an index; no index or constraint was changed.

## Protection and limits

- All queries were read-only. No fixture or production business row was inserted, updated, or deleted.
- The direct live database metadata check is distinct from the test suite's two skipped PostgreSQL integration tests.
- No migration was executed and no schema object was altered.
- Cross-field checks were limited to the explicit combinations above; no claim is made that every business-level invariant has been exhaustively checked.

**Overall: PASSED for structural/FK integrity; PARTIAL for complete business-integrity coverage.**
