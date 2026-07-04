# Odoo Armenia HayHashvapah MCP Recommended Answers

Generated: `2026-07-04T10:56:50.321494+00:00`
Schema: `odoo_armenia_hayhashvapah_mcp_recommended_answer_packet.v1`
Recommendation status: `contract_review_only_runtime_blocked`
Filled answer keys: `13` / `13`

## Recommended Answers

| Key | Recommended Answer |
| --- | --- |
| `exact_mcp_repo_url` | https://github.com/Armosphera/A1-SMB-HH-HY-MAX@4f1dac9bf4763b267e07ef5a222fdff95a307d6e; authenticated private HayHashvapah MAX app source found on Armosphera GitHub, but no explicit Model Context Protocol server entrypoint was found in that repo. If this app is the intended integration target, approve an HTTP/API adapter contract; if a separate MCP server exists, provide/grant access to its exact URL, branch/ref, server path, transport, command/container, and tool contract. |
| `mcp_transport` | blocked |
| `mcp_server_ref` | private_app_found:https://github.com/Armosphera/A1-SMB-HH-HY-MAX@main; head=4f1dac9bf4763b267e07ef5a222fdff95a307d6e; api_entrypoints=src/server.ts, src/app.ts, src/modules/ai/routes.ts, src/lib/rag.ts; explicit_mcp_server_entrypoint_not_found |
| `mcp_tool_contract_review` | local_review_only: Odoo seeded six disabled tool contracts (validate, prepare, submit, status, cancel, signature.verify); external MCP contract not approved |
| `dry_run_payload_validation_scope` | blocked |
| `taxservice_sandbox_credentials` | blocked_pending_private_taxservice_sandbox_access_reference |
| `credentials_custody_policy` | external_vault_required |
| `certificate_custody_policy` | external_signature_process |
| `src_einvoice_schema_mapping` | blocked_pending_SRC_mapping_review; current research references https://ews.taxservice.am/taxsystem-fe-ws/taxpayer/invoiceService?wsdl and https://e-invoice.taxservice.am/help/eInvoicingUserGuide.pdf |
| `signature_workflow_policy` | verify_evidence_only |
| `pilot_company_scope` | blocked_pending_private_pilot_company_reference |
| `live_submission_approval_status` | blocked |
| `approval_status` | blocked |

## Research Sources

| Source | Finding |
| --- | --- |
| [Odoo 19 source install](https://www.odoo.com/documentation/19.0/administration/on_premise/source.html) | Odoo source install is the right development/updateability model for separate custom add-ons. |
| [Odoo 19 AI documentation](https://www.odoo.com/documentation/19.0/applications/productivity/ai.html) | Odoo Ask AI is available across the database; standard Ask AI cannot change database records. |
| [Odoo 19 fiscal localizations](https://www.odoo.com/documentation/19.0/applications/finance/fiscal_localizations.html) | Fiscal localizations are country-specific add-ons; package changes are constrained once entries are posted. |
| [Armenian Tax Service e-invoice portal](https://e-invoice.taxservice.am/) | The official portal/application supports issuing e-invoices, e-books, viewing received/sent invoices, and offline draft preparation. |
| [Armenian Tax Service invoiceService WSDL](https://ews.taxservice.am/taxsystem-fe-ws/taxpayer/invoiceService?wsdl) | The public WSDL exposes Armenian invoice SOAP schema/types including TIN, invoice number, invoice type, decimal, and status types. |
| [SamStep74/A1-Localization-AM](https://github.com/SamStep74/A1-Localization-AM) | Public Armenian fiscal/e-invoice source engine; useful as source lineage, not as confirmed runnable MCP server. |
| [SamStep74/A1-Platform HayHashvapah product/import surface](https://github.com/SamStep74/A1-Platform) | Public SamStep74 HayHashvapah product/import surface; Sam reports HayHashvapah MCP is available on SamStep74 GitHub, but the exact runnable MCP repo URL and tool contract remain to be pinned. |
| [SamStep74 GitHub HayHashvapah MCP visibility probe](https://github.com/SamStep74?tab=repositories) | Direct gh repo view probes for SamStep74/hayhashvapah-mcp, hayhashvapah_mcp, and hayhashvapah did not resolve with the current GitHub auth; exact URL/access is still required before runtime use. |
| [Armosphera/A1-SMB-HH-HY-MAX private HayHashvapah MAX app](https://github.com/Armosphera/A1-SMB-HH-HY-MAX) | Authenticated GitHub search resolved the private HayHashvapah MAX app repo at https://github.com/Armosphera/A1-SMB-HH-HY-MAX@main (4f1dac9bf4763b267e07ef5a222fdff95a307d6e); app entrypoints include src/server.ts and src/app.ts, but no explicit MCP server entrypoint was found. |
| [Armosphera/A1-Localization-AM](https://github.com/Armosphera/A1-Localization-AM) | Mirror with chart, VAT return, payroll, Armenian phone/region, and e-invoice test surface paths. |
| [Armosphera/frappe_armenia](https://github.com/Armosphera/frappe_armenia) | ERPNext Armenia localization app pattern: separate app with hooks, aligned with the Odoo separate add-on model. |
| [Armosphera/SBOSS-ERPNEXT-AM](https://github.com/Armosphera/SBOSS-ERPNEXT-AM) | ERPNext localization platform combining Armenia, UAE, and local AI app separation; useful for roadmap structure. |
| [Armosphera/A1-Validator](https://github.com/Armosphera/A1-Validator) | Reusable validators include Armenian HHVH, e-invoice, chart of accounts, payroll, phone, and region checks. |

## Owner Notes

Use these as Sam's researched recommended answers for development planning. Sam instructed Codex to search private SamStep74/Armosphera repos. The current GitHub token resolves the private Armosphera HayHashvapah MAX app repo, but no explicit MCP server entrypoint was found there. They intentionally do not approve MCP runtime startup, Tax Service sandbox calls, live submission, credential storage, certificate/private-key storage, signing, journal posting, or production use. The next allowed implementation posture is contract review only: either approve an HTTP/API adapter contract for the private HayHashvapah app, or provide/grant access to a separate MCP server repository.

## Safety

- Contract review only.
- Does not approve MCP runtime startup or external calls.
- Does not store credentials, certificates, or private keys.
- Does not sign, submit, poll, or cancel e-invoices.
- Does not post journals or file tax returns.
