# Field Validation Report

## Scope and evidence

The API contract review used the Pydantic request/response models in `backend/app/schemas.py`, the live database column metadata, focused API tests, and relationship tests. Database/ORM application column names match exactly (217 fields); live FK targets and delete behavior also match. API behavior was not exhaustively exercised for every route.

## Key API field contracts

| Area / model | Important fields and types | Validation and observed handling |
|---|---|---|
| Admin login (`LoginRequest`) | `username: str`, `password: str` | Username 3–64 chars; password 1–256 chars. Tokens are not included in this report. |
| Product create/update | `name`, `brand`, `country_of_origin`, `description: str`; category/manufacturer/importer IDs: UUID | Name/brand lengths constrained; category and manufacturer required at create; importer and description optional. Update permits omitted/nullable fields; explicit API tests cover product create/update paths. |
| Product list/detail | UUID IDs; string codes/statuses; nullable brand/importer/country/image URLs; booleans; integer counts; `datetime` timestamps; nested category/manufacturer references | `ProductDetail` extends the list response and returns batches, approval history, prices, and inspections as typed lists. Missing optional relationships are nullable or empty lists rather than raw ORM objects. |
| Product batch create/update | Batch code string; dates as `date`; quantity integer; status strings; optional serial string list | Quantity is 1–1000; expiry cannot precede manufacture; supplied serial count must equal quantity and be unique within the batch. |
| Serial/QR | UUID IDs; serial/token strings; QR active boolean; revocation timestamp/reason nullable | QR revocation reason is required and constrained to 3–500 chars. QR token request is 1–2048 chars with a UUID request ID. |
| Price create/detail | `amount: Decimal`; currency string; effective dates; status enum | Amount > 0, at most 12 digits and 2 decimals; currency is 3 uppercase letters; end date must follow start date. Public prices are Decimal-valued, with currency and effective dates. |
| Public products | UUID ID; name/code/category/manufacturer strings; `public_status` literal (`APPROVED`, `SUSPENDED`, `RECALLED`); optional importer, country, image, price; QR availability boolean | Public list/detail response models exclude internal approval history, staff IDs, and private audit fields. Lists include `page`, `page_size`, `total`. |
| Verification | Token string and request UUID; result/message strings; timestamp; nullable product/batch/serial | Product and batch are nullable for invalid/unmatched credentials; repeated scan fields default to `false` and `0`. |
| Customer registration | Name, E.164-style phone, email, password/confirmation strings, consent booleans | Requires terms/privacy acceptance and matching password with uppercase/lowercase/number/symbol; password length is 12–128. |
| Customer profile | Nullable city UUID/name/region and phone verification timestamp | Optional values remain nullable. Profile update requires at least one field. |
| Customer price reports | UUID product ID; Decimal amounts; date; currency/status strings/enums; optional region/city/staff/receipt fields | Admin-specific report response includes reporter/assignment fields; public product schemas do not include those government-only values. |

## Database type and mapping checks

- UUID-backed references are represented as `UUID` in API schemas where exposed; invalid UUID parsing is delegated to Pydantic/FastAPI. The live FK scan found no orphan references.
- Date-only business values such as batch expiry and price effective request dates use `date`; event and audit timestamps use `datetime`.
- Monetary API values use `Decimal`, not binary float. Currency is carried as an explicit string.
- Product country-of-origin is a string in the existing schema, not a country FK. No normalized country table exists.
- `products.publication_status` is exposed internally through the ORM attribute `approval_status`; clients should not rely on the internal attribute name as a physical database column.
- Optional relation outputs such as importer, image URL, city, expiry, and recall notices can be null or empty. No fabricated relationship values were observed in the focused tests.

## Results and limitations

**PASSED:** application column-name fingerprint, FK metadata fingerprint, core request constraints, public response typing, and focused product/batch/QR/customer test coverage.

**PARTIAL:** field-level validation across all 92 OpenAPI operations. The full route set was discovered, but not every request/response combination was executed. Live service response for a public product detail lacked newly added importer, QR availability, public status, and recall fields; the running service needs reload/restart and recheck before source/runtime parity can be marked passed. See [ADMIN_PUBLIC_CONSISTENCY_REPORT.md](./ADMIN_PUBLIC_CONSISTENCY_REPORT.md).

**NOT TESTED:** malformed/null values for every field on every endpoint, full locale/encoding matrix, and all currency/enum boundary combinations.
