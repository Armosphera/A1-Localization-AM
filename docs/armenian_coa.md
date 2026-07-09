# Armenian Chart of Accounts (COA) — A1 Suite Reference

> **Audience:** CFO, CPA, accountants, and developers wiring the COA
> import.
> **Owner:** Mavis (for Samvel Stepanyan, CFO).
> **Source of truth for the ARLIS reference:** [`docs/arlis-coa-extraction-spec.md`](arlis-coa-extraction-spec.md).

---

## TL;DR — Read this first

**ARLIS N 39-Ն is REFERENCE, NOT AUTHORITATIVE.**

A1 Suite ships the ARLIS N 39-Ն chart as **reference data and a mapping
layer**, not as your authoritative chart. Your authoritative chart is the
CPA-approved `l10n_am` chart that lives in your existing accounting
system (Armsoft, 1C, etc.) and is mirrored into A1 Suite at install.

Per §2 of ARLIS N 39-Ն itself: the chart is "exemplary" / "օրինակելի"
and explicitly "not mandatory in nature" (չնայած հաշվային պլանը
պարտադիր բնույթ չի կրում). Organizations may extend or modify the chart
per §12 and §13 of the act.

---

## The 9 classes (ARLIS N 39-Ն, §6)

| # | Class (Armenian) | Class (English) | Active/Passive |
|---|---|---|---|
| 1 | Ոչ ընթացիկ ակտիվներ | Non-current assets | Active |
| 2 | Ընթացիկ ակտիվներ | Current assets | Active |
| 3 | Սեփական կապիտալ | Equity | Passive |
| 4 | Ոչ ընթացիկ պարտավորություններ | Non-current liabilities | Passive |
| 5 | Ընթացիկ պարտավորություններ | Current liabilities | Passive |
| 6 | Եկամուտներ | Income | Passive |
| 7 | Ծախսեր | Expenses | Active |
| 8 | Կառավարչական հաշվառման հաշիվներ | Administrative accounting | Active |
| 9 | Արտահաշվեկշռային հաշիվներ | Off-balance-sheet | Memo |

---

## Coding scheme (ARLIS N 39-Ն, §11)

| Hierarchy | Length | Example |
|---|---|---|
| Class | 1 digit | `1` |
| Group | 2 digits | `11` |
| First-order account (synthetic) | 3 digits | `111` |
| Second-order account (sub-account) | 4 digits | `1111` |

---

## Flex rules (ARLIS N 39-Ն, §12, §13)

- **§12 — Modify accounts** based on activity type (rental, securities
  trading) to better reflect operational, other operational, and
  non-operational results.
- **§13 — Add or modify** first/second-order accounts using free codes, OR
  modify existing accounts by presenting the changes in the accounting
  policy document.

This is why Armenian Software / Armsoft charts may deviate freely from
N 39-Ն. A1 Suite does **not** enforce code parity between the imported TB
and the ARLIS reference.

---

## How A1 Suite uses the ARLIS chart

```text
                          ARLIS N 39-Ն (reference, not mandatory)
                                    ↓
                  A1 reference chart (a1.coa.account, versioned)
                                    ↓
       ┌────────────────────┬────────────────────┬────────────────────┐
       ↓                    ↓                    ↓                    ↓
  Mapping table      Mapping table        Mapping table        Mapping table
  (Armsoft → A1)     (1C → A1)            (your chart → A1)    (custom → A1)
                                    ↓
                          A1 reporting layer
                    (TB, GL, P&L, BS, ratios, dashboards)
```

The mapping is what matters: when your daily TB/GL import comes in with
your chart's account codes, A1 Suite looks up the ARLIS equivalent via
the mapping table, then routes to the right reporting bucket.

---

## Mapping layer (custom-addons/l10n_am_arlis_coa_reference/)

Phase 5 of master plan v2 ships the ARLIS reference as a separate module:

- **Models:**
  - `a1.coa.source` — one row per source system (ARLIS, Armsoft, 1C).
  - `a1.coa.version` — versioned snapshot of a source's chart.
  - `a1.coa.account` — individual account (code, name, parent, class).
  - `a1.coa.mapping` — `<source_account_code> → <arlis_account_code>`.
- **Curated CSV fixture** from N 39-Ն, source metadata XML with SHA-256
  of the fetched ARLIS HTML.
- **Coverage report:** `tools/coa/coverage.py` generates
  `docs/armenian-coa-coverage-latest.md` showing the % of your chart
  mapped to ARLIS equivalents.

---

## CPA approval flow

1. **CPA reviews** the imported chart under
   **Accounting → Configuration → Armenia Chart of Accounts**.
2. **CPA returns** signed approval with any deviations.
3. **Operator edits** the chart (or the source CSV) and creates an
   `l10n_am.oc.checklist` action item "CPA chart signoff" with the
   approval date + reviewer name.
4. The signed-off state is required before any production customer
   deployment.

---

## What A1 Suite does NOT do with the COA

- **Does not enforce** code parity between your chart and ARLIS.
- **Does not override** your CPA's account naming or numbering.
- **Does not post** journal entries (import-only contract; see
  [`docs/armsoft_import_only_finance.md`](armsoft_import_only_finance.md)).
- **Does not replace** your accounting system — it reads from it.

---

## Daily operational flow

1. **Bookkeeper closes the day** in your accounting system (Armsoft etc.).
2. **Bookkeeper exports** the daily TB + GL CSVs.
3. **Bookkeeper uploads** both files to A1 Suite under
   **Accounting → External Finance → Import Daily TB/GL**.
4. **A1 Suite parses** the CSVs, **maps** each account to its ARLIS
   equivalent via `a1.coa.mapping`, and **rebuilds** the dashboards.
5. **Dashboards** under **Accounting → Dashboards** show today's TB, GL,
   P&L, BS, cash position, AR/AP aging, and any flagged variances.

If the mapping layer is missing for one of your accounts, A1 Suite flags
it under **Accounting → External Finance → Unmapped Accounts**. The
operator (or CPA) fills the mapping and re-runs the import.

---

## When ARLIS updates the chart

The ARLIS reference in A1 Suite is updated manually, not live-scraped.
When N 39-Ն is superseded:

1. Update the curated CSV fixture in
   `custom-addons/l10n_am_arlis_coa_reference/data/`.
2. Record the new SHA-256 in the source metadata XML.
3. Run `tools/coa/coverage.py` to regenerate the coverage report.
4. Open a PR; CI re-runs the coverage gate.

---

## Where to read more

- **ARLIS extraction spec (full):** [`docs/arlis-coa-extraction-spec.md`](arlis-coa-extraction-spec.md)
- **OCA parity matrix:** [`docs/oca-parity-matrix.md`](oca-parity-matrix.md)
- **Import workflow:** [`docs/armsoft_import_only_finance.md`](armsoft_import_only_finance.md)
- **Operator runbook:** [`A1_SUITE_OPERATIONS.md` §6](../A1_SUITE_OPERATIONS.md)
- **Master plan v2 Phase 5:** [`docs/a1-suite-by-odoo-plan-20260709-v2.md`](a1-suite-by-odoo-plan-20260709-v2.md)