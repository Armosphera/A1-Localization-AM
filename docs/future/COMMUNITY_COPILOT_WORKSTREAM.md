# Community Copilot workstream

**Product boundary:** optional, separately versioned, no Odoo Enterprise code,
no imitation of Enterprise source, no native Odoo accounting postings.

## Architecture

1. `a1_suite_copilot` provides the company/user-scoped Odoo workspace and
   immutable message/result hashes.
2. `a1_copilot_gateway` provides Unix-only authorization, bounded requests,
   value-free audit and deterministic routing without a model.
3. The legal RAG read model supplies hash-bound, temporally valid citations.
4. The Armsoft mirror supplies only approved owner-scoped projections and
   enqueue-only synchronization requests.
5. Optional local or approved model providers may summarize curated evidence;
   all core flows must pass with every model disabled.
6. Telegram, WhatsApp and voice are separate bridges with sender, company,
   retention, privacy and provider gates.

## Delivery phases

| Phase | Deliverable | Current state |
|---|---|---|
| C0 | Model-off Odoo/gateway security boundary | Implemented; dual-architecture Linux matrix passed. |
| C1 | Immutable corpus/source policy contract | Implemented with a synthetic four-document fixture; production content HOLD. |
| C2 | Deterministic authority, temporal, conflict and refusal engine | Implemented and regression-tested. |
| C3 | Armenian legal/accounting retrieval evaluation harness | Five-case synthetic contract evaluation passes; full semantic evaluation HOLD. |
| C4 | Reproducible ARLIS/SRC/DataLex/accountant.am acquisition | Protected acquisition foundation implemented. Dated source-specific terms and robots evidence captured; commercial corpus rights remain HOLD. |
| C5 | Local Armenian model/embedding evaluation | Exact ATE-2-large retrieval-only implementation and lock are complete. Model weights are not bundled; native Linux model-load/latency and full Armenian accounting/tax semantic benchmarks remain HOLD. Lexical mode remains independently operational. |
| C6 | Customer policy and external channels | Pending per-customer Telegram/WhatsApp/voice registrations and privacy controls. |
| C7 | Native-Linux provider release | Pending exact production corpus, provider matrix and separately signed tuple. |

## Non-negotiable acceptance

- A secondary source never silently outranks ARLIS or official SRC material.
- A stale, repealed, future, conflicting, hash-drifted or unapproved corpus
  refuses instead of answering.
- Every non-refusal exposes exact source URL, act/version, anchor, effective
  date, status-check date, content hash and corpus hash.
- The full gateway still starts and reports status when models and providers
  are disabled.
- No prompt or answer values enter the gateway audit log.
- Production promotion requires its own signed provider tuple; owner approval
  cannot replace missing engineering evidence.

## C4 acquisition boundary

Official ARLIS and SRC items use a bounded, one-document-at-a-time HTTPS
adapter with immutable raw evidence and deterministic extraction. DataLex and
Accountant.am use a separate metadata-only adapter that discards the fetched
body and cannot supply answer text. Both paths are network-free in tests,
retry transient failures within a fixed bound, reject unsafe redirects and
destinations, and publish atomically into ignored owner-only storage.

The acquisition code is production-shaped, but it is not production-cleared.
The exact four-source terms/robots evidence is now privately captured and
publicly hash-bound without page bodies. Full Armenian corpus rights, content
and legal review, evaluation thresholds, native-Linux provider evidence, and a
signed provider tuple remain required. Robots absence or allow-all rules have
no production-rights effect.
