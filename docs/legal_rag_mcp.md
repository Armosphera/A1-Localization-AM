# Legal RAG MCP

> **Status:** Phase 7 of master plan v2. **Module path:** `mcp/a1-legal-rag-mcp/`
> **Audience:** Legal/compliance reviewers, CPA, operators, and developers
> extending the corpus.
> **Owner:** Mavis (for Samvel Stepanyan, CFO).

---

## What it does

The Legal RAG MCP is a **citation-bounded legal answer engine** for
Armenian legislation, regulation, and export-related requirements. It
exposes a stable MCP tool surface that the rest of A1 Suite (including
the Odoo copilot facade) can call to ask natural-language questions in
Armenian, Russian, or English and get answers that:

1. **Cite every claim** to a real, indexed document in the corpus.
2. **Refuse to answer** if no citation is available.
3. **Carry a "not legal advice" disclaimer** on every response.
4. **Flag expired or repealed acts** and refuse to cite them as current law.
5. **Are auditable** — every question and answer is logged with the
   retrieved chunks, cited document IDs, and the disclaimer presence flag.

It is **separate** from the Legacy ERP MCP. They share the audit log
format but not the corpus, the database, or the deployment lifecycle.

---

## Sources

The first batch of indexed sources covers the most common regulatory
touchpoints for Armenian businesses:

| Source | Coverage | Refresh cadence |
|---|---|---|
| **ARLIS** (`arlis.am`) | All Armenian legislation (laws, ministerial orders, government decrees) | Daily |
| **SRC tax** (`taxservice.am`) | Tax code, VAT, profit, withholding, transfer pricing, international taxation | Daily |
| **SRC customs** (`customs.am`) | Customs code, EAEU regulations, import/export procedures | Daily |
| **Ministry of Economy** (`mineconomy.am`) | Export licensing, investment, SME support | Weekly |
| **Food Safety Inspection Body** (`snco.am` / `fbsc.am`) | Food export certificates, ISO 22000, HACCP | Weekly |
| **National Single Window** (`e-gov.am` / `nsw.am`) | Export/import single-window procedures | Weekly |

Each source has:

- A dedicated **ingestor** under
  `mcp/a1-legal-rag-mcp/src/ingestors/<source>/`.
- A **normalizer** that converts source-specific HTML/PDF to a common
  `legal.document` shape (title, URL, publication date, status, body).
- A **chunker** that splits documents into `legal.chunk` records
  (default 800 tokens, 100-token overlap).
- An **embedder** that produces vectors via the configured embedding
  backend (pgvector in prod, sqlite-vec in dev).

---

## Citation rules

Every answer must satisfy these rules before it leaves the engine:

1. **Every claim** in the answer body must have at least one citation
   in the `sources` array.
2. **Every citation** must reference a real `legal.document.id` in the
   corpus — not a generated UUID, not a stale cache.
3. **Expired or repealed acts** are flagged in `legal.document.status`
   and **excluded from citations by default**. To include them
   explicitly, the caller must pass `include_expired: true` (logged as a
   warning in the audit log).
4. **Acts in force for less than 30 days** are flagged as "very recent"
   in the answer body, with a note that case law and implementation
   guidance may not yet exist.
5. **No claim** may reference a source that has not been refreshed in
   the last `A1_LEGAL_RAG_STALENESS_DAYS` (default 30 days). Stale
   sources are auto-flagged and excluded.

---

## Disclaimer policy

Every answer carries a fixed disclaimer footer:

```
Այս պատասխանը տրամադրվում է տեղեկատվական նպատակներով և չի հանդիսանում իրավական
խորհրդատվություն: Որոշումներ կայացնելուց առաջ խորհրդակցեք ձեր փաստաբանի կամ հարկային
խորհրդատուի հետ:

This answer is provided for informational purposes only and does not
constitute legal advice. Consult your attorney or tax advisor before
making decisions.
```

The disclaimer is added by the answer builder, not the model, so the
model cannot omit it.

---

## How to add a source

1. **Implement the ingestor.** Create
   `mcp/a1-legal-rag-mcp/src/ingestors/<source>/index.ts`. It must
   export `fetch(url): AsyncIterable<RawDocument>` and
   `normalize(raw): LegalDocument`.

2. **Register the source.** Add a row to
   `rag/schemas/legal.source.json`:

   ```json
   {
     "id": "src_my_new_source",
     "name": "My New Source",
     "url": "https://example.gov.am",
     "kind": "html",
     "refresh_cadence_hours": 168,
     "license": "public",
     "notes": "Public registry; no auth required"
   }
   ```

3. **Add fixtures.** Drop 3-5 representative documents into
   `rag/fixtures/<source>/` and register them in
   `rag/fixtures/<source>/manifest.json`. The tests require fixtures
   to exist for any new source.

4. **Write tests.** Minimum coverage:
   - Ingest a fixture end-to-end.
   - Cite the fixture in a `legal.answer` call.
   - Refuse to cite when the fixture is marked expired.
   - Refuse to answer when no citation is available.

5. **Update the answer audit log schema** if the new source introduces
   a new metadata field.

6. **Open a PR.** CI runs the citation validator, which fails if any
   answer in the test corpus lacks a citation.

---

## Tool surface (v1.0)

| Tool | Purpose |
|---|---|
| `legal.search` | Free-text search across the corpus; returns top-K chunks. |
| `legal.answer` | Generate a structured answer to a natural-language question. |
| `legal.get_act` | Fetch a specific act by ID or by ARLIS URL. |
| `legal.compare_versions` | Diff two versions of the same act. |
| `legal.check_export_requirements` | Given an HS code + destination country, list the required certificates, licenses, and forms. |
| `legal.list_sources` | List all indexed sources with last-refresh timestamps and document counts. |
| `legal.refresh_source` | Trigger a refresh for one source (admin-only). |
| `legal.validate_citations` | Given a list of document IDs, verify they exist and are not expired. |

---

## Answer shape

Every `legal.answer` returns a fixed shape:

```json
{
  "conclusion": "Short 1-3 sentence summary in the user's language.",
  "normative_basis": ["Law N 39-Ն, §6", "Tax Code, Article 123"],
  "practical_checklist": [
    "Verify the partner's tax ID via SRC e-filing portal",
    "File the VAT return within 20 days of period end"
  ],
  "risks": ["Recent change — case law may not yet exist"],
  "sources": [
    {
      "id": "arlis-act-39N-2026",
      "title": "Հաշվապահական հաշվառման հաշիվների ցանկ",
      "url": "https://www.arlis.am/hy/acts/222875",
      "status": "in_force",
      "citation_count": 2
    }
  ],
  "disclaimer": "Այս պատասխանը տրամադրվում է տեղեկատվական նպատակներով...",
  "expired_acts_cited": [],
  "stale_sources_warned": []
}
```

The shape is enforced by the answer builder, not the model.

---

## Tests

| Test | Asserts |
|---|---|
| `fixture ingestion end-to-end` | Fixture PDF → `legal.document` → `legal.chunk` → embedded. |
| `refusal without citations` | A query that matches no chunk returns `conclusion: "insufficient citation"` with an empty `sources` array. |
| `citation validation` | Every answer's `sources[].id` exists in `legal.document` and is not expired. |
| `expired act warning` | An act with `status: 'expired'` is excluded from citations unless `include_expired: true` is passed. |
| `disclaimer presence` | Every answer's `disclaimer` field equals the canonical disclaimer for the requested language. |
| `stale source refusal` | A source with `last_refreshed > staleness_days` is excluded and noted in `stale_sources_warned`. |
| `no leakage of secrets` | The answer builder never includes environment variables, .env contents, or credential material. |

---

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Every answer says "insufficient citation" | Corpus not indexed or query mismatched | `docker compose exec a1-legal-rag-mcp npm run corpus:stats`; if zero, run `npm run ingest:all` |
| Answer cites an act you know is repealed | Stale corpus | `npm run refresh:source -- --source arlis` |
| Answer is missing the disclaimer | Should never happen; builder-level bug | File an incident; the test suite should catch this in CI |
| Slow answer latency | Embedding backend cold or large corpus | Check pgvector index; raise `A1_LEGAL_RAG_TOP_K` only after profiling |
| Embedding model changed and old chunks are stale | Schema migration required | Run `npm run reembed:all -- --model <new-model>` after backup |

---

## Where to read more

- **Master plan v2 §6 + Phase 7:** [`docs/a1-suite-by-odoo-plan-20260709-v2.md`](docs/a1-suite-by-odoo-plan-20260709-v2.md)
- **Security model:** [`docs/security.md`](docs/security.md)
- **Operator runbook (refresh, audit log):** [`A1_SUITE_OPERATIONS.md` §8](../A1_SUITE_OPERATIONS.md)
- **ARLIS COA reference (related):** [`docs/armenian_coa.md`](docs/armenian_coa.md)