# Odoo Armenia HayHashvapah MCP Connector Answer Packet

Generated: `2026-07-04T10:56:50.401725+00:00`
Source sync check generated: `2026-07-04T10:41:42.291516+00:00`
Source connector catalog generated: `2026-07-04T10:54:08.209737+00:00`
Overall status: `development_ready_blocked_by_owner_gates`
Decision: `hayhashvapah_mcp_connector_contract`
Recommended default: `keep_connector_disabled_until_exact_mcp_taxservice_contract_is_supplied`
Answer keys: `13`; filled answers: `0`.

Answer these questions in the JSON artifact. This packet prepares connector review only; it does not enable MCP calls, start a server, read or store credentials, store certificates/private keys, sign, submit, poll, cancel, post journals, file returns, or clear owner gates.

## Live Evidence

HayHashvapah MCP Odoo contract: profile/tool/request models=1/1/1; answer preview model/wizard=1/1; safety fields=6; answer preview safety fields=18; profiles=1; disabled/dry-run profiles=1; unsafe profiles=0; fiscal source repo profiles=1; exact repo profiles=0; tool contracts=6; disabled/schema-backed/unsafe tool contracts=6/6/0; answer previews=1; contract/dry-run/sandbox/live ready previews=1/0/0/0; rejected/stored-body/unsafe previews=0/0/0; requests=0; unblocked requests=0; attempted/secret requests=0; connector catalog=pass; integration=blocked_pending_exact_mcp_or_api_adapter_contract; fiscal source repo discovered=True; MCP server repo discovered=False; tools=6/6 disabled; seeded tool contracts=6; tool schema guard=True; payload contract=True; focused tests=True; network hits=0; production blockers=7.

## Questions

| Key | MCP Contract | Tax Service | Security | Question | Guidance | Example |
| --- | --- | --- | --- | --- | --- | --- |
| `exact_mcp_repo_url` | `yes` | `no` | `no` | What is the exact GitHub URL for the HayHashvapah MCP server? | Use the owner-approved repository URL and branch/tag reference; do not paste credentials. | https://github.com/SamStep74/<repo-name>@<tag-or-commit> |
| `mcp_transport` | `yes` | `no` | `no` | Which MCP transport should Odoo target for the first reviewed integration? | Use stdio, http, docker_service, local_service, or blocked. | stdio |
| `mcp_server_ref` | `yes` | `no` | `no` | What local server reference should identify the MCP connector? | Use a non-secret local service label, command alias, container name, or private reference. | hayhashvapah-mcp-local |
| `mcp_tool_contract_review` | `yes` | `no` | `no` | Who reviewed the validate/prepare/submit/status/cancel/signature tool contract? | Reference a private review artifact; do not paste full contracts or private data. | private-review-ref://hayhashvapah-tool-contract |
| `dry_run_payload_validation_scope` | `yes` | `no` | `no` | What dry-run scope is approved before live Tax Service submission? | Use validate_only, prepare_only, validate_and_prepare, or blocked. | validate_and_prepare |
| `taxservice_sandbox_credentials` | `no` | `yes` | `no` | Is Tax Service sandbox/test access available, and where is the private evidence reference? | Use a private reference only. Do not put usernames, passwords, API keys, or certificates here. | private-secret-ref://taxservice-sandbox-access |
| `credentials_custody_policy` | `no` | `no` | `yes` | Where may Tax Service/MCP credentials be stored, if any? | Use not_stored_in_odoo, external_vault_required, local_env_only, or blocked. | external_vault_required |
| `certificate_custody_policy` | `no` | `no` | `yes` | Where may certificates/private keys be stored, if any? | Use not_stored_in_odoo, external_signature_process, hardware_token, external_vault_required, or blocked. | external_signature_process |
| `src_einvoice_schema_mapping` | `no` | `yes` | `no` | Which SRC/taxservice.am e-invoice schema mapping was reviewed? | Reference schema version, mapping artifact, or explicit deferred status. | private-review-ref://src-einvoice-schema-map |
| `signature_workflow_policy` | `no` | `no` | `yes` | What signing workflow is approved for pilot review? | Use external_signature_only, verify_evidence_only, hardware_token, blocked, or another reviewed policy. | external_signature_only |
| `pilot_company_scope` | `no` | `yes` | `no` | Which company/taxpayer scope is approved for any dry-run connector test? | Use a private taxpayer/company reference; avoid storing TINs or personal contact details here. | private-company-ref://pilot-armenia-company |
| `live_submission_approval_status` | `no` | `yes` | `no` | What is the status of live taxservice.am submission approval? | Use blocked, under_review, approved_for_pilot, approved_for_production, or rejected_with_changes. | blocked |
| `approval_status` | `yes` | `yes` | `yes` | What is the overall approval status for the HayHashvapah MCP connector contract? | Use blocked, approved_for_dry_run_review, approved_for_sandbox_pilot, approved_for_live_pilot, or rejected_with_changes. | blocked |

## Blank JSON Shape

Fill only the values under `answer_template.answers`, `evidence`, and `owner_notes`.

```json
{
  "decision_id": "hayhashvapah_mcp_connector_contract",
  "title": "Approve HayHashvapah MCP connector contract for Armenian e-invoicing",
  "source_kind": "operator_supplied",
  "blocking_gates": [
    "einvoice_hayhashvapah_mcp_contract_gate",
    "hayhashvapah_mcp_connector_catalog_gate",
    "tax_einvoice_review_package_gate",
    "tax_einvoice_answer_validation_gate"
  ],
  "answers": {
    "exact_mcp_repo_url": "",
    "mcp_transport": "",
    "mcp_server_ref": "",
    "mcp_tool_contract_review": "",
    "dry_run_payload_validation_scope": "",
    "taxservice_sandbox_credentials": "",
    "credentials_custody_policy": "",
    "certificate_custody_policy": "",
    "src_einvoice_schema_mapping": "",
    "signature_workflow_policy": "",
    "pilot_company_scope": "",
    "live_submission_approval_status": "",
    "approval_status": ""
  },
  "evidence": "",
  "owner_notes": ""
}
```

## Safety

- Blank template only.
- Does not store filled answer bodies.
- Does not create Odoo records.
- Does not clear owner gates.
- Does not enable, start, or call an MCP connector.
- Does not connect to taxservice.am.
- Does not read or store credentials, certificates, or private keys.
- Does not sign, submit, poll, or cancel e-invoices.
- Does not post journals, file tax returns, or call AI models.
