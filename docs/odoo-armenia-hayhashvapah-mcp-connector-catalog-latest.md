# Odoo Armenia HayHashvapah MCP Connector Catalog

Generated: `2026-07-05T14:32:13.955256+00:00`
Schema: `odoo_armenia_hayhashvapah_mcp_connector_catalog.v1`
Catalog status: `pass`
Integration status: `blocked_pending_exact_mcp_or_api_adapter_contract`

## Summary

- Public references recorded: `6`
- Fiscal engine source repo pinned: `true`
- Fiscal engine source repo: `https://github.com/SamStep74/A1-Localization-AM`
- Owner-reported MCP available on SamStep74 GitHub: `true`
- GitHub auth account: `Armosphera`
- GitHub visible repo counts: `Live gh metadata refresh visible repositories: 30 total (22 public, 8 private); SamStep74 visible repos: 10; SamStep74 bounded HayHashvapah product candidates remain 5 (4 private, 1 public); Armosphera visible repos: 20 (8 private, 12 public); path probes resolved 6/6 with 0 MCP paths.`
- Live GitHub discovery artifact ready: `true`
- Live GitHub discovery artifact: `docs/odoo-armenia-hayhashvapah-github-live-discovery-latest.json`
- Live GitHub repositories visible: `30` total, SamStep74 `10`, Armosphera `20`.
- Live GitHub MCP repo/path hits: repos `0`, search `0`, paths `0`.
- SamStep74 HayHashvapah candidates visible: `5`
- SamStep74 private HayHashvapah candidates visible: `4`
- SamStep74 private clone access available locally: `false`
- SamStep74 exact MCP server path verified: `false`
- SamStep74 access-preflight repo: `SamStep74/HayHashvapah-iOS-iPadOS-macOS@main`
- Private HayHashvapah MAX app repo discovered: `true`
- Private HayHashvapah MAX app ref: `Armosphera/A1-SMB-HH-HY-MAX@4f1dac9bf4763b267e07ef5a222fdff95a307d6e`
- Private HayHashvapah runtime framework: `Fastify TypeScript API`
- Private HayHashvapah runtime review status: `metadata_review_only`
- Private app contains MCP server entrypoint: `false`
- Private app tree path count: `302`
- Private app MCP code-hit count: `0`
- Private suite HayHashvapah app ref: `Armosphera/A1-Suite-Local-MAX@af8413b384299cb5292b066241dc5e7fedd6ace1`
- Private suite HayHashvapah app path: `apps/hayhashvapah`
- Private suite HayHashvapah app path count: `28`
- Connector-vault reference ref: `Armosphera/A1-SMB-CRM-HY-MAX@28bcdac5da896e4cbe9a661c409e207f3db997f1`
- Connector-vault integration/MCP paths: `56` / `0`
- Platform MAX reference ref: `Armosphera/A1-Platform-MAX@b3cb33a128fad2d97aeb8878119360e035f1e531`
- Platform MAX integration-product/MCP/HayHashvapah paths: `2` / `0` / `0`
- Platform MAX review status: `metadata_review_only`
- API adapter candidate status: `blocked_pending_http_api_adapter_contract_review`
- API adapter proposed transport: `http_api`
- API adapter calls enabled: `false`
- API endpoint contracts: `14`
- API endpoint dry-run references: `8`
- API endpoint blocked routes: `4`
- API dry-run review status: `local_payload_endpoint_contract_review_ready`
- API dry-run review default endpoints: `8`
- API dry-run review stores response bodies: `false`
- API adapter contract review status: `ready_for_owner_review_when_dry_run_ready`
- API adapter contract review approval: `blocked_pending_owner_review`
- API adapter contract review starts MCP: `false`
- API adapter contract review clears owner gates: `false`
- Current GitHub auth resolves exact MCP repo: `false`
- MCP server repo discovered: `false`
- Required MCP tools: `6`
- Disabled-by-default MCP tools: `6`
- Exact MCP repo URL required: `true`
- Odoo blocked methods: `3` / `3`
- Odoo safety fields: `6`
- Odoo MCP connector models present: `true`
- Odoo MCP tool contract model present: `true`
- Odoo MCP answer preview model/wizard present: `true`
- Odoo MCP answer preview safety fields: `18`
- Odoo MCP answer preview no-body guard present: `true`
- Odoo MCP answer preview tests present: `true`
- Seeded MCP tool contracts: `6`
- Odoo MCP tool schema guard present: `true`
- Odoo payload tool contract reference present: `true`
- Odoo fiscal source fields present: `true`
- Odoo payload source lineage present: `true`
- Odoo private app source fields present: `true`
- Odoo private app payload lineage present: `true`
- Odoo connector-vault reference fields/views/tests present: `true` / `true` / `true`
- Odoo Platform MAX reference fields/views/tests present: `true` / `true` / `true`
- Odoo payload Platform MAX lineage present: `true`
- Odoo API adapter candidate model present: `true`
- Odoo API adapter candidate views present: `true`
- Odoo API adapter candidate seed count: `1`
- Odoo API adapter runtime entrypoint fields/views/tests present: `true` / `true` / `true`
- Odoo API adapter no-call guard present: `true`
- Odoo API adapter candidate tests present: `true`
- Odoo API endpoint contract model present: `true`
- Odoo API endpoint contract views present: `true`
- Odoo API endpoint contract seed count: `14`
- Odoo API endpoint contract no-call guard present: `true`
- Odoo API endpoint contract tests present: `true`
- Odoo API endpoint contract read-only access present: `true`
- Odoo API dry-run review model present: `true`
- Odoo API dry-run review views present: `true`
- Odoo API dry-run review access present: `true`
- Odoo API dry-run review safety fields: `14`
- Odoo API dry-run review no-call guard present: `true`
- Odoo API dry-run review tests present: `true`
- Odoo API adapter contract review model present: `true`
- Odoo API adapter contract review views present: `true`
- Odoo API adapter contract review access present: `true`
- Odoo API adapter contract review safety fields: `24`
- Odoo API adapter contract review no-call guard present: `true`
- Odoo API adapter contract review tests present: `true`
- Odoo MCP payload schema: `odoo_armenia_hayhashvapah_einvoice_payload.v1`
- Odoo MCP focused tests present: `true`
- Odoo network-client hits: `0`
- Tax/e-invoice review: `pass` / `blocked_pending_cpa_src_review`
- Tax/e-invoice answers: `0` / `9`
- Production blockers: `7`

## Required MCP Tools

| Tool | Phase | Enabled By Default | Purpose |
| --- | --- | --- | --- |
| `hayhashvapah.einvoice.validate` | `dry_run` | `false` | Validate Odoo invoice payload against HayHashvapah/SRC structural rules. |
| `hayhashvapah.einvoice.prepare` | `dry_run` | `false` | Prepare deterministic export payload and checksum without signing or submission. |
| `hayhashvapah.taxservice.submit` | `production_only` | `false` | Submit an approved signed e-invoice package to taxservice.am. |
| `hayhashvapah.taxservice.status` | `production_only` | `false` | Fetch official Tax Service status for a previously submitted package. |
| `hayhashvapah.taxservice.cancel` | `production_only` | `false` | Cancel or void a submitted package when the approved Tax Service flow allows it. |
| `hayhashvapah.signature.verify` | `review` | `false` | Verify detached signature/certificate evidence without storing private keys. |

## Private API Adapter Candidate

- Candidate status: `blocked_pending_http_api_adapter_contract_review`
- Repo: [Armosphera/A1-SMB-HH-HY-MAX@4f1dac9bf4763b267e07ef5a222fdff95a307d6e](https://github.com/Armosphera/A1-SMB-HH-HY-MAX)
- Default branch: `main`
- Head SHA: `4f1dac9bf4763b267e07ef5a222fdff95a307d6e`
- Runtime framework: `Fastify TypeScript API`
- Package name: `a1-smb-hh-hy-max`
- Package manifest: `package.json`
- Server entrypoint: `src/server.ts`
- App factory: `src/app.ts`
- OpenAPI docs route: `/docs`
- Local docs URL: `http://localhost:8090/docs`
- Dev/start commands recorded: `npm run dev` / `npm run start`
- Runtime review status: `metadata_review_only`
- Discovery observed at: `2026-07-05`
- Discovery auth account: `Armosphera`
- Discovery visible repo counts: `Live gh metadata refresh visible repositories: 30 total (22 public, 8 private); SamStep74 visible repos: 10; SamStep74 bounded HayHashvapah product candidates remain 5 (4 private, 1 public); Armosphera visible repos: 20 (8 private, 12 public); path probes resolved 6/6 with 0 MCP paths.`
- Live discovery artifact: `docs/odoo-armenia-hayhashvapah-github-live-discovery-latest.json`
- Live discovery ready: `true`
- Live discovery artifact SHA-256: `e9ae7225292f7711a81e5dfb70ff09afb9c7ff1da42678054254cfc4d85d1b0c`
- Tree path count: `302`
- MCP code-hit count: `0`
- Proposed transport: `http_api`
- Contains MCP server entrypoint: `false`
- Odoo model: `l10n_am.einvoice.api.adapter.candidate`
- Seed XML ID: `l10n_am_einvoice.hayhashvapah_max_api_adapter_candidate`
- Dry-run payload only: `true`
- Requires owner/tool/credential/SRC review: `true` / `true` / `true` / `true`
- Calls enabled: `false`
- Connects to taxservice.am: `false`
- Stores credentials/private keys: `false` / `false`
- Signs/submits/posts/creates records: `false` / `false` / `false` / `false`
- Connector-vault reference: `Armosphera/A1-SMB-CRM-HY-MAX@28bcdac5da896e4cbe9a661c409e207f3db997f1`
- Connector-vault paths integration/MCP: `56` / `0`
- Connector-vault status: `metadata_review_only`
- Platform MAX reference: `Armosphera/A1-Platform-MAX@b3cb33a128fad2d97aeb8878119360e035f1e531`
- Platform MAX paths integration-product/MCP/HayHashvapah: `2` / `0` / `0`
- Platform MAX status: `metadata_review_only`

Endpoint contracts:

| Method | Route | Role | Adapter Use | Review | Dry-run Ref | Source |
| --- | --- | --- | --- | --- | --- | --- |
| `GET` | `/healthz` | `health_check` | `candidate_dry_run_reference` | `contract_review_required` | `true` | `src/app.ts:129` |
| `GET` | `/readyz` | `health_check` | `candidate_dry_run_reference` | `contract_review_required` | `true` | `src/app.ts:130` |
| `GET` | `/docs` | `openapi_docs` | `candidate_dry_run_reference` | `contract_review_required` | `true` | `src/app.ts:57-92` |
| `GET` | `/api/invoices` | `invoice_read` | `future_read_only_review` | `contract_review_required` | `true` | `src/modules/invoices/routes.ts:68` |
| `GET` | `/api/invoices/:id` | `invoice_read` | `future_read_only_review` | `contract_review_required` | `true` | `src/modules/invoices/routes.ts:85` |
| `POST` | `/api/invoices` | `invoice_state_change` | `blocked_state_change` | `blocked_unsafe_for_odoo` | `false` | `src/modules/invoices/routes.ts:98` |
| `POST` | `/api/invoices/:id/approve` | `invoice_state_change` | `blocked_state_change` | `blocked_unsafe_for_odoo` | `false` | `src/modules/invoices/routes.ts:114` |
| `POST` | `/api/invoices/:id/send` | `invoice_state_change` | `blocked_state_change` | `blocked_unsafe_for_odoo` | `false` | `src/modules/invoices/routes.ts:127` |
| `GET` | `/api/invoices/export.csv` | `invoice_export` | `future_read_only_review` | `contract_review_required` | `false` | `src/modules/invoices/routes.ts:279` |
| `GET` | `/api/tax-codes` | `tax_reference` | `future_read_only_review` | `contract_review_required` | `true` | `src/modules/tax/routes.ts:42` |
| `GET` | `/api/reports/trial-balance` | `report_read` | `future_read_only_review` | `contract_review_required` | `true` | `src/modules/reports/routes.ts:190` |
| `GET` | `/api/reports/vat-return` | `report_read` | `future_read_only_review` | `contract_review_required` | `true` | `src/modules/reports/routes.ts:309` |
| `GET` | `/api/api-keys/scopes` | `credential_admin` | `metadata_only` | `contract_review_required` | `false` | `src/modules/apikeys/routes.ts:88` |
| `POST` | `/api/api-keys` | `credential_admin` | `blocked_secret_flow` | `blocked_unsafe_for_odoo` | `false` | `src/modules/apikeys/routes.ts:100` |

Private API app paths:

- `package.json`
- `README.md`
- `src/server.ts`
- `src/app.ts`
- `src/config/env.ts`
- `src/lib/egress.ts`
- `src/modules/tax/routes.ts`
- `src/modules/invoices/routes.ts`
- `src/modules/ai/routes.ts`
- `src/lib/rag.ts`
- `.env.example`

## API Dry-Run Review

- Review status: `local_payload_endpoint_contract_review_ready`
- Odoo model: `l10n_am.einvoice.api.dry.run.review`
- Odoo action: `l10n_am_einvoice.einvoice_api_dry_run_review_action`
- Request action method: `action_prepare_api_dry_run_review`
- Default endpoint count: `8`
- Default endpoint policy: `safe_for_dry_run_prepare_only`
- Payload schema: `odoo_armenia_hayhashvapah_einvoice_payload.v1`
- Payload storage policy: `checksum_only_review_record`
- Response storage policy: `no_response_body_storage`
- Ready state: `ready_for_contract_review`
- Calls private API/MCP/taxservice: `false` / `false` / `false`
- Stores credentials/private keys/response body: `false` / `false` / `false`
- Signs/submits/posts/creates records: `false` / `false` / `false` / `false`

## Public References

- [A1-Localization-AM fiscal engine](https://github.com/SamStep74/A1-Localization-AM): Reusable Armenian fiscal engine shared by A1 Suite and HayHashvapah; contains chart, VAT return, payroll, and e-invoice export logic.
- [A1-Localization-AM e-invoice export engine](https://github.com/SamStep74/A1-Localization-AM/blob/main/src/einvoice.js): HayHashvapah-lineage e-invoice structural export and validation namespace urn:hayhashvapah:einvoice:1.
- [A1 Suite SRC state integration stub](https://github.com/SamStep74/A1-Suite-Local-ANT/blob/main/server/stateIntegrations/src.js): Reference prepare/send/status/cancel/signature-verification shape for SRC VAT return and e-invoice integration, with production send blocked.
- [A1 Platform HayHashvapah product importer](https://github.com/SamStep74/A1-Platform/blob/main/src/product-importers/hayhashvapah.js): Public SamStep74 HayHashvapah product/import surface. It supports source-lineage discovery, but is not by itself an approved runnable MCP server contract.
- [Armenian Tax Service e-invoice portal](https://e-invoice.taxservice.am/invoice-homepage/): Official external e-invoice portal target; live use requires client account/certificate.
- [Armenian Tax Service e-invoice user guide](https://e-invoice.taxservice.am/help/eInvoicingUserGuide.pdf): Field and operator-process reference before any production connector contract is approved.

## GitHub Discovery

- Owner searched: `SamStep74, Armosphera`
- Observed at: `2026-07-05`
- Method: `authenticated gh repo list/search/code/tree probes`
- Auth account: `Armosphera`
- Visible repo counts: `Live gh metadata refresh visible repositories: 30 total (22 public, 8 private); SamStep74 visible repos: 10; SamStep74 bounded HayHashvapah product candidates remain 5 (4 private, 1 public); Armosphera visible repos: 20 (8 private, 12 public); path probes resolved 6/6 with 0 MCP paths.`
- Live discovery artifact: `docs/odoo-armenia-hayhashvapah-github-live-discovery-latest.json`
- Live discovery artifact SHA-256: `e9ae7225292f7711a81e5dfb70ff09afb9c7ff1da42678054254cfc4d85d1b0c`
- Live discovery ready: `true`
- Live discovery generated at: `2026-07-05T14:30:54.323813+00:00`
- Live visible repositories: `30` total / `22` public / `8` private
- Live SamStep74/Armosphera visible repositories: `10` / `20`
- Live direct MCP repo probes resolved: `0` / `6`
- Live MCP search/path hits: `0` / `0`
- Live HayHashvapah/invoice path hits: `60`
- Live private app path/MCP counts: `302` / `0`
- Live discovery recommended answer: Keep Odoo runtime blocked: current GitHub auth found HayHashvapah product/API surfaces but no standalone MCP repository or MCP path. Treat the private MAX app as API-adapter review evidence until an exact MCP repo/path or approved API adapter contract is supplied.
- SamStep74 HayHashvapah candidate count: `5`
- SamStep74 private/public HayHashvapah candidate counts: `4` / `1`
- SamStep74 access-preflight repo: [SamStep74/HayHashvapah-iOS-iPadOS-macOS@main](https://github.com/SamStep74/HayHashvapah-iOS-iPadOS-macOS)
- SamStep74 private clone access available locally: `false`
- SamStep74 exact MCP server path verified: `false`
- Armosphera visible/private/public repo counts: `20` / `8` / `12`
- Fiscal engine repo discovered: `true`
- Fiscal engine repo: [SamStep74/A1-Localization-AM@main](https://github.com/SamStep74/A1-Localization-AM)
- Owner-reported MCP available on SamStep74 GitHub: `true`
- Owner-reported detail: Sam reported that HayHashvapah MCP is available on SamStep74 GitHub, then instructed Codex to search private SamStep74/Armosphera repos.
- Private HayHashvapah app repo discovered: `true`
- Private HayHashvapah app repo: [Armosphera/A1-SMB-HH-HY-MAX@4f1dac9bf4763b267e07ef5a222fdff95a307d6e](https://github.com/Armosphera/A1-SMB-HH-HY-MAX)
- Private HayHashvapah app runtime: `Fastify TypeScript API` / `a1-smb-hh-hy-max`
- Private HayHashvapah app entrypoints: `src/server.ts` / `src/app.ts` / `/docs`
- Private HayHashvapah app contains MCP server entrypoint: `false`
- Private HayHashvapah app tree path count: `302`
- Private HayHashvapah app MCP code-hit count: `0`
- Connector-vault reference: [Armosphera/A1-SMB-CRM-HY-MAX@28bcdac5da896e4cbe9a661c409e207f3db997f1](https://github.com/Armosphera/A1-SMB-CRM-HY-MAX)
- Connector-vault integration/MCP path counts: `56` / `0`
- Connector-vault review status: `metadata_review_only`
- Platform MAX reference: [Armosphera/A1-Platform-MAX@b3cb33a128fad2d97aeb8878119360e035f1e531](https://github.com/Armosphera/A1-Platform-MAX)
- Platform MAX integration-product/MCP/HayHashvapah path counts: `2` / `0` / `0`
- Platform MAX review status: `metadata_review_only`
- Platform MAX observed role: Private A1 Platform MAX mirror with platform auth, API-key, product-module, and integration route surfaces. Authenticated discovery found no explicit HayHashvapah product path and no MCP server path; this is reference-only platform/router evidence, not a connector runtime.
- Current GitHub auth resolves exact MCP repo: `false`
- Exact MCP repo URL required: `true`
- Access follow-up: The GitHub App can see SamStep74 HayHashvapah product candidates, but local gh clone access cannot read their private file trees. If a separate runnable MCP server exists, provide/grant access to its exact URL, branch/ref, and server path. If the private app is the intended target, approve an HTTP/API adapter contract instead of treating it as MCP.
- MCP server repo discovered: `false`
- Conclusion: Authenticated product discovery found SamStep74 HayHashvapah candidates and the Armosphera HayHashvapah MAX app/API evidence, but did not identify an explicit runnable MCP server repository/path, transport, or reviewed tool contract.

SamStep74 access-preflight notes:

- GitHub App repository search can see private SamStep74 HayHashvapah candidates: HayHashvapah-iOS-iPadOS-macOS, A1-SMB-HH-HY, A1-HH-Android, and A1-SMB-HH-HY-MAX.
- Connector fetch read README metadata for SamStep74/HayHashvapah-iOS-iPadOS-macOS, A1-SMB-HH-HY, and A1-SMB-HH-HY-MAX.
- Local gh auth account Armosphera could not clone the SamStep74 private repositories, so file-tree/server-path proof remains unavailable.
- GitHub code search hit API rate limit during broader Armosphera MCP search; no exact standalone MCP server path was verified.
- Treat visible product evidence as access preflight only until exact repo/ref/server path or approved API adapter contract is supplied.

Visible HayHashvapah surfaces:

- https://github.com/SamStep74/A1-Localization-AM
- https://github.com/SamStep74/A1-Platform
- https://github.com/SamStep74/A1-Suite-Local-ANT
- https://github.com/SamStep74/HayHashvapah-iOS-iPadOS-macOS
- https://github.com/Armosphera/A1-SMB-HH-HY-MAX
- https://github.com/Armosphera/A1-Suite-Local-MAX
- https://github.com/Armosphera/A1-SMB-CRM-HY-MAX
- https://github.com/Armosphera/A1-Platform-MAX

Private HayHashvapah app paths inspected:

- `package.json`
- `README.md`
- `src/server.ts`
- `src/app.ts`
- `src/config/env.ts`
- `src/lib/egress.ts`
- `src/modules/tax/routes.ts`
- `src/modules/invoices/routes.ts`
- `src/modules/ai/routes.ts`
- `src/lib/rag.ts`
- `.env.example`

Connector-vault reference paths:

- `docs/integrations-admin-ui.md`
- `src/modules/integrations/config-vault.ts`
- `src/modules/integrations/oauth/registry.ts`
- `test/unit/integration-config-vault.test.ts`

Platform MAX reference paths:

- `AGENTS.md`
- `src/app.ts`
- `src/cli/index.ts`
- `src/config/env.ts`
- `src/modules/auth/apikeys.ts`
- `src/modules/integrations/routes.ts`
- `src/modules/products/modules.ts`
- `test/unit/module-state.test.ts`

Direct MCP repo probes:

- `SamStep74/hayhashvapah-mcp` via `gh repo view`: `repository_not_resolved`; resolved `false`
- `SamStep74/hayhashvapah_mcp` via `gh repo view`: `repository_not_resolved`; resolved `false`
- `SamStep74/hayhashvapah` via `gh repo view`: `repository_not_resolved`; resolved `false`
- `Armosphera/hayhashvapah-mcp` via `gh repo view`: `repository_not_resolved`; resolved `false`
- `Armosphera/hayhashvapah_mcp` via `gh repo view`: `repository_not_resolved`; resolved `false`
- `Armosphera/hayhashvapah` via `gh repo view`: `repository_not_resolved`; resolved `false`

GitHub search probes:

- `hayhashvapah mcp owner:SamStep74 owner:Armosphera`: `0` result(s); no_code_hits_for_exact_mcp_phrase
- `mcp owner:SamStep74 owner:Armosphera`: `20` result(s); generic agent/Chrome/project-note MCP mentions only; no HayHashvapah MCP server hit
- `hayhashvapah`: `20` result(s); SamStep74/A1-Localization-AM; SamStep74/A1-Platform; Armosphera/A1-SMB-HH-HY-MAX private repo confirmed separately by tree/API read
- `mcp repo:Armosphera/A1-SMB-HH-HY-MAX`: `0` result(s); no explicit MCP code-search hits in the private HayHashvapah MAX app
- `tree repo:Armosphera/A1-SMB-HH-HY-MAX (?i)mcp`: `0` result(s); direct recursive tree read found 302 blob paths and 0 MCP paths in the private HayHashvapah MAX app
- `tree repo:Armosphera/A1-SMB-HH-HY-MAX (?i)(taxservice|tiknik|signum|einvoice|provider)`: `0` result(s); direct recursive tree read found no provider-specific source paths; README/env still expose mock/tiknik/signum provider config
- `tree repo:Armosphera/A1-Suite-Local-MAX apps/hayhashvapah`: `28` result(s); private suite contains a HayHashvapah product app and integration routes, but no explicit MCP server path
- `tree repo:Armosphera/A1-SMB-CRM-HY-MAX (?i)(integration|config-vault|oauth|provider)`: `56` result(s); private CRM MAX integration-vault/OAuth/provider-registry patterns are reference-only connector configuration evidence
- `tree repo:Armosphera/A1-Platform-MAX (?i)(integration|product|hayhashvapah|mcp)`: `2` result(s); private platform MAX has integration/product module routes, but 0 HayHashvapah paths and 0 MCP paths

Relevant paths:

- `README.md`
- `INTEGRATION.md`
- `src/einvoice.js`
- `src/localization.js`
- `src/vatReturn.js`
- `src/armeniaChartOfAccounts.js`
- `test/einvoice.test.js`
- `test/einvoice-validate.test.js`
- `test/einvoice-line-consistency.test.js`

## Production Blockers

- `exact_hayhashvapah_mcp_repo_url_not_pinned`
- `mcp_tool_contract_review_missing`
- `taxservice_sandbox_credentials_missing`
- `qualified_signature_certificate_policy_missing`
- `src_schema_mapping_and_validation_missing`
- `cpa_src_connector_approval_missing`
- `live_submission_approval_missing`

## Gates

| Gate | Status |
| --- | --- |
| `connector_vault_reference_surface_present` | `pass` |
| `current_odoo_einvoice_has_no_network_client` | `pass` |
| `current_odoo_einvoice_safety_present` | `pass` |
| `github_discovery_snapshot_present` | `pass` |
| `github_fiscal_engine_source_pinned` | `pass` |
| `hayhashvapah_export_reference_recorded` | `pass` |
| `live_hayhashvapah_github_discovery_artifact_present` | `pass` |
| `live_taxservice_submission_blocked` | `pass` |
| `mcp_server_repo_still_requires_owner_contract` | `pass` |
| `mcp_tool_contract_seeded` | `pass` |
| `odoo_mcp_answer_preview_no_body_guard_present` | `pass` |
| `odoo_mcp_answer_preview_present` | `pass` |
| `odoo_mcp_connector_models_present` | `pass` |
| `odoo_mcp_external_actions_blocked` | `pass` |
| `odoo_mcp_focused_tests_present` | `pass` |
| `odoo_mcp_payload_contract_present` | `pass` |
| `odoo_mcp_tool_contract_register_present` | `pass` |
| `odoo_mcp_tool_contract_schema_guard_present` | `pass` |
| `owner_reported_mcp_availability_recorded` | `pass` |
| `platform_max_reference_surface_present` | `pass` |
| `private_hayhashvapah_api_adapter_candidate_present` | `pass` |
| `private_hayhashvapah_api_adapter_contract_review_surface_present` | `pass` |
| `private_hayhashvapah_api_adapter_no_call_guard_present` | `pass` |
| `private_hayhashvapah_api_adapter_runtime_entrypoints_recorded` | `pass` |
| `private_hayhashvapah_api_dry_run_review_surface_present` | `pass` |
| `private_hayhashvapah_api_endpoint_contract_no_call_guard_present` | `pass` |
| `private_hayhashvapah_api_endpoint_contract_register_present` | `pass` |
| `public_reference_urls_recorded` | `pass` |
| `tax_einvoice_review_package_present` | `pass` |
| `taxservice_reference_recorded` | `pass` |

## Safety

- This package reads local Odoo files and records public reference URLs only.
- It does not start or call an MCP server.
- It does not call the private HayHashvapah MAX API.
- It does not connect to taxservice.am, sign, submit, cancel, or poll e-invoices.
- It does not read credentials, store private keys, create records, post journals, or file tax returns.
