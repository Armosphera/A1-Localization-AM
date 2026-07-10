# Legal RAG Governance

Conclusion: Legal RAG is a separate MCP service and must behave as a cited research assistant, not as an uncited legal oracle. Every answer must carry source citations, source status and freshness awareness.

## Source registry

The machine-readable source registry is:

```text
data/governance/source_governance_registry.json
```

Initial governed sources include ARLIS, State Revenue Committee tax/customs resources, export documentation sources, Odoo official documentation, MCP official specification and OCA documentation.

## Ingestion requirements

Every ingested document must store:

- source name;
- source URL;
- authority;
- act number where applicable;
- language;
- status;
- effective date where available;
- retrieval timestamp;
- version hash;
- topic tags;
- export tags if relevant.

## Answer requirements

Every legal answer must include:

1. concise conclusion;
2. cited source basis;
3. practical checklist where appropriate;
4. warning for stale, repealed or uncertain source status;
5. disclaimer that the answer is not legal advice.

## Refusal behavior

The service must refuse or mark the answer insufficient when:

- no citation is available;
- the source status cannot be determined for a high-impact legal question;
- retrieved sources conflict and no reviewer has resolved the conflict;
- the question asks for a definitive legal action without enough source basis.

## Export documentation taxonomy

Export-oriented corpus tags should include:

- certificate of origin;
- invoice;
- customs declaration;
- health certificate;
- phytosanitary certificate;
- food safety export documents;
- EAEU customs rules;
- destination-country requirements;
- sanctions/restrictions review where applicable.
