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

## Batch product registration

After updating the backend, apply database migrations with
`.\.venv\Scripts\python.exe -m alembic upgrade head`. Revision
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
