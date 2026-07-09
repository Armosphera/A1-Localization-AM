# ARLIS COA Extraction Specification — N 39-Ն Reference

> **Status:** Phase 0 deliverable for A1 Suite by Odoo initiative.
> **Date:** 2026-07-09
> **Owner:** Mavis (for Samvel Stepanyan approval)
> **Source document:** ARLIS act N 39-Ն, Ministry of Finance of Armenia, adopted 19.03.2026, in force 20.03.2026 (V. Hovhannisyan).
> **URL:** https://www.arlis.am/hy/acts/222875
> **Supersedes:** 353-Ն (2012) — explicitly repealed by §2 of N 39-Ն.

---

## 1. Document verification

I fetched the ARLIS act page on 2026-07-09 and confirmed:

| Field | Verified value |
|---|---|
| Issuing body | ՀՀ ֆինանսների նախարար / Ministry of Finance of Armenia |
| Act number | N 39-Ն |
| Adoption date | «19» մարտի 2026 թ. (19 March 2026) |
| Official publication date | 2026-03-20 |
| In force from | day after official publication = 2026-03-20 |
| Signatory | Վ. Հովհաննիսյան / V. Hovhannisyan |
| Status | գործում է / действует / in force |
| Supersedes | 353-Ն (17 April 2012) |
| ARLIS URL | https://www.arlis.am/hy/acts/222875 |
| Character | "օրինակելի" / exemplary / reference — **NOT mandatory** (§2 of the act: "չնայած հաշվային պլանը պարտադիր բնույթ չի կրում" = "although the chart of accounts is not mandatory in nature") |

The act has three sections per §3:
1. Ընդհանուր դրույթներ — General provisions
2. Հաշվապահական հաշվառման հաշիվների ցանկ — List of accounting accounts
3. Հաշվապահական հաշվառման հաշիվների կիրառման հրահանգ — Application instructions for accounting accounts

---

## 2. Key facts about the COA structure

### 2.1. The 9 classes (դասեր)

Per §6 of N 39-Ն, the chart includes exactly 9 classes (matching what the user shared and what I verified at ARLIS):

| # | Class | Active/Passive type |
|---|---|---|
| 1 | Ոչ ընթացիկ ակտիվներ / Non-current assets | Active (except regulatory passive adjustments) |
| 2 | Ընթացիկ ակտիվներ / Current assets | Active (except regulatory passive adjustments) |
| 3 | Սեփական կապիտալ / Equity | Passive (except active-passive and regulatory) |
| 4 | Ոչ ընթացիկ պարտավորություններ / Non-current liabilities | Passive (except active-passive and regulatory) |
| 5 | Ընթացիկ պարտավորություններ / Current liabilities | Passive (except active-passive and regulatory) |
| 6 | Եկամուտներ / Income | Passive |
| 7 | Ծախսեր / Expenses | Active |
| 8 | Կառավարչական հաշվառման հաշիվներ / Administrative accounting accounts | Active |
| 9 | Արտահաշվեկշռային հաշիվներ / Off-balance-sheet accounts | Memo (no balance, except §15 dual-entry for class 9 group 92 broker/escrow) |

### 2.2. Coding scheme (§11)

| Hierarchy | Length | Example |
|---|---|---|
| Class | 1 digit | `1` |
| Group | 2 digits | `11` (class 1, group 1) |
| First-order account (synthetic) | 3 digits | `111` (group 11, account 1) |
| Second-order account (sub-account) | 4 digits | `1111` (first-order 111, sub 1) |

### 2.3. Flex rules (§12, §13)

§12: organizations may **modify accounts** based on their activity type (rental, securities trading) to better reflect operational, other operational, and non-operational results.

§13: organizations may **add** first/second-order accounts using free codes, OR **modify** existing accounts by presenting the changes in the accounting policy document.

This is the rule that matters most for A1's mapping design: the ARLIS COA is **a reference, not a constraint**. Armenian Software / Armsoft implementations may deviate freely.

---

## 3. Why this matters for A1 (and what it doesn't)

### 3.1. What N 39-Ն IS

- Official reference published by the regulator
- Aligned with IFRS-style reporting (chart is IFRS-oriented)
- Standard numbering for cross-organizational comparability
- Basis for tax authority understanding of financial statements

### 3.2. What N 39-Ն IS NOT

- **Not mandatory** (§2 explicitly: "not mandatory in nature" — though following it makes life easier for everyone)
- **Not a substitute** for an organization's chosen chart of accounts
- **Not the only valid chart** — organizations may extend or modify per §13
- **Not authoritative for legal accounting source-of-truth** — that remains Armenian Software / Armsoft / the customer's official accounting system

### 3.3. So what role does N 39-Ն play in A1?

A1 stores the N 39-Ն chart as **reference data + mapping layer**, NOT as A1's authoritative chart:

```text
                          ARLIS N 39-Ն (reference, not mandatory)
                                    ↓
                  A1 reference chart (a1.coa.account, versioned)
                                    ↓
       ┌────────────────────┬────────────────────┐
       ↓                    ↓                    ↓
   Mapping table      Mapping table        Mapping table
   (Armsoft)          (Legacy ERP)         (Odoo reporting)
       ↓                    ↓                    ↓
   A1 reporting ledger (import-only, never authoritative)
```

A1's `l10n_am` module (v0.2.5, 92 DRAFT accounts) is **the customer-facing chart**. It should be reconciled against N 39-Ն, not replaced by it.

---

## 4. Extraction schema

### 4.1. What we extract from ARLIS N 39-Ն

A JSON/CSV fixture that captures the chart structure. **We do not scrape the ARLIS page on every run** — we extract once, version-pin to N 39-Ն as adopted 19.03.2026, and store as a static fixture.

### 4.2. Fixture format (CSV, one row per second-order account)

```csv
class_code,group_code,first_order_code,second_order_code,account_name_hy,account_name_ru,account_name_en,normal_balance,account_type,statement_section,level,parent_code
1,11,111,1111,Շենքեր,Здания,Buildings,debit,fixed_asset,non_current_assets,4,111
1,11,111,1112,Կառուցվածքներ,Сооружения,Structures,debit,fixed_asset,non_current_assets,4,111
...
```

### 4.3. Module storage

`custom-addons/l10n_am_arlis_coa_reference/` (new module, NOT replacing `l10n_am`):

```python
# __manifest__.py
{
    "name": "Armenia - ARLIS N 39-Ն Chart of Accounts Reference",
    "version": "1.0.0.0.1",
    "category": "Accounting/Localizations/Account Charts",
    "summary": "Official ARLIS N 39-Ն chart as reference + mapping layer. NOT authoritative for legal accounting.",
    "depends": ["l10n_am"],
    "data": [
        "security/ir.model.access.csv",
        "data/arlis_coa_source.xml",
        "data/arlis_coa_version.xml",
        "data/arlis_coa_account.xml",
        "views/arlis_coa_views.xml",
    ],
    "author": "Samvel Stepanyan / Armosphera",
    "license": "LGPL-3",
    "installable": True,
    "application": False,
}
```

### 4.4. Models (matching the user's 2026-07-09 brief §4.2)

```text
a1.coa.source
├── source_name              (e.g. "ARLIS N 39-Ն")
├── source_url               ("https://www.arlis.am/hy/acts/222875")
├── arlis_act_number         ("N 39-Ն")
├── ministry                 ("ՀՀ ֆինանսների նախարար")
├── adopted_date             ("2026-03-19")
├── effective_date           ("2026-03-20")
├── status                   ("in_force")
├── document_hash            (SHA-256 of fetched HTML)
└── notes                    (free text)

a1.coa.version
├── source_id                (FK → a1.coa.source)
├── version_code             ("39N-2026")
├── valid_from               ("2026-03-20")
├── valid_to                 (NULL = still active)
├── is_active                (Boolean)
└── applicability            ("reference" / "draft" / "approved")

a1.coa.account
├── version_id               (FK → a1.coa.version)
├── class_code               ("1"..."9")
├── account_code             ("1111" — 4-digit second-order)
├── account_name_hy          ("Շենքեր")
├── account_name_ru          ("Здания")
├── account_name_en          ("Buildings")
├── parent_code              ("111" — first-order)
├── level                    (4)
├── normal_balance           ("debit" / "credit" / "active_passive")
├── account_type             ("fixed_asset" / "current_asset" / "liability" / "equity" / "income" / "expense" / "administrative" / "off_balance")
└── statement_section        ("non_current_assets" / "current_assets" / "equity" / "non_current_liabilities" / "current_liabilities" / "income" / "expenses" / "off_balance")

a1.coa.mapping
├── source_system            ("armsoft" / "armenian_software" / "legacy_erp" / "odoo")
├── source_account_code      (string — source system's code)
├── a1_reporting_account_code (FK → a1.coa.account.account_code)
├── official_coa_account_code(FK → a1.coa.account.account_code — can be the same)
├── mapping_confidence       (Selection: "exact" / "manual_review" / "inferred" / "unknown")
├── active_from              (date)
├── active_to                (date, NULL = still active)
└── approved_by              (res.users — Samvel or delegated CPA)
```

### 4.5. Source metadata for N 39-Ն

When this module is installed, the data XML seeds:

```xml
<record id="arlis_39n_source" model="a1.coa.source">
  <field name="source_name">ARLIS N 39-Ն</field>
  <field name="source_url">https://www.arlis.am/hy/acts/222875</field>
  <field name="arlis_act_number">N 39-Ն</field>
  <field name="ministry">ՀՀ ֆինանսների նախարար / Ministry of Finance of Armenia</field>
  <field name="adopted_date">2026-03-19</field>
  <field name="effective_date">2026-03-20</field>
  <field name="status">in_force</field>
  <field name="document_hash"><!-- SHA-256 --></field>
  <field name="notes">Exemplary / օրինակելի chart per §2 of the act; not mandatory.</field>
</record>

<record id="arlis_39n_version" model="a1.coa.version">
  <field name="source_id" ref="arlis_39n_source"/>
  <field name="version_code">39N-2026</field>
  <field name="valid_from">2026-03-20</field>
  <field name="valid_to"></field>
  <field name="is_active">True</field>
  <field name="applicability">reference</field>
</record>
```

### 4.6. Import-from-ARLIS process (one-time)

```bash
# Step 1: Fetch ARLIS page (manual verification)
curl -fsSL "https://www.arlis.am/hy/acts/222875" > /tmp/arlis_222875.html
sha256sum /tmp/arlis_222875.html  # → store as document_hash

# Step 2: Extract account table
# (The ARLIS page renders the chart as a complex nested table;
#  manual extraction into the CSV fixture is required.
#  Future: a parser script, but only after the manual first pass.)
```

The **first fixture is curated, not scraped**. Once the operator confirms the manual extraction is correct, the parser script becomes optional.

---

## 5. Mapping strategy for A1 reporting

A1 reporting (`l10n_am_external_finance`) needs to display accounts under either:
- A1's DRAFT chart (`l10n_am.account.account` records) — already exists, 92 accounts
- ARLIS N 39-Ն chart (this new module) — for cross-comparison with peer Armenian companies

The mapping table enables:
- "Show me what this A1 reporting account maps to in ARLIS N 39-Ն" → 1:1, 1:N, N:1 lookups
- "Validate that all A1 reporting accounts have an N 39-Ն equivalent" → coverage check
- "Translate account name between hy / ru / en using ARLIS terminology" → label fallback

---

## 6. Why we are NOT replacing `l10n_am`

The user's 2026-07-09 chat plan proposed `addons_a1/a1_l10n_am_coa_reference` as a new module. Our v0.2.0 already has `custom-addons/l10n_am` with 92 DRAFT accounts. **We don't replace it.** Reasons:

1. **92 accounts already exist and are CPA-reviewable.** Replacing them = breaking 141 tests + 5 cross-module integration tests + existing customer deployments.
2. **N 39-Ն is reference, not authoritative.** A1's authoritative chart is the operator-configured one (CPA-approved variant of `l10n_am`).
3. **The cleanest design is coexistence:** `l10n_am` = the chart A1 reports against; `l10n_am_arlis_coa_reference` = the official reference + mapping layer. Mappings relate them, but neither replaces the other.

---

## 7. Acceptance criteria

| # | Criterion | How to verify |
|---|---|---|
| A-COA-1 | `l10n_am_arlis_coa_reference` module installs without error on Odoo 19 | CI |
| A-COA-2 | After install, exactly 1 active `a1.coa.source` exists (ARLIS N 39-Ն) | Test |
| A-COA-3 | After install, exactly 1 active `a1.coa.version` exists (39N-2026) | Test |
| A-COA-4 | All 9 classes (1–9) are represented by at least one account | Test |
| A-COA-5 | `a1.coa.account.account_name_hy` / `_ru` / `_en` populated for at least the first 10 sample accounts | Test + manual review |
| A-COA-6 | `document_hash` matches SHA-256 of fetched ARLIS HTML | Test |
| A-COA-7 | `a1.coa.mapping` cannot be silently overwritten: every write logs `approved_by` (test asserts) | Test |
| A-COA-8 | Coverage report `docs/armenian-coa-coverage-latest.md` shows: % of A1 DRAFT accounts mapped to ARLIS; % of ARLIS accounts mapped from any source | `tools/coa/coverage.py` |

---

## 8. Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| ARLIS HTML structure changes, breaking extraction | L | Manual re-extraction needed | Fixture is curated once; we don't re-scrape on every install |
| A1's 92 DRAFT accounts don't map 1:1 to ARLIS | H | Mapping gaps documented | Many-to-many allowed; document gaps in coverage report |
| CPA wants to use a custom chart (per §13), not ARLIS | H | Mapping to ARLIS doesn't apply | Mappings are advisory; operator can leave them empty |
| N 39-Ն is amended by a future Ministry of Finance order | M | Chart version becomes stale | `a1.coa.version.valid_to` + a new `version_code` for the amended order; both stay in DB |
| Armenian Software / Armsoft uses different codes than ARLIS | H | Source-to-reference mapping is approximate | Mark `mapping_confidence="manual_review"` for every mapping; CPA approves |

---

## 9. Action items

| ID | Item | Owner | Blocks |
|---|---|---|---|
| M-COA-1 | Manually extract N 39-Ն chart into CSV fixture (one row per second-order account) | Mavis (curated) | Module installable |
| M-COA-2 | Create `custom-addons/l10n_am_arlis_coa_reference/__manifest__.py` + models | Mavis | Module installable |
| M-COA-3 | Compute SHA-256 of ARLIS HTML and store as `document_hash` | Mavis (one-time) | Audit trail |
| M-COA-4 | Generate initial `a1.coa.mapping` rows from A1 DRAFT accounts to ARLIS where 1:1 obvious | Mavis (best-effort) | Coverage baseline |
| M-COA-5 | Create `tools/coa/coverage.py` | Mavis | Coverage report |
| M-COA-6 | CPA reviews the mapping | Samvel-delegated CPA | Production confidence |
| M-COA-7 | Add per-model access rights in `security/ir.model.access.csv` | Mavis | Security |
| M-COA-8 | Document that `l10n_am` is authoritative for A1 reporting; `l10n_am_arlis_coa_reference` is reference-only | Mavis (in `docs/armenian_coa.md`) | Auditor clarity |

---

## 10. Out of scope (deliberate)

- Replacing `l10n_am` chart with N 39-Ն — explicitly NOT done
- Real-time sync of ARLIS — only one-time curated extraction
- CPA signoff on every A1 account mapping — operator/CPA reviews after M-COA-6; v1.0 ships with `mapping_confidence="manual_review"` defaults
- IFRS-to-ARLIS chart bridge — separate workstream if/when needed
- Foreign chart (e.g. IFRS for groups, Russian chart for CIS subsidiaries) — out of scope for v1.0

---

## 11. References

- ARLIS act N 39-Ն: https://www.arlis.am/hy/acts/222875
- ARLIS repealed act N 353-Ն: see act_changes view at https://www.arlis.am/en/acts/182319/download/act_changes
- ARLIS home: https://www.arlis.am/en/ (description of system: official publication and incorporation of normative legal acts)
- Existing `l10n_am` chart: `custom-addons/l10n_am/data/account_data.xml` (92 DRAFT accounts)
- User's A1 plan §4: original brief for `a1_l10n_am_coa_reference` module