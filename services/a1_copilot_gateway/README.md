# A1 Copilot Gateway

`a1_copilot_gateway` is the local control plane for the Community-native A1
Copilot. It never requires a language model to route or authorize a request.
The default transport is a Unix-domain socket; Telegram and WhatsApp are
disabled until a separately approved bridge maps a verified sender to an A1
user and company.

Supported capabilities:

- `copilot.status`
- `legal.answer` with mandatory official-source citations
- `armsoft.sync_status`
- `armsoft.supplier_balances`
- `armsoft.trace_supplier`
- `armsoft.trace_document`
- `armsoft.reconcile`
- `armsoft.unmapped_records`
- `task.armsoft_sync`, owner-only, confirmation-required, enqueue-only

The gateway does not read unrestricted Armsoft rows, mutate Armsoft, create
native Odoo accounting records, initiate bank transactions, or retain provider
credentials. Requests and results are audited by hashes; prompt and result
values are never written to the audit log.

## Runtime

Every identity boundary is explicit. Example values are intentionally absent:

```text
A1_COPILOT_GATEWAY_SOCKET=/run/a1-suite/copilot.sock
A1_COPILOT_ALLOWED_COMPANY_IDS=<comma-separated Odoo company IDs>
A1_COPILOT_ALLOWED_USER_IDS=<comma-separated Odoo user IDs>
A1_COPILOT_OWNER_USER_IDS=<comma-separated owner user IDs>
A1_COPILOT_PEER_UIDS=<comma-separated Unix service UIDs>
A1_COPILOT_ENABLED_CHANNELS=odoo
A1_COPILOT_AUDIT_LOG=/var/lib/a1-suite/copilot/audit.jsonl
A1_ARMSOFT_GATEWAY_SOCKET=/run/a1-suite/armsoft.sock
A1_LEGAL_RAG_DB=/var/lib/a1-suite/legal/legal.sqlite3
A1_LEGAL_RAG_MODE=production
A1_LEGAL_RAG_EXPECTED_CORPUS_SHA256=<exact signed corpus SHA-256>
A1_LEGAL_RAG_EXPECTED_INDEX_SHA256=<exact deployed SQLite SHA-256>
A1_LEGAL_RAG_PRODUCTION_APPROVED=true
```

Setting only `A1_LEGAL_RAG_DB` is deliberately insufficient. Evaluation mode
requires exact corpus and deployed-index hashes and remains Odoo-local. Production mode also
requires an index whose embedded manifest is `production_approved`, plus the
explicit release activation flag. A copied, stale, synthetic, or hash-drifted
SQLite file is reported unavailable and cannot answer.

`A1_COPILOT_ENABLED_CHANNELS` must remain `odoo` until the Telegram or
WhatsApp registration, sender allowlist, bridge peer UID, retention policy,
and owner activation evidence are complete.

## Linux deployment

Install the complete service tree at `/opt/a1-suite/copilot`, owned by root and
not group- or world-writable. The packaged launcher resolves its sibling Python
package without `PYTHONPATH`. Use
`packaging/systemd/a1-suite-copilot-gateway.service` with a mode-0600 copy of
the environment example at `/etc/a1-suite/copilot-gateway.env`; empty identity
sets deliberately prevent startup.

The systemd profile runs as `a1-copilot:a1-suite`, exposes only a mode-0660 Unix
socket, denies IP networking, grants no capabilities, and limits writable paths
to its systemd-managed runtime and state directories. Legal RAG and Armsoft
remain optional local read-only providers. Telegram and WhatsApp stay disabled
until their independent customer gates pass.

The generic native-Linux matrix is value-free and model-off. Passing it proves
launcher compatibility on both supported architectures, not corpus quality,
provider approval, H2 completion, or production authorization.
