# HUBIYE PRO QA — Database Relationship Audit

Audit date: 2026-11-17  
Scope: PostgreSQL foreign keys, ORM mappings, relationship loading, and test-database enforcement.

## Findings

| Check | Expected | Actual | Status |
|---|---|---|---|
| Foreign-key inventory | Existing relationships readable | 50 database foreign keys inspected | PASSED |
| ORM/schema compatibility | No unexplained column or nullability mismatch | ORM tables and columns matched; the expected database-only `alembic_version` table is present | PASSED |
| Referential integrity | No orphan rows | 0 orphan references across all 50 foreign keys | PASSED |
| Test SQLite FK enforcement | Invalid FK rejected | Test engine now enables `PRAGMA foreign_keys=ON`; invalid product parent references fail flush | PASSED |
| ORM relation joins | Core catalog and identity joins load | Focused relationship test passed for products, categories, manufacturers, importers, batches, serials, QR, prices, approvals, scans, profiles, sessions, and audit records | PASSED |

The focused relationship test is [test_relationships.py](../../backend/tests/test_relationships.py). Its database is an in-memory SQLite fixture and does not modify PostgreSQL.

## Relationship coverage and mapping limitations

- ORM navigation relationships cover the main catalog chain (`Product` → category/manufacturer/importer, batches, serials, prices, QR, approval history, and available cities), plus user roles, customer profiles, authentication sessions, refresh tokens, and audit actors.
- Some existing foreign keys intentionally have no ORM navigation property, including direct product/user/batch references on scans, product/inspector references on quality inspections, and product/reporter references on customer reports. These were checked using explicit SQL joins in the isolated relationship test.
- `CustomerProfile.city_id` is a foreign key but has no `city` ORM relationship. The test verifies it using a direct `City`/`Region` SQL join; no model relationship was added.
- No country table, lab-results table, notification table, separate product-number column, or separate product-price-history table was found. Price history is represented by multiple `product_prices` rows.

## Changes and safeguards

- The test fixture enables SQLite foreign-key enforcement and disables it only during teardown so the temporary in-memory schema can be dropped cleanly.
- The optional PostgreSQL integration test now binds its engine, session factory, and FastAPI database dependency override to `HUBIYE_TEST_DATABASE_URL`; dashboard assertions use the actual product-count baseline instead of assuming an empty database.
- The integration tests also skip unless the configured database name includes `test`, `qa`, or `integration`, preventing a mistakenly configured development/production target from being used.
- PostgreSQL integration tests were skipped because no dedicated test database URL was configured.
- No production database structure, rows, or migration history were changed.
