# HUBIYE PRO — Global Logo Replacement Report

## Summary

The two user-supplied HUBIYE PRO wordmarks are centralized and used by the Government Admin and public customer frontends. Original uploads remain unchanged. Transparent display variants were derived by removing only their baked-in backgrounds, keeping each canvas and aspect ratio; responsive styles use `object-fit: contain`.

The work is complete for the in-scope application references. A square/icon-only logo was not supplied, so the favicon still uses the full wordmark and may be difficult to recognize at small tab sizes.

## Supplied assets

| Project asset | Supplied variant | Verification |
| --- | --- | --- |
| `frontend/public/branding/hubiye-pro-logo-green-on-light.png` | Green wordmark on white; 1536 × 768 | HTTP 200; exact file hash match to upload |
| `frontend/public/branding/hubiye-pro-logo-white-on-green.png` | White wordmark on green; 1152 × 768 | HTTP 200; exact file hash match to upload |
| `frontend/public/branding/hubiye-pro-logo-green-transparent.png` | Transparent green wordmark; 1536 × 768 | Derived from supplied green-on-light image; transparent corners verified |
| `frontend/public/branding/hubiye-pro-logo-white-transparent.png` | Transparent white wordmark; 1152 × 768 | Derived from supplied white-on-green image; transparent corners verified |

Both supplied images are retained unchanged as provenance sources. The transparent derivatives preserve their original dimensions and complete horizontal wordmarks. They are selected by surface using [`BrandLogo.jsx`](./frontend/src/BrandLogo.jsx) and rendered proportionally with `object-fit: contain`.

## Locations updated

- Government Admin sign-in header, dashboard sidebar brand, dashboard welcome brand, and lazy-loading indicators: [`App.jsx`](./frontend/src/App.jsx), [`App.css`](./frontend/src/App.css).
- Public site header, footer, and loading states: [`PublicApp.jsx`](./frontend/src/PublicApp.jsx), [`PublicApp.css`](./frontend/src/PublicApp.css).
- Customer authentication/registration-related brand component: [`CustomerAuthPages.jsx`](./frontend/src/CustomerAuthPages.jsx).
- Development mobile preview brand: [`MobilePreview.jsx`](./frontend/src/MobilePreview.jsx), [`MobilePreview.css`](./frontend/src/MobilePreview.css).
- Browser favicon, Apple touch icon, Open Graph image, and Twitter image metadata: [`index.html`](./frontend/index.html), [`favicon.svg`](./frontend/public/favicon.svg).

The repository scan found no logo image use in backend email/PDF templates and no PWA manifest in the frontend public assets. No customer-uploaded or product/manufacturer images were changed.

## Legacy assets and reference audit

The following unreferenced legacy logo images were removed from `frontend/public` after checking source references:

- `hubiye-pro-dark.png`
- `hubiye-pro-emblem.png`
- `hubiye-pro-icon-dark.png`
- `hubiye-pro-logo.png`
- `hubiye-pro-wordmark-green.png`
- `hubiye-pro-wordmark-white.png`

A post-change search found no active source references to those old asset names. The old favicon artwork reference was also replaced. The new asset paths are centralized in `BrandLogo.jsx`; `index.html` and `favicon.svg` refer directly to the light-background wordmark where required by static metadata.

## Verification and results

| Check | Result | Evidence / limits |
| --- | --- | --- |
| Frontend production build | PASS | `npm run build` completed successfully after the final changes. |
| Frontend lint | PASS WITH WARNING | `npm run lint` completed; one warning remains in untouched `src/SmsManagement.jsx:37` (`react(set-state-in-effect`). |
| New logo paths | PASS | Both image URLs returned HTTP 200 with `image/png`; `favicon.svg` returned HTTP 200. |
| Public homepage | PASS, visual spot-check | Running local UI showed the supplied logo in the site header and footer; the header image loaded at its 1536 × 768 intrinsic size. |
| Customer login | PASS, page/asset spot-check | `/login` rendered its customer-account brand using the new asset component. Authentication itself was not tested. |
| Government Admin login | PASS, page/asset spot-check | `/admin` rendered the new 1536 × 768 brand at a proportional 156 × 78 CSS size. No login was attempted. |
| Government sidebar/dashboard brand | PARTIAL | All brand placements use the new component in source. The authenticated dashboard could not be opened because the local API at `localhost:8000` refused connections. |
| Desktop/mobile layouts | PARTIAL | Desktop public page was visually observed and mobile navigation appeared in the configured 375px preview. Automated viewport reporting showed a device/browser scaling discrepancy, so exact requested breakpoint measurements and full responsive acceptance are not claimed. |
| Light/dark surface selection | PARTIAL | Light and dark surfaces select the corresponding supplied variants in code. A reliable interactive dark-mode retest was blocked by the embedded browser automation's click-coordinate mismatch. |
| Browser tab/favicon | PARTIAL | New image is configured as favicon and the endpoint serves successfully. The supplied artwork is a full horizontal wordmark, not a square tab icon, so legibility at favicon size is limited. |
| Metadata/PWA | PARTIAL | Open Graph, Twitter, and Apple touch icon tags point to the new asset. No canonical deployment host or PWA manifest was present to validate absolute share URLs or manifest icons. |

## Follow-up: logo sizing and transparent backgrounds

- The two original uploads remain present and unchanged. Only their background presentation was changed in the derived display assets; no crop, stretch, or logo redesign was applied.
- The light-surface asset has transparent corner pixels and retains its 1536 × 768 canvas. The dark-surface asset has transparent corner pixels and retains its 1152 × 768 canvas.
- The shared component now selects the green transparent wordmark on light surfaces and the white transparent wordmark on green/dark surfaces.
- Logo styles explicitly set a transparent background, no border/padding, responsive maximum width, and `object-fit: contain` across admin, public, auth, loading, and mobile-preview placements.
- Browser checks: Government Admin login loaded the green transparent image at 156 × 78 CSS pixels with a transparent computed background. Public header/footer loaded it at desktop sizes 136 × 62 and 144 × 72, and mobile sizes 112 × 56 and 128 × 64. Public dark theme loaded the white transparent variant at both placements. The browser reported a viewport different from the requested emulated size, so these are image-box measurements, not full viewport acceptance results.
- Rebuild: PASS. Lint: PASS WITH the same pre-existing warning in untouched `src/SmsManagement.jsx:37`.
- The browser showed API connection errors because the local backend at `localhost:8000` was unavailable; they did not prevent logo asset/layout checks.

## Remaining limitations

1. A square, icon-only/favicon asset was not provided. The current favicon uses the supplied complete wordmark rather than cropping/recreating an emblem; it may be difficult to recognize at small tab sizes.
2. The Government Admin backend was unreachable during visual checks. Dashboard login and authenticated pages were therefore not exercised, although their source references were migrated.
3. An absolute production hostname was unavailable, so crawler-side Open Graph/Twitter behavior remains unverified.

No database, authentication, route, API, or business-logic changes were made.
