# HUBIYE PRO QA — Product Approval State Machine

Audit date: 2026-11-17  
Scope: persisted statuses, approval history, public visibility, and automated coverage.

## Persisted states

The database constraint allows `DRAFT`, `PENDING_REVIEW`, `APPROVED`, `REJECTED`, `SUSPENDED`, and `RECALLED`.

| State | Active | Current products |
|---|---:|---:|
| APPROVED | Yes | 8 |
| PENDING_REVIEW | No | 1 |
| RECALLED | No | 2 |
| SUSPENDED | Yes | 1 |
| Other allowed states | — | 0 |

There are 42 product approval history records in the current snapshot.

## Verification

| ID | Preconditions and steps | Expected | Actual | Status |
|---|---|---|---|---|
| APR-01 | Query product status distribution | Only allowed values and no invalid state | 12 products across APPROVED, PENDING_REVIEW, RECALLED, SUSPENDED; invalid status count 0 | PASSED |
| APR-02 | GET public product catalog | Only published/approved active products are public | 8 products returned; matches approved-active count | PASSED |
| APR-03 | Inspect P10 approval state | Pending/recalled entries remain non-public and QR state reflects status | 8 approved active, 1 pending inactive, 1 recalled inactive | PASSED |
| APR-04 | Exercise all admin transitions in live database | Authorized state transitions and history persisted | Not attempted; no admin credentials and no live writes | NOT TESTED |

The allowed action vocabulary in approval history includes `CREATE`, `EDIT`, `SUBMIT`, `APPROVE`, `REJECT`, `SUSPEND`, `RECALL`, and `PUBLISH`. Unit/API tests passed, but that does not constitute a live privileged transition test.

No approval status, history row, or product was changed during this audit.
