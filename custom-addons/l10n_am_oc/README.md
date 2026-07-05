# Armenia Operator Checklist

Runtime tracker for owner-action items across the Odoo Arm project.

Status: 0.40.9. Adds no-write navigation from Production Cutover Rehearsal phase rows to their safe-now public refresh command rows and blocked post-approval cutover action rows, so the final handoff can drill into concrete command/action templates without executing them, importing evidence, or clearing gates. Adds no-write navigation from Objective Completion Gap rows to goal answers, blocker rows, private review runbook, private evidence placement, production cutover phases, and GitHub product-research rows, so the full objective audit can be drilled into without importing evidence, clearing gates, or running actions. Adds no-write navigation from GitHub Product Research Backlog rows to the installed opening/statement case catalog, identity validation candidates, HayHashvapah MCP contract evidence, and external adapter contracts, so product-research recommendations can be traced to implementation proof without imports, service calls, private evidence, gate clearing, or journal posting. Adds no-write navigation from Recommended Answer Review Queue rows to the matching Private Review Runbook, Private Evidence Placement, and production cutover phase rows, so Sam-delegated recommended answers can be traced into the blocker evidence workflow without importing evidence, clearing gates, or running actions. Adds no-write navigation from Private Review Receipt Status rows to matching Remaining Blocker Resolution, Private Review Runbook, Private Evidence Placement, and production cutover phase rows, so aggregate receipt review can be traced without importing evidence or clearing gates. Adds no-write navigation from Private Review Runbook rows to the matching Remaining Blocker Resolution rows and production cutover phase rows, so each review bundle can be traced to its gates, placement slots, receipt status, and rehearsal phase without importing evidence or clearing anything. Adds no-write navigation from Private Evidence Placement rows back to the matching Remaining Blocker Resolution rows and bundle-level private review runbook, so each evidence slot can be traced to the gates and review bundle it supports without importing evidence or clearing anything. Adds no-write navigation from Remaining Blocker Resolution rows to the matching chart approval, tax mapping, TaxService contract-review, current-data action, and private evidence placement surfaces, so the 9 unresolved owner gates can be reviewed from one cockpit without approvals, imports, filings, service calls, private values, journals, staging, or commits.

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
  ``Private Review Receipt Status``, ``Import Receipt Validation``,
  ``Receipt Validation Previews``, ``Public Validation Artifacts``,
  ``Private Evidence Placement``,
  ``Private Review Runbook``,
  ``Recommended Answer Evidence``,
  ``Goal Recommended Answers``, ``Recommended Answer Review Queue``,
  ``Objective Completion Gap``,
  ``Remaining Blocker Resolution``,
  ``Production Cutover Rehearsal Queue``,
  ``Safe-Now Public Refresh Commands``,
  ``Post-Approval Cutover Actions``,
  ``Import Answer Preview``, ``Answer Intake Previews``,
  ``Generate Answer Bundle``, ``Answer Bundles``, ``Import Bundle Preview``,
  and ``Bundle Intake Previews`` menus.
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
- Provides ``l10n_am_oc.goal.recommended.answer``: a read-only metadata
  mirror for the objective-level recommended-answer synthesis. It exposes 12
  current goal questions, recommended answers, evidence-gate counters,
  residual gates, artifact paths, and no-operation safety flags; it stores no
  private evidence, source rows, receipt values, amounts, credentials,
  certificates, or keys, and cannot clear gates or approve production.
- Provides ``l10n_am_oc.recommended.answer.review.queue``: a read-only
  SQL-view queue joining the 12 objective-level recommended answers to the
  owner decision board, remaining blocker rows, and private receipt bundle
  status where applicable. It lets the operator review Sam's delegated
  recommended answers beside their residual gates and evidence bundles, while
  keeping accountant/CPA/SRC approval, HayHashvapah/TaxService contract
  review, and current Armosphera TB/GL evidence explicitly blocked until real
  approval or private receipt evidence exists.
- Provides ``l10n_am_oc.objective.completion.gap``: a read-only
  requirement matrix for the original Odoo Armenia objective. It exposes 11
  requirement rows, development/production-blocked status, proof-gate counts,
  production blocker counts, artifact paths, and no-operation safety flags; it
  stores no private evidence, source rows, receipt values, amounts,
  credentials, certificates, or keys, and cannot clear gates or mark the
  project production-ready.
- Provides ``l10n_am_oc.remaining.blocker.resolution``: a read-only
  operator handoff matrix for the nine current production blockers. It exposes
  chart, tax/e-invoice, and private Armosphera TB/GL blocker gates, required
  evidence counts, public refresh artifacts, Odoo review surfaces, forbidden
  actions, and no-operation safety flags; it stores no private evidence,
  source rows, receipt values, amounts, credentials, certificates, or keys,
  and cannot clear gates or mark the project production-ready.
- Provides ``l10n_am_oc.public.validation.artifact.queue``: a read-only
  queue for the public aggregate receipt-validation artifacts. The Armosphera
  TB/GL row can open either the OC receipt-preview importer or the external
  finance public-validation importer with the generated metadata payload
  preloaded; neither action reads private files, stores private receipt values,
  imports rows, posts journals, publishes reports, or clears gates.
- Provides ``l10n_am_oc.production.cutover.rehearsal.queue``: a read-only
  six-phase production cutover rehearsal queue. It mirrors the public refresh,
  accountant chart activation review, CPA/SRC tax/e-invoice review, private
  Armosphera TB/GL preflight, Community RAG policy review, and final completion
  audit phases with 25 command templates, 14 safe-now public refresh commands,
  11 post-approval actions, 10 negative controls, current objective/blocker
  counters, private review runbook links, and no-operation safety flags.
  It cannot run commands, inspect private directories, import files, clear
  gates, approve regulated content, post journals, call TaxService or external
  services, crawl/index sources, call AI models, or mark production ready.
- Provides ``l10n_am_oc.public.evidence.freeze.command``: a read-only
  command-level queue for the 14 safe-now public refresh commands from the
  production cutover rehearsal packet. It shows each command template, expected
  JSON and Markdown output paths, the linked cutover phase, and no-operation
  safety flags. It does not execute commands, inspect private directories,
  require private or regulated evidence, clear gates, create records, import
  files, call services, crawl/index sources, call AI models, or mark production
  ready.
- Provides ``l10n_am_oc.post.approval.cutover.action``: a read-only
  action-level queue for the 11 evidence-gated post-approval actions from the
  production cutover rehearsal packet. It shows the accountant chart, CPA/SRC
  tax/e-invoice, HayHashvapah/TaxService contract, Armosphera TB/GL, Community
  RAG policy, and final audit actions beside their phase, blocker, and runbook
  links. It cannot execute commands, import files, inspect private directories,
  store private evidence, clear gates, call services, crawl/index sources, call
  AI models, or mark production ready.
- Provides ``l10n_am_oc.evidence.handoff``: a read-only SQL-view queue
  with one row per current answer request, latest bundle/preview pointers,
  private-reference requirements, handoff status, and no-body/no-write
  safety flags.
- Provides ``l10n_am_oc.private.review.receipt.status``: a read-only
  SQL-view surface for the three private review receipt bundles:
  accountant chart approval, CPA/SRC tax and e-invoice approval, and
  Armosphera current TB/GL evidence. It exposes only public aggregate
  counters, private location/output templates, missing-value status, safe
  public-output descriptions, latest imported validation metadata, and
  no-operation safety flags.
- Provides ``l10n_am_oc.private.evidence.placement``: a read-only
  slot-level queue for the 15 normalized private evidence placement items
  across the accountant chart, CPA/SRC tax/e-invoice, and Armosphera TB/GL
  bundles. It exposes private drop-zone templates, required evidence labels,
  blocked gates, approval phrase status, Odoo review surfaces, receipt-status
  counters, next actions, and no-operation safety flags without inspecting
  private directories, listing private files, storing evidence bodies, or
  clearing gates.
- Provides ``l10n_am_oc.private.review.runbook``: a read-only bundle-level
  execution queue for the three remaining private review bundles. It exposes
  private directory command templates, public refresh commands, Odoo review
  surfaces, expected public output paths, blocked gates, evidence-slot
  counters, receipt-status counters, next actions, and no-operation safety
  flags. The Armosphera row includes both the explicit private-file preflight
  path and the opt-in ``--auto-detect-private-pair`` command for the git-ignored
  drop zone, plus the aggregate private-preflight-to-receipt bridge command
  that requires explicit review, approval-phrase, review-date,
  Odoo-pair-ready, draft-batch-count, and safety flags before any Armosphera
  receipt row can become public-sync-review ready. It also includes the
  metadata-only bridge-validation command whose JSON output can be imported
  through ``Import Receipt Validation`` without echoing receipt values. It still cannot run
  commands, inspect private directories, import files, call services, or clear
  gates.
- Provides ``l10n_am_oc.private.review.receipt.intake`` and lines:
  persistent metadata-only previews for the JSON output produced by
  ``tools/odoo_private_review_receipt_validate.py``. They store hashes,
  counts, status, missing/unknown/unsafe key names, source-kind provenance,
  and line-level receipt counters only; they do not store receipt values or
  private evidence. Use ``public_generated`` for tool-produced public
  validation packets and ``operator_supplied`` only for actual private-review
  intake metadata.
- ``Private Review Receipt Status`` also exposes the planned public validation
  JSON path, Markdown path, and validator command for each bundle. The
  Armosphera row points to the bridge-specific validation artifact so the
  operator can see the exact metadata JSON expected by ``Import Receipt
  Validation`` while the imported-intake count remains zero until an operator
  performs the wizard step. In the development compose stack, ``./docs`` is
  mounted read-only at ``/workspace/odoo-armenia-docs``; the ``Load Public
  Validation`` button preloads only whitelisted ``docs/odoo-armenia-*.json``
  artifacts into the wizard with ``public_generated`` provenance. The manual
  ``Import Receipt Validation`` button defaults to ``operator_supplied`` for
  actual private-review metadata.
- ``Public Validation Artifacts`` is a read-only queue over the same receipt
  status rows. It lists the loadable public JSON artifact, Markdown proof,
  validator command, route status, latest intake provenance, and safety flags
  for each bundle, and its ``Load Public Validation`` action reuses the same
  guarded loader without importing files, storing private values, clearing
  gates, posting journals, calling Tax Service, calling external services, or
  calling AI models.
- Provides ``l10n_am_oc.private.review.receipt.intake.wizard``: a transient
  parser for receipt-validation JSON. It creates preview metadata only and
  defaults new imports to operator-supplied provenance.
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
  board, recommended-answer evidence, objective completion gap, remaining
  blocker resolution, production cutover rehearsal queue, safe-now public
  refresh command queue, evidence handoff queue, private evidence placement,
  private review runbook, and accounting non-mutation.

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
- It does not treat goal recommended answers as production approval; they only
  mirror the generated objective-level recommendation matrix for review.
- It does not treat the recommended-answer review queue as production
  approval; the queue only joins recommended answers to public review
  metadata and cannot clear gates, store private evidence, call services,
  import files, publish reports, post journals, crawl/index sources, or call
  AI models.
- It does not treat objective completion gap rows as production approval; they
  only mirror the original requirement matrix and remaining production blockers.
- It does not treat remaining-blocker resolution rows as production approval;
  they only mirror the exact accountant/CPA/private-data evidence still needed.
- It does not treat production cutover rehearsal rows as execution approval;
  the queue only mirrors phase templates, public command text, private runbook
  links, and current blocker counters and cannot run commands, inspect private
  directories, import files, clear gates, approve regulated content, publish
  reports, call services, crawl/index sources, call AI models, or mark
  production ready.
- It does not execute the safe-now public refresh command rows; those rows
  only expose command templates and expected public output paths for operator
  review before any external approval or private evidence is available.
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
- It does not treat private receipt status as approval; the receipt surface
  and receipt-validation previews only show aggregate public receipt readiness
  and cannot import files, store private identifiers or receipt values, clear
  gates, post journals, file returns, call Tax Service, call external
  services, or call AI models.
- It does not treat private review runbook rows as execution approval; the
  runbook only mirrors public command templates, Odoo review surfaces, and
  remaining evidence counters and cannot run commands, import files, clear
  gates, approve regulated content, publish reports, call services, or call AI
  models.

Module layout::

    l10n_am_oc/
    |-- __init__.py
    |-- __manifest__.py
    |-- models/
    |   |-- __init__.py
    |   `-- operator_checklist.py
    |-- data/
    |   |-- operator_checklist_items.xml
    |   |-- recommended_answer_evidence.xml
    |   |-- goal_recommended_answers.xml
    |   |-- objective_completion_gaps.xml
    |   `-- remaining_blocker_resolutions.xml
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
