# A1 Suite release evidence

Generated at: 2026-07-09T18:06:08Z
Release manifest version: 0.7
Release manifest file count: 313
SBOM SHA-256: `f597b7000709ff46527dae027bd06b540f68764e09d39573dc48038e5558567a`

## Control checks

| Check | Status | Notes |
|---|---:|---|
| SBOM validation | PASS | SBOM OK: 25 components |
| License policy | PASS | WARN: docs/release_notes_v0.6.md mentions Odoo Enterprise source code; review context<br>WARN: docs/supply_chain_security_governance.md mentions Odoo Enterprise source code; review context<br>WARN: prototype exception: mcp/a1-legacy-erp-mcp/package.json uses floating version @modelcontextprotocol/sdk=latest<br>WARN: prototype exception: mcp/a1-legal-rag-mcp/package.json uses floating version @modelcontextprotocol/sdk=latest<br>License policy OK |
| CI workflow controls | PASS | CI workflow controls OK |
| Secret scan | PASS | No obvious committed secrets found |

## Boundaries confirmed

- No live connection to the local legacy ERP is performed by the evidence generator.
- No real credentials are required.
- Odoo accounting write targets remain blocked by project policy.
- Legal RAG answer generation remains citation-first.

## Deferred gates

- Real LAN discovery.
- Odoo test database staging UAT.
- Production dependency pinning and lockfile freeze.
- Full reviewed ARLIS COA seed.
