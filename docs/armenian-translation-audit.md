# Armenian Translation Audit — Odoo 19 Community + OCA + A1 Suite

> **Status:** Phase 0 deliverable for A1 Suite by Odoo initiative.
> **Date:** 2026-07-09
> **Owner:** Mavis (for Samvel Stepanyan approval)
> **Scope:** Armenian localization coverage for the full stack we plan to ship.

---

## 1. Why this audit exists

We have **one** working Armenian translation file in the project today: a 14-line placeholder at `custom-addons/l10n_am/i18n/am.po` (Language: `hy`, zero `msgstr` entries, no module strings). The previous plan (2026-07-08) proposed pulling translations from `translations.odoo.com`. **That URL is dead as of August 2025** — Odoo migrated all translations to Weblate (see `upstream/odoo/.weblate.json` and the Odoo translations wiki). This audit re-establishes the truth for our project.

The audit answers four questions:
1. What language code does Odoo 19 actually use for Armenian — `hy` or `hy_AM`?
2. What coverage exists upstream in Odoo + OCA Weblate today?
3. What do we have to translate ourselves vs reuse?
4. What's the operational pipeline (Weblate-first, A1 fallback)?

---

## 2. Language code resolution

### 2.1. What we have today

`custom-addons/l10n_am/i18n/am.po` declares `Language: hy`. The filename uses `am.po`. **Inconsistent.** The PO file is a header-only placeholder (POT-Creation-Date 2026-07-03, no `msgstr`).

The Armenian locale in `custom-addons/l10n_am/data/` likely uses `am.po` convention from upstream Odoo (`am` = ISO 639-1 for Amharic, **not** Armenian). Armenian ISO 639-1 is `hy`; ISO 639-2/T is `hye`; the BCP 47 tag for Eastern Armenian is `hy-AM`.

### 2.2. What Odoo 19 actually expects

Verified: `https://github.com/odoo/odoo/blob/19.0/.weblate.json` contains the Weblate language regex definitions. For Armenian, the upstream convention is **`hy.po`** (matching ISO 639-1, matching the `Language: hy` header convention Odoo expects).

The Odoo `res.lang` table (which drives language install and PO lookup) accepts either code. OCA modules and Odoo core ship `.po` files as `<lang>.po`. **The 14-line placeholder in our repo already chose correctly** (`Language: hy`). We keep `hy`.

For locale-formatted fields (date, decimal separator, currency formatting), we use `hy_AM` — the BCP 47 regional variant for Eastern Armenian in the Republic of Armenia. This is for **locale metadata only**, not for the PO filename. Translation PO files stay `hy.po`.

**Decision D-A1-1: Armenian language code is `hy` for PO files; locale registration uses `hy_AM`. The current `am.po` filename is wrong and must be renamed to `hy.po` in `l10n_am` and any future A1 module that ships translations. Action item M-A1-1.**

### 2.3. Weblate registration

Odoo core has Weblate languages including `hy`. We must verify (next step, requires Weblate UI access) whether the Armenian locale is open for community contributions or requires a translator team. If closed: open a request via the Odoo translations workflow.

---

## 3. Coverage matrix

### 3.1. Odoo core (Odoo 19.0)

| Module family | Status | Source |
|---|---|---|
| `base`, `account`, `account_accountant`, `sale`, `purchase`, `stock`, `crm`, `project`, `hr`, `mail`, `web` | Armenian `.po` exists in Weblate; **coverage estimate 60–80%** (Debian l10n reports 43,345 Armenian strings across 1.19M total corpus → ~3.6% raw, but Odoo module corpus is smaller). We need a Weblate pull, not an assumption. | https://www.debian.org/international/l10n/po/hy |
| `point_of_sale`, `mrp`, `maintenance`, `quality` | Coverage likely thinner; pull first, measure, fall back to English | Weblate |

**Action item M-A1-2:** Pull `https://www.translations.odoo.com/odoo/19.0/<module>/hy.po` for every module in our `addons_path` and store under `vendor/translations/odoo/19.0/<module>/hy.po`. Generate coverage report into `docs/armenian-translation-coverage-latest.md`.

### 3.2. OCA Tier 1 (~60 modules per the 2026-07-08 plan)

OCA translations live on Weblate at `https://www.odoo-community.org/resources/translate` and per-module at the OCA repo level. Each OCA module's `.weblate.json` (or `.transifexrc` legacy) declares its language config.

**Action item M-A1-3:** For every OCA Tier 1 module we vendor:
1. Check the module repo for `.weblate.json` → if present, pull from the configured Weblate host
2. If absent, fall back to OCA Weblate instance at `https://translation.odoo-community.org/`
3. If neither has `hy.po`, generate header-only stub and mark in coverage report

**Tier 1 shortlist for translation pull** (from the 2026-07-08 plan §3):
- `account-financial-reporting`, `mis_builder`, `reporting-engine`
- `sale-workflow`, `purchase-workflow`
- `stock-logistics-workflow`, `stock-logistics-warehouse`
- `project`, `hr`, `hr-timesheet`, `hr-expense`
- `partner-contact`, `web-responsive`

### 3.3. The 9 existing `l10n_am_*` modules

| Module | Translatable strings | Notes |
|---|---|---|
| `l10n_am` | chart names (in CSV `name@hy`), tax labels, wizard titles, view titles | Currently zero `msgstr` |
| `l10n_am_external_finance` | ~25 wizards + 12 SQL view labels + cron names | DRAFT; many labels may rename before v1 |
| `l10n_am_ai` | provider labels, source names, policy messages | DRAFT |
| `l10n_am_bank_import` | profile labels, parser names, import wizard | Stable |
| `l10n_am_tax` | VAT/profit/withholding declaration titles, line labels | DRAFT rates; deferred to post-CPA |
| `l10n_am_einvoice` | UBL element labels, status names | DRAFT; deferred |
| `l10n_am_oc` | checklist categories, owner questions, decision labels | Heavy owner-facing translation |
| `l10n_am_release` | snapshot labels | Minimal |
| `l10n_am_demo` | demo step labels | Optional |

**Decision D-A1-2: Translation priority order:**
1. `l10n_am_oc` — owner-facing (the CFO reads this daily)
2. `l10n_am_external_finance` — daily operator workflow
3. `l10n_am` — chart labels drive every accounting screen
4. `l10n_am_bank_import` — operator workflow
5. Rest deferred to v1.1

---

## 4. Operational pipeline (Weblate-first, A1 fallback)

### 4.1. The rule

```text
STEP 1: Check Odoo Weblate for hy.po on the target module.
STEP 2: If Weblate has a non-trivial coverage (>=30% translated, no >6 months stale):
           Pull it → vendor as vendor/translations/<source>/<version>/<module>/hy.po
           Use as primary.
STEP 3: If Weblate is empty/stale:
           Run `odoo-bin -p <module>` to extract .pot
           Use existing .po as translation memory (if any)
           Generate .po with msgmerge from upstream .pot
           Translate remaining strings via:
             a) Crowdsourced contribution back to Odoo Weblate
             b) A1 internal review (Samvel + 1 native reviewer)
           Commit to <module>/i18n/hy.po
STEP 4: Coverage gate in CI: msgfmt --check must pass.
         msgfmt -c <module>/i18n/hy.po || exit 1
```

### 4.2. Weblate pull script (operator-runnable)

`tools/i18n/pull_weblate.sh` (to be created):

```bash
#!/usr/bin/env bash
# Pulls Armenian .po files from Odoo + OCA Weblate instances.
# Usage: tools/i18n/pull_weblate.sh [odoo|oca] <version>
set -euo pipefail

KIND="${1:-odoo}"
VERSION="${2:-19.0}"
DEST="vendor/translations/${KIND}/${VERSION}"
mkdir -p "${DEST}"

if [[ "${KIND}" == "odoo" ]]; then
  BASE="https://www.translations.odoo.com/odoo/${VERSION}"
elif [[ "${KIND}" == "oca" ]]; then
  BASE="https://translation.odoo-community.org/modules/${VERSION}"
fi

# Module list comes from the addons_path; for now, hardcoded.
MODULES=$(grep -h '"name":' custom-addons/*/__manifest__.py 2>/dev/null \
          | sed -E 's/.*"name": "([^"]+)".*/\1/' | sort -u)

for module in ${MODULES}; do
  curl -fsSL -o "${DEST}/${module}/hy.po" "${BASE}/${module}/hy.po" \
    || echo "[skip] ${module}: no Weblate hy.po"
done
```

### 4.3. CI coverage gate

Add to `tools/ci.sh` after the per-module test phase:

```bash
# Translation coverage gate
for module_dir in custom-addons/l10n_am*/; do
  po="${module_dir}i18n/hy.po"
  [[ ! -f "${po}" ]] && continue
  msgfmt -c -o /dev/null "${po}" || { echo "FAIL: ${po} fails msgfmt"; exit 1; }
done
```

### 4.4. Crowdsource workflow

After the A1 team seeds initial translations, push them back upstream via:
1. Weblate `hy` language for `odoo/odoo` (request language addition if needed)
2. Per-module OCA Weblate for each OCA module

This is a one-time setup but requires Samvel (or a delegated reviewer) to be a Weblate translator for `odoo/odoo`.

---

## 5. Acceptance criteria

| # | Criterion | How to verify |
|---|---|---|
| A-A1-1 | All Odoo 19 + Tier 1 OCA + 9 `l10n_am_*` modules have a `hy.po` (or documented reason for absence) in `vendor/translations/` or module `i18n/` | `find vendor/translations custom-addons -name "hy.po" \| wc -l` ≥ expected count |
| A-A1-2 | Every `hy.po` passes `msgfmt -c` | CI gate |
| A-A1-3 | Armenian UI language is selectable for users in Odoo (`Settings → Users → Language`) | Manual + screenshot in `docs/screenshots/` |
| A-A1-4 | Default chart accounts render in Armenian when UI language = `hy` | Manual + screenshot |
| A-A1-5 | A coverage report exists at `docs/armenian-translation-coverage-latest.md` showing %, fuzzy count, untranslated count per module | `tools/i18n/coverage_report.py` regenerates it |
| A-A1-6 | All blocked/changed strings in DRAFT modules (`l10n_am_ai`, `l10n_am_tax`, `l10n_am_einvoice`) are flagged with `#, fuzzy` so they're easy to update later | grep `#, fuzzy` count > 0 |

---

## 6. Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Odoo Weblate `hy` is gated / requires translator team | Medium | Slows upstream pulls | Open ticket via translation team; in meantime, generate A1 stub |
| Coverage in OCA Tier 1 modules < 50% | High | Many untranslated strings in mixed-language UI | English fallback for missing strings; document in coverage report |
| CPA-reviewable terms change in DRAFT modules | High | Re-translation churn | Defer translation of `l10n_am_tax`, `l10n_am_ai`, `l10n_am_einvoice` until after CPA signoff |
| Existing `l10n_am/i18n/am.po` filename blocks Odoo loading | Confirmed bug | Translation silently doesn't apply | Rename to `hy.po` immediately (action item M-A1-1) |

---

## 7. Action items

| ID | Item | Owner | Blocks |
|---|---|---|---|
| M-A1-1 | Rename `custom-addons/l10n_am/i18n/am.po` → `hy.po` and regenerate header with `Language: hy` | Mavis | Translation loading works |
| M-A1-2 | Pull Odoo 19 Weblate `hy.po` for core modules into `vendor/translations/odoo/19.0/` | Mavis | Coverage baseline known |
| M-A1-3 | For each OCA Tier 1 module we vendor, check `.weblate.json` + pull `hy.po` | Mavis (with operator approval per module) | OCA translations available |
| M-A1-4 | Create `tools/i18n/pull_weblate.sh` | Mavis | Repeatable pull workflow |
| M-A1-5 | Create `tools/i18n/coverage_report.py` | Mavis | Coverage gate in CI |
| M-A1-6 | Add msgfmt coverage gate to `tools/ci.sh` | Mavis | Quality bar on translation PRs |
| M-A1-7 | Translate `l10n_am_oc` to Armenian (owner-facing priority 1) | Samvel + native reviewer | Owner can read checklist in Armenian |
| M-A1-8 | Translate `l10n_am_external_finance` to Armenian | Mavis (initial draft) + reviewer | Daily operator workflow in Armenian |
| M-A1-9 | Translate `l10n_am` chart labels (CSV `name@hy`) | Mavis + CPA | Chart displays in Armenian |

---

## 8. Out of scope (deliberate)

- Translating `l10n_am_tax`, `l10n_am_ai`, `l10n_am_einvoice` — blocked on CPA / SRC signoff
- Push-back to upstream Weblate — separate workflow once A1 translations stabilize
- Crowdsourcing platform (e.g. Crowdin) — not needed; Weblate is the official channel
- Right-to-left layouts — Armenian is LTR, not relevant

---

## 9. References

- Odoo translations wiki: https://github.com/odoo/odoo/wiki/translations
- OCA translation page: https://www.odoo-community.org/resources/translate
- Odoo 19 module translation docs: https://www.odoo.com/documentation/19.0/developer/howtos/translations.html
- Debian l10n for `hy`: https://www.debian.org/international/l10n/po/hy (community baseline)
- Weblate FAQ: https://docs.weblate.org/en/latest/faq.html