# Performance Report

## Evidence collected

| Check | Result | Interpretation |
|---|---|---|
| Product list/detail query plan | **PARTIAL** | A representative `EXPLAIN (FORMAT JSON)` showed a sequential scan of `products`, indexed lookups for category/manufacturer, sort, and limit |
| Query execution timing | **NOT TESTED** | Estimated plan only; no `EXPLAIN ANALYZE` or production latency benchmark |
| N+1 relationship behavior | **PARTIAL** | Relevant product detail tests pass and source uses eager loading/explicit related queries; no query-count benchmark across every route |
| Pagination | **PARTIAL** | Typed response pagination (`page`, `page_size`, `total`) and focused list tests exist; large-volume load test not run |
| Duplicate frontend requests | **NOT TESTED** | No browser network trace was collected for every admin/public route |
| Index usage | **PARTIAL** | 88 live indexes observed; 42 had zero recorded scans in the queried statistics window. Counters can be reset and are not grounds for removal |
| Public product endpoint response time | **NOT TESTED** | No target or stable benchmark environment supplied |

## Recommendations

1. Re-run representative query plans against realistic staging data using `EXPLAIN (ANALYZE, BUFFERS)` with a read-only-safe test environment.
2. Record SQL query counts for product list/detail and associated batch/serial/price/inspection serialization to confirm no N+1 regression.
3. Load-test pagination and public product search at expected catalogue size before changing indexes or query strategy.
4. Review zero-scan index statistics only after checking PostgreSQL statistics reset time and production workload history.

No indexes, queries, or schema objects were modified as part of this audit.
