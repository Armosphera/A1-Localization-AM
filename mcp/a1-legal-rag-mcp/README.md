# A1 Legal RAG MCP

Separate MCP server for Armenian legislation, tax/customs rules, export documentation and source-cited legal answers.

This server must not produce uncited legal answers. Every answer tool response must contain source metadata and a non-legal-advice disclaimer.

The embedded documents are synthetic/development fixtures and are disabled by
default. A local evaluation must set both:

```text
A1_LEGAL_RAG_CORPUS_MODE=synthetic_fixture
A1_LEGAL_RAG_SYNTHETIC_FIXTURE_APPROVED=true
```

This never grants production approval. Production legal answers use the
hash-bound corpus/index contract behind `a1_copilot_gateway`; a future MCP
release may proxy that curated read model after its own signed provider tuple.
