# HUBIYE PRO QA — Data Integrity

Audit date: 2026-11-17  
Method: PostgreSQL `SELECT` queries in a transaction explicitly set to read-only and rolled back.

## Current observed row counts

| Entity | Rows |
|---|---:|
| Products | 12 |
| Product batches | 13 |
| Package serials | 1,033 |
| Product QR records | 11 |
| Approval history | 42 |
| Product scans | 17 |
| Audit logs | 100 |
| Authentication sessions | 16 |
| Refresh tokens | 16 |
| Categories | 2 |
| Manufacturers | 3 |
| Importers | 2 |
| Cities | 0 |

Counts are a point-in-time snapshot. Prior audit snapshots differed, and application activity may change row counts.

## Integrity checks

| ID | Check | Actual result | Status |
|---|---|---:|---|
| DATA-01 | Orphan references over 50 foreign keys | 0 | PASSED |
| DATA-02 | Duplicate product-code groups | 0 | PASSED |
| DATA-03 | Duplicate product serial-number groups | 0 | PASSED |
| DATA-04 | Duplicate package serial-number groups | 0 | PASSED |
| DATA-05 | Duplicate product QR token-hash groups | 0 | PASSED |
| DATA-06 | Duplicate package QR token-hash groups | 0 | PASSED |
| DATA-07 | Invalid product publication statuses | 0 | PASSED |
| DATA-08 | Missing or blank required product identifiers | 0 | PASSED |
| DATA-09 | Invalid manufacture/expiry date ranges | 0 | PASSED |
| DATA-10 | Negative official prices | 0 | PASSED |

## Product and scan status snapshot

| Product publication status | Active | Count |
|---|---:|---:|
| APPROVED | Yes | 8 |
| PENDING_REVIEW | No | 1 |
| RECALLED | No | 2 |
| SUSPENDED | Yes | 1 |

| Scan type | Result | Count |
|---|---|---:|
| CUSTOMER_QR_SCAN | INVALID_QR | 6 |
| SYSTEM_REGISTRATION | NOT_APPROVED | 11 |

No successful customer verification scan was present in this snapshot. Registration events are reported separately from customer camera scans.

## Data-protection boundary

All live database checks were read-only. No disposable live records were inserted, updated, or deleted; no transaction was committed; no database DDL or Alembic migration was executed.
