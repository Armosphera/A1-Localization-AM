# Odoo Armenia AI Copilot Path Answer Packet

Generated: `2026-07-04T03:43:36.138599+00:00`
Source sync check generated: `2026-07-04T03:34:59.283490+00:00`
Overall status: `development_ready_blocked_by_owner_gates`
Decision: `ai_copilot_path`
Recommended default: `community_rag_fallback_until_enterprise_contract_confirmed`
Answer keys: `8`; filled answers: `0`.

Answer these questions in the JSON artifact. This packet prepares the AI copilot path decision only; it does not approve provider policy, activate Enterprise AI, store credentials, call Odoo AI, call open-source models, crawl, index, create RAG snippets, or clear owner gates.

## Live Evidence

AI provider policies: 1; latest=blocked; source/backend policy=blocked/blocked; ready sources/embedding/generation/enterprise=0/0/0/0; copilot requests=1; latest request=blocked; model/crawl/index attempts=false/false/false; guardrail=passed language=hy; guardrail cleanup=true; RAG sample=passed; fallback embedding=Metric-AI/armenian-text-embeddings-2-base; fallback generation=Tweeties/tweety-7b-armenian-v24a; ready AI sources/backends=0/0; next: choose_enterprise_bridge_or_community_rag_fallback

## Questions

| Key | Enterprise Bridge | Community RAG | Question | Guidance | Example |
| --- | --- | --- | --- | --- | --- |
| `enterprise_ai_access` | `yes` | `no` | Do we have lawful Odoo Enterprise/Odoo Online AI access for this project? | Use yes, no, under_review, or not_applicable, with contract/evidence references only. | under_review |
| `odoo_online_database` | `yes` | `no` | Which Odoo Online/Enterprise database or tenant would provide the AI bridge? | Use a private reference or explicitly mark not applicable; do not store credentials here. | private-contract-ref://odoo-online-db |
| `proxy_contract_status` | `yes` | `no` | What is the Odoo AI proxy/contract status? | Use blocked, under_review, approved_for_pilot, or not_applicable. | blocked |
| `credentials_storage_policy` | `yes` | `yes` | Where may AI credentials or proxy tokens be stored, if any? | Use none, external_secret_manager, local_env_only, or private_encrypted_vault. | none |
| `primary_copilot_path` | `yes` | `yes` | Which path should be primary: Enterprise bridge, Community RAG fallback, or hybrid review? | Use enterprise_bridge, community_rag_fallback, hybrid_review, or blocked. | community_rag_fallback |
| `fallback_embedding_model` | `no` | `yes` | Which fallback Armenian embedding model should be used if Community RAG is primary? | Use the exact Hugging Face model id or private model reference; ATE-2 evidence currently maps to the Armenian embedding fallback candidate. | Metric-AI/armenian-text-embeddings-2-base |
| `fallback_generation_model` | `no` | `yes` | Which fallback Armenian generation model should be used if Community RAG is primary? | Use the exact Hugging Face model id or private model reference. | Tweeties/tweety-7b-armenian-v24a |
| `approval_status` | `yes` | `yes` | What is the approval status for the AI copilot path decision? | Use blocked, approved_for_review, approved_for_pilot, or rejected_with_changes. | blocked |

## Blank JSON Shape

Fill only the values under `answer_template.answers`, `evidence`, and `owner_notes`.

```json
{
  "decision_id": "ai_copilot_path",
  "title": "Choose Enterprise AI bridge or Community RAG fallback",
  "source_kind": "operator_supplied",
  "blocking_gates": [
    "ai_rag_activation_gate"
  ],
  "answers": {
    "enterprise_ai_access": "",
    "odoo_online_database": "",
    "proxy_contract_status": "",
    "credentials_storage_policy": "",
    "primary_copilot_path": "",
    "fallback_embedding_model": "",
    "fallback_generation_model": "",
    "approval_status": ""
  },
  "evidence": "",
  "owner_notes": ""
}
```

## Safety

- Blank template only.
- Does not store filled answer bodies.
- Does not create Odoo records.
- Does not clear owner gates.
- Does not approve or activate AI provider policy.
- Does not store credentials.
- Does not call Odoo AI, open-source models, or external services.
- Does not crawl, index, create snippets, post journals, or file submissions.
