# HUBIYE PRO QA — Registration Automation and Batch P10

Audit date: 2026-11-17  
Method: live PostgreSQL read-only queries; no product was inserted or changed.

## P10 database verification

| Check | Expected | Actual | Status |
|---|---:|---:|---|
| P10 batch rows | 10 | 10 | PASSED |
| Distinct products in P10 | 10 | 10 | PASSED |
| Products in category RAASHIN | 10 | 10 | PASSED |
| Package serial records | 10 | 10 | PASSED |
| Distinct product codes | 10 | 10 | PASSED |
| Distinct product serial identifiers | 10 | 10 | PASSED |
| Distinct package serial identifiers | 10 | 10 | PASSED |
| Product QR records | 10 | 10 | PASSED |
| Missing package serials | 0 | 0 (10 batch products; 10 serial records) | PASSED |

The current products are Bariis, Baasto (`baasto` in the database), Galley, Hadhuudh, Qamadi, Bur Qamadi, Daqiiq Galley, Digir, Misir, and Garow.

## Actual current P10 status

| Publication status | Active | Products |
|---|---:|---:|
| APPROVED | Yes | 8 |
| PENDING_REVIEW | No | 1 |
| RECALLED | No | 1 |

Eight of the ten product-level QR codes and package-serial QR codes are active; two are inactive. P10 is therefore not uniformly pending approval. This reflects the current database state, not an assumption about the initial registration state.

## Automation evidence and limits

- The existing backend uses the `product_code_seq` and `product_serial_seq` sequences; no sequence was advanced by this audit.
- Uniqueness and relationship integrity were verified by read-only queries. Prior product/API unit tests cover registration and identifier behavior.
- Idempotency was not re-executed against live PostgreSQL because doing so could create or alter records. The current row counts alone do not prove repeated-execution behavior.
- Product Approval and QR Management screens were not opened with an authenticated administrator session. The underlying rows and status fields were inspected directly.
- No database schema changes or product writes were made.
