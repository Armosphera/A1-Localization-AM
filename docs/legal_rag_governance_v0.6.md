# Legal RAG Governance v0.6

## Conclusion

Legal RAG is a separate MCP and must never be treated as legal advice. It provides cited retrieval and operational checklists from approved Armenian sources. Answers without citations are refused.

## Source registry

Initial source classes:

1. ARLIS legal acts.
2. State Revenue Committee tax legislation.
3. State Revenue Committee customs legislation.
4. Ministry and inspection-body operational documents.
5. Export documentation and permit guidance.

## Ingestion controls

- Store source URL, authority, act number, status, language, retrieved date, and content hash.
- Preserve version metadata.
- Mark repealed or stale sources.
- Require manual approval for high-risk legal source additions.
- Keep answer logs with cited document IDs.

## Answer template

1. Conclusion.
2. Source basis.
3. Operational checklist.
4. Exceptions and risks.
5. Citation list.
6. Not-legal-advice disclaimer.

## Risk levels

| Level | Description | Required behavior |
|---|---|---|
| Low | General informational lookup | Cite sources |
| Medium | Operational compliance checklist | Cite and warn about review |
| High | Tax/customs/export obligation | Cite, provide checklist, recommend legal/accounting review |
| Critical | Penalties, dispute, criminal or sanctions risk | Refuse definitive advice and escalate to counsel |
