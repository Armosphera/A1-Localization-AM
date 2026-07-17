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
```

`A1_COPILOT_ENABLED_CHANNELS` must remain `odoo` until the Telegram or
WhatsApp registration, sender allowlist, bridge peer UID, retention policy,
and owner activation evidence are complete.
