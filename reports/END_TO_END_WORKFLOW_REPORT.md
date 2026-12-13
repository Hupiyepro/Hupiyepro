# End-to-End Workflow Report

## Workflow evidence

| Workflow | Automated evidence | Live end-to-end status |
|---|---|---|
| Product registration and relationship assignment | Product API tests create/read products with category, manufacturer, importer, and product fields | **PASSED** in isolated tests; live authenticated workflow **NOT TESTED** |
| Product approval/rejection/public visibility | Approval and customer catalogue tests cover state transitions and pending/rejected visibility | **PASSED** in isolated tests |
| Batch and serial registration | Batch API/schema tests check quantity, date ordering, serial count, and within-batch uniqueness; relationship tests check correct product/batch retrieval | **PASSED** for covered isolated cases |
| QR generation/revocation/verification | Product and verification tests cover QR association and credential state handling | **PASSED** for covered isolated cases |
| Public catalogue/detail/images | Customer API tests cover published status, related fields, image handling, price and recall/suspension messaging | **PASSED** in isolated tests |
| Customer registration and OTP | Customer API tests cover registration/authentication flows | **PARTIAL**; no external SMS delivery or real customer account flow was executed |
| Price monitoring and overpricing reports | Existing tests exercise covered price/report paths; live active-price ambiguity check returned zero | **PARTIAL**; no live authenticated government update/investigation workflow |
| Customer notifications/security reports | No notifications table was found; some report/alert entities exist | **NOT IMPLEMENTED / PARTIAL**, depending on route; do not infer a persisted notification system |
| Full live Admin-to-Public workflow | No authorized admin credentials/session supplied; public service response is stale relative to updated schema | **BLOCKED** for privileged live steps; public runtime parity **FAILED** |

## Evidence limits

Tests use isolated fixtures and do not create or delete production records. The live database checks were read-only. The two PostgreSQL-specific test cases were skipped because the dedicated test database URL was not configured. This report does not claim that a real production registration, approval, or QR issue was performed.

**Overall: PARTIAL.** Covered code-level workflows pass; privileged live workflows and external OTP delivery remain unverified.
