import base64
import csv
import hashlib
import io
import re
from decimal import Decimal, InvalidOperation

from odoo import _, fields, models
from odoo.exceptions import UserError

from ..models.external_finance import BASE_COLUMN_ALIASES, _normalize_column_header


class ArmeniaTrialBalanceImportWizard(models.TransientModel):
    _name = "l10n_am.external.trial.balance.import.wizard"
    _description = "Armenia External Trial Balance Import Wizard"

    profile_id = fields.Many2one("l10n_am.external.source.profile", required=True)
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

    def action_import_trial_balance(self):
        self.ensure_one()
        self.profile_id._ensure_manual_import_allowed("trial_balance")

        content = base64.b64decode(self.source_file)
        text = self._decode_content(content)
        rows = self._parse_rows(text)
        if not rows:
            raise UserError(_("The uploaded file did not contain any rows."))

        checksum = hashlib.sha256(content).hexdigest()
        line_values = []
        for index, row in enumerate(rows, start=1):
            line_values.append((0, 0, self._row_to_line_values(row, index)))

        started_at = fields.Datetime.now()
        run = self.env["l10n_am.external.import.run"].create({
            "name": self._batch_name(),
            "profile_id": self.profile_id.id,
            "import_kind": "trial_balance",
            "run_type": "manual_upload",
            "state": "draft",
            "period_start": self.period_start,
            "period_end": self.period_end,
            "started_at": started_at,
            "source_file_name": self.source_file_name,
            "source_checksum": checksum,
        })
        batch = self.env["l10n_am.external.import.batch"].create({
            "name": self._batch_name(),
            "profile_id": self.profile_id.id,
            "run_id": run.id,
            "import_kind": "trial_balance",
            "period_start": self.period_start,
            "period_end": self.period_end,
            "source_file_name": self.source_file_name,
            "source_checksum": checksum,
            "currency_id": self.profile_id.company_id.currency_id.id,
            "state": "draft",
            "line_ids": line_values,
        })
        batch.action_recompute_validation()
        run.write({
            "batch_id": batch.id,
            "state": "parsed",
            "finished_at": fields.Datetime.now(),
        })
        return {
            "type": "ir.actions.act_window",
            "name": _("External Trial Balance Batch"),
            "res_model": "l10n_am.external.import.batch",
            "res_id": batch.id,
            "view_mode": "form",
            "target": "current",
        }

    def _batch_name(self):
        self.ensure_one()
        return _(
            "%(profile)s trial balance %(start)s to %(end)s",
            profile=self.profile_id.name,
            start=self.period_start,
            end=self.period_end,
        )

    def _decode_content(self, content):
        for encoding in ("utf-8-sig", "utf-16", "cp1251"):
            try:
                return content.decode(encoding)
            except UnicodeDecodeError:
                continue
        raise UserError(_("The uploaded file encoding is not supported. Use UTF-8, UTF-16, or CP1251 CSV."))

    def _parse_rows(self, text):
        delimiter = self._get_delimiter(text)
        reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
        if not reader.fieldnames:
            raise UserError(_("The uploaded file must include a header row."))
        self._check_ambiguous_headers(reader.fieldnames)
        return [row for row in reader if any((value or "").strip() for value in row.values())]

    def _check_ambiguous_headers(self, headers):
        ambiguous = self._ambiguous_selected_headers(headers)
        if not ambiguous:
            return
        summary = "; ".join(
            "%s -> %s" % (header, ", ".join(fields))
            for header, fields in ambiguous
        )
        raise UserError(_(
            "The uploaded trial balance file has ambiguous source headers: %(headers)s. "
            "Rename those columns or create explicit column maps so each selected source header "
            "maps to only one import field before import.",
            headers=summary,
        ))

    def _ambiguous_selected_headers(self, headers):
        expected_fields = list(BASE_COLUMN_ALIASES.get("trial_balance", {}))
        normalized_headers = {}
        for header in headers:
            normalized = _normalize_column_header(header)
            if normalized:
                normalized_headers.setdefault(normalized, str(header or "").strip())
        aliases_by_field = self._aliases_by_field(expected_fields)
        selected_header_to_fields = {}
        for field in expected_fields:
            for alias in aliases_by_field.get(field, []):
                normalized_alias = _normalize_column_header(alias)
                if normalized_alias in normalized_headers:
                    selected_header = normalized_headers[normalized_alias]
                    selected_header_to_fields.setdefault(selected_header, []).append(field)
                    break
        return [
            (header, sorted(fields))
            for header, fields in selected_header_to_fields.items()
            if len(fields) > 1
        ]

    def _aliases_by_field(self, expected_fields):
        aliases_by_field = {}
        default_aliases = self.profile_id._get_default_column_aliases("trial_balance")
        for field in expected_fields:
            field_aliases = aliases_by_field.setdefault(field, [])
            seen = set()
            for alias in [field, *default_aliases.get(field, [])]:
                normalized_alias = _normalize_column_header(alias)
                if normalized_alias and normalized_alias not in seen:
                    field_aliases.append(alias)
                    seen.add(normalized_alias)
            for alias in self.profile_id._get_column_aliases("trial_balance", [field]):
                normalized_alias = _normalize_column_header(alias)
                if normalized_alias and normalized_alias not in seen:
                    field_aliases.append(alias)
                    seen.add(normalized_alias)
        return aliases_by_field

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

    def _row_to_line_values(self, row, sequence):
        account_code = self._get_value(row, "account_code", "code", "account")
        if not account_code:
            raise UserError(_("Row %(row)s is missing an account code.", row=sequence))

        period_debit = self._get_amount(row, "period_debit", "debit", "turnover_debit")
        period_credit = self._get_amount(row, "period_credit", "credit", "turnover_credit")
        closing_debit = self._get_amount(row, "closing_debit", "ending_debit")
        closing_credit = self._get_amount(row, "closing_credit", "ending_credit")

        if not any((period_debit, period_credit, closing_debit, closing_credit)):
            raise UserError(_("Row %(row)s has no debit or credit amount.", row=sequence))

        return {
            "source_sequence": sequence,
            "account_code": account_code,
            "account_name": self._get_value(row, "account_name", "name", "description"),
            "opening_debit": self._get_amount(row, "opening_debit", "beginning_debit"),
            "opening_credit": self._get_amount(row, "opening_credit", "beginning_credit"),
            "period_debit": period_debit,
            "period_credit": period_credit,
            "closing_debit": closing_debit,
            "closing_credit": closing_credit,
            "raw_payload": row,
        }

    def _get_value(self, row, *names):
        normalized = {self._normalize_header(key): value for key, value in row.items()}
        candidate_names = list(names)
        default_aliases = self.profile_id._get_default_column_aliases("trial_balance")
        for name in names:
            candidate_names.extend(default_aliases.get(name, []))
        candidate_names.extend(self.profile_id._get_column_aliases("trial_balance", names))
        seen = set()
        for name in candidate_names:
            normalized_name = self._normalize_header(name)
            if not normalized_name or normalized_name in seen:
                continue
            seen.add(normalized_name)
            value = normalized.get(normalized_name)
            if value is not None and str(value).strip():
                return str(value).strip()
        return False

    def _get_amount(self, row, *names):
        value = self._get_value(row, *names)
        if not value:
            return 0.0
        cleaned = str(value).strip().replace("\xa0", "").replace(" ", "")
        if "," in cleaned and "." not in cleaned:
            cleaned = cleaned.replace(",", ".")
        elif "," in cleaned and "." in cleaned:
            cleaned = cleaned.replace(",", "")
        cleaned = re.sub(r"[^0-9.\-]", "", cleaned)
        if cleaned in ("", "-", ".", "-."):
            return 0.0
        try:
            return float(Decimal(cleaned))
        except InvalidOperation as exc:
            raise UserError(_("Could not parse amount: %(amount)s", amount=value)) from exc

    def _normalize_header(self, header):
        normalized = re.sub(r"[^\w]+", "_", str(header or "").strip().casefold(), flags=re.UNICODE)
        return normalized.strip("_")
