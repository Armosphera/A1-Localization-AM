# Odoo Armenia HayHashvapah Contract Review Request

Generated: `2026-07-05T13:44:11.541453+00:00`
Schema: `odoo_armenia_hayhashvapah_contract_review_request.v1`
Request status: `ready_for_mcp_or_api_adapter_contract_review`
Production status: `blocked_pending_exact_mcp_or_reviewed_api_adapter_contract_and_cpa_src_approval`

## Summary

- Review requests / production blockers: `4` / `8`
- GitHub visible/private repos: `30` / `8`
- SamStep74/Armosphera visible repos: `10` / `20`
- MCP hits direct/search/path: `0` / `0` / `0`
- Private app discovered / MCP paths / suite HayHashvapah paths: `true` / `0` / `28`
- API endpoint contracts dry-run/blocked: `8` / `4` of `14`
- MCP tools disabled / total: `6` / `6`
- Tax Service required reachable / WSDL ops: `3` / `3`; `40`
- Runtime/credential/body/Odoo mutation allowed: `0` / `0` / `0` / `0`

## Current Evidence

- Owner-reported MCP availability recorded: `true`
- GitHub auth account: `Armosphera`
- Private app: `https://github.com/Armosphera/A1-SMB-HH-HY-MAX` at `4f1dac9bf4763b267e07ef5a222fdff95a307d6e`
- Runtime candidate: `Fastify TypeScript API`, entrypoint `src/server.ts`, docs `/docs`
- API adapter status: `blocked_pending_http_api_adapter_contract_review` / `ready_for_owner_review_when_dry_run_ready` / `blocked_pending_owner_review`
- Tax Service integration: `metadata_ready_live_taxservice_calls_blocked`
- Recommended answer validation: `ready_for_review`, production-ready `false`

## Review Requests

| Request | Reviewer | Status | Runtime Allowed | Gate Clear |
| --- | --- | --- | --- | --- |
| `exact_mcp_identity` | `owner_technical_security_review` | `pending_review` | `false` | `false` |
| `api_adapter_fallback` | `owner_security_api_review` | `pending_review` | `false` | `false` |
| `taxservice_src_sandbox` | `cpa_src_legal_security_review` | `pending_review` | `false` | `false` |
| `security_credential_custody` | `security_owner_review` | `pending_review` | `false` | `false` |

### Exact MCP Server Identity

The owner reported HayHashvapah MCP availability in SamStep74 GitHub, but the current authenticated metadata refresh did not resolve a standalone MCP repository or server path.

Required answers:
- Provide the exact MCP owner/repository URL.
- Pin the branch, tag, or commit ref to use for review.
- Provide the MCP server path and start command.
- Specify transport: stdio, HTTP, SSE, or another reviewed transport.
- List tool names, input schemas, output schemas, and dry-run/live boundaries.
- Confirm whether the current GitHub token/account should be granted file-tree access.

Required evidence:
- MCP repo/ref/path evidence
- MCP tool contract schema evidence
- Deployment and transport review note

### Private API Adapter Fallback

Private Armosphera HayHashvapah app/API surfaces are visible and pinned as metadata, but they are not confirmed as MCP. If this app is the intended runtime target, it needs an explicit HTTP/API adapter contract instead of being treated as MCP.

Required answers:
- Confirm whether Armosphera/A1-SMB-HH-HY-MAX is the intended adapter target.
- Approve or reject the HTTP/API adapter fallback path.
- Identify allowed dry-run endpoints and forbidden state-changing endpoints.
- Define request payload, response body, checksum, logging, and retention rules.
- Confirm external custody for API keys and any OAuth/provider registry material.

Required evidence:
- Owner API adapter contract review
- Approved endpoint allowlist
- No-call dry-run review record

### Tax Service / SRC Sandbox Scope

Tax Service public endpoint metadata is ready for review, including reachable portal, guide, and WSDL metadata. No SOAP requests, login, signing, submission, polling, or cancellation are allowed by this packet.

Required answers:
- Provide sandbox or test-account scope, if any, without storing credentials here.
- Confirm SRC schema mapping and e-invoice field validation scope.
- Define certificate/signature requirements and who controls signing.
- Define pilot company, document type, and live submission approval boundaries.
- Confirm whether status polling and cancellation are in or out of scope.

Required evidence:
- SRC/Tax Service sandbox approval
- CPA/SRC mapping approval
- Certificate/signature custody policy

### Security And Secret Custody

The Odoo-side design currently stores metadata and checksums only. It needs a reviewed credential, certificate, response-body, and audit policy before any runtime connector can be enabled.

Required answers:
- Confirm that Odoo and generated docs must not store credentials, certificates, or private keys.
- Define where secrets live and how operators authorize runtime use.
- Define response-body, request-body, and evidence redaction rules.
- Define audit log fields that may be stored safely.
- Confirm that owner gates cannot be cleared automatically from this packet.

Required evidence:
- Secret custody policy
- Response-body storage policy
- Audit and redaction policy

## Production Blockers

- `exact_mcp_server_repo_ref_path_transport_missing`
- `api_adapter_contract_owner_security_review_missing`
- `mcp_tool_contract_review_missing`
- `taxservice_sandbox_and_src_scope_missing`
- `credential_certificate_key_custody_policy_missing`
- `response_body_and_secret_storage_policy_missing`
- `cpa_src_connector_approval_missing`
- `live_submission_approval_missing`

## Gates

| Gate | Status |
| --- | --- |
| `github_discovery_present` | `pass` |
| `connector_catalog_present` | `pass` |
| `recommended_answer_validation_present` | `pass` |
| `taxservice_endpoint_discovery_present` | `pass` |
| `standalone_mcp_unresolved` | `pass` |
| `private_api_adapter_candidate_present` | `pass` |
| `mcp_tool_contract_disabled` | `pass` |
| `api_contract_review_blocked_and_no_call` | `pass` |
| `taxservice_metadata_ready_no_submission` | `pass` |
| `no_credentials_or_bodies_stored` | `pass` |
| `no_odoo_mutation_or_gate_clear` | `pass` |
| `review_sections_present` | `pass` |

## Safety

- Reads only local generated JSON evidence.
- Does not clone repositories, read private source bodies, start MCP, call a private API, call taxservice.am, read/store credentials, sign/submit/poll/cancel e-invoices, or store response bodies.
- Does not create or mutate Odoo records, clear owner gates, post journals, or file tax returns.
