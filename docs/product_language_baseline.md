# Product language baseline

A1 Suite ships Armenian, English, and Russian as the first three active product
languages, in that order:

1. `hy_AM` - Armenian is the default release language. Its exact installed
   graph remains governed by the Armenian H2, runtime import, browser, and PDF
   evidence.
2. `en_US` - English is the exported source language and deterministic fallback.
3. `ru_RU` - Russian is an active, selectable baseline language.

`a1_l10n_am` activates the three locales during install and upgrade. Its Odoo
post-install test proves activation, ordering, and real English/Russian catalog
lookups. A missing Odoo language record fails installation rather than silently
dropping a supported language.

## Russian release contract

Every user-facing source identity owned by an A1 addon in the exact release
graph must have a non-fuzzy, structurally valid Russian translation. English
fallback is forbidden for A1-owned strings.

Odoo Community and OCA Russian catalogs are upstream-owned. Their exact valid
coverage and every fallback are measured from the pinned corresponding-source
archive and pinned OCA trees. A1 does not edit those upstream trees and does not
describe partial upstream coverage as full Russian localization. The baseline
requires at least 90% valid Russian coverage over the exact graph and 100% for
A1-owned terms.

The machine-readable contract is
`data/governance/product_language_baseline_v1.json`. The tracked evidence is
`data/evidence/product_languages/product_language_baseline_v1.json`.

## Controlled delta workflow

The local delta generator is optional build tooling, not a runtime dependency:

```bash
python3 scripts/translate_a1_russian.py
python3 scripts/product_language_baseline.py build \
  --owner-authorization private/release_evidence/product-language-blanket-authorization-20260722.json
python3 scripts/product_language_baseline.py validate
```

The generator:

- preserves exact existing Russian translations;
- reuses only a unique structurally valid Russian reference from the pinned
  Odoo/OCA/A1 catalogs;
- sends only unresolved A1 source text to the digest-pinned local Qwen model;
- protects placeholders, markup, line breaks, RST tokens, identifiers, URLs,
  and whitespace;
- records model, source, catalog, authorization, and exact-graph hashes; and
- writes no catalog unless every A1 source identity validates.

The draft ledger and per-entry provenance are idempotent: rerunning the tool
keeps model drafts and their original model/reference/existing classification.
An entry outside the exact POT is dropped unless it carries the explicit
`component-reviewed-extra` marker, a source occurrence, and valid Russian.
This preserves a separately reviewed component contract without silently
retaining arbitrary stale catalog text.

The owner authorization is private mode-`0600` evidence and never enters Git.
Tracked catalogs contain only its SHA-256 binding and the provenance that the
decision was processed by AI under the owner's authorization. Owner approval
does not waive syntax, source identity, placeholder, markup, runtime, coverage,
security, privacy, licensing, provider, customer, or native-Linux gates.

Whisper models are speech-recognition components and are not used to approve
text translations. Armenian-CFO can provide a supplementary finance-language
review, but it cannot replace exact PO validation or the Armenian H2 process.

## Upgrade rule

Any Odoo, OCA, A1, or installed-module graph change invalidates the language
evidence. Regenerate only after the exact source graph is locked, review the
reported upstream fallbacks, run both language validators and Odoo lifecycle
tests, and then reissue the release tuple and detached attestation for the new
source revision.
