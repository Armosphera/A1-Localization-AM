# A1 Suite, built on Odoo Community 19

Current package: **v1.0.0 production-pilot baseline; post-v1.0 development is unpromoted**

**Conclusion:** **A1 Suite, built on Odoo Community 19**, is an Armenian
on-premise ERP distribution with OCA-compatible extensions, A1 custom modules,
Armenian localization, import-only finance reporting, a local legacy ERP MCP
bridge, and a separate Armenian legal RAG MCP.

The package is designed so that official accounting remains in Armenian Software/Armsoft or the client’s current accounting package. Odoo is used for ERP operations, imports, reporting, dashboards, financial analysis, and management views only.

Armenian, English, and Russian are activated as the three default product
languages, in that display order. Module-owned and exact-graph catalogs remain
separately versioned and review-gated. High-quality natural Eastern Armenian is
a release requirement across UI text, PDFs, voice, copilot answers, and
customer-facing output; catalog coverage or machine translation alone is not a
quality certification.

The install graph may carry Odoo's `account` models as dependencies, but
`a1_suite_accounting_lockdown` hides their menus, strips mutation ACLs, blocks
native accounting/payment operations at the ORM boundary even for superuser,
and records value-free immutable audit evidence for every rejected attempt.
`purchase_stock`, `sale_stock`, and `stock_account` are admitted only through
`a1_suite_stock_account_lockdown`: they remain non-auto-installable while A1
keeps order, picking, and quantity flows and suppresses every native valuation,
cost-revaluation, analytic, and accounting write. `mrp_account` remains absent.

## Non-negotiable constraints

1. No Odoo Enterprise source code is used or copied.
2. Finance in Odoo is import-only/read-only for accounting data.
3. Armenian Software/Armsoft or the existing official accounting system remains the source of truth.
4. Legacy ERP integration starts as read-only discovery through a local MCP server.
5. Legal RAG is a separate MCP service and must cite source documents.
6. Real credentials must never be committed.
7. Local services must not be exposed directly to the public internet.
8. Voice transcription is local, listener-free, release-pinned, and must pass
   without a cloud speech provider or language model.
9. Natural Eastern Armenian quality is release-blocking. No Armenian-facing
   language tool is promoted from availability or self-reported metrics alone;
   it needs exact licensing, reproducible A1 evaluation, and the applicable
   native-review gate.

## Repository layout

```text
a1-suite/
├── addons_a1/                  # A1 custom Odoo modules
├── addons_oca/                 # pinned OCA repositories go here
├── connectors/                 # independently versioned read-only source connectors
├── docs/                       # architecture and implementation specs
├── mcp/                        # local MCP services
├── services/                   # owner-only optional local control-plane services
├── packaging/                  # deployment templates
├── rag/                        # legal RAG schemas and ingestion notes
├── scripts/                    # build/test/backup/import helpers
└── tests/                      # fixtures and acceptance tests
```

## First local development flow

```bash
cp .env.example .env
bash scripts/build.sh
bash scripts/test.sh
docker compose up -d
```

The developer stack creates PostgreSQL's `postgres` maintenance database only.
Create initialized Odoo databases in the `a1_` namespace (for example,
`a1_dev`) through the database manager or the install harness. The development
`dbfilter` rejects maintenance and accidentally created shell databases, while
the production on-premise renderer binds each site to its exact configured
database name.

The root `docker-compose.yml` remains a developer starter. The supported
deployment baseline is `packaging/onprem/docker-compose.onprem.yml`: exact Odoo
19 and PostgreSQL 16.14 digests, Docker secret files, read-only container roots,
an internal database network, a loopback-only Odoo frontend, host egress
firewall enforcement, and the locked Nginx/TLS site. Validate it with
`python3 scripts/validate_onprem_deployment.py validate`; follow
`packaging/onprem/README.md` for initialization and startup. Customer production
still requires the site-specific backup/restore certificate and remaining gates.

The signed distribution includes a separate native-Linux production-site DR
gate. `make a1-linux-site-certify` restores an actual quiesced backup into
fresh isolated volumes and emits owner-only evidence. The certifier must run
directly on a Linux VM or physical host, never inside a container or WSL; the
synthetic release engineering drill cannot replace this site check. See
`docs/backup_restore_dr_runbook.md`.

## Optional Armsoft source mirror

`connectors/a1_armsoft_mirror` is an independently versioned, read-only
incremental mirror for exact source-document and purchased-item traceability.
It inventories every source table, appends immutable row versions, links only
by Armsoft identities, and publishes a normalized read graph only after row,
journal, supplier-balance, invoice, product-line, and document-link controls
reconcile.

Armsoft intake is now a customer-selectable product design. Certified file
import and the private read-only SQL mirror are implemented. Accountant 9
online REST now has a checksummed, secret-safe, read-only, non-publishing
candidate with a disabled-by-default acquisition scheduler, and hybrid mode has
an exact control comparator. Both remain
unavailable for production until the exact customer entitlement, product/build,
mapping, full reconciliation, runtime, H5/rights, and signed activation gates
pass. An Armsoft administrator may create the key, but A1 runs with a dedicated
least-privilege user and an exact read method/path allowlist. A mode change
creates a new profile and full reconciliation baseline; there is no silent
failover. See `docs/armsoft_connection_modes.md`.

The owner-only `services/a1_armsoft_mcp` control plane and
`a1_suite_armsoft_trace` Odoo app expose status, explicit enqueue-only sync,
reconciliation, unmapped records, and supplier-to-item drill-down over local
stdio/Unix-socket boundaries. They do not modify the existing daily-journal
imports or create native Odoo accounting or valuation records. See
`SOURCE_SPEC.md`, `docs/armsoft_connection_modes.md`, and
`docs/runbooks/armsoft_source_mirror_operations.md`.

## Budgeting and dynamic cash flow

`a1_suite_budgeting` provides company-scoped budget scenarios, versions,
rolling forecasts, revisions, variance analysis over accepted external-finance
actuals, tier review, and final owner approval. `a1_suite_dynamic_cashflow`
adds reconciled 13/26/52-week and 12/18/24-month liquidity forecasts, creditor
and loan schedules, immutable source evidence, and bank-transaction actuals.
Approved plans remain immutable; corrections create linked revisions.

The cash-flow workbook importer is header-driven and supports configurable
Armenian, English, and Russian sheet/header aliases, including the familiar
creditor and loan schedule layout from the supplied operator template. Bank
files are accepted only through an exact certified read-only provider profile.
Ameriabank live API synchronization is prepared but disabled until the bank
supplies the customer entitlement, exact endpoint/schema, sandbox evidence,
IP allowlisting, and a local secret-store receipt. Credentials never belong in
Git, Odoo fields, chat, or fixtures. See
`docs/budgeting_cashflow_benchmark_and_contract.md`.

`connectors/a1_bank_readonly` validates that private onboarding evidence as a
canonical owner-only receipt. It accepts only GET allowlists, exact hashes,
bounded runtime controls, and a secret-store reference; it never reads the
credential, contacts the bank, or enables production. See
`docs/runbooks/ameriabank_readonly_onboarding.md`.

## Governed approvals

`a1_suite_approvals` provides reusable company-scoped requests with typed
fields, ordered reviewer groups, exclusive steps, bounded delegation, required
decision rationale, final-owner approval, immutable revisions, and SHA-256-bound
content and policy evidence. It uses the exact-pinned OCA
`base_tier_validation` foundation and contains no Enterprise source, arbitrary
server actions, or native accounting writes. See
`docs/a1_governed_approvals.md`.

## Governed configuration

`a1_suite_configuration` provides the safe Community-native alternative for
adding operational metadata. Configuration managers draft multilingual scalar
fields on an exact model allowlist; a separate configuration owner must approve
the SHA-256-bound revision before namespaced, company-dependent Odoo fields and
a fixed inherited form section are activated. Later revisions preserve field
identity and data, while retirement hides the view without deleting columns.

This is deliberately narrower than a generic low-code builder. It cannot create
models, relations, server actions, Python expressions, arbitrary XML, menus,
ACLs, or fields on accounting, payment, identity, or framework models. Armenian
and Russian catalogs cover the exact Odoo exporter identities. See
`docs/a1_governed_configuration.md`.

## Controlled documents and sign-off

`a1_suite_documents_sign` provides the default Community document-control
baseline: company-scoped folders and categories, immutable hash-bound file
versions, owner-only publication, exact-version internal sign-off, expiry and
supersession handling, and append-only hash-chained audit evidence. Armenian
and Russian catalogs cover the exact module export. It creates no native Odoo
accounting or valuation records.

The sign-off is an authenticated internal acknowledgement, not a qualified
electronic signature. No public token, external signer, portal route, OTP, or
certificate surface is enabled. The security-reviewed OCA `sign_oca` source
remains held outside every install graph; external or qualified signing needs a
separately certified trust-provider integration. See
`docs/a1_controlled_documents_sign.md`.

## Optional Armenian voice transcription

`services/a1_voice_stt` provides one Linux-only CLI for Telegram and WhatsApp
voice notes delivered through OpenClaw. An explicit Armenian locale routes to
the exact Apache-2.0 Armenian fine-tune
`Chillarmo/whisper-large-v3-turbo-armenian`, with full multilingual Whisper
large-v3 as the bounded fallback. Automatic, Russian, Arabic, and English
routing goes directly to the multilingual model so an Armenian-only checkpoint
cannot force Armenian-looking output for another language. No listener, cloud
STT endpoint, desktop companion, transcript store, or model download exists in
the runtime.

The compatibility tuple in `packaging/voice_stt_linux/lock.json` binds both
model artifacts to `whisper.cpp` 1.8.6 and a checksummed offline conversion
recipe. The OpenClaw template ships disabled. Customer production remains on
HOLD until native `linux/amd64` and `linux/arm64` binaries, the A1 Armenian
business-audio benchmark, and an owner-controlled deployment approval are all
bound into the release lock. See
`docs/runbooks/voice_stt_linux_operations.md`.

`services/a1_voice_wav_am` adds a separate, disabled-by-default WAV.am cloud or
on-prem evaluation adapter for Armenian STT and TTS. It requires WAV's
authenticated official API schema, an exact contract hash, an owner-only token file, and explicit data
classification approvals; it does not guess private web endpoints. The free
cloud credit is synthetic-test-only until commercial rights, customer data
processing, Eastern Armenian quality, and the exact provider tuple are signed.
See `docs/research/WAV_AM_A1_EVALUATION_20260719.md`.

## Optional Community copilot

`a1_suite_copilot` and `services/a1_copilot_gateway` provide a Community-native
A1 Copilot without Odoo Enterprise source or imitation code. The local gateway
works with every language model disabled, requires official-source citations
for legal answers, and exposes only curated Armsoft status, reconciliation,
supplier-balance, and source-trace tools. The sole write-like capability is an
owner-confirmed, idempotent request that enqueues the existing read-only Armsoft
synchronization; it never fetches inline or approves a publication.

Production legal RAG cannot be enabled by an environment boolean. It requires
a short-lived Ed25519 receipt bound to the exact customer identities, signed
A1 release tuple, reviewed corpus and source policy, deployed indexes, provider
route, production evaluation, and nine distinct evidence gates. The Linux unit
revalidates the complete binding before every start. See
`docs/runbooks/copilot_production_activation.md`.

Odoo conversations and messages are company/user scoped and immutable after
creation. Audit records contain request/result hashes, not prompt or result
values. `services/a1_telegram_bridge` provides the disabled-by-default DM-only,
long-poll Telegram edge, optional local voice sidecars, and a short-lived
customer/bot/release/evidence-bound Ed25519 production certifier with systemd
preflight.
`services/a1_whatsapp_bridge` provides a separate signed-webhook candidate with
an immutable retention-bounded inbox, exact WABA/phone/sender identity, a
separate model-off worker, Meta Graph API `v25.0` lock, and customer-bound
Ed25519 registration and production receipts. Both providers remain disabled
until each customer completes provider registration, sender mapping,
retention/privacy review, local bridge identity, native-Linux certification,
secret custody, and owner activation. Provider and bank credentials never
belong in Odoo fields, chat, Git, fixtures, or audit logs. See
`docs/runbooks/telegram_bridge_onboarding.md` and
`docs/runbooks/whatsapp_cloud_api_onboarding.md` for the channel boundaries.

`services/a1_agent` is the model-off multilingual edge used by approved local
and messaging bridges. It maps Armenian, English, Russian, or Arabic requests
to one typed Copilot capability, requires an exact document identity for
traces, and keeps Armsoft synchronization behind a separate owner-confirmed
idempotent command. It opens no listener and inherits the gateway's company,
user, role, channel, and Unix-peer controls. See
`docs/agents/A1_AGENT_POLICY.md`.

## Local A1 operational agent

`services/a1_agent` adds a model-off, Armenian-first agent over the existing
Copilot Unix gateway. It converts plain Armenian, English, Russian, or Arabic requests
into one allowlisted typed capability and returns a stable response containing
`status`, `summary`, `next_actions`, and `artifacts`. It can be used
interactively in a terminal or through `--json` by an approved local bridge.

The agent is read-only by default. Natural language cannot start an Armsoft
synchronization; a Copilot Owner must use a separate confirmed idempotent
command, which only queues the existing read-only job. The agent adds no public
listener, no unrestricted ORM/shell/SQL tool, and no native Odoo accounting
write path. See `services/a1_agent/README.md` and
`docs/agents/A1_AGENT_POLICY.md`.

## Current deliverable status

The immutable `v1.0.0` tag is the approved production-pilot baseline under the
published known limits; it is not an unrestricted production release. The
current worktree also contains separately governed post-v1.0 development
candidates that are absent from that tag and must not be packaged or presented
as `v1.0.0`. The baseline and current development graph contain:

- architecture documents;
- Odoo A1 module skeletons;
- import-only finance model skeleton;
- Armenian COA reference model, reviewed seed classes, and a hash-bound 961-row full candidate;
- Odoo/OCA Armenian translation audit and fallback plan;
- OCA Enterprise-parity candidate matrix;
- ARLIS N 39-Ն COA extraction specification;
- offline-first ARLIS parser, deterministic source-anomaly review packet, signed promotion gate, and tests;
- legacy ERP MCP discovery checklist;
- legal RAG MCP skeleton and answer contract;
- Codex-ready implementation prompt.
- offline Armsoft/Armenian Software journal validator;
- optional immutable Armsoft source mirror and owner-only trace cockpit;
- governed budgeting, rolling forecasts, external-ledger variance analysis,
  and owner approval with immutable revisions;
- dynamic cash-flow planning from creditor/loan workbooks and reconciled
  read-only bank evidence, with live Ameriabank API activation held closed;
- reusable governed approvals with ordered review, bounded delegation,
  final-owner control, immutable evidence, and company-scoped RBAC;
- controlled document folders, immutable file versions, owner publication,
  authenticated internal sign-off, and hash-chained audit evidence;
- optional local Armenian-first voice transcription with a deterministic
  Whisper large-v3 fallback and fail-closed OpenClaw profile;
- optional Community-native A1 Copilot with citation-first legal RAG, curated
  Armsoft tools, immutable local evidence, and disabled-by-default messaging
  channel contracts;
- default authentication hardening with exact-pinned inactive-session expiry,
  Unicode passphrases, hash-locked common-password denial, and edge throttling;
- enforced native-accounting lockdown with durable blocked-attempt audit;
- guarded Sales/Purchase/Warehouse operations with zero native valuation rows;
- guarded Community Manufacturing/Maintenance/Repair with audited BOM changes,
  quantity movement, and zero native finance/valuation rows;
- optional Beta OCA Quality inspections, isolated from the default profile;
- stable OCA Helpdesk and Field Service plus Community Project/Timesheets in a
  guarded default profile, with prerelease extensions isolated as optional;
- Armenian `.po` QA validator;
- Odoo JSON-2 client foundation;
- ASP.NET WebForms legacy ERP adapter scaffold behind explicit env gates;
- Legal RAG citation store scaffold.

- supervised LAN discovery probe for ASP.NET WebForms-style legacy ERP pages;
- strict redaction for hidden fields, tokens, PII and sample values;
- source-to-Odoo field mapping template generator and validator;
- non-accounting Odoo staging payload builder and validator;
- v0.5 local discovery and Odoo staging UAT runbooks.

## Security note

The internal ERP URL may be configured in `.env`, but the real password must not be stored in this repository. The initial service account password should be rotated after the discovery prototype. See `docs/a1_authentication_hardening.md` for the default password, session, and rate-limit controls.

## Deliverable 002

The v0.2 package adds implementation specifications for Armenian translation audit, OCA parity gating, ARLIS chart-of-accounts extraction, Legacy ERP MCP discovery, and Legal RAG MCP. Run `bash scripts/test.sh` from any directory to execute skeleton checks.

## Deliverable 003

The v0.3 package adds offline finance import validation, Armenian translation QA, Odoo JSON-2 client scaffolding, safe ASP.NET WebForms discovery helpers for the local ERP MCP, and a Legal RAG citation store. Run `bash scripts/test.sh` from the repository root to execute offline validation checks.


## Deliverable 004

The v0.4 package adds CSV/XML/XLSX finance import adapters, a generic multi-format validator, two-sided immutable reporting-ledger projection, Odoo wizard support for daily journal files, JSON-2 staging methods in `a1_legacy_bridge`, gated MCP tools for Odoo staging, and an ARLIS COA review workflow. Run `bash scripts/test.sh` from the repository root to execute v0.4 validation checks.


## Deliverable 005

The v0.5 package adds the first operator-run LAN discovery toolchain: redacted HTML/page-structure probe, field map generator, field map validator, non-accounting Odoo staging payload builder, staging payload validator, MCP adapter factory cleanup, and runbooks for local discovery plus Odoo staging UAT. Run `bash scripts/test.sh` from the repository root to execute v0.5 validation checks.
