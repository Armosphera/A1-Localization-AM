# Armenian Translation Audit — Odoo/OCA Weblate First, A1 Fallback

## Conclusion

The Armenian localization strategy for **A1 Suite by Odoo** is **Weblate-first but A1-controlled**. The implementation must check Odoo Weblate and OCA Weblate before generating or importing any custom Armenian PO files. The public Odoo language list reviewed during planning did not visibly show Armenian as a ready language entry, so the project must keep an A1 fallback translation pack under source control until a running Odoo 19 database confirms the final language code and coverage.

## Confirmed translation facts

1. Odoo translations are managed through Odoo Weblate and synchronized with `.pot` source files.
2. OCA uses Weblate at `translation.odoo-community.org`.
3. Odoo modules support the standard `.pot/.po` workflow: export translatable terms, store PO files in `module/i18n/`, install/update language.
4. Public language discovery is insufficient for production acceptance; Armenian coverage must be verified against the exact installed module set.

## Language code policy

Use this order of preference:

```text
1. hy        Armenian master language, preferred if Odoo/Weblate supports it.
2. hy_AM     Armenia-specific fallback only if Odoo language registry accepts it.
3. Never use am for Armenian; am is commonly used for Amharic.
```

The final code must be checked in a live Odoo 19 database:

```python
# run from odoo shell
langs = env['res.lang'].search([])
[(l.code, l.name) for l in langs if 'Armen' in l.name or 'Հայ' in l.name or l.code.startswith('hy')]
```

## Audit workflow

### Step 1 — Odoo Weblate audit

Check:

```text
https://translate.odoo.com/languages/
https://translate.odoo.com/projects/odoo-19/
https://translate.odoo.com/projects/odoo-19-l10n/
```

Search for:

```text
Armenian
Հայերեն
hy
hy_AM
hye
```

Outcome categories:

| Result | Action |
|---|---|
| Armenian exists and is maintained | Use it as baseline, export installed-module translations after Odoo setup. |
| Armenian exists but is partial | Pull as translation memory, not as complete localization. |
| Armenian absent | Request language addition through Odoo translation process and maintain A1 local pack. |
| Only localized variant exists | Use only if compatible with Odoo language registry; otherwise normalize to `hy`. |

### Step 2 — OCA Weblate audit

Check OCA Weblate for the exact OCA modules selected in the parity matrix. Do not assume that a language present in one OCA repository covers another repository.

Required output per OCA module:

```text
repository
module
branch
language code
translated %
reviewed %
last update date
PO file location
risk
A1 action
```

### Step 3 — Build local translation baseline

For each installed module:

```bash
# Preferred CLI after Odoo database is available
odoo-bin i18n export <module_names> --languages hy
odoo-bin i18n export <module_names> --languages hy_AM

# Alternative UI path
Settings -> Translations -> Import / Export -> Export Translations
```

Expected result:

```text
module/i18n/module.pot
module/i18n/hy.po
module/i18n/hy_AM.po only if approved as fallback
```

### Step 4 — Translation QA gates

Each PO file must pass:

```text
msgfmt --check
placeholder preservation: %s, %(name)s, {name}, ${name}
HTML/XML tag preservation
Odoo technical variable preservation
no translated model IDs
no broken QWeb
no empty critical menu/action/report strings
glossary consistency
review of finance/legal/accounting terms by human reviewer
```

## Glossary domains

Minimum glossary domains:

```text
ERP core
CRM
sales
purchase
inventory
manufacturing
agriculture
finance reporting
import-only accounting terminology
HR
legal/export documentation
security/audit
```

## Output files

```text
addons_a1/a1_hy_translation_pack/i18n/hy.po
addons_a1/a1_hy_translation_pack/i18n/hy_AM.po
addons_a1/a1_hy_translation_pack/glossary/a1_armenian_glossary.yml
reports/translation_audit.csv
reports/untranslated_critical_strings.csv
```

## Acceptance criteria

1. Odoo/OCA Weblate check completed and documented.
2. Final language code selected after checking Odoo 19 `res.lang`.
3. A1 translation pack installs without breaking Odoo module updates.
4. Critical Armenian UI screens have no untranslated menu/action/report labels.
5. Placeholder/tag QA passes.
6. Human review completed for finance, import, legal, export, and accounting terminology.

## Implementation note

A1 Suite should submit reusable Armenian translations upstream to Odoo/OCA where possible, but production clients must not depend on upstream synchronization timing. The local A1 translation pack remains the release-controlled baseline.
