import base64
import csv
import io
import json
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

from odoo import _, fields, models
from odoo.exceptions import UserError

from ..models.external_finance import (
    BASE_COLUMN_ALIASES,
    SOURCE_FAMILY_COLUMN_ALIASES,
    _normalize_column_header,
)


class ArmeniaExternalFilePairPreflightWizard(models.TransientModel):
    _name = "l10n_am.external.file.pair.preflight.wizard"
    _description = "Armenia External TB/GL Pair Preflight Wizard"

    profile_id = fields.Many2one("l10n_am.external.source.profile", required=True)
    private_export_receipt_id = fields.Many2one(
        "l10n_am.external.private.export.receipt",
        readonly=True,
    )
    period_start = fields.Date(required=True)
    period_end = fields.Date(required=True)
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
    trial_balance_file = fields.Binary(required=True)
    trial_balance_file_name = fields.Char(required=True)
    general_ledger_file = fields.Binary(required=True)
    general_ledger_file_name = fields.Char(required=True)
    preflight_status = fields.Selection(
        [
            ("draft", "Draft"),
            ("ready", "Ready"),
            ("blocked", "Blocked"),
        ],
        readonly=True,
        default="draft",
    )
    trial_balance_header_ready = fields.Boolean(readonly=True)
    general_ledger_header_ready = fields.Boolean(readonly=True)
    trial_balance_sample_ready = fields.Boolean(readonly=True)
    general_ledger_sample_ready = fields.Boolean(readonly=True)
    can_proceed_to_guarded_import_review = fields.Boolean(readonly=True)
    trial_balance_data_row_count = fields.Integer(readonly=True)
    general_ledger_data_row_count = fields.Integer(readonly=True)
    trial_balance_sampled_row_count = fields.Integer(readonly=True)
    general_ledger_sampled_row_count = fields.Integer(readonly=True)
    trial_balance_missing_field_count = fields.Integer(readonly=True)
    general_ledger_missing_field_count = fields.Integer(readonly=True)
    error_count = fields.Integer(readonly=True)
    warning_count = fields.Integer(readonly=True)
    error_summary = fields.Text(readonly=True)
    warning_summary = fields.Text(readonly=True)
    safety_message = fields.Text(readonly=True)
    result_json = fields.Text(readonly=True)

    def action_run_pair_preflight(self):
        self.ensure_one()
        self._validate_inputs()
        trial_balance = self._analyze_file_pair_slot("trial_balance")
        general_ledger = self._analyze_file_pair_slot("general_ledger")
        errors = list(trial_balance["errors"]) + list(general_ledger["errors"])
        warnings = list(trial_balance["warnings"]) + list(general_ledger["warnings"])
        pair_ready = (
            trial_balance["header_ready"]
            and trial_balance["sample_ready"]
            and general_ledger["header_ready"]
            and general_ledger["sample_ready"]
        )
        result_payload = {
            "schema": "odoo_armenia_external_file_pair_preflight_wizard.v1",
            "profile_id": self.profile_id.id,
            "profile_name": self.profile_id.name,
            "source_family": self.profile_id.source_family,
            "period_start": fields.Date.to_string(self.period_start),
            "period_end": fields.Date.to_string(self.period_end),
            "sample_row_limit": self.sample_row_limit,
            "preflight_status": "ready" if pair_ready else "blocked",
            "can_proceed_to_guarded_import_review": pair_ready,
            "can_import_now": False,
            "can_clear_freshness_gate": False,
            "slots": {
                "trial_balance": trial_balance["payload"],
                "general_ledger": general_ledger["payload"],
            },
            "error_count": len(errors),
            "warning_count": len(warnings),
            "errors": errors,
            "warnings": warnings,
            "safety": {
                "paired_preflight_only": True,
                "stores_uploaded_binaries": False,
                "stores_source_rows": False,
                "renders_source_rows": False,
                "stores_row_values": False,
                "stores_numeric_totals": False,
                "creates_source_profiles": False,
                "creates_mappings": False,
                "creates_import_runs": False,
                "creates_import_batches": False,
                "creates_import_lines": False,
                "imports_source_rows": False,
                "publishes_reports": False,
                "posts_journals": False,
                "calls_external_services": False,
                "calls_ai_models": False,
                "clears_external_freshness_gate": False,
            },
        }
        self.write({
            "trial_balance_file": False,
            "general_ledger_file": False,
            "preflight_status": "ready" if pair_ready else "blocked",
            "trial_balance_header_ready": trial_balance["header_ready"],
            "general_ledger_header_ready": general_ledger["header_ready"],
            "trial_balance_sample_ready": trial_balance["sample_ready"],
            "general_ledger_sample_ready": general_ledger["sample_ready"],
            "can_proceed_to_guarded_import_review": pair_ready,
            "trial_balance_data_row_count": trial_balance["data_row_count"],
            "general_ledger_data_row_count": general_ledger["data_row_count"],
            "trial_balance_sampled_row_count": trial_balance["sampled_row_count"],
            "general_ledger_sampled_row_count": general_ledger["sampled_row_count"],
            "trial_balance_missing_field_count": trial_balance["missing_field_count"],
            "general_ledger_missing_field_count": general_ledger["missing_field_count"],
            "error_count": len(errors),
            "warning_count": len(warnings),
            "error_summary": "\n".join(errors),
            "warning_summary": "\n".join(warnings),
            "safety_message": _(
                "Paired TB/GL preflight only. Uploaded binaries are cleared after analysis. "
                "No source rows, row values, numeric totals, source profiles, mappings, import runs, "
                "batches, lines, reports, journal entries, external calls, AI calls, or freshness "
                "clearance are created."
            ),
            "result_json": json.dumps(result_payload, ensure_ascii=False, indent=2),
        })
        self._update_private_export_receipt_from_preflight(pair_ready, trial_balance, general_ledger, errors, warnings)
        return {
            "type": "ir.actions.act_window",
            "name": _("External TB/GL Pair Preflight"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def _validate_inputs(self):
        self.ensure_one()
        if self.profile_id.allow_odoo_journal_posting:
            raise UserError(_("Pair preflight is blocked while Odoo journal posting is enabled on the source profile."))
        if self.profile_id.import_mode not in ("both", "trial_balance", "general_ledger"):
            raise UserError(_("The source profile import mode is not supported for paired preflight."))
        if self.private_export_receipt_id:
            receipt = self.private_export_receipt_id
            if receipt.profile_id != self.profile_id:
                raise UserError(_("The private export receipt must belong to the selected source profile."))
            if not receipt.can_proceed_to_guarded_import_review:
                raise UserError(_("Run and import the private export preflight receipt before recording Odoo pair preflight."))
        if self.period_start > self.period_end:
            raise UserError(_("The period start must be on or before the period end."))
        if self.sample_row_limit < 1 or self.sample_row_limit > 200:
            raise UserError(_("Sample row limit must be between 1 and 200."))

    def _update_private_export_receipt_from_preflight(self, pair_ready, trial_balance, general_ledger, errors, warnings):
        self.ensure_one()
        if not self.private_export_receipt_id:
            return
        header_ready_count = int(bool(trial_balance["header_ready"])) + int(bool(general_ledger["header_ready"]))
        sample_ready_count = int(bool(trial_balance["sample_ready"])) + int(bool(general_ledger["sample_ready"]))
        if pair_ready:
            status = "odoo_pair_preflight_ready"
            next_action_code = "run_guarded_pair_import"
            next_action = _(
                "Odoo pair preflight is ready. Open guarded TB/GL pair import review, then review draft "
                "batches before any report publication or freshness clearance."
            )
        else:
            status = "blocked_odoo_pair_preflight_failed"
            next_action_code = "review_odoo_pair_preflight_errors"
            next_action = _("Review Odoo pair preflight errors, fix the source exports, and rerun pair preflight.")
        self.private_export_receipt_id.sudo().write({
            "odoo_pair_preflight_status": status,
            "odoo_pair_preflight_ready": bool(pair_ready),
            "odoo_pair_preflight_header_ready_count": header_ready_count,
            "odoo_pair_preflight_sample_ready_count": sample_ready_count,
            "odoo_pair_preflight_error_count": len(errors),
            "odoo_pair_preflight_warning_count": len(warnings),
            "odoo_pair_preflight_summary": _(
                "Odoo pair preflight aggregate only: TB header %(tb_header)s, TB sample %(tb_sample)s, "
                "GL header %(gl_header)s, GL sample %(gl_sample)s, errors %(errors)s, warnings %(warnings)s. "
                "No source rows, file names, row values, numeric totals, or partner names were copied to the receipt.",
                tb_header="ready" if trial_balance["header_ready"] else "blocked",
                tb_sample="ready" if trial_balance["sample_ready"] else "blocked",
                gl_header="ready" if general_ledger["header_ready"] else "blocked",
                gl_sample="ready" if general_ledger["sample_ready"] else "blocked",
                errors=len(errors),
                warnings=len(warnings),
            ),
            "next_action_code": next_action_code,
            "next_action": next_action,
        })

    def _analyze_file_pair_slot(self, import_kind):
        file_field = "%s_file" % import_kind
        name_field = "%s_file_name" % import_kind
        text, delimiter, delimiter_name = self._read_csv_text(getattr(self, file_field), getattr(self, name_field))
        headers = self._read_headers(text, delimiter)
        header_result = self._analyze_headers(import_kind, headers)
        if header_result["wizard_parse_ready"]:
            sample_result = self._analyze_sample_rows(import_kind, text, delimiter)
        else:
            sample_result = {
                "data_row_count": 0,
                "sampled_row_count": 0,
                "sample_complete": False,
                "sample_ready": False,
                "warnings": [],
                "errors": ["%s_header_preflight_not_parse_ready" % import_kind],
            }
        errors = [
            "%s_%s" % (import_kind, error)
            for error in header_result["errors"] + sample_result["errors"]
        ]
        warnings = [
            "%s_%s" % (import_kind, warning)
            for warning in header_result["warnings"] + sample_result["warnings"]
        ]
        payload = {
            "file_name": getattr(self, name_field),
            "delimiter": delimiter_name,
            "header_ready": header_result["full_statement_ready"],
            "wizard_parse_ready": header_result["wizard_parse_ready"],
            "header_count": header_result["header_count"],
            "expected_field_count": header_result["expected_field_count"],
            "matched_field_count": header_result["matched_field_count"],
            "missing_field_count": len(header_result["missing_fields"]),
            "missing_fields": header_result["missing_fields"],
            "ambiguous_header_count": header_result["ambiguous_header_count"],
            "alias_ambiguous_header_count": header_result["alias_ambiguous_header_count"],
            "data_row_count": sample_result["data_row_count"],
            "sampled_row_count": sample_result["sampled_row_count"],
            "sample_complete": sample_result["sample_complete"],
            "sample_ready": sample_result["sample_ready"],
            "error_count": len(errors),
            "warning_count": len(warnings),
        }
        return {
            "payload": payload,
            "header_ready": header_result["full_statement_ready"],
            "sample_ready": sample_result["sample_ready"],
            "data_row_count": sample_result["data_row_count"],
            "sampled_row_count": sample_result["sampled_row_count"],
            "missing_field_count": len(header_result["missing_fields"]),
            "errors": errors,
            "warnings": warnings,
        }

    def _read_csv_text(self, encoded_content, file_name):
        if not encoded_content:
            raise UserError(_("Missing uploaded file for %(file)s.", file=file_name or "preflight"))
        content = base64.b64decode(encoded_content)
        for encoding in ("utf-8-sig", "utf-16", "cp1251"):
            try:
                text = content.decode(encoding)
                break
            except UnicodeDecodeError:
                text = ""
        if not text:
            raise UserError(_("The uploaded file encoding is not supported. Use UTF-8, UTF-16, or CP1251 CSV."))
        delimiter = self._get_delimiter(text)
        delimiter_name = {"\t": "tab", ",": "comma", ";": "semicolon"}.get(delimiter, delimiter)
        return text, delimiter, delimiter_name

    def _get_delimiter(self, text):
        delimiters = {
            "comma": ",",
            "semicolon": ";",
            "tab": "\t",
        }
        if self.delimiter in delimiters:
            return delimiters[self.delimiter]
        try:
            return csv.Sniffer().sniff(text[:4096], delimiters=",;\t").delimiter
        except csv.Error:
            return ","

    def _read_headers(self, text, delimiter):
        reader = csv.reader(io.StringIO(text), delimiter=delimiter)
        try:
            headers = [str(header or "").strip() for header in next(reader)]
        except StopIteration as exc:
            raise UserError(_("The uploaded file did not contain a header row.")) from exc
        if not any(headers):
            raise UserError(_("The uploaded file header row is empty."))
        return headers

    def _aliases_by_field(self, import_kind):
        aliases_by_field = {}
        sources = [
            BASE_COLUMN_ALIASES.get(import_kind, {}),
            SOURCE_FAMILY_COLUMN_ALIASES.get(self.profile_id.source_family, {}).get(import_kind, {}),
        ]
        for source in sources:
            for normalized_field, aliases in source.items():
                target = aliases_by_field.setdefault(normalized_field, [])
                seen = {_normalize_column_header(alias) for alias in target}
                for alias in aliases:
                    normalized_alias = _normalize_column_header(alias)
                    if normalized_alias and normalized_alias not in seen:
                        target.append(alias)
                        seen.add(normalized_alias)
        return aliases_by_field

    def _analyze_headers(self, import_kind, headers):
        aliases_by_field = self._aliases_by_field(import_kind)
        expected_fields = list(BASE_COLUMN_ALIASES.get(import_kind, {}))
        alias_to_fields = {}
        for field, aliases in aliases_by_field.items():
            for alias in aliases:
                normalized_alias = _normalize_column_header(alias)
                if normalized_alias:
                    alias_to_fields.setdefault(normalized_alias, set()).add(field)
        normalized_headers = {}
        for header in headers:
            normalized_headers.setdefault(_normalize_column_header(header), []).append(header)
        field_matches = {field: [] for field in expected_fields}
        for field in expected_fields:
            for alias in aliases_by_field.get(field, []):
                normalized_alias = _normalize_column_header(alias)
                if normalized_alias in normalized_headers:
                    field_matches[field].append(normalized_headers[normalized_alias][0])
                    break
        selected_header_to_fields = {}
        for field, matched_headers in field_matches.items():
            for matched_header in matched_headers:
                selected_header_to_fields.setdefault(matched_header, set()).add(field)
        missing_fields = [field for field in expected_fields if not field_matches.get(field)]
        if import_kind == "trial_balance":
            required_fields = ("account_code",)
            amount_group = ("period_debit", "period_credit", "closing_debit", "closing_credit")
        else:
            required_fields = ("posting_date", "account_code", "document_ref")
            amount_group = ("debit", "credit")
        missing_required_fields = [field for field in required_fields if not field_matches.get(field)]
        amount_group_matched = any(field_matches.get(field) for field in amount_group)
        ambiguous_headers = [
            {
                "header": header,
                "normalized": _normalize_column_header(header),
                "matched_fields": sorted(fields),
            }
            for header, fields in selected_header_to_fields.items()
            if len(fields) > 1
        ]
        alias_ambiguous_headers = [
            {
                "header": header,
                "normalized": _normalize_column_header(header),
                "matched_fields": sorted(alias_to_fields.get(_normalize_column_header(header), set())),
            }
            for header in headers
            if len(alias_to_fields.get(_normalize_column_header(header), set())) > 1
        ]
        warnings = []
        errors = []
        if missing_required_fields:
            errors.extend("missing_required_%s" % field for field in missing_required_fields)
        if not amount_group_matched:
            errors.append("missing_amount_group")
        if ambiguous_headers:
            errors.extend(
                "ambiguous_header_%s_%s" % (
                    row["normalized"],
                    "_".join(row["matched_fields"]),
                )
                for row in ambiguous_headers
            )
        if missing_fields:
            warnings.extend("missing_field_%s" % field for field in missing_fields)
        return {
            "header_count": len(headers),
            "expected_field_count": len(expected_fields),
            "matched_field_count": len(expected_fields) - len(missing_fields),
            "missing_fields": missing_fields,
            "ambiguous_header_count": len(ambiguous_headers),
            "alias_ambiguous_header_count": len(alias_ambiguous_headers),
            "wizard_parse_ready": not missing_required_fields and amount_group_matched and not ambiguous_headers,
            "full_statement_ready": not missing_fields and not ambiguous_headers,
            "errors": errors,
            "warnings": warnings,
        }

    def _analyze_sample_rows(self, import_kind, text, delimiter):
        reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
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
            debit, credit, document_key, error = self._validate_sample_row(import_kind, row, total_rows)
            if error:
                errors.append("row_%s_%s" % (total_rows, error))
                continue
            total_debit += debit
            total_credit += credit
            if document_key:
                amounts = gl_document_groups.setdefault(document_key, {"debit": Decimal("0"), "credit": Decimal("0")})
                amounts["debit"] += debit
                amounts["credit"] += credit

        sample_complete = total_rows == sampled_rows
        if total_rows > sampled_rows:
            warnings.append("sample_truncated_to_row_limit")
        if not total_rows:
            errors.append("no_non_empty_data_rows")
        balance_difference = total_debit - total_credit
        if import_kind == "general_ledger":
            gl_unbalanced = sum(1 for amounts in gl_document_groups.values() if amounts["debit"] != amounts["credit"])
            if gl_unbalanced and sample_complete:
                errors.append("unbalanced_general_ledger_document_groups")
            elif gl_unbalanced:
                warnings.append("partial_sample_contains_unbalanced_document_groups")
        elif balance_difference and sample_complete:
            errors.append("trial_balance_sample_does_not_balance")
        elif balance_difference:
            warnings.append("partial_trial_balance_sample_does_not_balance")
        return {
            "data_row_count": total_rows,
            "sampled_row_count": sampled_rows,
            "sample_complete": sample_complete,
            "sample_ready": total_rows > 0 and not errors,
            "errors": errors,
            "warnings": warnings,
        }

    def _validate_sample_row(self, import_kind, row, row_number):
        if import_kind == "trial_balance":
            debit, credit, error = self._validate_trial_balance_row(row, row_number)
            return debit, credit, False, error
        return self._validate_general_ledger_row(row, row_number)

    def _validate_trial_balance_row(self, row, row_number):
        if not self._get_value(row, "trial_balance", "account_code"):
            return Decimal("0"), Decimal("0"), "missing_account_code"
        period_debit, error = self._get_amount(row, row_number, "trial_balance", "period_debit")
        if error:
            return Decimal("0"), Decimal("0"), error
        period_credit, error = self._get_amount(row, row_number, "trial_balance", "period_credit")
        if error:
            return Decimal("0"), Decimal("0"), error
        closing_debit, error = self._get_amount(row, row_number, "trial_balance", "closing_debit")
        if error:
            return Decimal("0"), Decimal("0"), error
        closing_credit, error = self._get_amount(row, row_number, "trial_balance", "closing_credit")
        if error:
            return Decimal("0"), Decimal("0"), error
        if not any((period_debit, period_credit, closing_debit, closing_credit)):
            return Decimal("0"), Decimal("0"), "missing_debit_or_credit_amount"
        if period_debit or period_credit:
            return period_debit, period_credit, ""
        return closing_debit, closing_credit, ""

    def _validate_general_ledger_row(self, row, row_number):
        if not self._get_value(row, "general_ledger", "account_code"):
            return Decimal("0"), Decimal("0"), False, "missing_account_code"
        posting_date = self._get_date(row, row_number, "general_ledger", "posting_date")
        if not posting_date:
            return Decimal("0"), Decimal("0"), False, "missing_or_invalid_posting_date"
        period_start = fields.Date.to_date(self.period_start)
        period_end = fields.Date.to_date(self.period_end)
        if posting_date < period_start or posting_date > period_end:
            return Decimal("0"), Decimal("0"), False, "posting_date_outside_period"
        document_ref = self._get_value(row, "general_ledger", "document_ref")
        entry_ref = self._get_value(row, "general_ledger", "entry_ref")
        document_ref = document_ref or entry_ref
        if not document_ref:
            return Decimal("0"), Decimal("0"), False, "missing_document_ref"
        debit, error = self._get_amount(row, row_number, "general_ledger", "debit")
        if error:
            return Decimal("0"), Decimal("0"), False, error
        credit, error = self._get_amount(row, row_number, "general_ledger", "credit")
        if error:
            return Decimal("0"), Decimal("0"), False, error
        if not debit and not credit:
            return Decimal("0"), Decimal("0"), False, "missing_debit_or_credit_amount"
        if debit and credit:
            return Decimal("0"), Decimal("0"), False, "both_debit_and_credit_amounts"
        document_key = (
            entry_ref or document_ref,
            document_ref,
            fields.Date.to_string(posting_date),
            self._get_value(row, "general_ledger", "partner_ref") or "",
        )
        return debit, credit, document_key, ""

    def _get_value(self, row, import_kind, *normalized_fields):
        normalized_row = {
            _normalize_column_header(key): value
            for key, value in row.items()
        }
        aliases = []
        default_aliases = self.profile_id._get_default_column_aliases(import_kind)
        for field in normalized_fields:
            aliases.append(field)
            aliases.extend(default_aliases.get(field, []))
        aliases.extend(self.profile_id._get_column_aliases(import_kind, normalized_fields))
        seen = set()
        for alias in aliases:
            normalized_alias = _normalize_column_header(alias)
            if not normalized_alias or normalized_alias in seen:
                continue
            seen.add(normalized_alias)
            value = normalized_row.get(normalized_alias)
            if value is not None and str(value).strip():
                return str(value).strip()
        return False

    def _get_amount(self, row, row_number, import_kind, *normalized_fields):
        value = self._get_value(row, import_kind, *normalized_fields)
        if not value:
            return Decimal("0"), ""
        cleaned = str(value).strip().replace("\xa0", "").replace(" ", "")
        if "," in cleaned and "." not in cleaned:
            cleaned = cleaned.replace(",", ".")
        elif "," in cleaned and "." in cleaned:
            cleaned = cleaned.replace(",", "")
        cleaned = re.sub(r"[^0-9.\-]", "", cleaned)
        if cleaned in ("", "-", ".", "-."):
            return Decimal("0"), ""
        try:
            return Decimal(cleaned), ""
        except InvalidOperation:
            return Decimal("0"), "amount_parse_error"

    def _get_date(self, row, row_number, import_kind, *normalized_fields):
        value = self._get_value(row, import_kind, *normalized_fields)
        if not value:
            return False
        cleaned = str(value).strip()
        for date_format in ("%Y-%m-%d", "%Y/%m/%d", "%d.%m.%Y", "%d/%m/%Y", "%m/%d/%Y"):
            try:
                return datetime.strptime(cleaned, date_format).date()
            except ValueError:
                continue
        return False
