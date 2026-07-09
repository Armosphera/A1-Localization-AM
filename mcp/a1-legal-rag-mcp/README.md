# @a1/legal-rag-mcp

A1 Suite by Odoo — Armenian legal RAG (retrieval-augmented generation) MCP
server. Ships with a citation-enforcing answer engine, a fixed-corpus of
Armenian legal fixtures (no live network ingest in v0.1), and a
disclaimer-bounded response policy.

> **NOT LEGAL ADVICE** — every answer carries a disclaimer and every
> citation is validated against the corpus. Refuses to answer when no
> evidence matches.

## Scope

This package is **one of three A1-Suite MCP servers**:

| Server | Purpose |
|---|---|
| `a1-legacy-erp-mcp` | Read-only discovery connector for the SPAYKACRM legacy ERP (Track 3). |
| `a1-legal-rag-mcp` (this) | Armenian legal RAG with citation enforcement (Track 4). |
| (future) Copilot MCP | Drives the Odoo-side AI assistant. |

The legal RAG MCP is **completely isolated** from the ERP MCP: separate
package, separate fixtures tree, separate audit log. They share only the
`@modelcontextprotocol/sdk` dependency.

## Sources (v0.1, fixtures only)

| `source_name` | Folder | Purpose |
|---|---|---|
| `arlis` | `rag/fixtures/arlis/` | ARLIS — Armenian Legal Information System (`arlis.am`). |
| `src_tax` | `rag/fixtures/src_tax/` | State Revenue Committee tax clarifications (`petekamutner.am`). |
| `src_customs` | `rag/fixtures/src_customs/` | SRC customs department — EAEU customs code excerpts. |
| `ministry_economy` | `rag/fixtures/ministry_economy/` | RA Ministry of Economy procedures. |
| `export_docs` | `rag/fixtures/export_docs/` | Export Promotion Agency — destination-country checklists. |
| `national_single_window` | `rag/fixtures/national_single_window/` | Permit types + licensing. |

Real-network ingest is **out of scope** for v0.1. Each source ships
behind a fixture-backed stub ingestor — swap the `fetch()` body with a
scraper/API client when ready, and the rest of the pipeline (normalize,
chunk, embed, vector-store, answer) stays unchanged.

## Schema

JSON Schemas (draft-07) live under `rag/schemas/`:

- `legal.document.json` — canonical normalized document record.
- `legal.chunk.json` — chunked slice with article/section metadata.
- `legal.source.json` — per-source coverage stats.
- `legal.ingestion_run.json` — one ingestion run record.
- `legal.answer_log.json` — audit-log entry per `legal.answer` call.

The TypeScript mirrors live under `src/schemas/`.

## MCP tools (8)

| Tool | Purpose |
|---|---|
| `legal.search` | Vector query (top-k chunks). No answer generation. |
| `legal.answer` | Full `AnswerEngine` — retrieve, assemble, validate. |
| `legal.get_act` | Look up a document by `act_number`. |
| `legal.compare_versions` | Diff two documents article by article. |
| `legal.check_export_requirements` | Lookup destination-country checklist from `export_docs`. |
| `legal.list_sources` | Coverage stats per source. |
| `legal.refresh_source` | Re-run ingestion for one source (v0.1: re-reads fixtures). |
| `legal.validate_citations` | Standalone citation validator. |

## Citation rules

Every successful `legal.answer` MUST cite real document IDs that exist
in the in-memory corpus. The `CitationValidator` enforces:

1. **Existence** — every cited `document_id` resolves in the corpus.
2. **Status** — `repealed` and `expired` documents are dropped from the
   citation set. If the only retrieved matches are expired/repealed,
   the engine returns `refused_expired` and emits a warning listing
   every filtered-out document.
3. **Freshness** — every cited document's `retrieved_at` is within
   `max_age_days` of "now" (default 365).
4. **Non-empty** — refusal if the engine would have answered with zero
   citations.

Refusal responses explicitly carry `cited_document_ids: []` and the
markdown body starts with the literal string `refused:`. The rendered
markdown also includes the disclaimer block.

## Disclaimer policy

Every answer — successful or refused — is rendered with the
`NOT LEGAL ADVICE` English disclaimer **and** the Armenian equivalent
(`Սա իրավական խորհրդատվություն չէ...`). The literal English string is
required by the spec; the Armenian version is a courtesy and a
safety-net for the audience that reads Armenian legislation natively.

## Security model

- **HTTP transport** binds to loopback only (`127.0.0.1`, `localhost`,
  `::1`). Any other host is refused at startup with a clear error
  message. Operators who need LAN access must put the host behind a
  WireGuard/Tailscale tunnel.
- **No destructive tools.** Every tool name is grep-checked in CI.
- **Audit log** — every `legal.answer` invocation appends a JSONL line
  to `A1_LEGAL_AUDIT_LOG_PATH` (default `./legal-answer-audit.jsonl`).
  Includes outcome, cited IDs, warnings, refusal reason.
- **No network egress in tests.** All fixtures are local JSON files.

## Configuration

Environment variables (see `.env.example`):

| Variable | Default | Notes |
|---|---|---|
| `A1_MCP_TRANSPORT` | `stdio` | `stdio` or `http`. |
| `A1_MCP_BIND_HOST` | `127.0.0.1` | Refused if not loopback. |
| `A1_MCP_LEGAL_PORT` | `7412` | HTTP port (when transport=http). |
| `A1_VECTOR_BACKEND` | `memory` | `memory` (v0.1) or `pgvector` (reserved). |
| `A1_LEGAL_RAG_DB_URL` | unset | Used only when `A1_VECTOR_BACKEND=pgvector`. |
| `A1_FIXTURES_PATH` | `../../rag/fixtures` | Relative to the package root. |
| `A1_LEGAL_AUDIT_LOG_PATH` | `./legal-answer-audit.jsonl` | Audit-log target. |
| `LEGAL_RAG_LIVE_SUBMIT_ENABLED` | `false` | Reserved; v0.1 always reads fixtures. |

## Quickstart

```bash
# from repo root
cd mcp/a1-legal-rag-mcp

# install
npm install

# build
npm run build

# test (44 tests, all green)
npm test

# run on stdio (for MCP clients like Claude Desktop)
node dist/index.js

# run on HTTP (loopback only)
A1_MCP_TRANSPORT=http A1_MCP_BIND_HOST=127.0.0.1 A1_MCP_LEGAL_PORT=7412 \
  node dist/index.js
```

## Architecture

```
┌─────────────────────┐     ┌──────────────────┐     ┌──────────────────┐
│ Ingestors (6)       │ ──▶ │ DocumentNormalizer│ ──▶ │ Chunker          │
│ (fixture-backed)    │     │ + version_hash   │     │ (max 512 tokens) │
└─────────────────────┘     └──────────────────┘     └────────┬─────────┘
                                                               │
                                                               ▼
                          ┌──────────────────┐     ┌──────────────────────┐
                          │ MemoryVectorStore│ ◀── │ MockEmbeddingProvider │
                          │ (Map + cosine)   │     │ (SHA-256 → ±1 / norm)│
                          └────────┬─────────┘     └──────────────────────┘
                                   │
                                   ▼
                          ┌──────────────────┐     ┌──────────────────────┐
                          │ AnswerEngine     │ ──▶ │ CitationValidator    │
                          │ (retrieve+k+dis- │     │ (status + freshness) │
                          │ claimer+refusal) │     └──────────────────────┘
                          └────────┬─────────┘
                                   │
                                   ▼
                          ┌──────────────────┐
                          │ AnswerAuditLog   │
                          │ (JSONL)          │
                          └──────────────────┘
```

The `EmbeddingProvider` and `VectorStore` are interfaces — a real
pgvector or onnx embedder can be dropped in without touching the
answer engine.

## Test inventory (44 tests)

- `test-schema.ts` (4) — JSON Schema validation + required-field contract.
- `test-ingestion.ts` (7) — all 6 ingestors + version_hash.
- `test-chunker.ts` (4) — token counting + boundary preservation + split.
- `test-embedding.ts` (5) — determinism, near-identical cosine > 0.99, dims.
- `test-vector-store.ts` (5) — top-k, replacement, clear, errors.
- `test-citation.ts` (8) — missing / repealed / expired / stale / unknown.
- `test-answer-refusal.ts` (3) — refuses empty + random; no citations.
- `test-answer-disclaimer.ts` (2) — `NOT LEGAL ADVICE` + Armenian equivalent.
- `test-answer-expired.ts` (1) — refuses on fully-expired corpus.
- `test-export-checklist.ts` (2) — `{honey, RU}` and `{wine, EU}` return ≥3 items.
- `test-transport-http.ts` (3) — refuses 0.0.0.0; binds 127.0.0.1.

## Out of scope (v0.1)

- Real network ingest (any source).
- pgvector / onnx / OpenAI embeddings.
- Bidirectional sync.
- Armenian-language chunker improvements (current tokenizer is whitespace-split).
- Browser automation.
- WebSocket transport.

## License

LGPL-3.0 — same as the rest of A1 Suite by Odoo.