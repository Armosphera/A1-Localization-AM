# Odoo Armenia AI Copilot Path Recommended Answers

Generated: `2026-07-04T18:19:31.502615+00:00`
Schema: `odoo_armenia_ai_copilot_path_recommended_answer_packet.v1`
Recommendation status: `community_rag_review_provider_activation_blocked`
Filled answer keys: `8` / `8`

## Recommended Answers

| Key | Recommended Answer |
| --- | --- |
| `approval_status` | development_review_only_provider_activation_blocked |
| `credentials_storage_policy` | none |
| `enterprise_ai_access` | not_available_owner_selected_community_rag_primary |
| `fallback_embedding_model` | Metric-AI/armenian-text-embeddings-2-base |
| `fallback_generation_model` | Tweeties/tweety-7b-armenian-v24a |
| `odoo_online_database` | not_configured |
| `primary_copilot_path` | community_rag_primary |
| `proxy_contract_status` | not_applicable_community_rag_primary |

## Research Sources

| Source | Finding |
| --- | --- |
| [Odoo 19 AI agents documentation](https://www.odoo.com/documentation/19.0/applications/productivity/ai/agents.html) | Odoo 19 describes AI agents built from prompts, topics, sources, and tools; this maps to an Enterprise bridge only after lawful provider and database access are confirmed. |
| [Odoo 19 AI API keys documentation](https://www.odoo.com/documentation/19.0/applications/productivity/ai/apikeys.html) | Odoo AI app settings can manage provider credentials and providers; this project keeps credentials out of Odoo until owner/provider policy is approved. |
| [Metric-AI/armenian-text-embeddings-2-base](https://huggingface.co/Metric-AI/armenian-text-embeddings-2-base) | ATE-2 base is an Armenian text embedding model suitable as the current Community fallback embedding candidate. |
| [Tweeties/tweety-7b-armenian-v24a](https://huggingface.co/Tweeties/tweety-7b-armenian-v24a) | Tweeties Armenian 7B is the current Armenian generation candidate for local fallback planning. |
| `Odoo Armenia AI bridge/fallback catalog` | Local evidence proves Enterprise bridge metadata, ATE-2, Tweeties, requested source domains, and blocked safety posture are all tracked. |
| `Odoo Armenia AI copilot path review package` | The review package compares Enterprise bridge, Community RAG, and hybrid review while keeping activation-ready choices at zero. |
| `Odoo Armenia RAG source approval review package` | The four Armenian source domains have metadata-only owner approval recorded and remain blocked from crawl/index until legal/source-policy approval. |
| `Owner answer: Community RAG path` | Sam answered that Odoo Community RAG should remain the primary path instead of Odoo Enterprise/Odoo Online AI access. |

## Owner Notes

Use these as Sam's recommended AI copilot path answers for development planning. Sam selected Community Armenian RAG as the primary path. This does not approve AI provider activation, source crawling, indexing, snippet creation, model calls, credentials, accounting mutations, filing, or production use.

## Safety

- Development review only.
- Does not approve or activate AI provider policy.
- Does not store credentials.
- Does not call Odoo AI, open-source models, or external services.
- Does not approve RAG sources, crawl, index, create snippets, or store source content.
- Does not post journals, file submissions, or mark production ready.
