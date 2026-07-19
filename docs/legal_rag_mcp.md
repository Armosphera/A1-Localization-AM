# A1 Legal RAG MCP — Armenian Legislation and Export Documentation

## Conclusion

The Legal RAG must be a separate MCP from the ERP connector. Its job is to answer operational legal/export questions with citations, version awareness, and source freshness checks. It must not mutate Odoo or the legacy ERP. It must not answer legal questions without source citations.

## Architecture

```text
a1-legal-rag-mcp
├── source registry
├── ingestion runs
├── document normalizer
├── chunker
├── append-only PostgreSQL projection contract
├── hash-bound SQLite/FTS read model for controlled development
├── citation validator
├── legal answer engine
└── MCP tools
```

## Initial source families

```text
ARLIS official legal acts
State Revenue Committee tax legislation
State Revenue Committee customs legislation
Ministry of Economy export/business materials
Food Safety Inspection Body export requirements
National Single Window permission documents
Trade.gov.am service catalog
DataLex case-specific judicial evidence
Accountant.am secondary discovery/commentary
```

## MCP tools

```text
legal.list_sources
legal.search
legal.answer
legal.check_export_requirements
legal.validate_citations
legal.discovery_status
legal.config_redacted
```

The current TypeScript MCP tools are fixture-only and disabled by default.
Production acquisition, version comparison, and refresh are not MCP write
tools; deterministic ingestion jobs publish a new immutable corpus first.

## Answer contract

Every `legal.answer` response must contain:

```text
1. Short conclusion.
2. Applicable source basis.
3. Practical checklist.
4. Exceptions/risks.
5. Citations with source URL, title, authority, version/status, retrieved_at.
6. Disclaimer: this is not legal advice.
```

## Refusal / caution cases

```text
No citation found -> refuse to answer and suggest source ingestion.
Source is repealed, future, expired, or stale -> refuse.
Conflicting unresolved sources -> refuse and require disposition.
Export country unknown -> provide general Armenian side checklist and ask for destination country.
High-risk legal/tax decision -> cite sources and flag human legal/accounting review.
```

## Source freshness

```text
ARLIS: track act number, status, version hash, retrieved_at.
SRC: track tax/customs section path and publication/update date where available.
Export sources: track product/category/country and form/checklist date.
```

## Storage

See `rag/schemas/legal_rag_postgres.sql` for the normalized append-only read
model, `data/governance/legal_rag_source_policy_v1.json` for the enforceable
source policy, and `docs/legal_rag_governance.md` for activation and release
gates.
