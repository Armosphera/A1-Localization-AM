# Odoo Armenia RAG Source Policy Recommended Answers

Generated: `2026-07-04T18:17:29.743134+00:00`
Schema: `odoo_armenia_rag_source_policy_recommended_answer_packet.v1`
Recommendation status: `source_policy_review_only_no_crawl_no_index`
Filled answer keys: `10` / `10`

## Recommended Answers

| Key | Recommended Answer |
| --- | --- |
| `accountant_am_approval` | metadata_only_approved |
| `arlis_am_approval` | metadata_only_approved |
| `crawl_policy_status` | disabled |
| `datalex_am_approval` | metadata_only_approved |
| `exceptions_or_required_changes` | Legal/robots/copyright review must approve exact source use, storage, crawl/index limits, retention, and citation policy before real ingestion. |
| `index_policy_status` | blocked |
| `petekamutner_am_approval` | metadata_only_approved |
| `reviewer_name` | Sam-delegated development research review; legal approval still required |
| `robots_policy_status` | pending_review |
| `storage_policy_status` | metadata_only |

## Research Sources

| Source | Finding |
| --- | --- |
| [ARLIS Armenian Legal Information System](https://arlis.am/) | ARLIS is the primary Armenian legal acts source candidate; use is still metadata-only pending legal/robots/copyright approval. |
| [State Revenue Committee / petekamutner.am](https://www.petekamutner.am/) | The Armenian tax authority source is a primary candidate for tax guidance and forms; real ingestion remains blocked pending source policy approval. |
| [DataLex judicial information system](https://datalex.am/) | DataLex exposes Armenian judicial/case-law search surfaces useful for legal context; real ingestion remains blocked pending source policy approval. |
| [accountant.am](https://accountant.am/) | Accountant.am is useful as a professional/accounting interpretation source candidate, but it should rank below official sources and requires explicit usage approval. |
| `Odoo Armenia RAG source approval review package` | Local review evidence tracks four source packets with metadata-only owner approval recorded; legal, robots, storage, crawl, and index policy remain blocked. |
| `Odoo Armenia RAG ingestion checklist` | The sync checker proves the ingestion checklist is metadata-only and no crawl/index/model-call attempts are enabled. |
| `Odoo Armenia AI copilot path review package` | Community RAG is the selected path, but it can activate only after source policy and model/provider policy gates are closed. |
| `Owner answer: metadata-only source use` | Sam approved all recommended source candidates for metadata-only use; crawling/indexing remains blocked pending legal/robots review. |

## Owner Notes

Use these as Sam's recommended RAG source-policy answers for development planning. Sam approved the four requested sources for metadata-only use. Official sources should be ranked first, accountant.am should be treated as secondary professional context, and no source content may be crawled, stored, indexed, embedded, summarized, or used in model calls until legal/robots/storage approval is explicit.

## Safety

- Source-policy review only.
- Does not approve sources or apply source-policy changes.
- Does not crawl, index, store source content, create snippets, or store credentials.
- Does not call external services or AI models.
- Does not post journals, file submissions, or mark production ready.
