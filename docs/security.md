# Security Model — A1 Suite by Odoo

> **Audience:** Security reviewers, DevOps engineers, and operators
> responsible for the production deployment.
> **Owner:** Mavis (for Samvel Stepanyan, CFO).

---

## Threat model summary

A1 Suite by Odoo is a **read-mostly reporting and analysis layer** that
sits on top of an existing Armenian accounting system. The threats it
must defend against are:

1. **Credential leakage** — the legacy ERP password, Odoo admin
   password, MCP service-account passwords, and Docker secrets must
   never appear in code, logs, or chat.
2. **Unintended posting** — the import-only contract must be unforgeable;
   any code path that posts a journal entry in default mode must be
   blocked and audited.
3. **LAN exposure** — the legacy ERP lives on a private network; the
   connector must never expose a public port.
4. **Citation fraud in legal RAG** — every legal answer must reference a
   real, current document; expired or hallucinated citations must be
   impossible.
5. **Real-LAN probe contamination** — the MCP discovery probe must
   never write to the production legacy ERP, even by accident.

This document describes the defenses in place for each.

---

## 1. Import-only contract

The most important security property of A1 Suite is the import-only
accounting posture. See [`docs/armsoft_import_only_finance.md`](armsoft_import_only_finance.md)
for the full contract. The three layers are:

| Layer | When | What |
|---|---|---|
| 1 — Convention + tests | v0.2.x (today) | Module source never writes to `account.move` / `account.journal`; test suite enforces. |
| 2 — Adapter guards | v0.2.x (today) | Adapter profiles carry `import_only: true`; wizard refuses to instantiate a non-conforming profile. |
| 3 — Runtime contract | v1.0 (Phase 4 of master plan v2) | `l10n_am_external_finance_contract` overrides `account.move.create()` and `.write()`; blocks `account.journal.create()`; logs every blocked attempt. |

CPA-approved override is available via `res.company.a1_accounting_mode =
'dual'`, which is itself logged in the audit log.

---

## 2. Credentials and secrets

### 2.1 What goes where

| Secret | Storage | Rotation | Never in |
|---|---|---|---|
| Odoo admin password | Docker secret (`secrets/odoo_admin_password.txt`) | 90 days | Code, `.env`, chat, logs |
| Postgres password | Docker secret (`secrets/db_password.txt`) | 90 days | Code, `.env`, chat, logs |
| Legacy ERP password | `.env` (`LEGACY_ERP_PASSWORD`) | 90 days, on credential rotation at legacy ERP | Code, committed `.env`, chat, logs |
| MCP service-account passwords | `.env` | 90 days | Code, chat, logs |
| TLS private key | Docker secret (`secrets/caddy_tls_key.pem`) | Annual | Code, chat, logs |

### 2.2 Password rotation policy

- **90-day rotation** for all human and service-account passwords.
- **Immediate rotation** on:
  - Operator departure.
  - Suspected exposure (chat leak, accidental commit, lost laptop).
  - MCP audit log showing unauthorized access.
- Rotation procedure documented in
  [`docs/deployment.md` §4](../A1_SUITE_OPERATIONS.md).

### 2.3 `.env` hygiene

- `.env` is gitignored.
- `.env.example` ships with placeholder values (`change_me`,
  `change_me_do_not_commit`).
- `.env` is mounted into containers as a read-only volume.
- A pre-commit hook greps for known secret patterns in any staged file.
- The CI gate (Phase 8 of master plan v2) runs `gitleaks` (or equivalent)
  on every push.

### 2.4 Incident: legacy ERP password leak (v1 phase, resolved)

In an earlier phase of the project, the legacy ERP password appeared in
chat. The remediation was:

1. Rotate the password at the legacy ERP.
2. Move the new password to `.env` only.
3. Add the grep gate that fails CI if the password substring appears in
   any tracked file.
4. Add the audit-log test that asserts the password never appears in
   any captured log stream.

This incident is why the password-redaction policy is enforced at
**two** layers (CI gate + runtime test), not just one.

---

## 3. MCP audit log

Every MCP call is logged as JSON Lines under:

- `logs/legacy-erp-mcp/audit.log`
- `logs/legal-rag-mcp/answer.log`

Each entry carries:

- `ts` (ISO-8601 timestamp)
- `user` (caller identity)
- `tool` (e.g., `legacy.get_partner`)
- `args` (sanitized; never includes password, token, cookie, secret)
- `adapter` (which adapter served the call)
- `duration_ms`
- `result_shape` (`object` | `list` | `scalar`)
- `result_size_bytes`
- `error` (null on success)

### 3.1 Secret-redaction guarantee

Tests assert:

- The audit log never contains a field matching `password|token|cookie|secret`.
- The audit log is searchable by tool, user, time range — but the
  args are never re-rendered into HTML responses (only the keys, not
  the values).

### 3.2 Retention

- Default retention: 90 days.
- Configurable via `A1_MCP_AUDIT_RETENTION_DAYS` env var.
- On retention expiry, audit lines are hashed (SHA-256 of the original
  JSON) and the hash kept for compliance; the original is deleted.

---

## 4. RAG audit log

The Legal RAG answer log lives at `logs/legal-rag-mcp/answer.log`. Each
entry includes the question, retrieved chunk IDs, cited document IDs,
disclaimer presence flag, and the answer text.

### 4.1 Citation enforcement

Every answer is rejected at the builder level unless:

1. Every claim in the answer body has at least one citation.
2. Every citation references a real `legal.document.id`.
3. The disclaimer is present and equal to the canonical disclaimer for
   the requested language.
4. No expired act is cited (unless `include_expired: true` is passed,
   which is itself logged as a warning).

Tests assert all four conditions.

### 4.2 Freshness

Every source has a `last_refreshed` timestamp. Sources older than
`A1_LEGAL_RAG_STALENESS_DAYS` (default 30) are excluded from citations
and noted in `stale_sources_warned`.

---

## 5. No real-LAN connection in tests

The MCP test suite uses a **mock legacy ERP server**. CI runs with
`LEGACY_ERP_LAN_PROBE_ENABLED=false` and `A1_MCP_BIND_HOST=127.0.0.1`,
which means:

- The mock server is the only target reachable.
- The real LAN is not contacted.
- No production data is touched.

The real-LAN probe is a separate manual workflow that the operator runs
**only** with explicit signoff and **only** against a non-production
legacy ERP instance.

---

## 6. Network exposure

### 6.1 Dev

- Odoo: bound to `127.0.0.1:8069` only.
- Postgres: bound to `127.0.0.1:5432` only, no public port.
- MCPs: bound to `127.0.0.1` only (`A1_MCP_BIND_HOST=127.0.0.1`).

### 6.2 Prod

- Odoo: fronted by Caddy on `:80`/`:443`.
- Postgres: no public port; only reachable from the Odoo container on the
  internal Docker network.
- MCPs: HTTP transport bound to `127.0.0.1` only; if remote access is
  required, it is over a **WireGuard or Tailscale** private tunnel.
  See [`docs/deployment.md`](deployment.md) for the tunnel configuration.

### 6.3 LAN access to legacy ERP

The legacy ERP lives on a private LAN. The MCP reaches it over:

- **Dev:** the operator's own VPN.
- **Prod:** a WireGuard or Tailscale tunnel between the A1 Suite host
  and the legacy ERP host. No public port is opened.

---

## 7. Operator actions (security checklist)

| Action | Frequency | How |
|---|---|---|
| Rotate Odoo admin password | 90 days | `tools/rotate_secrets.sh odoo_admin_password` (planned Phase 8) |
| Rotate Postgres password | 90 days | `tools/rotate_secrets.sh db_password` |
| Rotate legacy ERP password | 90 days | Update `.env`; restart MCP container |
| Review MCP audit log for anomalies | Weekly | `grep -i 'error' logs/*/audit.log` |
| Review RAG answer log for refusals | Weekly | `grep '"conclusion": "insufficient citation"' logs/legal-rag-mcp/answer.log` |
| Run `gitleaks` on the repo | On every commit | CI gate (planned Phase 8) |
| Run a backup | Daily | `tools/backup.sh` (planned Phase 8) |
| Test restore from backup | Quarterly | `tools/restore.sh --verify` (planned Phase 8) |
| Review operator checklist | Weekly | **Accounting → A1 Operator Checklist** in Odoo |

---

## 8. Compliance posture

A1 Suite by Odoo is designed to support (not replace) the customer's
existing compliance posture. The system is built to be:

- **Auditable.** Every state-changing operation is logged.
- **Reproducible.** Daily TB/GL imports produce the same dashboards from
  the same input.
- **Withdrawal-safe.** All credentials can be rotated without code
  changes; all secrets can be revoked without data loss.
- **CPA-aligned.** The chart of accounts is CPA-approved; the import-only
  posture is CPA-defensible.

A1 Suite does **not** certify compliance with any specific Armenian
regulation. That responsibility remains with the customer's CPA and
with their existing accounting system.

---

## 9. Where to read more

- **Import-only contract (full):** [`docs/armsoft_import_only_finance.md`](armsoft_import_only_finance.md)
- **ARLIS chart reference:** [`docs/armenian_coa.md`](armenian_coa.md)
- **Legacy ERP MCP details:** [`docs/legacy_erp_mcp.md`](legacy_erp_mcp.md)
- **Legal RAG details:** [`docs/legal_rag_mcp.md`](legal_rag_mcp.md)
- **Deployment (WireGuard/Tailscale, Docker secrets, backup/restore):** [`docs/deployment.md`](deployment.md)
- **Cross-module safety review:** [`custom-addons/REVIEW.md`](../custom-addons/REVIEW.md)
- **Master plan v2 risk register:** [`docs/a1-suite-by-odoo-plan-20260709-v2.md` §6](a1-suite-by-odoo-plan-20260709-v2.md)