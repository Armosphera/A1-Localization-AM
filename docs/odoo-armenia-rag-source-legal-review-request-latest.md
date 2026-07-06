# Odoo Armenia RAG Source Legal Review Request

Generated: `2026-07-05T13:30:38.369057+00:00`
Schema: `odoo_armenia_rag_source_legal_review_request.v1`
Request status: `ready_for_legal_robots_review`
Production status: `blocked_pending_legal_robots_storage_crawl_index_approval`

## Summary

- Sources: `4` / `4`
- Metadata-only owner approved: `4`
- Legal/robots review requests: `4` / `4`
- Crawl/index disabled: `4` / `4`
- Content stored / crawl allowed / index allowed / model allowed: `0` / `0` / `0` / `0`
- Official/secondary sources: `3` / `1`
- Unsafe rows: `0`

## Source Requests

| Rank | Domain | Role | Homepage | Robots | Legal | Storage | Crawl | Index | Safe To Ingest |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 10 | `arlis.am` | `primary_authoritative_law` | `200` `reachable` | `404` `robots_metadata_review_required` | `pending` | `metadata_only` | `disabled` | `disabled` | `false` |
| 20 | `petekamutner.am` | `primary_tax_authority_guidance` | `0` `review_required` | `0` `robots_unavailable_review_required` | `pending` | `metadata_only` | `disabled` | `disabled` | `false` |
| 30 | `datalex.am` | `secondary_authoritative_case_law_context` | `200` `reachable` | `404` `robots_metadata_review_required` | `pending` | `metadata_only` | `disabled` | `disabled` | `false` |
| 40 | `accountant.am` | `secondary_non_authoritative_professional_context` | `200` `reachable` | `200` `robots_metadata_review_required` | `pending` | `metadata_only` | `disabled` | `disabled` | `false` |

## Review Questions

- Is metadata-only tracking of the source domain, URL, title, HTTP status, and robots status allowed?
- May page content be crawled for Armenia accounting/tax RAG? If yes, specify exact paths, rate limits, retention, and attribution.
- May excerpts, snippets, embeddings, or summaries be stored? If yes, specify retention, citation, and deletion requirements.
- Is a missing, unavailable, or HTTP 404 robots.txt response acceptable for metadata-only/manual review, and what extra caution is required?
- For accountant.am, may professional commentary be used only as secondary, non-authoritative context below official sources?

## Production Blockers

- `legal_review_missing`
- `robots_review_missing`
- `source_storage_policy_missing`
- `crawl_scope_missing`
- `index_embedding_policy_missing`
- `retention_attribution_policy_missing`
- `model_activation_approval_missing`

## Gates

| Gate | Status |
| --- | --- |
| `discovery_catalog_present` | `pass` |
| `approval_review_package_present` | `pass` |
| `recommended_answer_packet_present` | `pass` |
| `recommended_answer_validation_present` | `pass` |
| `required_sources_present` | `pass` |
| `metadata_only_owner_approval_recorded` | `pass` |
| `legal_reviews_pending` | `pass` |
| `robots_reviews_pending` | `pass` |
| `metadata_storage_only` | `pass` |
| `crawl_policy_disabled` | `pass` |
| `index_policy_disabled` | `pass` |
| `no_content_storage` | `pass` |
| `no_crawl_index_model_activation` | `pass` |
| `no_unsafe_flags` | `pass` |

## Safety

- Reads only local generated JSON evidence.
- Does not fetch websites or robots.txt, crawl, index, store source text, create snippets, store credentials, or call AI models.
- Does not create Odoo records, approve/apply source policy, post journals, or file submissions.
