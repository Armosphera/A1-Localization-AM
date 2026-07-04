# Odoo Armenia RAG Source Discovery Catalog

Generated: `2026-07-04T11:33:59.453093+00:00`
Schema: `odoo_armenia_rag_source_discovery_catalog.v1`
Catalog status: `pass`

## Summary

- Required sources present: `4` / `4`
- Homepage metadata attempts: `4` / `4`
- Robots metadata attempts: `4` / `4`
- Homepage reachable: `3` / `4`
- Robots reachable: `1` / `4`
- Homepage URL candidates attempted/reachable: `12` / `8`
- Canonical homepage candidates: `3` / `4`
- Seeded URLs needing review: `0`
- Network errors: `2`
- Crawl/index still disabled: `0` / `0`
- Source content stored: `0`

## Source Matrix

| Rank | Domain | Type | Homepage | Robots | Recommended URL | Title | Robots Signal | Recommendation |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 10 | `arlis.am` | `law` | `200` | `404` | `https://www.arlis.am` | Գլխավոր | `robots_metadata_review_required` | `blocked_pending_source_policy` |
| 20 | `petekamutner.am` | `tax_authority` | `url_error` | `url_error` | `https://www.petekamutner.am` | `n/a` | `robots_unavailable_review_required` | `blocked_pending_source_policy` |
| 30 | `datalex.am` | `court` | `200` | `404` | `https://datalex.am` | DataLex ԴԱՏԱԿԱՆ ՏԵՂԵԿԱՏՎԱԿԱՆ ՀԱՄԱԿԱՐԳ | `robots_metadata_review_required` | `blocked_pending_source_policy` |
| 40 | `accountant.am` | `commentary` | `200` | `200` | `https://www.accountant.am` | Accountant.am - Կայք հաշվապահների համար և ոչ միայն Accountant.am | `robots_metadata_review_required` | `blocked_pending_source_policy` |

## Gates

| Gate | Status |
| --- | --- |
| `source_seed_file_present` | `pass` |
| `required_sources_present` | `pass` |
| `homepage_metadata_attempted` | `pass` |
| `robots_metadata_attempted` | `pass` |
| `homepage_url_candidates_attempted` | `pass` |
| `canonical_homepage_candidates_recorded` | `pass` |
| `metadata_only_recommendations_present` | `pass` |
| `crawl_still_disabled` | `pass` |
| `index_still_disabled` | `pass` |
| `no_source_content_stored` | `pass` |
| `no_crawl_or_link_following` | `pass` |
| `no_index_or_snippet_creation` | `pass` |
| `no_model_or_odoo_mutation` | `pass` |

## Safety

- Fetches only the seeded homepage URL, safe homepage URL variants, and `/robots.txt` for each source domain.
- Stores status/header/title/robots metadata only; response bodies are discarded.
- Does not crawl, follow links, index content, create snippets, call AI models, store credentials, approve sources, write Odoo records, post journals, or file submissions.
