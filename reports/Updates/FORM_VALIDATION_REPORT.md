# Form Validation Report

## Overall status: PARTIAL

Existing HTML and backend validation remain in place. The shared notification system adds a consistent error presentation after API/validation failures.

## Validation behavior

| Field/operation | Existing protection | Notification behavior |
|---|---|---|
| Required product fields | HTML required fields plus backend Pydantic/models | Backend-safe message or "Please check required fields" toast |
| Product image | Requires `File` for create; image MIME/size handled in backend | Upload mutation displays success/error toast |
| Category name | Required form input and backend duplicate handling | Create/update/archive displays success or safe API error |
| Manufacturer/importer name | Required form input and organization fields | Create/update displays success or API error |
| Staff username/password | Username sanitization plus HTML length constraints; password minimum length | Create success/error toast; form remains open on failure |
| Location names | Required text and existing UUID region reference | Add/update success/error toast |
| Price amount/currency/dates | HTML numeric/date/currency constraints plus backend validation | Save/update success or backend validation toast |
| Report status/officer/outcome | Existing status enums and change detection | No-change warning; API success/error toast |
| Approval rejection reason | Required nonblank prompt | Error toast and inline local error |
| QR serial revocation reason | Required nonblank prompt | Error toast and inline local error |

## Invalid login browser evidence

- Entered an intentionally unknown government username and invalid password.
- API response: `401 Unauthorized`.
- Safe backend message: `Invalid username or password`.
- Inline alert: PASSED.
- Red accessible toast: PASSED.
- No false success toast: PASSED.
- Light/Dark rendering: PASSED.

## Duplicate submission protection

- Product save button is disabled by `busy`.
- Category, organization, batch, and staff mutation handlers set/guard busy state.
- Price create/status handlers guard `busy`.
- Location mutations guard `mutating`.
- User role/status/staff handlers guard `mutatingUser`.
- These guards prevent repeated handler execution during an in-flight request.

## Not executed

- Browser-level invalid UUID entry.
- Browser-level invalid email/phone field entry.
- Browser-level duplicate-record submission.
- Browser-level required-field validation for every form.
- Mobile virtual keyboard validation.
- Network-disconnected mutation submission.

The implementation uses existing HTML constraints and backend Pydantic/FastAPI validation. Raw backend stack traces and database internals are not displayed.
