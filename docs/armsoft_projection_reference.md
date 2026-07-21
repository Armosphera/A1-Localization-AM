# ArmSoft database projection reference

How to read an Armenian Software (ՀԾ / ArmSoft) accounting database and
project it into A1's import-only reporting ledger. These rules summarize the
customer-neutral contract proven by governed pilot evidence retained outside
Git. Nothing here authorizes touching live customer data: the customer-profile,
receipt, and reconciliation gates in `connectors/a1_armsoft_mirror` still
govern acquisition.

## 1. The correspondence model (ENTRIES)

ArmSoft stores one **correspondence row** per posting, not two one-sided
rows. The fields that matter:

| Field | Meaning |
| --- | --- |
| `fACC` / `fACCCOR` | The two account codes of the correspondence pair |
| `fDBCR` | Which way round the pair posts. Treat `1`, `-1`, `C`, `K` as "fACCCOR is the debit side"; anything else means `fACC` debits |
| `fSUMM` | The AMD amount (one amount for both sides) |
| `fDATE`, `fDOCNUM`, `fOP` | Date, document number, document-type code |
| `fCUR`, `fCURSUMM` | Currency code and foreign-currency amount (blank/`AMD` for drams) |
| `fPARTID` / `fPARTIDCOR` | Partner id for each side (see sentinels below) |
| `fANALYTIC1` / `fANALYTIC2` | Cost-center / department analytics |

Projection to a ledger therefore **duplicates each row into a debit line
and a credit line**, resolving direction from `fDBCR` first. The partner
follows the side it is attached to.

### The consequence that bites: partner balances

Because both projected sides of a line carry the same partner, **summing a
partner's whole ledger always nets to exactly zero** — a confident,
meaningless number, not an error. A counterparty balance must be scoped to
receivable/payable accounts only (statutory chart):

- include: `221`–`224`, `227`, `228` (դեբիտորական / receivables),
  `521`–`523`, `525`–`529` (կրեդիտորական / payables)
- exclude on BOTH sides: `225`, `226` (tax receivable), `524` (tax payable,
  e.g. `5243` VAT — owed to the state, not the counterparty even though the
  source tags it with the supplier's name), `229` (impairment provision)

A pilot exposed a material overstatement that unit tests did not catch; an
independent source aggregate identified the tax-account error. Always verify a
new balance calculation against an independently computed source control before
trusting it.

## 2. Partner master (PARTNERS)

| Field | Meaning |
| --- | --- |
| `fPARTID` | Numeric key that ENTRIES joins on |
| `fPARTCODE` | The human-facing partner code — emit this, not fPARTID |
| `fFULLCAPTION` / `fCAPTION` | Name (prefer fFULLCAPTION) |
| `fTAXCODE` | ՀՎՀՀ (tax id) |

**Sentinels:** `fPARTID`/`fPARTIDCOR` use `-1` (and sometimes `0`) to mean
"no partner on this side". Treating the sentinel as a real id can invent many
counterparties. An absent partner stays absent: A1 never infers a counterparty
by amount, caption, or another customer's mapping. If a document references no
PARTNERS master row, preserve the unresolved identity and do not guess.

## 3. Chart of accounts (CHARTOFACC)

| Field | Meaning |
| --- | --- |
| `fACC` | Account code — **dashed** here (`11-12`) |
| `fCAPTION` / `fCAPTIONRU` | Armenian / Russian names |
| `fOFFBALANCE` | Explicit off-balance flag — use it, do not infer from the code |
| `fLEAF`, `fPARENT`, `fPATH` | Hierarchy |

**Dash normalization:** CHARTOFACC writes `11-12`; ENTRIES writes the same
account as `1112` — and is internally inconsistent (`5151-` appears
alongside `5151`). Strip dashes on **both** sides before joining, or the
join silently drops accounts (this surfaced as exactly one unnamed account
in a pilot until fixed).

**Unknown internal accounts:** ArmSoft emits internal codes absent from the
statutory chart (seen: `2000` self-balancing dr=cr technical postings, and
`999` as the off-balance contra of `947`). The conservative disposition
that provably cannot move any reported figure: map them to statutory `959`
«Արտահաշվեկշռային այլ ցուցանիշներ» (other off-balance indicators) — and
record the mapping as PROVISIONAL pending the owner's accounting
confirmation. Verify after projection that every pre-existing statement
section is byte-identical and only `off_balance_sheet` changed.

## 4. Canonical journal contract

The projection emits a semicolon-delimited UTF-8 CSV with dot decimals that
`a1_armsoft_import`'s wizard accepts (see `_CANONICAL_ALIASES` in
`wizards/import_wizard.py`):

```
source_row_no;source_entry_id;source_line_id;journal_code;document_no;
document_type;accounting_date;account_debit;account_credit;debit_amount;
credit_amount;currency;fx_rate;amount_currency;partner_code;partner_name;
partner_tin;cost_center;department;project;description;reversal_of_source_entry_id
```

`source_entry_id` must be derived from the exact source identity supplied by
the certified customer/version adapter. Do not substitute a value-only UUID,
document number, amount, or array position where Armsoft exposes `fISN`,
`fBASE`, `fTRANS`, `fDBCR`, or `fROWNUM`. The current customer-neutral source
mirror, identity rules, and reconciliation gates live in
`connectors/a1_armsoft_mirror`; the CSV wizard is a separate certified-file
intake path and must not be described as the SQL/online mirror itself.

## 5. Acceptance gates for any projection

1. Row count in == row count out; refuse partial extraction.
2. Total debit == total credit to the money quantum (0.01) before staging.
3. Every used account resolves to a chart name after dash normalization;
   list the exceptions, never silently drop.
4. Partner coverage reported (rows with partner / total), sentinels
   excluded.
5. After importing: every pre-existing reporting aggregate byte-identical;
   only the expected new section moved.
6. Corrected re-imports go through batch supersession
   (`action_supersede`) — never delete ledger evidence, never bypass the
   immutability guard with SQL, never force a quarantined batch past its
   dedup guard (double-counting).
7. A supersession must bind the same company, source system, accounting date,
   and period; require a distinct source-file hash and an explicit audit reason;
   and prove that both the original and corrected batch have complete exact
   ledger projections before the original rows are withdrawn from reports.
   Corrections may add, change, or remove lines. Requiring old line content to
   remain present would reject the correction the workflow exists to preserve.

## 6. Supersession outcome contract

A corrected full re-export may legitimately add, change, or remove source
lines. After validation and projection, the replacement must balance and pass
the source controls before supersession. The old projection remains present as
withdrawn evidence, the replacement remains active, and all unaffected
statement sections must reconcile to their pre-change controls. Customer row
counts, amounts, partner identities, and evidence hashes belong only in the
owner-approved private evidence store, never in this reference document.
