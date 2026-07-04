# Odoo Armenia AI Copilot Path Review Package

Generated: `2026-07-04T05:53:09.729269+00:00`
Schema: `odoo_armenia_ai_copilot_path_review_package.v1`
Review status: `pass`
Production status: `blocked_pending_owner_provider_ai_path_and_source_policy`

## Summary

- Seeded path choices: `3` / `3`
- Activation-ready choices: `0` / `3`
- Enterprise backend present: `true`
- ATE-2 embedding backend present: `true`
- Armenian generation backend present: `true`
- Required HF models present/live: `2` / `2`; `2` / `2`
- Required RAG sources present: `4` / `4`
- AI path answers: `0` / `8`
- Enterprise answers: `0` / `6`
- Community RAG answers: `0` / `5`
- Fallback model confirmations: `0` / `2`

## Path Choices

| Path | Seeded | Activation Ready | Answers | Evidence | Next Action |
| --- | --- | --- | ---: | --- | --- |
| `enterprise_bridge` | `true` | `false` | 0/6 | enterprise backend seeded; proxy payload tools disabled; source scope restricted to l10n_am_ai | `fill_ai_copilot_path_answer_packet` |
| `community_rag_fallback` | `true` | `false` | 0/5 | Metric-AI/armenian-text-embeddings-2-base seeded; Tweeties/tweety-7b-armenian-v24a seeded; required HF models live-found 2/2; required RAG sources present 4/4 | `fill_ai_copilot_path_answer_packet_and_rag_source_policy_packet` |
| `hybrid_review` | `true` | `false` | 0/8 | enterprise bridge seed present; community fallback seed present; hybrid provider policy kind seeded | `choose_primary_path_and_fill_owner_provider_answers` |

## Operator Choice

- Ready local choices: `enterprise_bridge, community_rag_fallback, hybrid_review`
- Recommended default: `community_rag_fallback_until_enterprise_contract_confirmed`
- Answer key to fill: `primary_copilot_path`
- Next answer packet: `docs/odoo-armenia-ai-copilot-path-answer-packet-latest.json`
- Next source policy packet: `docs/odoo-armenia-rag-source-policy-answer-packet-latest.json`

## Production Blockers

- `primary_ai_copilot_path_missing`
- `lawful_enterprise_ai_access_or_explicit_fallback_decision_missing`
- `ai_credentials_storage_policy_missing`
- `odoo_ai_proxy_contract_missing_if_enterprise`
- `ate2_and_generation_model_owner_confirmation_missing_if_community`
- `rag_source_owner_legal_policy_missing`
- `ai_provider_activation_approval_missing`

## Gates

| Gate | Status |
| --- | --- |
| `activation_stays_blocked` | `pass` |
| `answer_packet_present` | `pass` |
| `answer_validation_missing_answers` | `pass` |
| `bridge_catalog_present` | `pass` |
| `bridge_catalog_ready` | `pass` |
| `bridge_catalog_schema` | `pass` |
| `choices_seeded` | `pass` |
| `hf_model_catalog_present` | `pass` |
| `hf_model_catalog_schema` | `pass` |
| `hf_required_models_ready` | `pass` |
| `no_unsafe_ai_actions` | `pass` |
| `rag_source_review_present` | `pass` |
| `rag_sources_ready_for_review_not_activation` | `pass` |

## Safety

- Reads only local seed files and generated metadata evidence.
- Does not activate Odoo Enterprise AI, call Hugging Face/local models, or call external services.
- Does not store credentials or filled answer bodies.
- Does not crawl, index, create RAG snippets, approve sources, or approve provider policy.
- Does not create Odoo records, post journals, file submissions, or mutate accounting records.
