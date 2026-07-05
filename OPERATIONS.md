# OPERATIONS.md — Running the Odoo Arm Project

This runbook is the single entry point for someone picking up the
project. It covers: dev environment setup, the three tool scripts,
per-module usage, common workflows, troubleshooting, and operator
actions.

> For the project's safety story and the "why" behind each module,
> see [`custom-addons/REVIEW.md`](custom-addons/REVIEW.md) (cross-module
> AI-first-engineering review).
>
> For per-module "what it does" and "how to use", see each module's
> `README.md` under `custom-addons/<module>/`.
>
> For the test count, module versions, and known follow-ups, see
> [`CHANGELOG.md`](CHANGELOG.md).

## 1. Project layout

```
Odoo Arm/
├── upstream/odoo/                  # Odoo 19.0 community source (shallow clone)
├── custom-addons/                  # the 9 l10n_am_* modules
│   ├── l10n_am/                    # chart + taxes + fiscal positions
│   ├── l10n_am_external_finance/   # TB/GL importer (read-only)
│   ├── l10n_am_ai/                 # provider facade + Gemma 4 E2B
│   ├── l10n_am_bank_import/        # CAMT.052 / MT940 / Armenian CSV
│   ├── l10n_am_tax/                # VAT / profit / withholding PDFs (DRAFT)
│   ├── l10n_am_einvoice/           # UBL 2.1 generator (DRAFT)
│   ├── l10n_am_release/            # release manifest + health rollup
│   ├── l10n_am_demo/               # end-to-end cross-module demo
│   └── l10n_am_oc/                 # operator checklist tracker
├── tools/
│   ├── ci.sh                       # full build-and-test pipeline
│   ├── smoke.sh                    # post-upgrade verify
│   ├── release.sh                  # release automation
│   └── odoo_armenia_sync_check.py  # repo-vs-disk sync check
├── compose.yaml                    # Postgres 17 + Odoo 19.0 dev stack
├── CHANGELOG.md                    # per-module versions + test counts
├── REVIEW.md                       # cross-module safety review
├── README.md                       # workspace overview
└── OPERATIONS.md                   # this file
```

## 2. Quick start (one-shot dev setup)

Assumes a Mac / Linux with Docker. Tested on macOS 14 + Docker Desktop.

```bash
# 1. Clone (shallow, Odoo source is 1.3 GB)
git clone <repo> odoo-arm
cd odoo-arm

# 2. Bring up the dev stack
docker compose up -d

# 3. Verify Odoo is responsive
open http://127.0.0.1:8069
# default admin password: admin (set in compose.yaml)

# 4. Install the 9 l10n_am_* modules
docker compose run --rm odoo odoo -d odoo_armenia_dev \
    -i l10n_am,l10n_am_external_finance,l10n_am_ai,l10n_am_bank_import,\
l10n_am_tax,l10n_am_einvoice,l10n_am_release,l10n_am_demo,l10n_am_oc \
    --stop-after-init --no-http
```

After step 4, log in to Odoo, go to **Settings → Apps**, and verify
"Release & Health", "Demo", "Tax Returns", "Operator Checklist",
"E-Invoice", "Bank Statements", "AI Copilot", "External Finance",
"Armenia - Accounting" all appear in the apps list as installed.

## 2.5. Production deployment (Docker Desktop)

For a real production deployment (vs. the dev stack at `compose.yaml`),
the project ships a separate production compose file and a deploy
script that bakes the 9 modules into a custom image.

```bash
tools/deploy.sh                  # full deployment
tools/deploy.sh --build-only    # just build the image (odoo-arm:dev)
tools/deploy.sh --down          # tear down (preserves data)
tools/deploy.sh --clean         # tear down AND delete volumes (DESTRUCTIVE)
```

**What `tools/deploy.sh` does**:
1. Verifies Docker is reachable (Docker Desktop running).
2. Builds `odoo-arm:dev` from the project's `Dockerfile` (which is
   the official `odoo:19.0` image + the 9 `l10n_am_*` modules
   pre-installed at `/mnt/extra-addons/`).
3. Generates `secrets/db_password.txt` and `secrets/odoo_admin_password.txt`
   if absent.
4. Writes a `tools/caddy/Caddyfile` (HTTP/HTTPS reverse proxy, self-signed
   dev cert) if absent.
5. Brings up `compose.prod.yaml` (Postgres 17 + custom `odoo-arm:dev` +
   caddy reverse proxy).
6. Waits for Odoo to be ready at `http://127.0.0.1:8069`.
7. Prints the URL + admin credentials (truncated, see `secrets/` for full).

**Production compose file** (`compose.prod.yaml`):
- Uses `odoo-arm:dev` (not generic `odoo:19.0`); modules are baked in.
- Drops dev-only flags: `--dev=reload,qweb,xml` is **off**.
- Sets `WITHOUT_DEMO=True` (no demo data on prod).
- Uses Docker secrets for `db_password` and `odoo_admin_password`
  (not environment variables).
- Adds a Caddy reverse proxy on `:80` and `:443` in front of Odoo.
- Mounts separate named volumes: `odoo-prod-db-data`,
  `odoo-prod-web-data`, `odoo-prod-logs`, `caddy_data`, `caddy_config`.
- Adds healthcheck for the database.

**Pre-requisites**:
- The custom image must be built first:
  ```
  docker build -t odoo-arm:dev -f Dockerfile .
  ```
- `secrets/db_password.txt` and `secrets/odoo_admin_password.txt` must
  exist (the deploy script generates them if absent).

**Operating the prod stack**:
- Tail logs: `docker compose -f compose.prod.yaml logs -f odoo`
- Inspect logs dir on host: `ls -la` (mounted to `odoo-prod-logs` volume)
- Tear down (preserves data): `tools/deploy.sh --down`
- Tear down (DESTRUCTIVE): `tools/deploy.sh --clean` (deletes volumes)

**Production deploy URL**: `http://127.0.0.1:80` (via Caddy) or
`https://127.0.0.1:443` (self-signed dev cert; bring your own real
TLS for production-grade deployment).

## 3. The three tool scripts

### `tools/ci.sh` — full pipeline

```
boot compose stack
  → cross-module upgrade of all 9 l10n_am_* modules
  → per-module tests (--test-tags=/<module>)
  → cross-module integration tests
    (l10n_am_external_finance/tests/test_integration.py)
  → full cross-module smoke
```

Use for full CI / pre-merge validation. Exit codes map to failure
stages (0 = pass, 1-5 = fail).

```bash
tools/ci.sh                  # full pipeline
tools/ci.sh --module X       # one module only
tools/ci.sh --skip-smoke     # no full smoke
```

### `tools/smoke.sh` — post-upgrade verify

```
pre-release smoke only
  → if --module X, only that module
  → if --quick, just one module
  → otherwise, full cross-module smoke
```

Use for the operator's "I just upgraded; is everything still green?"
check. Fast, no per-module detail.

```bash
tools/smoke.sh                 # full cross-module smoke
tools/smoke.sh --module X      # one module
tools/smoke.sh --quick         # upgrade + 1 module
```

### `tools/release.sh` — release automation

```
working tree clean check
  → pre-release smoke (the cross-module upgrade + tests)
  → read latest l10n_am.release snapshot record
  → optional git tag
```

Use for cutting a real version. The Odoo step reads the most recent
release record so the operator can confirm "yes, this is the
snapshot I want to release" before tagging.

```bash
tools/release.sh                  # dry-run preview
tools/release.sh --tag            # also create git tag
tools/release.sh --version v0.2.0 # explicit version
```

## 4. Workflows

### 4.1 Take a release snapshot

1. Open Odoo UI → **Accounting → Release & Health → Take Project Snapshot**
2. Fill in name + version, click **Run**
3. Open the new record (under **Releases**)
4. Verify per-module manifest versions + file counts + test counts
5. Mark state: `ready` (CPA-reviewed) or `blocked`

### 4.2 Test the demo end-to-end

1. Open Odoo UI → **Accounting → Demo → Run End-to-End Demo**
2. The wizard walks the 6 cross-module flow steps (chart load, TB,
   bank statement, tax return, e-invoice, AI default-blocking) and
   records each result
3. Open the new record under **Demo Runs**
4. Verify all 6 step flags are `True` for a clean run

### 4.3 Use the AI copilot facade

1. Install an Armenian LLM backend (default seed is a placeholder)
2. Open Odoo UI → **Accounting → Armenian AI / Backend Candidates**
3. Mark the candidate as `approved` and `model_calls_allowed=True`
4. Hit **AI Copilot** in the Accounting menu → write a question
   (in Armenian, Russian, or English)
5. Verify the response is non-empty and references the source

The provider refuses to call any backend with `model_calls_allowed=False`
or `network_allowed=False` (default). The first call returns
`blocked_by_policy`; the operator must explicitly enable the
backend before any model is invoked.

### 4.4 Import a bank statement

1. Download a CAMT.052 (XML) or MT940 (text) from your bank's
   internet-banking portal
2. Open Odoo UI → **Accounting → Bank Statements → Import Bank
   Statement**
3. Select the bank-statement profile
4. Upload the file
5. Review the parsed lines under **Bank Statements → Lines**
6. Confirm the line totals match the bank statement

The CAMT.052 parser is XXE-safe (`defusedxml` preferred; stdlib
fallback explicitly forbids DTD + external entities).

### 4.5 Submit a tax return (DRAFT)

1. Open Odoo UI → **Accounting → Tax Returns**
2. Click **Compute VAT Return** (or Profit / Employee Withholding)
3. Fill in period_start, period_end
4. Click **Run** — the wizard creates a `l10n_am.tax.return` record
   in `computed` state
5. Review the line items
6. **Mark Reviewed** (state → reviewed)
7. PDF report available via the `state` field button or the standard
   "Print" menu

The 20% VAT / 18% profit / 21.4% employee withholding rates are
**DRAFT placeholders**. Verify against the current Armenian Tax
Code before filing. The PDFs carry a "DRAFT — NOT FOR FILING"
watermark on every page until state = `reviewed`, and the watermark
stays even after review.

### 4.6 Generate a DRAFT e-invoice

1. Open Odoo UI → **Accounting → E-Invoice**
2. Click **Generate E-Invoice**
3. Pick a posted customer invoice (`move_type=out_invoice`,
   `state=posted`)
4. Click **Run** — the wizard creates a `l10n_am.einvoice.document`
   with `raw_payload` set to the UBL 2.1 XML
5. Verify the XML in the form view's "UBL 2.1 XML" tab
6. Mark `signed_off` after offline PKI signing
7. Mark `ready_for_upload` after verifying the operator's
   commercial e-invoice service provider
8. Mark `archived` after the upload completes

The module **does not** generate signed XML, contact SRC, or upload.
Operators sign externally (qualified e-Signature from a commercial
CA) and upload through their chosen service provider.

## 5. Dev environment details

- **Postgres**: 17 (in compose.yaml)
- **Odoo**: 19.0 (in compose.yaml, official image)
- **Python deps**: managed by Odoo image (no custom pip)
- **Disk**:
  - `~/.cache/autoresearch/` / `~/.cache/nanochat/` — not used by this
    project (Karpathy training is not part of the workflow)
  - `upstream/odoo/` — 1.3 GB; `.gitignore`d, do not commit
  - `compose.yaml` defines the dev stack; rebuild with
    `docker compose build` if you change it

## 6. Common error patterns

| Symptom | Cause | Fix |
|---------|-------|-----|
| `tools/ci.sh` fails step 3 (upgrade) | DB not reachable | `docker compose logs db`; check `~/.cache`/ports |
| `tools/ci.sh` fails step 4 (per-module tests) | A test references a phantom model | `git status`; check for pre-existing test files referencing a vendor that's been excluded from the project; remove them with `git rm` if authorized |
| Cross-module smoke shows 22 inflated tests | Pre-existing test files referencing excluded vendor | `git rm <files>` (cleanup in next commit, with your authorization) |
| `l10n_am.chart.load.proof` model has no table | Old migration / partial install | `docker compose run --rm odoo odoo -d odoo_armenia_dev -u l10n_am --stop-after-init --no-http` to upgrade |
| AI provider returns `blocked_by_policy` | Default flags; operator must explicitly enable the backend | `Accounting → Armenian AI / Backend Candidates` → mark `approved` + `model_calls_allowed=True` |
| Search for `Hayhashvapah` raises 22 phantom tests | Same as above | cleanup (see prior bullet) |
| `l10n_am_einvoice` UBL generator raises UserError on a draft invoice | The generator only accepts posted moves | post the invoice, then retry |

## 7. Operator action items (from `custom-addons/REVIEW.md`)

| Item | Owner | When |
|------|--------|------|
| CPA chart signoff on `l10n_am` | CPA | Before production release |
| CPA review of `l10n_am_tax` rates (20% / 18% / 21.4%) | CPA | Before production release |
| SRC e-invoice spec validation on `l10n_am_einvoice` | SRC liaison | Before production release |
| `l10n_am_tax` account selection: bind to `account.account.tag` | Developer | After CPA signoff |
| Cleanup of pre-existing phantom files referencing excluded vendor | Developer | Now (after authorization) |
| OCA submission prep (`CONTRIBUTING.md`, `LICENSE`, PR template) | Maintainer | Before community release |
| Production deployment | Operator | After CPA + SRC + OCA signoff |

## 8. When to use which script

| Goal | Script |
|------|--------|
| Full pipeline (boots, upgrade, per-module tests, integration tests, smoke) | `tools/ci.sh` |
| Verify everything is still green after an upgrade | `tools/smoke.sh` |
| Cut a real version (operator signs off, then `git tag v0.2.0`) | `tools/release.sh --tag --version v0.2.0` |
| Periodic sync check (read-only) | `python3 tools/odoo_armenia_sync_check.py` |
| One module only | any of the above with `--module X` |
| Quick sanity (one module, no upgrade) | `tools/smoke.sh --quick` |

## 9. Where to read more

- `custom-addons/REVIEW.md` — cross-module AI-first-engineering review (the "why" of each module's design).
- `custom-addons/<module>/README.md` — per-module "what it does" + tests + DRAFT markers.
- `CHANGELOG.md` — per-module versions + the most accurate test counts.
- `README.md` — workspace overview.
- `docs/odoo-armenia-*.md` — implementation plan + module catalog + sync check (auto-generated by `tools/odoo_armenia_sync_check.py`).
