# Armenian Translation H2 Review

The exact installed graph is structurally complete, but structural QA is not
human linguistic approval. The H2 tool turns every pending Armenian catalog
occurrence into a reproducible, workbook-bound reviewer packet without editing
Odoo or OCA source files.

## Current packet

- Exact graph occurrences requiring H2 evidence: **11,881**.
- Signed exact-content carry-forward: **4,539 decisions / 6,633 occurrences**.
- Remaining human packet: **4,854 decisions / 5,248 occurrences**.
- Repeated decisions removed from the remaining reviewer surface: **394**.
- Public carry-forward identity: `data/review/translation_h2_carryforward_manifest.json`.
- Public identity: `data/review/translation_h2_manifest.json`.
- Owner-local workbook: `private/review/translation_h2/<graph-prefix>/a1_suite_translation_h2_review.xlsx`.
- Production gate: **HOLD** until the reviewed workbook is signed, validated,
  applied to the exact catalogs, regenerated, and rechecked.

Carry-forward is allowed only when the context, English singular/plural source,
and complete Armenian singular/plural candidate are exact matches to a protected
signed workbook. The validator also binds the original receipt, signature,
delegation where applicable, current graph, and current decision identities.
Changed or unmatched content remains in the workbook.

One remaining decision may represent the same source/context/candidate in several
modules. The `Occurrences` sheet preserves every module, PO line, source
reference, provenance, and original review state. Different candidates for the
same source identity are never merged.

## Reviewer steps

1. Open the workbook and edit only the five purple columns on `Review`.
2. Choose `APPROVE`, `CORRECT`, or `REJECT` for every row.
3. For `CORRECT`, enter the replacement Armenian text in the matching singular
   or plural field. Preserve placeholders, markup, newlines, and edge spaces.
4. For `REJECT`, explain the problem in `reviewer_note`.
5. Do not rename sheets, reorder rows, paste formulas, add links, or change the
   immutable source columns.

Armenian reviewer note:

> Յուրաքանչյուր տող ստուգեք ըստ անգլերեն աղբյուրի, համատեքստի եւ
> `Occurrences` թերթում նշված բոլոր կիրառման վայրերի։ Փոփոխեք միայն մանուշակագույն
> դաշտերը։ Ավտոմատ ստուգումը չի փոխարինում լեզվական հաստատմանը։

## Commands

Use the repository's pinned virtual environment (created from
`requirements.txt`) for every packet and reviewer command.

```bash
.venv/bin/python scripts/translation_h2_carryforward.py check
.venv/bin/python scripts/build_translation_h2_packet.py check
.venv/bin/python scripts/build_translation_h2_packet.py build
```

For a promotion candidate, reproduce the public carry-forward manifest from
the owner-only evidence copy as well:

```bash
.venv/bin/python scripts/translation_h2_carryforward.py check \
  --evidence-root private/review/translation_h2/carryforward/evidence
```

For the lowest-click workflow, start the owner-local reviewer. It binds only to
`127.0.0.1`, resumes from its mode-0600 SQLite state, and opens no external
resource:

```bash
.venv/bin/python scripts/translation_h2_review_assistant.py check
.venv/bin/python scripts/translation_h2_review_assistant.py serve --open
```

The reviewer presents P0 first, supports priority/risk/module/search filters,
and saves each `APPROVE`, `CORRECT`, or `REJECT` action immediately. One
decision covers every exact duplicate listed under its occurrence set; there
is no class-wide or model-generated approval. Keyboard actions are `A`, `C`,
and `R` when focus is outside an input field. The state database and its
hash-chained event history are bound to the exact packet hash.

When all decisions are complete, use **Արտահանել ավարտված փաթեթը** in the
reviewer. The exported XLSX is run through the same fail-closed workbook
validator before the service reports success.

After every row is completed, create a workbook-bound signoff draft in the same
owner-only directory:

```bash
.venv/bin/python scripts/build_translation_h2_packet.py prepare-signoff \
  --reviewed-workbook private/review/translation_h2/<graph-prefix>/a1_suite_translation_h2_review.xlsx \
  --output private/review/translation_h2/<graph-prefix>/translation_h2_signoff.json
```

Complete the reviewer identity, authority, qualification, date, and evidence in
that JSON, then validate it into a new owner-only receipt:

```bash
.venv/bin/python scripts/build_translation_h2_packet.py validate-reviewed \
  --reviewed-workbook private/review/translation_h2/<graph-prefix>/a1_suite_translation_h2_review.xlsx \
  --signoff private/review/translation_h2/<graph-prefix>/translation_h2_signoff.json \
  --receipt private/review/translation_h2/<graph-prefix>/translation_h2_receipt.json
```

The validator rejects changed source cells, missing or duplicate decisions,
formulas, external relationships, active content, malformed corrections, stale
graph identities, and unbound signoff files. Corrections and rejections produce
a HOLD receipt. Even an all-approved receipt does not silently mutate catalogs
or close H2; applying the signed result is a separate audited change.

## Graph changes

Any installed-module, POT, overlay, provenance, translation, or review-state
change creates a different graph or packet hash. Rebuild the carry-forward
manifest from protected evidence first, then regenerate public packet metadata
and build a new owner-local workbook:

```bash
.venv/bin/python scripts/translation_h2_carryforward.py build \
  --evidence-root private/review/translation_h2/carryforward/evidence \
  --write-public
.venv/bin/python scripts/build_translation_h2_packet.py write-public
.venv/bin/python scripts/build_translation_h2_packet.py build
```

Never reuse a reviewed workbook or signoff across graph hashes. Only exact
content identities that pass the carry-forward validator may retain their
prior signed decision.

## Successor graph after H2 completion

A later installed-graph change does not erase or silently reopen a completed
H2 cycle. Before rebuilding the public packet, archive the prior completion
and carry-forward manifest byte-for-byte under
`data/review/translation_h2_history/<prior-graph-sha256>/`. The normal
carry-forward and packet builders then operate only when the current coverage
graph differs and has a non-empty reviewable delta.

After the successor workbook, signoff, validator receipt, and packet-bound
owner authorization pass, apply the metadata-only decision with:

```bash
.venv/bin/python scripts/apply_translation_h2_receipt.py apply-successor \
  --reviewed-workbook private/review/translation_h2/<graph-prefix>/reviewed.xlsx \
  --signoff private/review/translation_h2/<graph-prefix>/signoff.json \
  --receipt private/review/translation_h2/<graph-prefix>/receipt.json \
  --authorization private/review/translation_h2/<graph-prefix>/authorization.json \
  --application-receipt private/review/translation_h2/<graph-prefix>/application.json
```

The successor completion records the predecessor file paths and hashes,
current-cycle counts, cumulative counts, and exact source authorization hash.
It never changes translation content and refuses an unarchived, same-graph, or
unbound predecessor.
