# Local development

Start the API from PowerShell with `.\run-dev.ps1`. It binds the existing API port
8000 to local interfaces for trusted-device testing. In development, CORS also
allows the machine's detected RFC1918 addresses on the Vite port (5173), plus
the origins listed in `CORS_ORIGINS`.

Use this only on a trusted private network. Do not configure router port
forwarding or expose the development API to the public internet. Windows
Firewall may need a private-network-only allow rule for ports 5173 and 8000.

The mobile preview uses HTTP by default. Camera access from a phone generally
requires HTTPS. To enable it, create a local certificate with the computer's
LAN IP in its subject alternative names (for example with `mkcert`), and trust
the certificate on the phone and computer. Set `HUBIYE_DEV_HTTPS_KEY_FILE` and
`HUBIYE_DEV_HTTPS_CERT_FILE` in the frontend environment file for Vite. Set the
same variables in the PowerShell environment before starting `.\run-dev.ps1`
so FastAPI also uses TLS. The variables are read by Node/Python server startup,
not exposed to browser code. In development, CORS includes the detected RFC1918
address on both HTTP and HTTPS Vite origins.

## Production deployment

The Render blueprint is at the repository root in `render.yaml`. Set the Render
service root directory to `backend` (the blueprint does this), build with
`uv sync --frozen --no-dev`, run migrations with
`uv run --no-sync alembic upgrade head` before deploy, and start with
`uv run --no-sync uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
The health check is `/api/v1/health/database`; it verifies database connectivity
and that all SQLAlchemy application tables exist.

Set `DATABASE_URL` and `JWT_SECRET_KEY` as Render secret environment variables.
Use the Neon connection URL without publishing or committing it. Standard
`postgresql://` Neon URLs are normalized to the installed `psycopg` driver, and
TLS (`sslmode=require`) is added if the URL does not specify an SSL mode. Do not
set `sslmode=disable` in production. Preserve the existing JWT key when adopting
the blueprint so active sessions are not invalidated. Set
`APP_ENVIRONMENT=production`, `CORS_ORIGINS=https://hupiyepro.vercel.app`, and
`PUBLIC_VERIFICATION_BASE_URL=https://hupiyepro.vercel.app`.

For Vercel, use `frontend` as the project root, `npm run build` as the build
command, and `dist` as the output directory. Set
`VITE_API_BASE_URL=/api/v1`; the rewrite in `frontend/vercel.json` forwards
`/api/*` to `https://hupiyepro-sb6v.onrender.com/api/*` and sends other paths
to the frontend SPA. The frontend falls back to this same-origin API path if a
production build accidentally receives a loopback API URL.

For local development, copy `backend/.env.example` to `backend/.env`, set a
local PostgreSQL `DATABASE_URL`, and replace the JWT placeholder with a random
secret of at least 32 characters. Keep `APP_ENVIRONMENT=development` and use
`sslmode=disable` only for local, non-production PostgreSQL. Vercel needs only
`VITE_API_BASE_URL`; no database or JWT variables belong in the frontend.
Optional SMS provider credentials and the one-time bootstrap administrator
password belong only in the backend's secret environment, never in the frontend.

### Creating a government administrator

The CLI needs the database connection, but does not issue JWTs and therefore
does not need `JWT_SECRET_KEY`. Keep the actual Neon URL in the ignored
`backend/.env` file or in the process environment; do not put it in source
control. The checked-in `.env.example` contains a local placeholder, not a
production connection. From Git Bash:

```bash
cd /c/Users/dggem/OneDrive/Desktop/Hupiyepro-main/backend
if [ ! -f .env ]; then cp .env.example .env; fi
notepad.exe .env
```

Replace `DATABASE_URL` with the intended Neon URL before continuing. Then run
the CLI from this `backend` directory:

```bash
uv run python -m app.cli create-admin --username useradmin
```

The command prompts twice for a password without echoing it, hashes it using
the existing password hasher, refuses duplicate usernames, and requires an
active Government-scoped Super Admin role. On success it prints
`Government administrator 'useradmin' created.` Sign in at
`https://hupiyepro.vercel.app/admin` with that username and the password you
entered. The API issues the session using Render's configured JWT secret.

### Development Government Staff samples

`scripts/seed_government_users.py` prepares three synthetic accounts using the
migrated roles `ADMIN_GOVERNMENT`, `Product Approval Officer`, and
`Batch & Product Creator`. It does not create roles or locations. It refuses to
run unless `APP_ENVIRONMENT=development`, the configured Neon hostname exactly
matches the development endpoint supplied on the command line, and both
`--apply` and `--allow-super-admin` are present. The administrator sample is a
Super Admin; the ordinary staff creation API intentionally does not allow that
role, so the script assigns it directly through SQLAlchemy only behind these
development-only gates.

The script skips an account if its username, email, or phone already exists,
prompts for distinct strong passwords without echo, stores only application
password hashes, and commits all new users or rolls the transaction back.
Sample emails use the reserved `.invalid` domain. Before running it, verify the
development endpoint hostname in Neon Console and configure the backend's
`DATABASE_URL` and `APP_ENVIRONMENT=development` securely. This database-only
script uses `DatabaseSettings` and does not require `JWT_SECRET_KEY`.
From Git Bash, after approval:

```bash
cd /c/Users/dggem/OneDrive/Desktop/Hupiyepro-main/backend
APP_ENVIRONMENT=development uv run python -m scripts.seed_government_users \
  --expected-neon-host "REPLACE_WITH_CONFIRMED_DEV_ENDPOINT.neon.tech" \
  --allow-super-admin --apply
```

Never use the production Neon endpoint with this command. The expected-host
argument is an endpoint identifier, not a connection URL or credential.

Backend environment variables:

| Variable | Required / purpose | Configure in |
| --- | --- | --- |
| `DATABASE_URL` | Required PostgreSQL URL; Neon URL belongs in secrets | Local `backend/.env`, Render secret |
| `JWT_SECRET_KEY` | Required, random, at least 32 characters; preserve existing production key | Local `backend/.env`, Render secret |
| `APP_ENVIRONMENT` | `development`, `test`, or `production` | Local `.env`, Render |
| `CORS_ORIGINS` | Comma-separated allowed browser origins | Local `.env`, Render |
| `PUBLIC_VERIFICATION_BASE_URL` | Public frontend URL used in verification links | Local `.env`, Render |
| `JWT_ISSUER`, `JWT_AUDIENCE`, `ACCESS_TOKEN_MINUTES`, `REFRESH_TOKEN_DAYS` | Optional authentication policy (defaults are in `app/config.py`) | Backend only |
| `MEDIA_STORAGE_DIR` | Local development/test media directory; production must use `/var/data` mounted from a Render Persistent Disk | Backend only |
| `SMS_PROVIDER`, `SMS_ENABLED`, `SMS_DEFAULT_COUNTRY_CODE`, `SMS_MAX_RECIPIENTS` | Optional SMS behavior | Backend only |
| `TEXTBEE_API_KEY`, `TEXTBEE_DEVICE_ID`, `TEXTBEE_BASE_URL` | Required only when TextBee SMS is enabled | Backend secrets |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER` | Required only with `SMS_PROVIDER=twilio` | Backend secrets |
| `BOOTSTRAP_GOV_ADMIN_PASSWORD`, `BOOTSTRAP_GOV_ADMIN_ROLE_NAME`, `BOOTSTRAP_GOV_ADMIN_ALLOW_SUPER_ADMIN` | Optional one-time bootstrap; remove password after use | Backend secret for the one-time operation |
| `MAX_BATCH_GENERATION_QUANTITY` | Optional product-batch cap | Backend only |
| `VITE_API_BASE_URL` | Set to `/api/v1` for the Vercel production build | Vercel |
| `VITE_PUBLIC_BASE_URL` | Optional public frontend URL for local tooling | Local frontend |
| `HUBIYE_DEV_HTTPS_KEY_FILE`, `HUBIYE_DEV_HTTPS_CERT_FILE` | Optional local HTTPS file paths; not browser variables | Local dev process only |

Development and tests use `MEDIA_STORAGE_DIR` (defaulting to `backend/storage`)
and database-relative media keys. Legacy uploaded product images, registration
batch sample images, QR images, and price-report receipt images use the shared
local storage adapter. Product records can additionally store primary and
secondary HTTPS image URLs directly; those URLs are not downloaded or re-uploaded.
Existing local image keys and API URLs remain unchanged.

Production requires `MEDIA_STORAGE_DIR=/var/data`. Render must attach a Persistent Disk mounted at
`/var/data`; application startup fails unless that exact path is mounted and
writable. The checked-in `render.yaml` does not provision a disk. Determine the
disk capacity from a complete production media inventory before configuring
the Render service; do not infer capacity from this checkout's media files.
The application does not fall back to ephemeral storage when the disk is
missing or unavailable.

The additive Alembic revision `0017_product_image_urls` adds nullable product
URL columns. Apply it through the reviewed database migration process before
deploying code that reads or writes those fields.

The copy-only migration utility is dry-run by default and does not access a
database. First prepare an offline text manifest with one expected relative
media key per line, then inventory and review:

```powershell
uv run python scripts/migrate_media_to_disk.py `
  --source-dir <read-only-media-backup> `
  --destination-dir /var/data `
  --keys-manifest <offline-key-manifest.txt> `
  --report <new-report.json>
```

Only after reviewing missing files, key conflicts, checksums, and capacity,
repeat the command with `--apply` to copy missing files. Existing destination
files are never overwritten: matching SHA-256 files are accepted, mismatches
are reported as conflicts, and missing source keys are reported. Copying is
idempotent and source files are not changed. Validate all four categories by
checking uploads, reads, existence checks, deletes, and QR PDF generation in
staging before switching production traffic. Retain the source backup for
rollback; restore files by copying them back to the original relative keys
while keeping the database keys and API URLs unchanged.

`DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`, and `DB_SSL` are an
optional alternative to `DATABASE_URL`; set all four connection identity fields
(`DB_HOST`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`) together. Prefer the single
Neon-provided `DATABASE_URL` in Render.

Before upgrading an existing Neon database, take a backup and inspect
`uv run alembic current` and `uv run alembic history` from `backend`. Run these
commands from `backend` so `uv` uses `backend/pyproject.toml` and `backend/.venv`,
not the unrelated repository-root `.venv`. The checked-in migration chain runs
from `0001_stage_1` through `0015_product_quality_and_packaging`. Revision
`0015` adds nullable product quality, net-weight, and packaging fields, does not
backfill or rewrite legacy quality information, and refuses downgrade while any
of those fields contain data. Upgrade steps create/add schema objects,
backfill or normalize existing values, and adjust constraints; they do not drop
tables or columns. They assume the schema is either fresh or accurately tracked
by `alembic_version`: if tables exist without a matching Alembic history, stop
and inspect the schema instead of stamping or retrying blindly. Downgrades are
not part of deployment and may remove data.

The Render blueprint keeps `autoDeploy` disabled intentionally. After reviewing
the production backup and current migration state, deploy it manually; do not
enable unattended production migrations until the existing Neon schema is
confirmed to match Alembic's history.

## Batch product registration

After updating the backend in a local or disposable test environment, apply
database migrations with `.\.venv\Scripts\python.exe -m alembic upgrade head`.
Never run this command against production without the project owner's explicit
approval. Revision
`0009_registration_batches` adds the administrative registration-batch relationship
and product quality/restriction/reference fields; existing product rows remain
unassigned until an administrator explicitly adds them to a batch.

Revision `0010_batch_master_samples` adds one editable master sample per
registration batch, a product-to-source-sample foreign key, and the planned batch
quantity. Existing batches are backfilled with their current product count.
Configure `MAX_BATCH_GENERATION_QUANTITY` to set the maximum generated quantity
(default 1,000; allowed configuration range 1–10,000).

Revision `0012_batch_importer_submitter` adds the batch-level importer name and
the submitter's user ID/name snapshot. Existing submitters are backfilled from
the batch creator; an importer name is backfilled only when all linked products
identify the same importer. The migration also recalculates stored batch statuses
from product approval statuses without changing product, QR, or serial records.
New batch requests require `importer_name`; an optional `submitted_by_user_id`
selects an existing user, otherwise the authenticated administrator is recorded.

Government administrators can create a draft batch and its required image-backed
master sample with multipart `POST /api/v1/admin/product-registration-batches/sample`
(`batch_json`, `master_sample_json`, and `sample_image`). Before generation, the
sample can be replaced through multipart
`PATCH /api/v1/admin/product-registration-batches/{batch_id}/sample`; this route
rejects edits after products have been generated. Generate products with
`POST /api/v1/admin/product-registration-batches/{batch_id}/generate` and JSON
`{"quantity": 100}`. Generation writes all child products, product codes, serials,
QR credentials, inventory lots, prices, inspection records, approval history, and
audit entries in one database transaction. Any generation failure rolls back the
entire set of generated records; the previously saved draft remains available for
correction or retry.
The authenticated `GET /api/v1/admin/product-registration-batches/generation-limits`
endpoint exposes the configured maximum to the admin UI.

Government administrators can create batches through
`POST /api/v1/admin/product-registration-batches`. The multipart request contains
`batch_json`, `products_json`, and one repeated `files` upload for each new
product. Existing products are linked by ID and keep their original code, serial,
and QR credential. Batch metadata, product records, approval history, and QR
credentials are committed atomically. Use
`GET /api/v1/admin/product-registration-batches/{batch_id}/qr-labels.pdf` with
repeated `product_ids` parameters to print selected existing product QR labels.
The PDF contains up to 12 A4 portrait labels per page and uses each product's
registered QR image and serial number.

Batch management supports `importer_name` and `submitted_by` text filters;
general search also matches both fields and product names. Batch status is
derived and cannot be manually changed. `POST /api/v1/admin/product-registration-batches/{batch_id}/submit`
moves eligible draft products into review. `POST /api/v1/admin/product-registration-batches/{batch_id}/approve`
validates every product and approves the entire batch atomically, while the `reject` action
requires a reason and applies only to pending-review products.
`GET /api/v1/admin/product-registration-batches/{batch_id}/approval-history`
returns the product-level actions with actor, timestamp, status transition, and
note.
