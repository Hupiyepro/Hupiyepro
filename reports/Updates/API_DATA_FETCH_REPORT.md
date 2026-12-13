# API Data Fetch Report

## Status: PARTIAL

### Customer Reports

`GET /api/v1/admin/customer-reports`

Supported query parameters: `page` (minimum 1), `page_size` (1–100), `search` (maximum 180 characters), `status`, and `report_type`. The response is paginated and latest-first. Search covers report type/description, product name, username, customer display name, and phone. Product/reporter/profile joins are optional outer joins.

Test evidence includes anonymous and customer authorization failures, authorized admin success, both first and second pages, latest ordering, search, status/type filtering, null optional relationships, and invalid page-size rejection.

### Price Control

| Endpoint | Verified behavior |
|---|---|
| `GET /api/v1/admin/price-products` | Latest-first eligible products with product and category labels. |
| `GET /api/v1/admin/prices` | Product/category joins, search, category/status/type filters, page metadata, and latest-first ordering. |
| `POST /api/v1/admin/prices` | Existing create workflow and price validation exercised. |
| `PATCH /api/v1/admin/prices/{price_id}` | Active/inactive updates exercised. |
| `GET /api/v1/admin/price-reports` | Search and report retrieval exercised by existing tests. |
| `PATCH /api/v1/admin/price-reports/{report_id}` | Investigation update/history workflow exercised by existing tests. |
| `GET /api/v1/admin/price-reports/{report_id}/history` | History retrieval covered by the existing workflow test. |
| `GET /api/v1/admin/officers` | Latest-first officer options covered by the selection tests. |
| `GET /api/v1/admin/products/categories` | Latest-first category records covered by reference-list tests. |

### UI integration

`App.jsx` routes Customer Reports to the new component. Customer Reports calls the admin report endpoint with its current filter/page state. Price Monitoring calls the price, price-report, product-option, category, officer, and analytics endpoints. Frontend lint and production build passed.

### Not verified

- No browser-based request/response inspection or live server run was performed.
- Frontend loading, empty, failure, and retry interactions were not exercised in a browser.
- Live PostgreSQL/API behavior is blocked in this run by missing `ALLOYDB_POSTGRES_DATABASE`; test evidence is from isolated fixtures.

