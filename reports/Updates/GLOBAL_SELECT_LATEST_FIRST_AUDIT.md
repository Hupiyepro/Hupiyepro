# Global Select Latest-First Audit

## Status: PARTIAL

The admin source scan found native `<select>` controls in Product Management, User Management, Location Management, Scan Review, Customer Reports, and Price Monitoring. Database-backed option endpoints were aligned to creation-time descending order where the existing schema provides a timestamp. Static status/type filters do not represent database records and retain their defined choices.

### Backend ordering and relationship scope

| Selection/list data | Ordering or limitation | Verification |
|---|---|---|
| Product categories, manufacturers, importers | `created_at DESC`, stable ID tie-breaker; categories exclude inactive rows by default. | Categories/manufacturer/importer endpoint test passed. |
| Products and Price Control product options | Product registration `created_at DESC`, stable ID tie-breaker. | Product and price-option tests passed. |
| Regions and cities | Regions and each region's cities are sorted newest-first; cities remain nested under their actual region. | Location endpoint test passed, including region scoping. |
| Customers and government officers | Customer-profile or user creation timestamp descending. Customer contact data remains government-protected. | Customer/officer endpoint test passed. |
| Batches and serial numbers | Creation timestamp descending; existing batch/product relationships are preserved. | Batch and serial API test passed. |
| Price records and customer price reports | Record creation timestamp descending with stable ID tie-breakers. | Price/report API tests passed. |
| QR records | Query ordering uses QR creation time descending. | Source inspected; no dedicated ordering test was run. |
| Countries | No normalized country table/list endpoint exists; product country of origin is currently text. | BLOCKED by existing schema. |
| Role and status choices | Role/status options shown by the inspected controls are fixed role/status values, not timestamp-backed selection records. | No timestamp sort applies. |

The Price Control category filter now reads the existing categories API instead of deriving category order from product order. Product form selections retain an inactive selected value while excluding other inactive category/manufacturer/importer choices.

### Limitations

- No shared custom searchable combobox exists. The portal uses native selects, which retain native keyboard/type-to-select behavior; a consistent custom search, asynchronous per-control loading, and per-control error UX was not implemented across every select.
- Static status/type filters are not sorted by creation time.
- QR ordering, every select's keyboard behavior, and mobile interaction were not exercised in a browser.
- Serial-number and country selection controls are not backed by a normalized country/serial selection workflow in the existing UI/schema.

### Test command

`backend\.venv\Scripts\python.exe -m pytest tests\test_admin_latest_first_selects_api.py tests\test_price_monitoring.py`

Result: **8 passed** across the two focused files.

