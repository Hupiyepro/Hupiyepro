# HUBIYE PRO Phase UI, Permissions, Alerts & Serial Report

## 1. Public/Admin UI consistency

The existing public and government interfaces were preserved. The existing green palette, rounded controls, glass surfaces, focus states, and dark-mode behavior remain shared through the current CSS architecture and the previously added admin Liquid Glass layer.

## 2. Button design

Primary green actions use white text/icons; white or glass secondary actions use government-green text/icons; disabled actions use readable muted colors. Existing functionality and button handlers were not replaced.

## 3. Government user permissions

The existing database supports role-level permission records returned by `GET /api/v1/admin/roles`. It does not contain a user-permission assignment table or relationship. A per-user checkbox assignment UI and backend persistence would require a schema change, which was intentionally not made under the strict database-protection requirement. Existing role assignment remains protected by `require_government_admin` and the protected `government-admin` rule.

## 4. Backend permission enforcement

Existing admin endpoints continue to require `require_government_admin`. No frontend-only security assumption was added. Full per-permission enforcement cannot be claimed because the current schema has only role-level permission data.

## 5. Alerts and complaints

Existing real tables are present: `security_alerts`, `customer_reports`, and `customer_price_reports`. Existing dashboard, customer-report, price-report, and scan-review APIs were preserved. A separate unified “Alerts & Complaints Center” workflow with assignment, evidence, and status mutation was not fabricated because the current API/schema does not expose all requested fields or a unified status workflow.

## 6. QR and serial display

Existing admin product, batch, serial, and QR views already expose serial numbers and QR download/revoke actions. No serial values were generated or overwritten.

## 7. Public serial-number search

Implemented a real endpoint:

`GET /api/v1/public/verify/serial/{serial_number}`

It reads the existing serial, batch, product, manufacturer, category, recall, inspection, and current public price records. The public verification page now offers “Verify by serial number” beside QR scanning and displays the existing verification result component.

## 8. Manufacturing and expiry verification

Serial lookup returns the stored batch manufacture/expiry context through the existing batch record. Verification status respects approval, active QR state, revocation, recall, suspension, inspection, and expiry rules. No product is presented as verified when the existing rules return expired, recalled, suspended, inactive, or under-investigation status.

## 9. Database protection

No migrations, table changes, column changes, resets, truncations, credential changes, or destructive database operations were performed.

## 10. Tests

- Frontend `npm.cmd run lint`: passed.
- Frontend `npm.cmd run build`: passed.
- Backend Python compile check: passed.
- Existing backend pytest suite: not run in this pass because the local environment/database service was not started; live admin/customer credential and record tests remain pending.

## 11. Files changed

- `backend/app/schemas.py`
- `backend/app/api/v1/verification.py`
- `frontend/src/ProductScanner.jsx`
- `frontend/src/ProductScanner.css`
- `HUBIYE_PRO_PHASE_UI_PERMISSIONS_ALERTS_SERIAL_REPORT.md`

## 12. Remaining limitations

- User-level checkbox permission persistence requires an approved schema/API change.
- Unified alerts/complaints assignment and status workflow requires existing backend support or explicit schema approval.
- Live device tests require a running backend/database and valid Admin/customer credentials.
