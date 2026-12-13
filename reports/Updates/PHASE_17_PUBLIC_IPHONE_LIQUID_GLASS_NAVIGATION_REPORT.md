# Phase 17 — Public iPhone Liquid Glass UI Report

## Scope and implementation

Updated the existing public website only. The Government Admin UI, backend implementation, APIs, database schema, authentication rules, and stored data were not changed.

- Kept the shared header and existing routes; added a native English/Somali selector and an accessible animated light/dark switch.
- Refined the mobile menu and floating five-item bottom bar, including the raised QR action, safe-area spacing, active state, and focus/keyboard behavior.
- Added real-data category pills to the catalog and a clear-search control. Category pills, filters, and search continue to use existing state and API parameters.
- Added a responsive recall-notice panel using the existing `/public/recalls` response, with loading, empty, error/retry, and “View all” states.
- Recall badges show **active recall count**, not unread count. The current public API contains no read/unread state, so those features are not represented or simulated.
- Standardized primary, glass-secondary, ghost, danger, focus, disabled, pressed, and loading styles; customer-auth submit buttons show their actual busy state. Removed disabled Google/Apple placeholder buttons while retaining the existing explanatory provider-availability message.
- Added a confirmation and danger style to the customer “Sign out all sessions” action.
- Added reduced-motion handling, compact narrow-screen header behavior, and mobile touch target sizing.
- Existing backend product query orders by `Product.created_at DESC` before offset/limit; this behavior was left unchanged.

## Files changed

- `frontend/src/PublicApp.jsx`
- `frontend/src/PublicApp.css`
- `frontend/src/CustomerAuthPages.jsx`
- `frontend/src/publicTranslations.js`
- `PHASE_17_PUBLIC_IPHONE_LIQUID_GLASS_NAVIGATION_REPORT.md`

## Test results

| Area | Result | Evidence |
|---|---|---|
| Frontend lint | **PASSED** | `npm.cmd run lint` completed with no warnings or errors. |
| Production build | **PASSED** | `npm.cmd run build` completed; Vite transformed 2,724 modules. |
| Live homepage/catalog data | **PASSED** | Browser loaded seven actual published products and the actual `RAASHIN` category. |
| Category pill selection | **PASSED** | “RAASHIN” became selected and remained integrated with the existing catalog filter. |
| Product search and clear | **PASSED** | “Bariis” returned one real product; Clear search restored all seven. |
| Filter sheet | **PASSED** | Five existing controls rendered; Escape closed the sheet and restored focus. |
| Drawer keyboard behavior | **PASSED** | Drawer opened/closed with Escape and restored focus to its trigger. |
| Recall panel | **PASSED** | Opened from the bottom bar, rendered the API’s real empty state, closed with Escape, and restored focus. |
| Existing notifications route | **PASSED** | “View all” opened `/notifications` and displayed its existing recall-notice page. |
| QR scanner navigation | **PASSED** | Existing `/verify` route loaded the live-camera, image-upload, and manual-token UI. Camera permission/scan was not started. |
| Product detail action | **PASSED** | Selecting “Bariis” opened its existing product detail route with the live product name. |
| Profile navigation | **PASSED** | Logged-out Profile action opened the existing `/login` route. |
| Language selector | **PASSED** | English and Somali selection updated the public app language state. |
| Theme toggle | **PASSED** | Light and dark theme states toggled in the browser. |
| Responsive header/overflow | **PASSED** | Checked 320, 375, and 390 CSS-pixel widths; menu remained in the header and no horizontal overflow was measured. |
| Tablet/desktop navigation | **PASSED** | At the tested wider browser sizes the mobile bottom bar was hidden. |
| Reduced motion | **PASSED** | Emulated reduced motion; the page-entry animation duration resolved to `0.00001s`. |
| Latest-first query | **PASSED** | Inspected the existing public product query: `created_at DESC` is applied before pagination. |
| Cross-page chronological ordering | **NOT TESTED** | The local catalog has seven records, fewer than the 24-item page size, so multiple-page ordering could not be exercised. |
| Notification read/unread state | **BLOCKED** | No read/unread field or public notification-state endpoint exists in the current API. The UI shows real active recalls only. |
| Forced recall API failure/retry | **NOT TESTED** | Error and retry handling is implemented, but no forced network failure was induced. |
| Physical iPhone Safari / iPhone Chrome / Android | **NOT TESTED** | Only the integrated browser’s responsive viewport was available. |
| Physical camera and same-Wi-Fi access | **NOT TESTED** | No physical-device camera or LAN test was performed. |

## Notes and remaining limitations

- The first browser load returned one `401` for an expired remembered customer session; the existing sign-in-expired notice was displayed. No authentication behavior was changed.
- A formal WCAG contrast audit was not run. Light and dark themes were exercised visually in the browser.
- Camera access still depends on browser permission and secure-context requirements; a physical-device camera test remains outstanding.
- No fake notification counts, product records, unread states, or authentication providers were added.
