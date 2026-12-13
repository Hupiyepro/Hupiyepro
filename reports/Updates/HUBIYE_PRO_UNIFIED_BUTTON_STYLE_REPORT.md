# HUBIYE PRO Unified Button Style Report

## Reference used

The existing Public Website button system in `frontend/src/PublicApp.css` was used as the source of truth. Its green gradient, glass outline treatment, blur, shadows, rounded geometry, hover lift, focus ring, and press animation were preserved unchanged.

## Components and areas updated

- Government login and submit actions.
- Product add, save, update, approve, reject, QR, archive, and table actions.
- Location, government-user, role, customer-report, price-control, and price-report actions.
- Search, filter, retry, pagination, modal, dropdown, notification, profile, and dashboard quick-action buttons.
- Admin icon-only buttons and mobile controls.

## Unified styling applied

- Primary actions use the Public Website green gradient with white text/icons.
- Secondary and outline actions use the Public Website translucent white glass treatment with government-green text/icons.
- Danger, delete, and reject actions use a readable red surface with white text/icons.
- Dark mode uses the Public Website dark glass surface and light-green text while preserving primary contrast.
- Hover uses subtle lift and glass highlight; press uses `scale(0.96)`; focus uses a visible green ring.
- Disabled buttons remain muted and cannot animate.
- Motion respects `prefers-reduced-motion`.

## Scope confirmation

Only button styling and button animations were changed in this pass. Existing click handlers, API requests, routes, authentication, permissions, layouts, tables, cards, typography, backgrounds, and database records were not changed.

## Validation

- `npm.cmd run lint` passed.
- `npm.cmd run build` passed.
- Public Website styles remain unchanged; the new rules are scoped to `.dashboard-layout` and `.login-page`.
- Light/dark contrast rules cover primary, secondary, danger, disabled, icon-only, and focus states.
