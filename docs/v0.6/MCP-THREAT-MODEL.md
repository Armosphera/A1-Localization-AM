# A1 Suite — MCP Threat Model (v0.6)

**Status:** Active for v0.6. Supersedes `docs/mcp_security_threat_model.md`
(v0.3 draft).

**Method:** STRIDE per MCP, scoped to the assets the MCP touches. Each row
points to the control (where in code, which doc) that mitigates it.

**Convention for likelihood / impact:**

- **L** — Likelihood: Low / Medium / High (qualitative, no scoring).
- **I** — Impact: Low / Medium / High.
- **Risk** — composite judgment, not a numeric score.

---

## 1. Protected assets

| ID | Asset | Where it lives |
|----|-------|----------------|
| A1 | Legacy ERP service-account credentials | `.env` / operator vault, never committed |
| A2 | ASP.NET session cookies, ViewState, EventValidation | `mcp/a1-legacy-erp-mcp` runtime, fixture HTML in `tests/fixtures/legacy_html/` |
| A3 | Legacy ERP records (partner, product, stock, journal tables) | Legacy ERP host, mirrored into `data/discovery/local/` as redacted JSON |
| A4 | Odoo staging batches, bridge records, batch metadata | Odoo `a1_legacy_bridge` model, Odoo JSON-2 endpoint |
| A5 | Odoo accounting data (chart of accounts, journals, ledgers) | Odoo Postgres, immutable after import per `a1_armsoft_import` |
| A6 | Legal source corpus (official ARLIS, SRC, FSIB documents) | `mcp/a1-legal-rag-mcp/src/store/LegalStore.ts` fixtures + future RAG backend |
| A7 | Legal answer transcripts (questions, conclusions, citations) | Agent runtime, audit log |
| A8 | MCP audit logs (every tool call) | `data/audit/<mcp>-<YYYY-MM-DD>.jsonl` |
| A9 | Operator role / approval flags | Environment variables, never in payloads |

---

## 2. Trust boundaries

```
+----------------+     stdio      +-------------------+      stdio       +-----------------+
| Agent (LLM)    | <------------> | Legacy ERP MCP    | <--------------> | Odoo JSON-2     |
| - role: viewer |                | - localhost only  |                  | (only if ODOO_  |
+----------------+                +-------------------+                  |  STAGING_ENAB.) |
                                       |                                   +-----------------+
                                       | HTTPS / fixture
                                       v
                                +-------------------+
                                | Legacy ERP host   |
                                | (aspnet_webforms) |
                                +-------------------+

+----------------+     stdio      +-------------------+
| Agent (LLM)    | <------------> | Legal RAG MCP     |
| - role: viewer |                | - localhost only  |
+----------------+                +-------------------+
```

Trust boundaries in v0.6:

1. **Agent ↔ MCP** — the agent is untrusted. Every tool call is gated, audited,
   and rate-limited (rate limit out of scope for v0.6, deferred to production
   pack).
2. **MCP ↔ Legacy ERP** — outbound calls only to a single approved host.
   Browser automation is off by default.
3. **MCP ↔ Odoo** — outbound calls only to a single approved host. Staging
   only; write tools blocked unless `ODOO_STAGING_ENABLED=true` and
   `ODOO_API_KEY` is set.
4. **MCP ↔ Legal RAG backend** — fixture mode default; production RAG
   backend (out of scope for v0.6) will be single-host and credential-gated.

---

## 3. STRIDE — `a1-legacy-erp-mcp`

| ID | Category | Threat | L | I | Risk | Control |
|----|----------|--------|---|---|------|---------|
| LT-1 | Spoofing | Agent claims role `admin` via `A1_ROLE` env | M | H | M-H | Role is set by operator at MCP startup, not by the agent. Agent cannot mutate `process.env` over stdio. Audit logs role on every call. |
| LT-2 | Tampering | Legacy ERP HTML response contains prompt-injection payloads aimed at the agent | M | M | M | All tool results are wrapped in JSON `{content:[{type:'text',text:JSON.stringify(...)}]}`. The agent is told to treat MCP results as data, not instructions. Staging is preview-only by default. |
| LT-3 | Repudiation | Operator denies a real discovery happened | L | H | M | Audit log captures every call with timestamp, role, tool, inputHash. Log file is operator-owned (not in repo), WORM-style rotation. |
| LT-4 | Information disclosure | ViewState / cookie / password leaks into agent-visible tool result | M | H | H | `src/security/redaction.ts` patterns cover password, pass, token, cookie, viewstate, eventvalidation, authorization. `audit.redactText` covers audit messages. Boundary test in `tests/test_mcp_security.py`. |
| LT-5 | Information disclosure | MCP bound to `0.0.0.0` instead of `127.0.0.1` | L | H | M | `src/security/config.ts` throws unless `bindHost` is `127.0.0.1` or `localhost`. CI smoke asserts the invariant. |
| LT-6 | Information disclosure | Browser automation screenshots ViewState values into disk | M | H | H | `LEGACY_ERP_BROWSER_AUTOMATION_ENABLED=false` by default. When enabled, `A1_DISCOVERY_REDACTION_STRICT=true` and the discovery probe redacts values before writing JSON. |
| LT-7 | Denial of service | Long-running legacy ERP query blocks the MCP for other calls | L | L | L | stdio is single-threaded per process; the operator runs one MCP per role. Timeouts are delegated to the adapter. (Hard timeouts deferred to production pack.) |
| LT-8 | Elevation of privilege | `legacy.apply_*` / `*.write_*` / `*.update_*` / `*.delete_*` tool reaches the adapter | M | H | H | `src/security/approval.ts#assertReadOnlyTool` blocks the tool family. `src/security/config.ts#loadConfig` throws if `writeToolsEnabled=true`. CI smoke asserts both. |
| LT-9 | Elevation of privilege | `odoo.stage_records` writes real records to Odoo | M | H | H | `assertOdooStagingAllowed` requires `ODOO_STAGING_ENABLED=true` AND `ODOO_API_KEY` set AND not `change_me`. CI smoke asserts. |
| LT-10 | Information disclosure | Odoo API key leaks into audit log via error message | M | H | H | `audit.redactText` is applied to the error message field. Boundary test asserts `ODOO_API_KEY=...` strings do not appear in the audit log line. |
| LT-11 | Tampering | Duplicate / replay of an import file | L | M | L-M | File hash + staging payload hash captured in audit. (Dedup enforcement deferred to production pack.) |

---

## 4. STRIDE — `a1-legal-rag-mcp`

The Legal RAG MCP in v0.5 ships **without** any security scaffolding (no
audit, no redaction, no approval gate, no role allowlist). v0.6 introduces
the same scaffold the Legacy ERP MCP has, plus Legal-RAG-specific threats.

| ID | Category | Threat | L | I | Risk | Control |
|----|----------|--------|---|---|------|---------|
| LR-1 | Information disclosure | Legal answer omits citations and the agent treats it as authoritative | M | H | H | `src/policy.ts#requireCitations` throws on empty citations. `legal.answer` returns a `refusal:true` payload when no hits are found. Boundary test in `tests/test_mcp_security.py`. |
| LR-2 | Information disclosure | Stale legal source is cited as current — operator acts on outdated rule | M | H | H | Each `LegalDoc` has `retrievedAt` and `status` fields. `legal.list_sources` returns them; the agent should display them. (Refresh-cadence enforcement is v0.6 Legal RAG Governance, deferred.) |
| LR-3 | Tampering | A fixture document is mutated to drop citations | L | H | M | Fixture corpus is checked into git; any mutation is a PR. CI smoke loads fixtures and asserts non-empty citations per doc. |
| LR-4 | Spoofing | Agent pretends to be `legal-admin` to use future write tools | L | M | L-M | v0.6 ships no write tools in this MCP. If added later, role allowlist (default deny) blocks until allowlist edit. |
| LR-5 | Information disclosure | MCP bound to a non-localhost interface | L | H | M | Same as LT-5 — `transport.ts` enforces stdio default and `A1_MCP_BIND_HOST` constraint. |
| LR-6 | Repudiation | No audit trail of legal queries | M | M | M-H | v0.6 adds audit module parity with Legacy MCP. Every `legal.*` tool call is audited. CI smoke asserts the audit line shape. |
| LR-7 | Information disclosure | `question` payload contains PII or credentials | L | M | L-M | `audit.redactText` covers the `message` and the `inputHash` is the only thing stored. (PII redaction in the input itself is out of scope for v0.6; the operator should not send PII through `legal.answer`.) |
| LR-8 | Tampering | Prompt injection in `legal.search` results | L | M | L-M | All tool results wrapped in JSON envelope. Agent is told to treat results as data. (No additional control in v0.6.) |
| LR-9 | Elevation of privilege | Future `legal.write_*` / `legal.update_*` / `legal.delete_*` tool sneaks in | L | H | M | `allowlist.assertReadOnlyTool` added to the Legal MCP in v0.6, mirroring the Legacy MCP. CI smoke asserts. |

---

## 5. Cross-MCP threats

| ID | Category | Threat | L | I | Risk | Control |
|----|----------|--------|---|---|------|---------|
| XR-1 | Information disclosure | Same `ODOO_API_KEY` is reused across dev / staging / prod | M | H | H | `.env.example` says `change_me`. The MCP throws if the value equals `change_me`. (Per-environment key rotation is the operator's job, documented in v0.6 Production Pack.) |
| XR-2 | Tampering | A "helpful" MCP prompt file tries to redirect the agent | L | H | M | v0.6 has no `prompts/` content beyond empty placeholders. Any future prompt file is a PR. |
| XR-3 | Information disclosure | Audit log file world-readable | M | M | M | CI smoke does not enforce FS permissions; out of scope for v0.6. Production pack should chmod 0600 on `data/audit/`. |
| XR-4 | Spoofing | A second MCP server impersonates `a1-*` over a different transport | L | H | M | stdio-only by default; the operator controls the spawn command. Any network-exposed MCP requires explicit `A1_MCP_NETWORK_EXPOSED=true` and bind-host check. |

---

## 6. Threat acceptance register

Threats that are **accepted** in v0.6 (mitigated only partially, with
explicit owner and review date):

| ID | Why accepted | Owner | Review at |
|----|--------------|-------|-----------|
| LT-7 | Timeouts deferred to production pack; stdio is single-threaded so blast radius is small. | Mavis | v0.6 Production Pack |
| LR-7 | PII redaction in `legal.answer` payloads — operator policy: never send PII. | Mavis | v0.6 UAT Pack |
| XR-3 | FS permissions on audit log — handled by the deployment runbook, not by the MCP. | Mavis | v0.6 Production Pack |

Anything not in this register is either mitigated by the controls in the
table or deferred to a named future pack (column "Control" points there).

---

## 7. What v0.6 does NOT cover

- Rate limiting / per-tool quotas → v0.6 Production Pack.
- MCP TLS termination in network-exposed mode → v0.6 Production Pack.
- RAG backend hardening (production vector store, embedding provider keys) →
  v0.6 Legal RAG Governance Pack.
- Browser automation redaction unit tests beyond the existing probe →
  v0.6 Local Discovery Runbook update.
- Cross-session replay / nonce for staging batch IDs → v0.6 Production Pack.
