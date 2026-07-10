# ADR-005: Legal RAG answers require citations

## Status
Accepted.

## Decision
Legal RAG MCP must refuse legal answers when it cannot cite source documents. Stale/repealed sources must be flagged.

## Consequences
- `legal.answer` and `legal.check_export_requirements` require citation validation.
- Source registry must store status, retrieval date and source hash where possible.
