# HUBIYE PRO QA — QR and Scan Audit

Audit date: 2026-11-17  
Scope: QR row state, scan-event classification, and verification protections.

## Current database evidence

| Check | Actual | Status |
|---|---|---|
| Product-level QR rows | 11 | PASSED |
| P10 product-level QR rows | 10; 8 active, 2 inactive | PASSED |
| P10 package serials | 10; 8 have active serial QR, 2 inactive | PASSED |
| Total package serial records | 1,033 | OBSERVED |
| CUSTOMER_QR_SCAN rows | 6, all `INVALID_QR` | OBSERVED |
| SYSTEM_REGISTRATION rows | 11, all `NOT_APPROVED` | OBSERVED |
| Successful customer QR verifications | 0 in snapshot | OBSERVED |

## Behavior and safety checks

- The database distinguishes `SYSTEM_REGISTRATION`, `CUSTOMER_QR_SCAN`, and `ADMIN_VERIFICATION` scan types. System registration rows are not counted as customer camera scans.
- QR verification logic checks product approval/active state and applicable recall, suspension, quality, expiry, and revocation conditions.
- Automated verification tests cover invalid QR and product-state outcomes; the backend non-integration suite passed.
- Anonymous protected admin endpoints return HTTP 401.
- A live QR verification POST was not sent: verification may create a scan record, and the audit kept PostgreSQL read-only.
- Camera access, QR image upload, and an authenticated admin QR workflow were not exercised end-to-end.

## Interpretation

The current P10 QR state is mixed rather than uniformly active. Eight products have active QR codes; the pending-review product and recalled Baasto have inactive codes. No successful public scan is evidenced by the current scan table.
