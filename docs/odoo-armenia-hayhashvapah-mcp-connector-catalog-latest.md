# Odoo Armenia HayHashvapah MCP Connector Catalog

Generated: `2026-07-04T08:26:30.026541+00:00`
Schema: `odoo_armenia_hayhashvapah_mcp_connector_catalog.v1`
Catalog status: `pass`
Integration status: `blocked_pending_exact_mcp_contract`

## Summary

- Public references recorded: `5`
- Fiscal engine source repo pinned: `true`
- Fiscal engine source repo: `https://github.com/SamStep74/A1-Localization-AM`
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

## Public References

- [A1-Localization-AM fiscal engine](https://github.com/SamStep74/A1-Localization-AM): Reusable Armenian fiscal engine shared by A1 Suite and HayHashvapah; contains chart, VAT return, payroll, and e-invoice export logic.
- [A1-Localization-AM e-invoice export engine](https://github.com/SamStep74/A1-Localization-AM/blob/main/src/einvoice.js): HayHashvapah-lineage e-invoice structural export and validation namespace urn:hayhashvapah:einvoice:1.
- [A1 Suite SRC state integration stub](https://github.com/SamStep74/A1-Suite-Local-ANT/blob/main/server/stateIntegrations/src.js): Reference prepare/send/status/cancel/signature-verification shape for SRC VAT return and e-invoice integration, with production send blocked.
- [Armenian Tax Service e-invoice portal](https://e-invoice.taxservice.am/invoice-homepage/): Official external e-invoice portal target; live use requires client account/certificate.
- [Armenian Tax Service e-invoice user guide](https://e-invoice.taxservice.am/help/eInvoicingUserGuide.pdf): Field and operator-process reference before any production connector contract is approved.

## GitHub Discovery

- Owner searched: `SamStep74`
- Observed at: `2026-07-04`
- Method: `authenticated_gh_repo_list_and_search`
- Fiscal engine repo discovered: `true`
- Fiscal engine repo: [SamStep74/A1-Localization-AM@main](https://github.com/SamStep74/A1-Localization-AM)
- MCP server repo discovered: `false`
- Conclusion: The public SamStep74 repository evidence pins the HayHashvapah-lineage fiscal/e-invoice source engine, but does not identify a runnable MCP server repository, transport, or tool contract.

Relevant paths:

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
| `current_odoo_einvoice_has_no_network_client` | `pass` |
| `current_odoo_einvoice_safety_present` | `pass` |
| `github_fiscal_engine_source_pinned` | `pass` |
| `hayhashvapah_export_reference_recorded` | `pass` |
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
| `public_reference_urls_recorded` | `pass` |
| `tax_einvoice_review_package_present` | `pass` |
| `taxservice_reference_recorded` | `pass` |

## Safety

- This package reads local Odoo files and records public reference URLs only.
- It does not start or call an MCP server.
- It does not connect to taxservice.am, sign, submit, cancel, or poll e-invoices.
- It does not read credentials, store private keys, create records, post journals, or file tax returns.
