# Armenia Accounting and Tax AI

This add-on is the open-source fallback when Odoo Enterprise AI is unavailable.

Status: 0.9.2. Adds the installed read-only Community RAG Activation Queue, joining the four Armenian source-policy rows, ATE-2 embedding candidate, Armenian generation candidate, dedicated Community RAG provider policy, and synthetic RAG proof into one no-crawl/no-model-call development queue. Carries Sam's recommended Community RAG source-policy answer into installed Odoo data as metadata-only owner approval for the four public Armenian source domains. Copilot requests can navigate directly to the Community RAG queue and guardrail proof list without creating records, crawling, indexing, calling models, storing credentials, or mutating accounting records. Approved source/backend metadata can make policy packets ready without crawling, indexing, calling models, storing credentials, or mutating accounting records. Real public-domain ingestion and production use remain approval-blocked.

Initial policy:

- read-only advisory copilot;
- source-gated RAG for Armenian accounting and tax;
- no tax filing, journal posting, approval, or record mutation;
- official-source priority before commentary;
- optional internal memory references for approved project context recall.

Candidate source families:

- `arlis.am` for official legal texts;
- `petekamutner.am` for tax authority material;
- `datalex.am` for court/practice references;
- `accountant.am` for professional commentary and examples.

Installed gates:

- `AI Sources` records source approval, robots review, storage policy, crawl permission, index permission, and readiness.
- `RAG Source Approvals` records the owner/legal/robots/storage/crawl/index checklist before any source can be promoted from metadata-only to ingestion-ready.
- `RAG Ingestion Checklist` marks the four requested Armenian domains as recommended public sources and shows whether metadata-only owner approval has been recorded, without treating that as legal, crawl, index, storage, or production approval.
- `Community RAG Activation Queue` shows the ordered Community RAG development path: four source-policy rows, ATE-2 embeddings, Armenian generation, Community RAG provider policy, and the synthetic proof. It keeps activation, content storage, embeddings, model calls, accounting mutation, journal posting, filing submission, and production flags false until source/legal/backend approvals are real.
- `Record Recommended Metadata-Only Owner Approval` records Sam's approval of the four public Armenian source domains for metadata-only Community RAG planning. The same action is run during module install/update so dev databases stay synchronized with the owner answer. It leaves legal, robots/source, PII/retention, copyright/content, storage, crawl, and index gates blocked and does not apply source metadata.
- `Backend Candidates` records Enterprise, local, Hugging Face inference, embedding, and translation candidates.
- `tools/odoo_ai_hf_model_catalog.py` builds a metadata-only catalog for the seeded Hugging Face fallback candidates and verifies ATE-2/Tweeties model-card metadata without downloading weights or calling inference.
- `tools/odoo_ai_copilot_path_review_package.py` renders the no-activation owner/provider choice package across Enterprise bridge, Community ATE-2/Tweeties RAG fallback, and hybrid review.
- `tools/odoo_rag_source_discovery_catalog.py` performs live metadata-only homepage, safe URL-variant, and robots.txt discovery for `arlis.am`, `petekamutner.am`, `datalex.am`, and `accountant.am`; it stores status/header/title/robots signals only and discards response bodies.
- `Readiness Checks` verify that at least one approved RAG source, one approved embedding backend, and one approved generation backend exist before activation.
- `Copilot Requests` capture advisory questions, prepare blocked/ready policy packets from approved source/backend/memory state, and open the Community RAG activation queue plus guardrail proof list as no-op navigation actions.
- `Provider Policies` evaluate Enterprise bridge and Community RAG activation readiness without storing credentials or executing calls.
- `Copilot Guardrail Proofs` create a temporary Armenian copilot request, prove it either blocks before approval or becomes activation-ready after approved metadata, confirm official source ordering, then delete the request.
- `Odoo Online Provider` proxy tests exercise the Enterprise bridge payload with `tools_enabled = false` and `sources = l10n_am_ai` through a mocked HTTP call only.
- `RAG Snippets` records approved snippets for future retrieval. It remains empty for real sources until owner/legal/source policy approvals are complete.
- `RAG Pipeline Proofs` records self-cleaning synthetic retrieval proofs over temporary snippets and temporary ATE-2/Tweeties backends.
- Source approval packets, readiness checks, copilot requests, provider policies, and sample RAG proofs do not crawl, index real content, call models, post journals, create filings, store credentials, or mutate Odoo accounting records.
- Copilot guardrail proofs do not crawl, index real content, call models, create responses/tool calls, post journals, create filings, store credentials, or mutate Odoo accounting records.
- RAG source discovery fetches only seeded homepage, safe homepage URL-variant, and robots.txt metadata; it does not follow links, crawl pages, retain source text, index content, create RAG snippets, approve sources, or activate providers.

Approval packet behavior:

- Four metadata-only approval packets are seeded for `arlis.am`, `petekamutner.am`, `datalex.am`, and `accountant.am`; source matching accepts both root-domain and `www` URL variants for those domains.
- Seeded packets remain blocked until owner approval, legal review, robots/source policy, content storage, crawl scope, index policy, PII/data-retention policy, and copyright/content policy are all approved.
- After Sam's recommended metadata-only answer is recorded, those four packets show owner approval complete, but remain blocked at legal/source-policy/storage/crawl/index review and cannot be applied to sources.
- Applying an approved packet updates only the `AI Sources` metadata flags; it does not fetch content, build embeddings, call a model, or enable accounting-side actions.

Sample RAG proof behavior:

- `Run Sample RAG Proof` creates temporary synthetic sources, snippets, one copilot request, and temporary approved local backend candidates for `Metric-AI/armenian-text-embeddings-2-base` and `Tweeties/tweety-7b-armenian-v24a`.
- The proof performs deterministic keyword retrieval over synthetic snippets only and checks that official-source authority rank wins.
- The proof deletes all temporary source/backend/snippet/request rows and persists only counters/provenance.
- The proof does not crawl real domains, build a real index, call ATE-2, call a generation model, store credentials, mutate accounting records, post journals, or submit filings.

Seeded backend candidates:

- Odoo Enterprise AI agent, pending lawful Enterprise access.
- `Metric-AI/armenian-text-embeddings-2-base` as the ATE-2 Armenian embedding candidate.
- `Tweeties/tweety-7b-armenian-v24a` as the local Armenian generation candidate.
- Gemma E2B/E4B/31B local or Hugging Face candidates as explicitly gated fallback routes.
- `CohereLabs/aya-expanse-8b` as a multilingual fallback candidate, pending access and language fit.
- `facebook/nllb-200-distilled-600M` as a translation bridge candidate, not a certified translation service.
