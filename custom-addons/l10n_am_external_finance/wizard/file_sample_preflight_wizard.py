import base64
import csv
import io
import json
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

from odoo import _, fields, models
from odoo.exceptions import UserError

from ..models.external_finance import _normalize_column_header


class ArmeniaExternalFileSamplePreflightWizard(models.TransientModel):
    _name = "l10n_am.external.file.sample.preflight.wizard"
    _description = "Armenia External File Sample Preflight Wizard"

    profile_id = fields.Many2one("l10n_am.external.source.profile", required=True)
    import_kind = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
        ],
        required=True,
        default="trial_balance",
    )
    period_start = fields.Date(required=True)
    period_end = fields.Date(required=True)
    source_file = fields.Binary(required=True)
    source_file_name = fields.Char(required=True)
    delimiter = fields.Selection(
        [
            ("auto", "Auto"),
            ("comma", "Comma"),
            ("semicolon", "Semicolon"),
            ("tab", "Tab"),
        ],
        required=True,
        default="auto",
    )
    sample_row_limit = fields.Integer(required=True, default=25)
    preflight_status = fields.Selection(
        [
            ("draft", "Draft"),
            ("ready", "Ready"),
            ("blocked", "Blocked"),
        ],
        readonly=True,
        default="draft",
    )
    data_row_count = fields.Integer(readonly=True)
    sampled_row_count = fields.Integer(readonly=True)
    error_count = fields.Integer(readonly=True)
    warning_count = fields.Integer(readonly=True)
    parse_ready = fields.Boolean(readonly=True)
    sample_complete = fields.Boolean(readonly=True)
    balance_ready = fields.Boolean(readonly=True)
    total_debit = fields.Float(readonly=True)
    total_credit = fields.Float(readonly=True)
    balance_difference = fields.Float(readonly=True)
    gl_document_group_count = fields.Integer(readonly=True)
    gl_unbalanced_document_count = fields.Integer(readonly=True)
    error_summary = fields.Text(readonly=True)
    warning_summary = fields.Text(readonly=True)
    safety_message = fields.Text(readonly=True)
    result_json = fields.Text(readonly=True)

    def action_run_sample_preflight(self):
        self.ensure_one()
        self._validate_inputs()
        result = self._analyze_sample_rows()
        self.write({
            "source_file": False,
            "preflight_status": "ready" if result["parse_ready"] and result["balance_ready"] else "blocked",
            "data_row_count": result["data_row_count"],
            "sampled_row_count": result["sampled_row_count"],
            "error_count": result["error_count"],
            "warning_count": result["warning_count"],
            "parse_ready": result["parse_ready"],
            "sample_complete": result["sample_complete"],
            "balance_ready": result["balance_ready"],
            "total_debit": result["total_debit"],
            "total_credit": result["total_credit"],
            "balance_difference": result["balance_difference"],
            "gl_document_group_count": result["gl_document_group_count"],
            "gl_unbalanced_document_count": result["gl_unbalanced_document_count"],
            "error_summary": "\n".join(result["errors"]),
            "warning_summary": "\n".join(result["warnings"]),
            "safety_message": _(
                "Sample-row preflight only. Row values are inspected in memory and discarded. "
                "No source rows are stored or rendered, no import run, batch, import line, "
                "source profile, mapping, journal entry, external call, or AI call is created."
            ),
            "result_json": result["result_json"],
        })
        return {
            "type": "ir.actions.act_window",
            "name": _("External File Sample Preflight"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def _validate_inputs(self):
        self.ensure_one()
        if self.profile_id.allow_odoo_journal_posting:
            raise UserError(_("Sample preflight is blocked while Odoo journal posting is enabled on the source profile."))
        if self.period_start > self.period_end:
            raise UserError(_("The period start must be on or before the period end."))
        if self.sample_row_limit < 1 or self.sample_row_limit > 200:
            raise UserError(_("Sample row limit must be between 1 and 200."))

    def _analyze_sample_rows(self):
        self.ensure_one()
        content = base64.b64decode(self.source_file)
        text = self._decode_content(content)
        delimiter = self._get_delimiter(text)
        reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
        if not reader.fieldnames:
            raise UserError(_("The uploaded file must include a header row."))

        total_rows = 0
        sampled_rows = 0
        errors = []
        warnings = []
        total_debit = Decimal("0")
        total_credit = Decimal("0")
        gl_document_groups = {}

        for row in reader:
            if not any((value or "").strip() for value in row.values()):
                continue
            total_rows += 1
            if sampled_rows >= self.sample_row_limit:
                continue
            sampled_rows += 1
            try:
                debit, credit, document_key = self._validate_row(row, total_rows)
                total_debit += debit
                total_credit += credit
                if document_key:
                    amounts = gl_document_groups.setdefault(document_key, {"debit": Decimal("0"), "credit": Decimal("0")})
                    amounts["debit"] += debit
                    amounts["credit"] += credit
            except UserError as exc:
                errors.append(str(exc.args[0]))

        sample_complete = total_rows == sampled_rows
        if total_rows > sampled_rows:
            warnings.append(
                _("Only the first %(sampled)s of %(total)s non-empty data rows were inspected.", sampled=sampled_rows, total=total_rows)
            )
        if not total_rows:
            errors.append(_("No non-empty data rows were found."))

        balance_difference = total_debit - total_credit
        gl_unbalanced = 0
        if self.import_kind == "general_ledger":
            gl_unbalanced = sum(1 for amounts in gl_document_groups.values() if amounts["debit"] != amounts["credit"])
            if gl_unbalanced and sample_complete:
                errors.append(_("Sample contains %(count)s unbalanced general-ledger document group(s).", count=gl_unbalanced))
            elif gl_unbalanced:
                warnings.append(_("Sampled rows contain %(count)s unbalanced partial document group(s).", count=gl_unbalanced))
        elif balance_difference and sample_complete:
            errors.append(_("Sample trial balance does not balance."))
        elif balance_difference:
            warnings.append(_("Sampled trial-balance rows do not balance; full file was not inspected."))

        parse_ready = total_rows > 0 and not errors
        balance_ready = not errors
        result_payload = {
            "schema": "odoo_armenia_external_file_sample_preflight_wizard.v1",
            "profile_id": self.profile_id.id,
            "profile_name": self.profile_id.name,
            "source_family": self.profile_id.source_family,
            "import_kind": self.import_kind,
            "period_start": fields.Date.to_string(self.period_start),
            "period_end": fields.Date.to_string(self.period_end),
            "source_file_name": self.source_file_name,
            "data_row_count": total_rows,
            "sampled_row_count": sampled_rows,
            "sample_row_limit": self.sample_row_limit,
            "sample_complete": sample_complete,
            "error_count": len(errors),
            "warning_count": len(warnings),
            "parse_ready": parse_ready,
            "balance_ready": balance_ready,
            "total_debit": float(total_debit),
            "total_credit": float(total_credit),
            "balance_difference": float(balance_difference),
            "gl_document_group_count": len(gl_document_groups),
            "gl_unbalanced_document_count": gl_unbalanced,
            "errors": errors,
            "warnings": warnings,
            "safety": {
                "bounded_sample_only": True,
                "stores_source_rows": False,
                "renders_source_rows": False,
                "stores_row_values": False,
                "creates_import_runs": False,
                "creates_import_batches": False,
                "creates_import_lines": False,
                "creates_source_profiles": False,
                "creates_mappings": False,
                "posts_journals": False,
                "calls_external_services": False,
                "calls_ai_models": False,
            },
        }
        return {
            **result_payload,
            "result_json": json.dumps(result_payload, ensure_ascii=False, indent=2),
        }

    def _validate_row(self, row, row_number):
        if self.import_kind == "trial_balance":
            return self._validate_trial_balance_row(row, row_number)
        return self._validate_general_ledger_row(row, row_number)

    def _validate_trial_balance_row(self, row, row_number):
        account_code = self._get_value(row, "account_code")
        if not account_code:
            raise UserError(_("Row %(row)s is missing account_code.", row=row_number))

        period_debit = self._get_amount(row, row_number, "period_debit")
        period_credit = self._get_amount(row, row_number, "period_credit")
        closing_debit = self._get_amount(row, row_number, "closing_debit")
        closing_credit = self._get_amount(row, row_number, "closing_credit")
        if not any((period_debit, period_credit, closing_debit, closing_credit)):
            raise UserError(_("Row %(row)s has no debit or credit amount.", row=row_number))
        if period_debit or period_credit:
            return period_debit, period_credit, False
        return closing_debit, closing_credit, False

    def _validate_general_ledger_row(self, row, row_number):
        account_code = self._get_value(row, "account_code")
        if not account_code:
            raise UserError(_("Row %(row)s is missing account_code.", row=row_number))

        posting_date = self._get_date(row, row_number, "posting_date")
        period_start = fields.Date.to_date(self.period_start)
        period_end = fields.Date.to_date(self.period_end)
        if posting_date < period_start or posting_date > period_end:
            raise UserError(_("Row %(row)s posting date is outside the import period.", row=row_number))

        document_ref = self._get_value(row, "document_ref")
        entry_ref = self._get_value(row, "entry_ref")
        document_ref = document_ref or entry_ref
        if not document_ref:
            raise UserError(_("Row %(row)s is missing document_ref.", row=row_number))

        debit = self._get_amount(row, row_number, "debit")
        credit = self._get_amount(row, row_number, "credit")
        if not debit and not credit:
            raise UserError(_("Row %(row)s has no debit or credit amount.", row=row_number))
        if debit and credit:
            raise UserError(_("Row %(row)s has both debit and credit amounts.", row=row_number))

        document_key = (
            entry_ref or document_ref,
            document_ref,
            fields.Date.to_string(posting_date),
            self._get_value(row, "partner_ref") or "",
        )
        return debit, credit, document_key

    def _get_value(self, row, *normalized_fields):
        normalized_row = {
            _normalize_column_header(key): value
            for key, value in row.items()
        }
        candidates = self._candidate_headers(normalized_fields)
        seen = set()
        for candidate in candidates:
            normalized_candidate = _normalize_column_header(candidate)
            if not normalized_candidate or normalized_candidate in seen:
                continue
            seen.add(normalized_candidate)
            value = normalized_row.get(normalized_candidate)
            if value is not None and str(value).strip():
                return str(value).strip()
        return False

    def _candidate_headers(self, normalized_fields):
        aliases = []
        default_aliases = self.profile_id._get_default_column_aliases(self.import_kind)
        for field in normalized_fields:
            aliases.append(field)
            aliases.extend(default_aliases.get(field, []))
        aliases.extend(self.profile_id._get_column_aliases(self.import_kind, normalized_fields))
        return aliases

    def _get_amount(self, row, row_number, *normalized_fields):
        value = self._get_value(row, *normalized_fields)
        if not value:
            return Decimal("0")
        cleaned = str(value).strip().replace("\xa0", "").replace(" ", "")
        if "," in cleaned and "." not in cleaned:
            cleaned = cleaned.replace(",", ".")
        elif "," in cleaned and "." in cleaned:
            cleaned = cleaned.replace(",", "")
        cleaned = re.sub(r"[^0-9.\-]", "", cleaned)
        if cleaned in ("", "-", ".", "-."):
            return Decimal("0")
        try:
            return Decimal(cleaned)
        except InvalidOperation as exc:
            raise UserError(_("Row %(row)s has an amount parsing error.", row=row_number)) from exc

    def _get_date(self, row, row_number, *normalized_fields):
        value = self._get_value(row, *normalized_fields)
        if not value:
            raise UserError(_("Row %(row)s is missing posting_date.", row=row_number))
        cleaned = str(value).strip()
        for date_format in ("%Y-%m-%d", "%Y/%m/%d", "%d.%m.%Y", "%d/%m/%Y", "%m/%d/%Y"):
            try:
                return datetime.strptime(cleaned, date_format).date()
            except ValueError:
                continue
        raise UserError(_("Row %(row)s has an unsupported posting_date format.", row=row_number))

    def _decode_content(self, content):
        for encoding in ("utf-8-sig", "utf-16", "cp1251"):
            try:
                return content.decode(encoding)
            except UnicodeDecodeError:
                continue
        raise UserError(_("The uploaded file encoding is not supported. Use UTF-8, UTF-16, or CP1251 CSV."))

    def _get_delimiter(self, text):
        delimiters = {
            "comma": ",",
            "semicolon": ";",
            "tab": "\t",
        }
        if self.delimiter in delimiters:
            return delimiters[self.delimiter]
        sample = text[:4096]
        try:
            return csv.Sniffer().sniff(sample, delimiters=",;\t").delimiter
        except csv.Error:
            return ","
