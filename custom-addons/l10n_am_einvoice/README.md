# Armenia E-Invoice (UBL 2.1)

Status: **0.1.1 (Phase 6) — DRAFT / local review only**

Local UBL 2.1 e-invoice generator for Armenian compliance.

> ⚠️ **DRAFT — NOT FOR FILING.** This module does **not**:
>
> - Contact the Armenian State Revenue Committee (SRC) e-invoice
>   platform.
> - Apply qualified e-Signature PKI.
> - Submit invoices.
>
> The generated UBL 2.1 XML is a draft. **CPA review** and
> **SRC schema validation** are required before any output of this
> generator is used in an official external filing/signing/upload
> process. Odoo does not perform that process.

What it does:

- Creates a ``l10n_am.einvoice.document`` record from a posted
  ``account.move`` (customer invoice) via the **Generate E-Invoice**
  wizard.
- Renders UBL 2.1 invoice XML locally (no network) using the
  ``l10n_am.einvoice.ubl`` generator.
- Persists the rendered XML in the document's ``raw_payload`` field
  with a SHA-256 ``xml_checksum`` for tamper-evidence.
- Persists explicit safety fields proving Odoo did not perform SRC
  schema certification, PKI signing, provider upload, or SRC submission.
- Tracks document state through
  ``draft → generated → signed_off → ready_for_upload → archived``.

State machine:

- **draft** — initial; no XML yet.
- **generated** — XML rendered; the form remains marked DRAFT and the
  XML remains local-review output only.
- **signed_off** — operator marked the XML internally reviewed;
  document is *still* not signed or submitted to SRC.
- **ready_for_upload** — operator marked the local review packet ready
  for external handoff; Odoo still performs no upload.
- **archived** — operator archived the internal review copy. This is
  not proof of SRC acceptance.

What it does NOT do (deferred to follow-up work):

- PKI signing inside Odoo.
- Direct upload to the SRC e-invoice platform.
- Upload to a commercial e-invoice provider inside Odoo.
- Schema validation against the SRC-published UBL 2.1 overlay.
- Armenian-specific extension elements (e.g.,
  ``cac:AdditionalAttributes`` carrying SRC-specific codes).

Test coverage: 8 tests across two files; all pass.

Implementation modules:

- ``models/einvoice_document.py``: state machine and party/total fields.
- ``models/ubl_generator.py``: DRAFT UBL 2.1 XML emitter.
- ``wizard/einvoice_generate_wizard.py``: operator-triggered generation flow.
- ``reports/einvoice_report.py`` and ``reports/einvoice_report_views.xml``:
  report registration stubs.
- ``views/einvoice_views.xml``: list/form/menu surfaces.
- ``security/ir.model.access.csv``: accounting-user access rules.
- ``tests/*``: post-install generator and safety tests.

Out of scope (deferred to v0.2.0):

- A real QWeb PDF report action/template pair.
- Bank-statement ↔ e-invoice line matching (could pull in work from
  the bank-import module via shared l10n_am_external_finance).
- Periodic external-process journal (operator upload remains outside
  Odoo unless a later approved adapter is designed).
- Cross-currency line pricing (the generator assumes one currency per
  document).
