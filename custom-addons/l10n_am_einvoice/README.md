# Armenia E-Invoice (UBL 2.1)

Status: **0.1.16 (Phase 8) — DRAFT / local review only**

Local UBL 2.1 e-invoice generator for Armenian compliance.

> ⚠️ **DRAFT — NOT FOR FILING.** This module does **not**:
>
> - Contact the Armenian State Revenue Committee (SRC) e-invoice
>   platform.
> - Apply qualified e-Signature PKI.
> - Submit invoices.
>
> The generated UBL 2.1 XML is a draft. **CPA review** and
> **SRC schema validation** are required before any output of this
> generator is used in an official external filing/signing/upload
> process. Odoo does not perform that process.

What it does:

- Creates a ``l10n_am.einvoice.document`` record from a posted
  ``account.move`` (customer invoice) via the **Generate E-Invoice**
  wizard.
- Renders UBL 2.1 invoice XML locally (no network) using the
  ``l10n_am.einvoice.ubl`` generator.
- Persists the rendered XML in the document's ``raw_payload`` field
  with a SHA-256 ``xml_checksum`` for tamper-evidence.
- Persists explicit safety fields proving Odoo did not perform SRC
  schema certification, PKI signing, provider upload, or SRC submission.
- Tracks document state through
  ``draft → generated → signed_off → ready_for_upload → archived``.
- The generated `docs/odoo-armenia-tax-einvoice-review-package-latest.md`
  handoff keeps this local-only generator tied to the tax mapping and
  CPA/SRC approval gates before any future connector is enabled.
- The generated
  `docs/odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.md`
  catalog records the planned HayHashvapah MCP / taxservice.am connector
  contract while keeping every MCP, credential, signing, and submission
  path disabled by default.
- The generated
  `docs/odoo-armenia-taxservice-endpoint-discovery-catalog-latest.md`
  catalog records public Tax Service portal, user-guide PDF, and
  `invoiceService` WSDL metadata for connector review. It stores no
  response bodies and does not log in, invoke SOAP operations, read
  credentials, sign, submit, poll, cancel, post journals, or file returns.
- A disabled Odoo-side HayHashvapah MCP profile/request contract can
  prepare deterministic local payload JSON and SHA-256 checksums for
  reviewer handoff. It does not call an MCP server, store credentials,
  store private keys, sign, submit, poll, or cancel Tax Service
  documents.
- The disabled HayHashvapah MCP profile form acts as a no-call review cockpit:
  it opens private GitHub discovery, TaxService endpoint discovery,
  the private API adapter candidate, endpoint contracts, tool contracts,
  dry-run reviews, and adapter contract reviews without creating records,
  starting MCP, reading credentials, or calling taxservice.am.
- The `HayHashvapah MCP Tool Contracts` menu seeds the six expected MCP
  tools with JSON input/output schemas, checksums, disabled-by-default
  flags, and no-call/no-secret/no-posting safety guards.
- The `Import HayHashvapah Answer Preview` menu accepts the blank or
  privately filled connector answer-packet JSON and stores only validation
  metadata: payload hash, answer/evidence counts, readiness flags, missing or
  invalid key names, and unsafe-attempt flags. It does not store answer
  bodies, payload text, credentials, certificates, or private keys.
- The `HayHashvapah Answer Previews` menu gives reviewers a no-body status
  register for connector-contract, dry-run, sandbox, and live-review
  readiness while every MCP/taxservice action remains blocked.
- The disabled profile pins the discovered public fiscal-engine source
  repository, `https://github.com/SamStep74/A1-Localization-AM`, as
  review lineage only. This does **not** satisfy the exact MCP server
  repository, transport, tool-contract, credential, certificate, or SRC
  approval gates.
- The `HayHashvapah API Adapter Candidates` menu records the private
  HayHashvapah MAX app/API repository,
  `https://github.com/Armosphera/A1-SMB-HH-HY-MAX` at
  `4f1dac9bf4763b267e07ef5a222fdff95a307d6e`, as a blocked HTTP/API
  adapter candidate. It is deliberately separate from the MCP profile
  because no explicit MCP server entrypoint was found in that private app.
  The candidate does not call the private app, connect to taxservice.am,
  store credentials, sign, submit, post journals, or create records.
- The disabled profile and API adapter candidate now also expose an
  authenticated GitHub discovery snapshot in Odoo: current auth account
  `Armosphera`, visible repo counts `SamStep74=10` and
  `Armosphera=20` (`8` private), six unresolved direct HayHashvapah MCP
  repo probes, 302 inspected private-app blob paths, and zero explicit MCP
  paths inside the private MAX app. Direct reads of the private app confirm
  `src/config/env.ts` exposes mock/tiknik/signum e-invoice provider config
  and `src/lib/egress.ts` keeps outbound network blocked unless explicitly
  allowed. This evidence keeps the private app classified as a blocked
  HTTP/API adapter candidate until an exact MCP repo/server path or reviewed
  API adapter contract exists.
- The `HayHashvapah Private GitHub Discovery` menu rolls those private
  discovery signals into one read-only queue. It exposes direct MCP repo
  probes, the private MAX app/API candidate, Suite Local HayHashvapah app,
  connector-vault reference, Platform MAX reference, endpoint contracts,
  tool contracts, and answer-preview status as aggregate metadata rows. It
  stores no source bodies, secrets, credentials, certificates, private keys,
  response bodies, or tokens, and it cannot start MCP, call private APIs,
  connect to taxservice.am, clear owner gates, submit invoices, file returns,
  post journals, or create records.
- The API adapter candidate and contract-review forms also expose the
  private CRM MAX connector-vault reference
  `Armosphera/A1-SMB-CRM-HY-MAX@28bcdac5da896e4cbe9a661c409e207f3db997f1`
  as metadata-only evidence for config-vault, OAuth registry, and provider
  registry design. Odoo does not start OAuth, store tokens, read credentials,
  mutate provider registries, or make live calls from this reference.
- The disabled profile, API adapter candidate, and contract-review forms also
  expose the private `Armosphera/A1-Platform-MAX@b3cb33a128fad2d97aeb8878119360e035f1e531`
  platform/product/integration reference as metadata-only evidence: 75 paths
  inspected, 2 integration/product paths, 0 HayHashvapah paths, and 0 MCP paths.
  It is not treated as a runnable connector, MCP server, OAuth source, or
  approval-gate substitute.
- The `HayHashvapah API Endpoint Contracts` menu records 14 observed
  private MAX route contracts as read-only metadata. It separates
  dry-run/reference-safe routes such as `/healthz`, `/readyz`, `/docs`,
  invoice/tax/report reads, and trial-balance/VAT report reads from blocked
  state-changing or secret-generating routes such as invoice create/approve/send
  and API-key creation. These rows do not call the private app, read or store
  credentials, fetch response bodies, connect to taxservice.am, submit invoices,
  post journals, or create Odoo records.
- The `HayHashvapah API Dry-Run Reviews` menu links a prepared local
  HayHashvapah payload checksum to the safe endpoint contracts selected for
  adapter-contract review. It defaults to the eight `safe_for_dry_run_prepare`
  endpoints, stores no API response bodies, and rejects blocked, non-dry-run,
  state-changing, or secret-generating endpoints.
- The `HayHashvapah API Adapter Contract Reviews` menu packages the ready
  dry-run checksum, selected endpoint metadata, direct private app reference,
  and supporting `Armosphera/A1-Suite-Local-MAX/apps/hayhashvapah` evidence
  plus connector-vault/OAuth/provider-registry reference metadata into an
  owner/API contract review record. It stores no contract bodies, stores no
  response bodies, starts no MCP server, starts no OAuth flow, stores no
  tokens, clears no approval gates, and still blocks private API calls,
  taxservice.am calls, credentials, signing, submission, filing, posting, and
  accounting mutations.

State machine:

- **draft** — initial; no XML yet.
- **generated** — XML rendered; the form remains marked DRAFT and the
  XML remains local-review output only.
- **signed_off** — operator marked the XML internally reviewed;
  document is *still* not signed or submitted to SRC.
- **ready_for_upload** — operator marked the local review packet ready
  for external handoff; Odoo still performs no upload.
- **archived** — operator archived the internal review copy. This is
  not proof of SRC acceptance.

What it does NOT do (deferred to follow-up work):

- PKI signing inside Odoo.
- MCP calls, private HayHashvapah API calls, or direct upload to the SRC
  e-invoice platform.
- Upload to a commercial e-invoice provider inside Odoo.
- HayHashvapah/taxservice.am production submission, status polling,
  cancellation, or signature verification inside Odoo.
- Schema validation against the SRC-published UBL 2.1 overlay.
- Armenian-specific extension elements (e.g.,
  ``cac:AdditionalAttributes`` carrying SRC-specific codes).

Test coverage: the full Odoo module run reports 35 `l10n_am_einvoice`
tests with 0 failures and 0 errors.

Implementation modules:

- ``models/einvoice_document.py``: state machine and party/total fields.
- ``models/hayhashvapah_mcp.py``: disabled HayHashvapah MCP profile,
  public fiscal-engine source lineage, authenticated GitHub discovery
  snapshot, private HayHashvapah MAX API adapter candidate with pinned
  Fastify runtime entrypoint metadata, read-only private API endpoint
  contracts, API dry-run review records, disabled
  tool-contract schemas, read-only private GitHub discovery queue, local
  payload request, payload schema, no-body answer-preview intake, and
  blocked external actions.
- ``models/ubl_generator.py``: DRAFT UBL 2.1 XML emitter.
- ``data/hayhashvapah_mcp_profile.xml``: disabled seed connector profile,
  private API adapter candidate, private API endpoint contract rows, and
  disabled tool-contract schemas.
- ``wizard/einvoice_generate_wizard.py``: operator-triggered generation flow.
- ``reports/einvoice_report.py`` and ``reports/einvoice_report_views.xml``:
  report registration stubs.
- ``views/einvoice_views.xml``: list/form/menu surfaces, including the
  API dry-run review action from prepared HayHashvapah requests.
- ``security/ir.model.access.csv``: accounting-user access rules.
- ``tests/*``: post-install generator and safety tests.

Out of scope (deferred to v0.2.0):

- A real QWeb PDF report action/template pair.
- Bank-statement ↔ e-invoice line matching (could pull in work from
  the bank-import module via shared l10n_am_external_finance).
- Periodic external-process journal (operator upload remains outside
  Odoo unless a later approved adapter is designed).
- Cross-currency line pricing (the generator assumes one currency per
  document).
