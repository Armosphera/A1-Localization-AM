# Armenia Accounting and Tax AI

This add-on is the open-source fallback when Odoo Enterprise AI is unavailable.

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
- `Backend Candidates` records Enterprise, local, Hugging Face inference, embedding, and translation candidates.
- `Readiness Checks` verify that at least one approved RAG source, one approved embedding backend, and one approved generation backend exist before activation.
- `Copilot Requests` capture advisory questions and prepare blocked/ready policy packets from approved source/backend/memory state.
- `Provider Policies` evaluate Enterprise bridge and Community RAG activation readiness without storing credentials or executing calls.
- Readiness checks, copilot requests, and provider policies do not crawl, index, call models, post journals, create filings, store credentials, or mutate Odoo accounting records.

Seeded backend candidates:

- Odoo Enterprise AI agent, pending lawful Enterprise access.
- `Metric-AI/armenian-text-embeddings-2-base` as the ATE-2 Armenian embedding candidate.
- `Tweeties/tweety-7b-armenian-v24a` as the local Armenian generation candidate.
- Gemma E2B/E4B/31B local or Hugging Face candidates as explicitly gated fallback routes.
- `CohereLabs/aya-expanse-8b` as a multilingual fallback candidate, pending access and language fit.
- `facebook/nllb-200-distilled-600M` as a translation bridge candidate, not a certified translation service.
