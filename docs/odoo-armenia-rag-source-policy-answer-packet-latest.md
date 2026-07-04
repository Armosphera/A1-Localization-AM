# Odoo Armenia RAG Source Policy Answer Packet

Generated: `2026-07-04T03:34:50.082182+00:00`
Source sync check generated: `2026-07-04T03:24:06.142417+00:00`
Overall status: `development_ready_blocked_by_owner_gates`
Decision: `rag_source_policy`
Recommended default: `no_crawl_no_index_until_owner_legal_approval`
Answer keys: `10`; filled answers: `0`.

Answer these questions in the JSON artifact. This packet prepares owner/legal source-policy review for accountant.am, arlis.am, datalex.am, and petekamutner.am only; it does not approve sources, crawl, index, store source content, create RAG snippets, call models, or clear owner gates.

## Live Evidence

RAG source packets: 4; sources: 4; blocked: 4; ready/applied: 0/0; owner/legal approved: 0/0; robots allowed: 0; storage/crawl/index policies enabled: 0/0/0; checklist rows: 4; packet rows/missing: 4/0; safe to ingest: 0; blocked rows: 4; owner/legal/robots next: 4/0/0; storage/crawl/index next: 0/0/0; apply packet next: 0; source writes applied: 0; crawl/index allowed: 0/0; unsafe packets/rows: 0/0; blocker count: 60; next: owner_legal_source_policy_approval

## Questions

| Key | Source Policy | RAG Policy | Question | Guidance | Example |
| --- | --- | --- | --- | --- | --- |
| `reviewer_name` | `yes` | `no` | Who is the owner/legal reviewer for Armenian RAG source policy? | Capture role/name metadata only; avoid personal contact details in this packet. | legal reviewer / project owner |
| `arlis_am_approval` | `yes` | `yes` | May arlis.am content be used for Armenian accounting/tax RAG? | Reference the approved use, robots, copyright, storage, crawl, and index posture. | blocked pending legal review |
| `petekamutner_am_approval` | `yes` | `yes` | May petekamutner.am content be used for Armenian accounting/tax RAG? | Reference the approved use, robots, copyright, storage, crawl, and index posture. | blocked pending legal review |
| `datalex_am_approval` | `yes` | `yes` | May datalex.am content be used for Armenian accounting/tax RAG? | Reference the approved use, robots, copyright, storage, crawl, and index posture. | blocked pending legal review |
| `accountant_am_approval` | `yes` | `yes` | May accountant.am content be used for Armenian accounting/tax RAG? | Reference the approved use, robots, copyright, storage, crawl, and index posture. | blocked pending legal review |
| `robots_policy_status` | `no` | `yes` | What is the robots/terms review status for the four RAG sources? | Use blocked, allowed, not_required, or source_specific with evidence references. | blocked |
| `storage_policy_status` | `no` | `yes` | What content storage policy is approved for RAG source material? | Use metadata_only, snippets, embeddings_only, or private_retained_source with retention metadata. | metadata_only |
| `crawl_policy_status` | `no` | `yes` | What crawl policy is approved for the four RAG sources? | Use disabled, manual_upload_only, scheduled_crawl, or source_specific with limits. | disabled |
| `index_policy_status` | `no` | `yes` | What index/vector-storage policy is approved for RAG source material? | Use blocked, snippets_only, embeddings_only, approved, or source_specific. | blocked |
| `exceptions_or_required_changes` | `no` | `no` | What exceptions or required source-policy changes did the reviewer identify? | Use none, or provide private issue references and required correction metadata. | none |

## Blank JSON Shape

Fill only the values under `answer_template.answers`, `evidence`, and `owner_notes`.

```json
{
  "decision_id": "rag_source_policy",
  "title": "Approve legal/tax source policy for RAG",
  "source_kind": "operator_supplied",
  "blocking_gates": [
    "ai_rag_activation_gate"
  ],
  "answers": {
    "reviewer_name": "",
    "arlis_am_approval": "",
    "petekamutner_am_approval": "",
    "datalex_am_approval": "",
    "accountant_am_approval": "",
    "robots_policy_status": "",
    "storage_policy_status": "",
    "crawl_policy_status": "",
    "index_policy_status": "",
    "exceptions_or_required_changes": ""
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
- Does not approve sources or apply source-policy changes.
- Does not crawl, index, store source content, create snippets, or store credentials.
- Does not call external services or AI models.
- Does not post journals or file submissions.
