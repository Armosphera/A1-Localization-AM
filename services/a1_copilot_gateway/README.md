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
A1_COPILOT_ACTIVATION_RECEIPT=/secure/a1/copilot/activation-receipt.json
A1_COPILOT_ACTIVATION_PUBLIC_KEY=/secure/a1/copilot/activation-public.pem
A1_COPILOT_CUSTOMER_PROFILE_ID=<exact customer profile ID>
A1_COPILOT_CUSTOMER_POLICY=/secure/a1/copilot/customer-policy.json
A1_COPILOT_RELEASE_TUPLE=/secure/a1/release/a1-suite-release-tuple.json
A1_COPILOT_RELEASE_PUBLIC_KEY=/secure/a1/release/a1-suite-release-public.pem
A1_LEGAL_RAG_CORPUS_MANIFEST=/secure/a1/legal/manifest.json
A1_LEGAL_RAG_SOURCE_POLICY=/secure/a1/legal/source-policy.json
A1_LEGAL_RAG_PRODUCTION_EVALUATION=/secure/a1/copilot/production-evaluation.json
A1_LEGAL_RAG_SEMANTIC_INDEX=/var/lib/a1-suite/legal/legal-ate2.sqlite3
A1_LEGAL_RAG_SEMANTIC_MODE=production
A1_LEGAL_RAG_SEMANTIC_EXPECTED_INDEX_SHA256=<exact semantic index SHA-256>
A1_LEGAL_RAG_ATE2_MODEL_DIR=/opt/a1-suite/models/armenian-text-embeddings-2-large
A1_LEGAL_RAG_ATE2_MODEL_LOCK=/opt/a1-suite/locks/ate2_legal_semantic_lock_v1.json
A1_LEGAL_RAG_ATE2_EXPECTED_LOCK_SHA256=<exact tracked lock SHA-256>
A1_LEGAL_RAG_ATE2_NATIVE_RUNTIME_EVIDENCE=/secure/a1/copilot/ate2-native-runtime.json
A1_LEGAL_RAG_ATE2_NATIVE_PLATFORM=linux/amd64
```

Setting only `A1_LEGAL_RAG_DB` is deliberately insufficient. Evaluation mode
requires exact corpus and deployed-index hashes and remains Odoo-local. Production mode also
requires an index whose embedded manifest is `production_approved`, plus a
short-lived Ed25519 activation receipt bound to the customer identity, exact
signed release, corpus, provider, production evaluation, and nine distinct
evidence gates. Direct approval booleans are rejected. A copied, stale,
synthetic, or hash-drifted SQLite file is reported unavailable and cannot
answer. See `docs/runbooks/copilot_production_activation.md`.

ATE-2 semantic retrieval is optional and never silently substituted. When its
index is configured, the exact local model snapshot, lock, corpus-bound vector
index, and hashes must all validate or the legal provider is unavailable. The
model only proposes and ranks document candidates. Source authority, temporal
status, freshness, conflict, citation, and refusal checks run afterwards and
remain decisive. Leave semantic mode disabled for the fully supported
model-off lexical path.

Build an index only from a locally materialized exact model snapshot:

```bash
python3 scripts/build_legal_semantic_index.py \
  --manifest /secure/legal-corpus/manifest.json \
  --policy data/governance/legal_rag_source_policy_v1.json \
  --model-dir /opt/a1-suite/models/armenian-text-embeddings-2-large \
  --model-lock data/governance/ate2_legal_semantic_lock_v1.json \
  --expected-model-lock-sha256 4ed3b150a64021aa22fe0a26406a3e0e91bc1470dbb413bf125be7cfa97a63a9 \
  --output /var/lib/a1-suite/legal/legal-ate2.sqlite3
```

The checked-in release graph does not include the 2.26 GB model snapshot and
does not certify semantic production use. Exact snapshot materialization,
native Linux model loading, and the full Armenian accounting/tax retrieval
benchmark remain separate promotion gates.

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

The systemd unit runs the signed activation preflight before every start. The
generic native-Linux matrix is value-free and model-off. Passing it proves
launcher compatibility on both supported architectures, not corpus quality,
provider approval, H2 completion, or production authorization.
