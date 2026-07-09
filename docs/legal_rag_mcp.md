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
├── PostgreSQL + pgvector production store
├── SQLite/FTS fallback for local development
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
```

## MCP tools

```text
legal.list_sources
legal.search
legal.answer
legal.get_act
legal.compare_versions
legal.check_export_requirements
legal.refresh_source
legal.validate_citations
```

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
Source is repealed or outdated -> answer only with warning.
Conflicting sources -> present conflict and ask for legal review.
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

See `rag/schemas/legal_rag_postgres.sql` for the production schema skeleton and `rag/sources/initial_legal_sources.yaml` for the first source registry.
