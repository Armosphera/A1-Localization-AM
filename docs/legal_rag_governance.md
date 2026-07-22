# Legal RAG governance

## Decision

The A1 legal/accounting RAG is a separate, citation-first research service. It
must never act as an uncited legal oracle. The deterministic corpus, temporal,
authority, conflict, and refusal controls run without a language model and
cannot be bypassed by one.

The current checked-in corpus is a **synthetic contract fixture**, not a
production Armenian legal corpus. It proves the ingestion, hashing, retrieval,
authority, citation, and refusal machinery only. Its manifest explicitly has
`production_approved: false`.

## Source precedence

The machine-readable policy is
`data/governance/legal_rag_source_policy_v1.json`.

Acquisition is a separate fail-closed layer. ARLIS and SRC permit protected,
one-document-at-a-time raw capture for controlled development. DataLex and
Accountant.am are metadata/link discovery only; their fetched page bodies are
discarded and cannot supply answer text. See
`docs/runbooks/legal_source_acquisition.md`.

| Precedence | Source | Permitted role |
|---:|---|---|
| 10 | [ARLIS](https://www.arlis.am/) | Official legislation and effective-status source. |
| 20 | [ՀՀ ՊԵԿ / SRC](https://www.src.am/am) (`src.am`, legacy `petekamutner.am`) | Official tax/customs guidance and administrative material. It cannot override legislation. |
| 30 | [DataLex](https://datalex.am/) | Case-specific judicial evidence. It is not silently generalized into legislation. |
| 40 | [Accountant.am](https://www.accountant.am/) | Secondary discovery and professional commentary only. It can never be the sole support for a high-impact answer. |

Accountant.am itself describes participant content as informational and warns
that it does not guarantee accuracy. That confirms the secondary-source
classification. Source precedence is applied before text-search rank.

## Immutable bundle

A corpus snapshot consists of:

- one exact source-policy SHA-256;
- one manifest with corpus identity, kind, date, document count and approval;
- one JSON file per immutable document version;
- exact file byte counts and SHA-256 values;
- a content SHA-256 over each normalized source text;
- source URL, authority, act number, effective dates, status-check date,
  citation anchor and conflict identity.

The validator rejects duplicate JSON keys, symlinks, path traversal, unlisted
files, unregistered domains, non-HTTPS sources, changed bytes, changed content,
future-dated retrieval metadata and incomplete conflict identities. A changed
source is a new document version and a new corpus; accepted evidence is never
updated in place.

The SQLite index is an atomic, mode-0600, rebuildable read model. It embeds the
exact corpus hash, normalized-document hash, search-index hash, and approval
state. Runtime activation additionally binds the SHA-256 of the deployed SQLite
artifact. The PostgreSQL projection in
`rag/schemas/legal_rag_postgres.sql` has append-only corpus/document/chunk and
value-free answer-audit tables.

## Answer gate

Every answer is evaluated at an explicit corpus date and must expose:

1. refusal status and stable reason code;
2. corpus SHA-256 and risk level;
3. exact document, source, act/version, status check and effective dates;
4. citation anchor and content SHA-256;
5. source-backed snippets;
6. an Armenian non-legal-advice warning.

The engine refuses when there is no meaningful match, a source is inactive,
not yet effective, no longer effective, stale, only an index page, too weak for
the risk level, or part of an unresolved conflicting position. Search ignores
Armenian and English stop words and requires multiple meaningful terms for a
multi-term question.

## ATE-2 semantic candidate

The optional semantic layer uses the MIT-licensed
[ATE-2-large model](https://huggingface.co/Metric-AI/armenian-text-embeddings-2-large)
revision
`49cbcc0eca0e8c1b452f8d44c47b9d12ac892ebe`. Its exact 1024-dimensional,
512-token, `query: ` / `passage: `, attention-mask mean-pooling, and L2
normalization contract is pinned in
`data/governance/ate2_legal_semantic_lock_v1.json`.

ATE-2 is a candidate generator and ranker only. It cannot generate legal
answers, modify source authority, or make an ineligible source eligible. The
engine joins semantic results back to exact document and content hashes before
applying precedence, status, effective-date, freshness, high-impact authority,
conflict, citation, and refusal controls. Unknown, duplicated, drifted, or
ambiguous semantic identities fail closed.

The semantic index is an immutable mode-0600 SQLite read model bound to the
exact corpus, exact model lock, model revision, document content hashes, and
normalized float32 vectors. A configured but unavailable semantic model does
not silently fall back. Operators must either configure the complete exact
semantic contract or explicitly run the independent lexical-only mode.

The locked `0.60` cosine floor and the project-native
`a1-eastern-armenian-latin-v2` query normalizer pass the frozen 51-case
accounting/tax development benchmark. The normalizer is deterministic,
Eastern-Armenian-first, query-only, preserves bounded business identifiers, and
has no third-party runtime dependency. The protected development corpus binds
two official acts, 503 articles, and 1,692 immutable fragments; all
machine-unreviewed source statuses remain unknown and therefore answer-inactive.
The query-free aggregate result is pinned in
`data/governance/ate2_domain_benchmark_result_v1.json`: Armenian held-out
recall@5 is 0.9286, transliterated recall@5 and MRR are 1.0, negative rejection
and authority refusal are 1.0. This is development evidence, not production
corpus approval or expert legal/accounting review.

The exact-model Linux harness is independently bound by
`packaging/copilot_semantic_linux/lock.json`. The 2026-07-20 candidate passed
on native Linux arm64 and functionally under amd64 emulation with network off,
non-root execution, a read-only root filesystem, and an exact read-only model
mount. Fresh receipts bind the v2 normalizer and locked runtime floor. They have
no production-approval effect; native amd64, reviewed/current production
sources, commercial corpus rights, expert review, and the signed provider tuple
remain required.

## Runtime activation

The local copilot gateway is fail-closed. Configuring a database path alone is
not enough:

```text
A1_LEGAL_RAG_DB=/var/lib/a1-suite/legal/legal.sqlite3
A1_LEGAL_RAG_MODE=evaluation|production
A1_LEGAL_RAG_EXPECTED_CORPUS_SHA256=<exact corpus SHA-256>
A1_LEGAL_RAG_EXPECTED_INDEX_SHA256=<exact deployed SQLite SHA-256>
A1_LEGAL_RAG_PRODUCTION_APPROVED=false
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
A1_LEGAL_RAG_SEMANTIC_MODE=evaluation|production
A1_LEGAL_RAG_SEMANTIC_EXPECTED_INDEX_SHA256=<exact semantic index SHA-256>
A1_LEGAL_RAG_ATE2_MODEL_DIR=/opt/a1-suite/models/armenian-text-embeddings-2-large
A1_LEGAL_RAG_ATE2_MODEL_LOCK=/opt/a1-suite/locks/ate2_legal_semantic_lock_v1.json
A1_LEGAL_RAG_ATE2_EXPECTED_LOCK_SHA256=<exact model lock SHA-256>
A1_LEGAL_RAG_SEMANTIC_PRODUCTION_APPROVED=false
```

Evaluation mode requires both exact hashes and is blocked on Telegram/WhatsApp.
Production mode additionally requires a production-kind, internally approved
index and a short-lived signed activation receipt that binds the customer,
release, corpus, provider, evaluation, and evidence packet. Both legacy
approval booleans are rejected if true. A copied synthetic or drifted database
is unavailable. See `docs/runbooks/copilot_production_activation.md`. The older TypeScript MCP fixtures are disabled unless both
synthetic-fixture evaluation flags are explicitly set.

The repository deliberately excludes the 2.26 GB ATE-2 snapshot. Build the
semantic index only after materializing every exact snapshot file from the
pinned revision and verifying it with the tracked file-size and SHA-256 list:

```bash
python3 scripts/build_legal_semantic_index.py \
  --manifest /secure/legal-corpus/manifest.json \
  --policy data/governance/legal_rag_source_policy_v1.json \
  --model-dir /opt/a1-suite/models/armenian-text-embeddings-2-large \
  --model-lock data/governance/ate2_legal_semantic_lock_v1.json \
  --expected-model-lock-sha256 4ed3b150a64021aa22fe0a26406a3e0e91bc1470dbb413bf125be7cfa97a63a9 \
  --output /var/lib/a1-suite/legal/legal-ate2.sqlite3
```

## Reproducible checks

```bash
python3 rag/engine/legal_rag_engine.py validate-corpus \
  --manifest rag/fixtures/legal_corpus_v1/manifest.json \
  --policy data/governance/legal_rag_source_policy_v1.json

python3 rag/engine/legal_rag_engine.py index \
  --manifest rag/fixtures/legal_corpus_v1/manifest.json \
  --policy data/governance/legal_rag_source_policy_v1.json \
  --db /tmp/a1-legal.sqlite3

python3 rag/engine/legal_rag_engine.py evaluate \
  --db /tmp/a1-legal.sqlite3 \
  --cases rag/evaluations/legal_retrieval_contract_v1.json
```

The `index` command emits the exact `index_sha256` required by
`A1_LEGAL_RAG_EXPECTED_INDEX_SHA256`; do not derive it from an earlier build.

The five-case synthetic contract evaluation must pass 100%. It verifies two
authoritative Armenian retrievals plus secondary-source, source-index and
unknown-topic refusals. It has `production_approval_effect: none` and is not a
substitute for a full production corpus or semantic legal-answer evaluation.

## Production gate

Owner-side review decisions may be processed under the 2026-07-19 blanket
authorization recorded in ignored private release evidence. Production remains
HOLD until all of the following exist for the exact corpus and release tuple:

- source-specific acquisition/redistribution terms snapshots;
- a reproducible, rights-cleared Armenian accounting/tax production corpus with
  update receipts;
- status/effective-date coverage and unresolved-conflict count of zero;
- independent expert review of the frozen benchmark labels and exact production
  corpus; owner-authorized AI processing is not represented as expert review;
- exact ATE-2 model-load and latency certification on native Linux amd64/arm64
  for semantic mode;
- transliterated and Armenian-script accounting/tax semantic retrieval,
  authority-adversarial, bias, and refusal benchmarks for the exact production
  corpus;
- exact H2 review of user-facing outputs;
- customer identity, privacy, retention and channel policy;
- native-Linux provider certification and a separately signed provider tuple.
