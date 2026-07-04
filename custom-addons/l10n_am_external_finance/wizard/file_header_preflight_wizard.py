import base64
import csv
import io
import json

from odoo import _, fields, models
from odoo.exceptions import UserError

from ..models.external_finance import (
    BASE_COLUMN_ALIASES,
    SOURCE_FAMILY_COLUMN_ALIASES,
    _normalize_column_header,
)


class ArmeniaExternalFileHeaderPreflightWizard(models.TransientModel):
    _name = "l10n_am.external.file.header.preflight.wizard"
    _description = "Armenia External File Header Preflight Wizard"

    profile_id = fields.Many2one("l10n_am.external.source.profile", required=True)
    import_kind = fields.Selection(
        [
            ("trial_balance", "Trial balance"),
            ("general_ledger", "General ledger"),
        ],
        required=True,
        default="trial_balance",
    )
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
    preflight_status = fields.Selection(
        [
            ("draft", "Draft"),
            ("ready", "Ready"),
            ("blocked", "Blocked"),
        ],
        readonly=True,
        default="draft",
    )
    header_count = fields.Integer(readonly=True)
    expected_field_count = fields.Integer(readonly=True)
    matched_field_count = fields.Integer(readonly=True)
    wizard_parse_ready = fields.Boolean(readonly=True)
    full_statement_ready = fields.Boolean(readonly=True)
    matched_summary = fields.Text(readonly=True)
    missing_field_summary = fields.Text(readonly=True)
    missing_required_summary = fields.Text(readonly=True)
    ambiguous_header_summary = fields.Text(readonly=True)
    unknown_header_summary = fields.Text(readonly=True)
    safety_message = fields.Text(readonly=True)
    result_json = fields.Text(readonly=True)

    def action_run_header_preflight(self):
        self.ensure_one()
        headers = self._read_header_row()
        result = self._analyze_headers(headers)
        self.write({
            "source_file": False,
            "preflight_status": "ready" if result["full_statement_ready"] else "blocked",
            "header_count": result["header_count"],
            "expected_field_count": result["expected_field_count"],
            "matched_field_count": result["matched_field_count"],
            "wizard_parse_ready": result["wizard_parse_ready"],
            "full_statement_ready": result["full_statement_ready"],
            "matched_summary": "\n".join(result["matched_lines"]),
            "missing_field_summary": "\n".join(result["missing_fields"]),
            "missing_required_summary": "\n".join(result["missing_required_fields"]),
            "ambiguous_header_summary": "\n".join(result["ambiguous_lines"]),
            "unknown_header_summary": "\n".join(result["unknown_headers"]),
            "safety_message": _(
                "Header preflight only. No source rows are stored or rendered, no import run, "
                "batch, import line, source profile, journal entry, external call, or AI call "
                "is created."
            ),
            "result_json": result["result_json"],
        })
        return {
            "type": "ir.actions.act_window",
            "name": _("External File Header Preflight"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
        }

    def _read_header_row(self):
        self.ensure_one()
        content = base64.b64decode(self.source_file)
        text = self._decode_content(content)
        delimiter = self._get_delimiter(text)
        reader = csv.reader(io.StringIO(text), delimiter=delimiter)
        try:
            headers = next(reader)
        except StopIteration as exc:
            raise UserError(_("The uploaded file did not contain a header row.")) from exc
        headers = [str(header or "").strip() for header in headers]
        if not any(headers):
            raise UserError(_("The uploaded file header row is empty."))
        return headers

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

    def _aliases_by_field(self):
        self.ensure_one()
        aliases_by_field = {}
        sources = [
            BASE_COLUMN_ALIASES.get(self.import_kind, {}),
            SOURCE_FAMILY_COLUMN_ALIASES.get(self.profile_id.source_family, {}).get(self.import_kind, {}),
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

    def _analyze_headers(self, headers):
        self.ensure_one()
        aliases_by_field = self._aliases_by_field()
        expected_fields = list(BASE_COLUMN_ALIASES.get(self.import_kind, {}))
        normalized_headers = {}
        for header in headers:
            normalized_headers.setdefault(_normalize_column_header(header), []).append(header)

        field_matches = {field: [] for field in expected_fields}
        alias_to_fields = {}
        for field, aliases in aliases_by_field.items():
            for alias in aliases:
                normalized_alias = _normalize_column_header(alias)
                if normalized_alias:
                    alias_to_fields.setdefault(normalized_alias, set()).add(field)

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
        if self.import_kind == "trial_balance":
            required_fields = ("account_code",)
            amount_group = ("period_debit", "period_credit", "closing_debit", "closing_credit")
        else:
            required_fields = ("posting_date", "account_code", "document_ref")
            amount_group = ("debit", "credit")
        missing_required_fields = [field for field in required_fields if not field_matches.get(field)]
        amount_group_matched = any(field_matches.get(field) for field in amount_group)

        alias_headers = {
            _normalize_column_header(alias)
            for aliases in aliases_by_field.values()
            for alias in aliases
        }
        unknown_headers = [
            header
            for header in headers
            if _normalize_column_header(header) not in alias_headers
        ]
        alias_ambiguous_headers = [
            {
                "header": header,
                "matched_fields": sorted(alias_to_fields.get(_normalize_column_header(header), set())),
            }
            for header in headers
            if len(alias_to_fields.get(_normalize_column_header(header), set())) > 1
        ]
        ambiguous_headers = [
            {"header": header, "matched_fields": sorted(fields)}
            for header, fields in selected_header_to_fields.items()
            if len(fields) > 1
        ]
        matched_lines = [
            "%s: %s" % (field, ", ".join(field_matches[field]))
            for field in expected_fields
            if field_matches.get(field)
        ]
        ambiguous_lines = [
            "%s: %s" % (row["header"], ", ".join(row["matched_fields"]))
            for row in ambiguous_headers
        ]
        wizard_parse_ready = not missing_required_fields and amount_group_matched and not ambiguous_headers
        full_statement_ready = not missing_fields and not ambiguous_headers
        result_payload = {
            "schema": "odoo_armenia_external_file_header_preflight_wizard.v1",
            "profile_id": self.profile_id.id,
            "profile_name": self.profile_id.name,
            "source_family": self.profile_id.source_family,
            "import_kind": self.import_kind,
            "source_file_name": self.source_file_name,
            "header_count": len(headers),
            "expected_field_count": len(expected_fields),
            "matched_field_count": len(expected_fields) - len(missing_fields),
            "headers": headers,
            "matched_fields": {
                field: field_matches[field][0]
                for field in expected_fields
                if field_matches.get(field)
            },
            "ambiguous_headers": ambiguous_headers,
            "alias_ambiguous_headers": alias_ambiguous_headers,
            "missing_fields": missing_fields,
            "missing_required_fields": missing_required_fields,
            "unknown_headers": unknown_headers,
            "amount_group_matched": amount_group_matched,
            "wizard_parse_ready": wizard_parse_ready,
            "full_statement_ready": full_statement_ready,
            "safety": {
                "header_only": True,
                "stores_source_rows": False,
                "renders_source_rows": False,
                "creates_import_runs": False,
                "creates_import_batches": False,
                "creates_import_lines": False,
                "creates_source_profiles": False,
                "posts_journals": False,
                "calls_external_services": False,
                "calls_ai_models": False,
            },
        }
        return {
            **result_payload,
            "matched_lines": matched_lines,
            "ambiguous_lines": ambiguous_lines,
            "result_json": json.dumps(result_payload, ensure_ascii=False, indent=2),
        }
