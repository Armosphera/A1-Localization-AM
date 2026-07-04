# Armenia Operator Checklist

Runtime tracker for owner-action items across the Odoo Arm project.

What it does:

- Provides ``l10n_am_oc.item``: a single model with name, description,
  category, state machine, priority, due date, owner, target module,
  answer keys, evidence expectations, completion criteria, safety flags,
  and a computed blank JSON answer template.
- Provides views: list (with priority decoration + state coloring),
  form (with state machine and answer-request tabs), search (with state
  and category filters), plus ``Current Answer Requests``,
  ``Owner Readiness Dashboard``, ``Notification Rollup``,
  ``Owner Decision Board``, ``Evidence Handoff Queue``,
  ``Recommended Answer Evidence``, ``Import Answer Preview``,
  ``Answer Intake Previews``, ``Generate Answer Bundle``, ``Answer Bundles``,
  ``Import Bundle Preview``, and ``Bundle Intake Previews`` menus.
- Provides ``l10n_am_oc.dashboard``: a read-only SQL-view rollup over
  current answer requests, answer keys, bundles, bundle previews,
  operator evidence readiness, and no-body/no-write safety counters.
- Provides ``l10n_am_oc.notification.rollup``: a read-only SQL-view
  rollup over open, high-priority, overdue, due-soon, no-due-date, and
  current answer-request items, with no email, activity, or owner-gate
  clearing side effects.
- Provides ``l10n_am_oc.decision.board``: a read-only SQL-view board for
  the seven current owner/accountant/legal/security decisions, 73 answer keys,
  recommended defaults, related blocker counts, first-source request/daily
  checklist evidence on the first-source row, RAG source-policy evidence on
  the RAG source row, chart replacement evidence on the chart approval row,
  tax/e-invoice scope evidence on the tax/SRC review row, HayHashvapah MCP
  no-call connector plus no-body answer-preview evidence on the
  connector-contract row, answer-body storage metadata-only evidence,
  recommended-answer review readiness, separated production evidence
  readiness, and no-body/no-write safety flags.
- Provides ``l10n_am_oc.recommended.answer.evidence``: a read-only
  metadata mirror for the seven validated recommended-answer packets. It stores
  counts, paths, review status, and safety flags only; it stores no answer
  bodies and cannot approve production, create records, call services, or
  mutate accounting data.
- Provides ``l10n_am_oc.evidence.handoff``: a read-only SQL-view queue
  with one row per current answer request, latest bundle/preview pointers,
  private-reference requirements, handoff status, and no-body/no-write
  safety flags.
- Provides ``l10n_am_oc.answer.intake``: a persistent no-body preview
  record with payload hash, validation status, answer-key counts,
  missing/unknown keys, evidence flags, and no-operation safety flags.
- Provides ``l10n_am_oc.answer.intake.wizard``: a transient parser for
  filled answer-request JSON templates. It creates preview metadata only.
- Provides ``l10n_am_oc.answer.bundle`` and bundle lines: a generated
  current answer-request package with blank templates, counters, category
  and gate rollups, payload hash, and no filled answer bodies.
- Provides ``l10n_am_oc.answer.bundle.wizard``: a transient generator for
  the current bundle, with optional done-item and high-priority filters.
- Provides ``l10n_am_oc.answer.bundle.intake``: a persistent no-body
  bundle preview with item/key/evidence counters, validation status,
  source-kind provenance, payload hash, and no-operation safety flags.
- Provides ``l10n_am_oc.answer.bundle.intake.wizard``: a transient parser
  for filled answer-bundle JSON. It creates preview metadata only and
  defaults new imports to operator-supplied provenance.
- Seeds 8 owner/operator action questions for the current Armenia rollout:
  chart CPA signoff, tax review, SRC e-invoice validation, first external
  source approval, real daily TB/GL sample, AI RAG source approval, Odoo
  Enterprise AI access decision, and OCA submission prep.
- Provides focused post-install tests for lifecycle, invalid-transition
  blocking, default owner, search-by-state, seeded question presence,
  answer-template backing, external first-source answer keys, non-operational safety
  flags, complete/missing/missing-evidence/invalid answer previews, and
  current answer-bundle generation/filtering, complete/missing-item/
  missing-answer/missing-evidence/invalid bundle previews, synthetic-proof
  provenance, owner dashboard rollup, notification rollup, owner decision
  board, recommended-answer evidence, evidence handoff queue, and accounting
  non-mutation.

State machine: ``open`` -> ``in_progress`` -> ``done``, with ``blocked``
as a side-state. The ``reopen`` action moves from ``done`` back to ``open``.

Categories: chart, tax, e-invoice, external_finance, ai, bank_import,
payroll, oca, demo, deployment, other. The seeded questions align with
the active owner-action gates in the implementation plan and
``custom-addons/REVIEW.md``.

What this module does NOT do:

- It does not integrate with REVIEW.md — the static review is the
  source of truth; this is the operator's runtime tracker.
- It does not mutate Odoo Accounting tables.
- It does not post journal entries or contact any third-party service.
- It does not require network access.
- It does not apply approvals, create source profiles, enable production
  actions, crawl sources, index content, call AI models, or file returns.
- It does not store filled answer bodies in persistent preview records;
  previews keep only hashes, counters, status, and key names.
- It does not store filled answer bodies in answer bundles; bundles store
  only blank templates, line metadata, counters, summaries, and hashes.
- It does not store filled answer bodies in bundle preview records; those
  previews keep only hashes, counters, status, and missing/unknown names.
- It does not count synthetic bundle-intake parser proofs as
  operator-supplied owner evidence.
- It does not clear the owner-evidence checker gate until a ready
  ``operator_supplied`` bundle preview exists.
- It does not treat dashboard readiness as production approval; the
  dashboard only reports current evidence and safety counters.
- It does not treat notification rollup status as owner approval; the
  rollup only reports current due/answer-request counters and action
  links.
- It does not treat decision-board status as approval; the board only
  asks current questions and reports review readiness.
- It does not treat recommended-answer evidence as production approval; that
  evidence only shows that the recommended answers are ready for human review.
- It does not treat evidence-handoff status as approval; the queue only
  points to private evidence references and no-body preview metadata.

Module layout::

    l10n_am_oc/
    |-- __init__.py
    |-- __manifest__.py
    |-- models/
    |   |-- __init__.py
    |   `-- operator_checklist.py
    |-- data/
    |   |-- operator_checklist_items.xml
    |   `-- recommended_answer_evidence.xml
    |-- views/operator_checklist_views.xml
    |-- security/ir.model.access.csv
    `-- tests/
        |-- __init__.py
        `-- test_operator_checklist.py

Test coverage: focused post-install checks for the operator workflow and
read-only rollups.

Out of scope:

- Notification emails when due_date passes.
- Cross-reference between items and the relevant module's
  ``_compute_failure_handling`` (not all modules have it).
