# Database Query Validation

## Status: PARTIAL

### Schema and data protection

- No database tables, columns, constraints, foreign keys, or migrations were added, removed, renamed, or altered.
- No production records or government credentials were changed.
- Customer Reports uses `customer_reports` and its existing optional product/reporter foreign keys.
- Price Control uses existing `product_prices` → `products` → `product_categories` relationships.
- Price location filtering/display is unsupported by the existing `product_prices` structure and remains unimplemented.

### Query behavior verified

| Query path | Validation |
|---|---|
| Customer reports count and page rows | Isolated API test verifies filters, nullable joins, latest-first ordering, total count, and page boundaries. |
| Price rows | Isolated API test verifies joins, search/category/status filters, total count, and latest-first pagination. |
| Product/category reference lists | Isolated API tests verify timestamp ordering and category association. |
| Locations | Isolated API test verifies regions and their own cities remain correctly scoped and ordered. |
| Customers, officers, batches, serials | Isolated API tests verify latest-first ordering and existing association boundaries. |

The customer-report count query counts distinct report IDs from the filtered joined query. Listing queries apply their ordering and offset/limit in SQL; frontend array sorting is not relied on for pagination order.

### Live database and performance checks

- A previous read-only inspection recorded zero rows in `customer_reports`, `customer_price_reports`, and `product_prices`; no live records were modified.
- A repeat live query in this run was **BLOCKED** because the AlloyDB tool configuration did not provide `ALLOYDB_POSTGRES_DATABASE`.
- No live `EXPLAIN ANALYZE`, PostgreSQL endpoint request, query timing, or N+1 profiler run was performed.
- Targeted backend tests used isolated test fixtures, not a live production database.

