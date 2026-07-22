# Armenian Linguistic Quality Gate

The exact translation graph proves catalog completeness and structural safety.
The Armenian linguistic gate adds deterministic checks for high-impact wording
that coverage alone cannot catch.

## Scope

`scripts/armenian_linguistic_qa.py` audits:

- all 129 modules in the exact installed graph through `i18n/overlays/*/hy.po`;
- A1 Armenian catalogs outside that default graph, including the optional
  Copilot and capability profiles;
- owner-approved high-frequency UI terms;
- known malformed or mistranslated Armenian fragments;
- foreign-script corruption not present in the source;
- untranslated visible prose, mixed-script prose, glossary divergence, and
  Community-visible Enterprise references as review advisories.

Blocking issues stop the gate. Advisories remain visible with stable
fingerprints and do not trigger an automatic edit. Local language models may
help triage advisories, but their output is never approval evidence and cannot
change a catalog without the exact repair and H2 controls.

## Commands

```bash
python3 scripts/armenian_linguistic_qa.py audit \
  --output data/evidence/armenian_linguistic_qa_v1.json
python3 scripts/armenian_linguistic_qa.py check
python3 scripts/apply_armenian_linguistic_repairs.py plan --json
```

Applying a repair requires a mode-0600 owner authorization bound to the current
graph, policy hash, repair count, and repair-set hash. The repair path writes a
public value-free delta and a private receipt, re-runs structural validation,
sets only the exact repaired entries to `owner_reviewed_reference`, and extends
the existing H2 completion. It never edits upstream Odoo or OCA files.

The current owner authorization does not make unknown future strings approved.
Every new or changed repair must produce a new exact plan and authorization
binding, and every engineering validator continues to fail closed.
