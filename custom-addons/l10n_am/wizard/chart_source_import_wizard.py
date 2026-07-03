import base64
import csv
import hashlib
import io
import re

from odoo import _, fields, models
from odoo.exceptions import UserError

from odoo.addons.l10n_am.models.chart_source import _as_bool


class ArmeniaChartSourceImportWizard(models.TransientModel):
    _name = "l10n_am.chart.source.import.wizard"
    _description = "Armenia Chart Source Import Wizard"

    name = fields.Char(required=True, default="Armenia chart candidate")
    source_kind = fields.Selection(
        [
            ("unknown", "Unknown"),
            ("accountant_approved", "Accountant approved"),
            ("development_draft", "Development draft"),
        ],
        required=True,
        default="unknown",
    )
    approval_reference = fields.Char()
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

    def action_import_chart_source(self):
        self.ensure_one()
        content = base64.b64decode(self.source_file)
        text = self._decode_content(content)
        rows = self._parse_rows(text)
        if not rows:
            raise UserError(_("The uploaded chart source did not contain any rows."))

        line_values = []
        for sequence, row in enumerate(rows, start=1):
            line_values.append((0, 0, self._row_to_line_values(row, sequence)))

        source = self.env["l10n_am.chart.source"].create({
            "name": self.name,
            "source_kind": self.source_kind,
            "approval_reference": self.approval_reference,
            "source_file_name": self.source_file_name,
            "source_checksum": hashlib.sha256(content).hexdigest(),
            "line_ids": line_values,
        })
        source.action_validate()
        return {
            "type": "ir.actions.act_window",
            "name": _("Armenia Chart Source"),
            "res_model": "l10n_am.chart.source",
            "res_id": source.id,
            "view_mode": "form",
            "target": "current",
        }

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
            raise UserError(_("The uploaded chart source must include a header row."))
        return [row for row in reader if any((value or "").strip() for value in row.values())]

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
        code = self._get_value(row, "code", "account_code", "account", "account no", "account number")
        template_xml_id = self._get_value(row, "id", "xml_id", "template_xml_id") or f"am_account_{code}"
        account_type = self._get_value(row, "account_type", "type", "odoo_type")

        if not code:
            raise UserError(_("Row %(row)s is missing an account code.", row=sequence))
        if not self._get_value(row, "name", "account_name"):
            raise UserError(_("Row %(row)s is missing an account name.", row=sequence))
        if not account_type:
            raise UserError(_("Row %(row)s is missing an account type.", row=sequence))

        return {
            "sequence": sequence,
            "template_xml_id": template_xml_id,
            "code": str(code).strip(),
            "name": self._get_value(row, "name", "account_name"),
            "name_hy": self._get_value(row, "name_hy", "name@hy", "name@hy_am", "armenian_name"),
            "account_type": account_type,
            "reconcile": _as_bool(self._get_value(row, "reconcile")),
            "non_trade": _as_bool(self._get_value(row, "non_trade")),
            "tag_ids_text": self._get_value(row, "tag_ids", "tags"),
            "tax_ids_text": self._get_value(row, "tax_ids", "taxes"),
            "raw_payload": row,
        }

    def _get_value(self, row, *names):
        normalized = {self._normalize_header(key): value for key, value in row.items()}
        for name in names:
            value = normalized.get(self._normalize_header(name))
            if value is not None and str(value).strip():
                return str(value).strip()
        return False

    def _normalize_header(self, header):
        normalized = re.sub(r"[^\w@]+", "_", str(header or "").strip().casefold(), flags=re.UNICODE)
        return normalized.strip("_")
