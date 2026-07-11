# A1 Suite — Tool Allowlist (v0.6)

**Status:** Active for v0.6. Source of truth for which roles can call which
tools on each MCP.

**Enforcement:** `mcp/*/src/security/allowlist.ts` reads this matrix at MCP
startup and gates every tool call. Default is **deny** — a tool must be
explicitly listed in the calling role's row.

**Roles:**

- `viewer` — read-only. Default for any MCP the agent spawns.
- `operator` — read + staging + apply (only for tools whose approval gate
  is also satisfied). Set explicitly via `A1_ROLE=operator`.
- `admin` — same as operator plus the ability to flip config flags at
  runtime in a future release. v0.6 ships **no admin-only tools**; the row
  is empty.

The role is set by the operator at MCP startup via `A1_ROLE`. The agent
cannot mutate it. There is no per-call role override.

---

## 1. `a1-legacy-erp-mcp` — allowlist

| Tool | `viewer` | `operator` | `admin` | Extra gate |
|------|:--------:|:----------:|:-------:|------------|
| `legacy.health_check` | yes | yes | yes | none |
| `legacy.login_check` | yes | yes | yes | none |
| `legacy.discovery_status` | yes | yes | yes | none |
| `legacy.config_redacted` | yes | yes | yes | none |
| `legacy.get_record_by_fragment` | yes | yes | yes | `LEGACY_ERP_REAL_DISCOVERY_APPROVED=true` when adapter != mock |
| `legacy.search_partner` | yes | yes | yes | same |
| `legacy.search_product` | yes | yes | yes | same |
| `legacy.get_stock_balance` | yes | yes | yes | same |
| `legacy.export_table` | yes | yes | yes | same |
| `odoo.stage_records_preview` | yes | yes | yes | none (preview-only) |
| `odoo.stage_records` | **no** | yes | yes | `ODOO_STAGING_ENABLED=true` AND `ODOO_API_KEY` set |
| `odoo.preview_batch` | **no** | yes | yes | same |
| `odoo.apply_batch` | **no** | yes | yes | same **and** future write-tool approval (deferred) |
| `legacy.*` (any future write / apply / update / delete / write tool) | **no** | **no** | **no** | **Always blocked in v0.6.** |

Notes:

- The `Extra gate` column lists what the tool handler checks **in addition**
  to the role check.
- A tool blocked by the role gate emits `status=blocked` with
  `decisionReason=role_not_allowed`.
- A tool blocked by the extra gate emits `status=blocked` with the
  matching reason (`staging_disabled`, `api_key_unset`, etc.).
- Any tool name matching the regex
  `/(apply|write|update|delete|destroy)/i` is **always blocked**, regardless
  of role, until `LEGACY_ERP_WRITE_TOOLS_ENABLED=true` is set — which the
  config throws on in v0.6 (see `src/security/config.ts#loadConfig`).

---

## 2. `a1-legal-rag-mcp` — allowlist

| Tool | `viewer` | `operator` | `admin` | Extra gate |
|------|:--------:|:----------:|:-------:|------------|
| `legal.list_sources` | yes | yes | yes | none |
| `legal.search` | yes | yes | yes | none |
| `legal.answer` | yes | yes | yes | `requireCitations` — refusal when corpus has no hits |
| `legal.check_export_requirements` | yes | yes | yes | none (fixture mode only in v0.6) |
| `legal.validate_citations` | yes | yes | yes | none |
| `legal.*` (any future write / apply / update / delete tool) | **no** | **no** | **no** | **Always blocked in v0.6.** |

Notes:

- The Legal RAG MCP ships **no write tools** in v0.6. If a future tool
  needs to mutate the corpus (e.g. `legal.refresh_source`), it goes behind
  the same role + extra-gate pattern and bumps the package version.
- `legal.answer` returns `refusal:true` when no citations are found. This
  is **not** a deny — the tool ran, it returned a structured refusal. The
  audit log records `status=success` with the refusal payload.

---

## 3. Default-deny semantics

The allowlist is checked at three layers, in order:

1. **Static deny** — tool name matches a `write / apply / update / delete`
   pattern → deny, regardless of role, regardless of flags. This is the
   belt to the braces below.
2. **Role deny** — role not in the tool's row → deny with
   `decisionReason=role_not_allowed`.
3. **Extra-gate deny** — role is in the row but a required flag is missing
   → deny with the matching `decisionReason`.

A tool that passes all three is allowed. There is no "permit all" back
door; there is no environment variable that flips a tool to "permit all".

---

## 4. Adding a new tool

The procedure for adding a new tool is:

1. Open a PR.
2. Add the tool name to **exactly one** row in the relevant table above.
3. Add the corresponding handler in `mcp/<mcp>/src/index.ts` with the
   three gate calls in order (transport → role → approval).
4. Add a vitest unit test in `mcp/<mcp>/tests/<tool>.test.ts`.
5. Add a structural test entry in `tests/test_mcp_security.py` if the
   tool's role/approval gate is novel.
6. Update `docs/v0.6/CHANGELOG-allowlist.md` (or the equivalent release
   notes) with the new row.

A tool added without updating the allowlist is **denied by default** — the
agent sees `role_not_allowed` and the operator sees the audit event.

---

## 5. What v0.6 does NOT cover

- Per-tool rate limits → v0.6 Production Pack.
- Per-tenant allowlists (multi-org) → not in scope; the v0.6 model is
  single-operator.
- Dynamic allowlist edits at runtime → not in scope; allowlist is a code
  change.
- Approval workflows for write tools beyond the existing boolean flags →
  v0.6 Production Pack (likely a separate `A1_APPROVAL_*` mechanism).
