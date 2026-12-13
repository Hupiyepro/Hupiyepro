# Full Database Relationship Map

## Scope and method

This map was checked against the live PostgreSQL `public` schema using read-only metadata and integrity queries, then compared with SQLAlchemy metadata. No schema or business data was changed.

**Result: PASSED for structural comparison.** The application schema contains 28 ORM tables and 217 application columns; the live schema has those same table/column names plus the `alembic_version` table and its version column. The live and ORM foreign-key fingerprints (target columns and delete actions) match. All 50 live foreign keys are validated.

## Inventory

| Object | Live count | Notes |
|---|---:|---|
| Application tables | 28 | Matches SQLAlchemy metadata |
| `alembic_version` | 1 | Not an application model |
| Application columns | 217 | Names match ORM metadata |
| Total columns including migration table | 218 | |
| Foreign keys | 50 | All validated |
| Primary keys | 29 | Includes migration table |
| Unique constraints | 17 | Includes the application uniqueness rules |
| Check constraints | 29 | |
| Indexes | 88 | Includes PK/unique backing indexes |
| SQLAlchemy relationships | 37 | Some API joins are explicit rather than navigational ORM relationships |

## Verified foreign keys

The `Optional` column reflects whether the live child FK column is nullable. Delete behavior is copied from PostgreSQL metadata.

| Child table.column | References | Optional | On delete |
|---|---|:---:|---|
| `audit_logs.actor_user_id` | `users.id` | Yes | SET NULL |
| `auth_sessions.user_id` | `users.id` | No | CASCADE |
| `cities.region_id` | `regions.id` | No | RESTRICT |
| `customer_price_report_history.actor_user_id` | `users.id` | Yes | SET NULL |
| `customer_price_report_history.assigned_to_user_id` | `users.id` | Yes | SET NULL |
| `customer_price_report_history.report_id` | `customer_price_reports.id` | No | CASCADE |
| `customer_price_reports.assigned_to_user_id` | `users.id` | Yes | SET NULL |
| `customer_price_reports.city_id` | `cities.id` | Yes | SET NULL |
| `customer_price_reports.product_id` | `products.id` | No | RESTRICT |
| `customer_price_reports.region_id` | `regions.id` | Yes | SET NULL |
| `customer_price_reports.reporter_user_id` | `users.id` | Yes | SET NULL |
| `customer_profiles.city_id` | `cities.id` | Yes | SET NULL |
| `customer_profiles.user_id` | `users.id` | No | CASCADE |
| `customer_reports.product_id` | `products.id` | Yes | SET NULL |
| `customer_reports.reporter_user_id` | `users.id` | Yes | SET NULL |
| `customer_saved_products.product_id` | `products.id` | No | RESTRICT |
| `customer_saved_products.user_id` | `users.id` | No | CASCADE |
| `product_approval_history.actor_user_id` | `users.id` | Yes | SET NULL |
| `product_approval_history.product_id` | `products.id` | No | RESTRICT |
| `product_batches.product_id` | `products.id` | No | RESTRICT |
| `product_categories.parent_id` | `product_categories.id` | Yes | RESTRICT |
| `product_cities.city_id` | `cities.id` | No | RESTRICT |
| `product_cities.product_id` | `products.id` | No | CASCADE |
| `product_prices.product_id` | `products.id` | No | RESTRICT |
| `product_prices.set_by_user_id` | `users.id` | Yes | SET NULL |
| `product_prices.updated_by_user_id` | `users.id` | Yes | SET NULL |
| `product_qr_codes.product_id` | `products.id` | No | CASCADE |
| `product_qr_codes.qr_revoked_by_user_id` | `users.id` | Yes | SET NULL |
| `product_recalls.announced_by_user_id` | `users.id` | Yes | SET NULL |
| `product_recalls.product_id` | `products.id` | No | RESTRICT |
| `product_scans.batch_id` | `product_batches.id` | Yes | SET NULL |
| `product_scans.city_id` | `cities.id` | Yes | SET NULL |
| `product_scans.product_id` | `products.id` | Yes | SET NULL |
| `product_scans.product_serial_id` | `product_serials.id` | Yes | SET NULL |
| `product_scans.scanned_by_user_id` | `users.id` | Yes | SET NULL |
| `product_serials.batch_id` | `product_batches.id` | No | RESTRICT |
| `product_serials.qr_revoked_by_user_id` | `users.id` | Yes | SET NULL |
| `products.category_id` | `product_categories.id` | No | RESTRICT |
| `products.created_by_user_id` | `users.id` | No | RESTRICT |
| `products.importer_id` | `importers.id` | Yes | RESTRICT |
| `products.manufacturer_id` | `manufacturers.id` | No | RESTRICT |
| `quality_inspections.batch_id` | `product_batches.id` | Yes | SET NULL |
| `quality_inspections.inspector_user_id` | `users.id` | Yes | SET NULL |
| `quality_inspections.product_id` | `products.id` | No | RESTRICT |
| `refresh_tokens.session_id` | `auth_sessions.id` | No | CASCADE |
| `security_alerts.batch_id` | `product_batches.id` | Yes | SET NULL |
| `security_alerts.created_by_user_id` | `users.id` | Yes | SET NULL |
| `security_alerts.product_id` | `products.id` | Yes | SET NULL |
| `user_roles.role_id` | `roles.id` | No | CASCADE |
| `user_roles.user_id` | `users.id` | No | CASCADE |

## Relationship and model notes

- Product → category and manufacturer are required; importer is optional. Product → batches, prices, approvals, recalls, and inspections are one-to-many. Product → product QR is constrained to one QR row per product by the live unique rule. Product ↔ city is many-to-many through `product_cities`.
- Batch → serials is one-to-many. Serial numbers reference their batch; product association is derived through that batch.
- User ↔ roles is many-to-many through `user_roles`. Customer profile → user is one-to-one by the user uniqueness rule. Refresh tokens belong to an authentication session.
- Scan rows keep separate nullable product, batch, serial, city, and user references. Their cross-reference consistency is not enforced by a composite FK; see the semantic checks in [DATABASE_INTEGRITY_REPORT.md](./DATABASE_INTEGRITY_REPORT.md).
- Quality inspection stores both product and optional batch references. Their agreement is likewise a semantic invariant rather than a composite FK.
- Scan/inspection/history serialization uses explicit query joins in some paths; the database FK is authoritative even when no direct ORM navigation property exists.
- There is no normalized countries table; country of origin and organization country are string fields. There is no permissions or notifications table. The role table supports `ADMIN_GOVERNMENT` and `CUSTOMER`; permissions are represented by application-level definitions.
- The physical `products.publication_status` column is mapped to SQLAlchemy attribute `Product.approval_status`.

## Limits

This is a live metadata and referential-integrity review, not a proof of every business invariant, permission decision, or query plan. No DDL, migration, or data mutation was run.
