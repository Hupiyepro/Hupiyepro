# HUBIYE PRO Mobile QR Test Report

## Result

**PARTIAL** — The development-only preview, LAN configuration, and QR encoding are implemented and automated checks pass. Physical-device access is not yet verified because the development servers that were already running are bound to loopback; they were not stopped or replaced during this work.

## LAN configuration

- Detected private Wi-Fi IPv4: `192.168.0.246` (may change when the network changes).
- Frontend QR URL: `http://192.168.0.246:5173/`.
- Backend API URL after restart: `http://192.168.0.246:8000/api/v1`.
- Frontend Vite configuration: `0.0.0.0:5173`, strict port.
- Backend development runner: `0.0.0.0:8000`; CORS adds detected RFC1918 interface origins on Vite port 5173 only in development, and preserves explicitly configured origins.
- `VITE_PUBLIC_BASE_URL` can override the detected address. The preview rejects localhost, public/non-private hosts, missing ports, and URLs containing paths, credentials, query strings, or fragments.
- In development, API requests adapt loopback API hosts to the current page host. HTTPS previews switch the API scheme to HTTPS to avoid browser mixed-content blocking.

## QR and mobile preview

- **PASSED** — The existing ZXing browser package generated an SVG QR for `http://192.168.0.246:5173/`.
- **PASSED** — ZXing decoded the generated QR back to the exact same URL in a desktop browser.
- **PASSED** — A scannable PNG QR artifact was generated for the detected LAN URL.
- **PASSED** — The “Mobile Preview / QR Testing” panel is included in the authenticated admin shell only when Vite is in development mode. It includes QR, LAN URL input, copy/open/refresh actions, API/database health, and network/security notes.
- **NOT TESTED** — Invalid URL cases were not exercised through the panel UI; the validator rejects localhost, non-private addresses, and URLs without a port.
- **NOT TESTED** — Admin panel click-through; the available browser session did not have an active government administrator session.
- **NOT TESTED** — iPhone Safari, iPhone Chrome, Android Chrome, and camera scanning on a physical phone.
- **NOT TESTED** — HTTPS on a phone; no local certificate was configured or installed. Optional Vite and FastAPI TLS settings are documented in `backend/README.md`.

![QR code for the local HUBIYE PRO preview](./HUBIYE_PRO_MOBILE_PREVIEW_QR.png)

## API, reachability, and security

- **PASSED** — The existing local API health URL `http://127.0.0.1:8000/api/v1/health/database` returned HTTP 200.
- **PASSED** — Development CORS tests confirm detected RFC1918 origins are included and a public IP is not; production settings do not add LAN origins.
- **PASSED** — `backend/run-dev.ps1` parses successfully and preserves backend port 8000.
- **BLOCKED** — Requests to `http://192.168.0.246:5173/` and `http://192.168.0.246:8000/api/v1/health/database` failed from this computer. The currently running processes were listening only on `127.0.0.1`/`::1`, not on LAN interfaces. Restart Vite with `npm run dev` and FastAPI with `.\run-dev.ps1` to apply the new bind settings.
- **PARTIAL** — A temporary loopback-only Vite instance on port 5174 loaded the public site, but its API calls were blocked by the existing CORS policy because 5174 is intentionally not an allowed frontend port. The configured development port remains 5173.
- **NOT TESTED** — Windows Firewall rules. No firewall changes or router port forwarding were made. Permit ports 5173 and 8000 only on trusted private networks as needed.
- **NOTE** — Reading the existing backend environment emitted a `python-dotenv` parse warning for line 1. Its contents were not inspected; the loaded settings still reported development mode and included the detected LAN CORS origin.

## Automated checks

| Check | Result | Evidence |
|---|---|---|
| Frontend lint | PASSED | `npm run lint` |
| Frontend production build | PASSED | `npm run build`; the development preview is absent from production chunks |
| Backend configuration tests | PASSED | `pytest -q tests/test_config.py` — 3 passed |
| Backend lint | PASSED | `ruff check app/config.py tests/test_config.py` |
| Vite development settings | PASSED | Resolved host `0.0.0.0`, port `5173`, strict port, detected IP `192.168.0.246` |
| QR generation and payload decode | PASSED | Browser-generated QR decoded to `http://192.168.0.246:5173/` |

## Modified files

- `frontend/vite.config.js`
- `frontend/.env.example`
- `frontend/src/apiBaseUrl.js`
- `frontend/src/App.jsx`
- `frontend/src/PublicApp.jsx`
- `frontend/src/ProductScanner.jsx`
- `frontend/src/MobilePreview.jsx`
- `frontend/src/MobilePreview.css`
- `backend/app/config.py`
- `backend/run-dev.ps1`
- `backend/README.md`
- `backend/tests/test_config.py`