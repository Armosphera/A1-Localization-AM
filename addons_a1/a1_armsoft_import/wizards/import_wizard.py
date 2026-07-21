import base64
import csv
import hashlib
import io
import json
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime
from zipfile import BadZipFile

from odoo import fields, models
from odoo.exceptions import UserError

_CANONICAL_ALIASES = {
    "source_row_no": ["source_row_no", "row_no", "row", "line", "line_no", "տող"],
    "journal_code": ["journal_code", "journal", "journalcode", "մատյան"],
    "document_no": ["document_no", "doc_no", "document", "document_number", "փաստաթուղթ"],
    "document_date": ["document_date", "doc_date", "date", "operation_date", "ամսաթիվ"],
    "account_debit": [
        "account_debit",
        "debit_account",
        "debet_account",
        "dt_account",
        "debit",
        "debitaccount",
        "դեբետ",
    ],
    "account_credit": ["account_credit", "credit_account", "kt_account", "credit", "creditaccount", "կրեդիտ"],
    "debit_amount": [
        "debit_amount",
        "amount_debit",
        "debit_value",
        "dt_amount",
        "debit_sum",
        "debitamount",
        "դեբետ_գումար",
    ],
    "credit_amount": [
        "credit_amount",
        "amount_credit",
        "credit_value",
        "kt_amount",
        "credit_sum",
        "creditamount",
        "կրեդիտ_գումար",
    ],
    "currency": ["currency", "currency_code", "ccy", "արժույթ"],
    "fx_rate": ["fx_rate", "rate", "exchange_rate", "փոխարժեք"],
    "partner_code": ["partner_code", "partner", "counterparty", "գործընկեր"],
    "partner_name": ["partner_name", "partner_title", "counterparty_name", "գործընկերոջ_անուն", "անվանում"],
    "partner_tin": ["partner_tin", "tin", "tax_id", "vat", "հվհհ"],
    "cost_center": ["cost_center", "costcenter", "ծախսակենտրոն"],
    "department": ["department", "dept", "բաժին"],
    "project": ["project", "project_code", "նախագիծ"],
    "memo": ["memo", "description", "comment", "note", "նկարագրություն"],
}
_ALIAS_TO_CANONICAL = {
    re.sub(r"[^0-9a-zա-ֆ]+", "_", alias.strip().lower()).strip("_"): canonical
    for canonical, aliases in _CANONICAL_ALIASES.items()
    for alias in aliases
}
_REQUIRED = {"account_debit", "account_credit", "debit_amount", "credit_amount"}


class A1ArmsoftImportWizard(models.TransientModel):
    _name = "a1.armsoft.import.wizard"
    _description = "A1 Daily Journal File Import Wizard"

    source_system = fields.Selection(
        [
            ("armsoft", "Armenian Software / Armsoft"),
            ("legacy_erp", "Legacy ERP/CRM"),
            ("manual_fixture", "Manual test fixture"),
        ],
        required=True,
        default="armsoft",
    )
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    accounting_date = fields.Date(required=True, default=fields.Date.context_today)
    period = fields.Char(required=True)
    input_format = fields.Selection(
        [
            ("auto", "Auto-detect"),
            ("csv", "CSV"),
            ("xml", "XML"),
            ("xlsx", "XLSX"),
        ],
        required=True,
        default="auto",
    )
    file_name = fields.Char(required=True)
    file_data = fields.Binary(required=True)
    strict_accounts = fields.Boolean(default=True)

    def action_stage_csv(self):
        # Backward-compatible button name from v0.3.
        return self.action_stage_file()

    def action_stage_file(self):
        self.ensure_one()
        raw = base64.b64decode(self.file_data or b"")
        file_hash = hashlib.sha256(raw).hexdigest()
        existing = self.env["a1.armsoft.import.batch"].search([("file_hash", "=", file_hash)], limit=1)
        if existing:
            raise UserError(self.env._("This file hash has already been staged/imported."))
        batch = self.env["a1.armsoft.import.batch"].create(
            {
                "source_system": self.source_system,
                "company_id": self.company_id.id,
                "file_name": self.file_name,
                "file_data": self.file_data,
                "file_hash": file_hash,
                "accounting_date": self.accounting_date,
                "period": self.period,
            }
        )
        try:
            rows = list(self._iter_rows(raw))
        except (BadZipFile, ET.ParseError, UnicodeDecodeError, UserError, ValueError) as exc:
            message = self.env._(
                "The source file could not be parsed as the selected journal format: %(error)s",
                error=type(exc).__name__,
            )
            batch._seal_evidence()
            batch._quarantine("source_parse_error", message)
            return self._batch_action(batch)
        if not rows:
            batch._seal_evidence()
            batch._quarantine("empty_source_file", self.env._("The file contains no journal lines."))
            return self._batch_action(batch)

        line_values = []
        issue_specs = []
        for index, row in enumerate(rows, start=1):
            normalized = self._canonical_row(row)
            missing = sorted(field for field in _REQUIRED if not normalized.get(field))
            for field_name in missing:
                issue_specs.append(
                    {
                        "line_index": index - 1,
                        "code": "missing_required_field",
                        "field_name": field_name,
                        "message": self.env._(
                            "Row %(row)s is missing required field %(field)s.",
                            row=index,
                            field=field_name,
                        ),
                    }
                )

            source_row_no = index
            try:
                source_row_no = int(normalized.get("source_row_no") or index)
            except (TypeError, ValueError):
                issue_specs.append(
                    {
                        "line_index": index - 1,
                        "code": "invalid_source_row",
                        "field_name": "source_row_no",
                        "message": self.env._("Row %(row)s has an invalid source-row identity.", row=index),
                    }
                )

            document_date = self.accounting_date
            try:
                document_date = self._parse_date(normalized.get("document_date")) or self.accounting_date
            except UserError:
                issue_specs.append(
                    {
                        "line_index": index - 1,
                        "code": "invalid_document_date",
                        "field_name": "document_date",
                        "message": self.env._("Row %(row)s has an invalid document date.", row=index),
                    }
                )

            amounts = {}
            for field_name, default in (
                ("debit_amount", "0"),
                ("credit_amount", "0"),
                ("fx_rate", "1"),
            ):
                try:
                    amounts[field_name] = self._parse_amount(normalized.get(field_name) or default)
                except (TypeError, ValueError):
                    amounts[field_name] = 1.0 if field_name == "fx_rate" else 0.0
                    issue_specs.append(
                        {
                            "line_index": index - 1,
                            "code": "invalid_amount",
                            "field_name": field_name,
                            "message": self.env._(
                                "Row %(row)s has an invalid numeric value in %(field)s.",
                                row=index,
                                field=field_name,
                            ),
                        }
                    )

            line_values.append(
                {
                    "source_row_no": source_row_no,
                    "journal_code": normalized.get("journal_code") or "",
                    "document_no": normalized.get("document_no") or "",
                    "document_date": document_date,
                    "account_debit": self._normalize_account(normalized.get("account_debit")),
                    "account_credit": self._normalize_account(normalized.get("account_credit")),
                    "debit_amount": amounts["debit_amount"],
                    "credit_amount": amounts["credit_amount"],
                    "fx_rate": amounts["fx_rate"],
                    "partner_code": normalized.get("partner_code") or "",
                    "partner_name": normalized.get("partner_name") or "",
                    "partner_tin": normalized.get("partner_tin") or "",
                    "cost_center": normalized.get("cost_center") or "",
                    "department": normalized.get("department") or "",
                    "project": normalized.get("project") or "",
                    "memo": normalized.get("memo") or "",
                    "raw_payload": json.dumps(row, ensure_ascii=False, sort_keys=True, default=str),
                }
            )
        lines = batch._stage_raw_lines(line_values)
        batch._seal_evidence()
        for issue in issue_specs:
            batch._record_issue(
                issue["code"],
                issue["message"],
                line=lines[issue["line_index"]],
                field_name=issue["field_name"],
            )
        if issue_specs:
            batch._transition_to_quarantine_notification(
                self.env._("The source file was retained but contains rows requiring correction at source.")
            )
        return self._batch_action(batch)

    @staticmethod
    def _batch_action(batch):
        return {
            "type": "ir.actions.act_window",
            "res_model": "a1.armsoft.import.batch",
            "res_id": batch.id,
            "view_mode": "form",
            "target": "current",
        }

    def _detect_format(self, raw):
        if self.input_format != "auto":
            return self.input_format
        name = (self.file_name or "").lower()
        if name.endswith(".xml"):
            return "xml"
        if name.endswith(".xlsx"):
            return "xlsx"
        if raw.lstrip().startswith(b"<"):
            return "xml"
        if raw.startswith(b"PK"):
            return "xlsx"
        return "csv"

    def _iter_rows(self, raw):
        fmt = self._detect_format(raw)
        if fmt == "csv":
            text = raw.decode("utf-8-sig")
            yield from csv.DictReader(io.StringIO(text))
            return
        if fmt == "xml":
            root = ET.fromstring(raw)
            for elem in root.iter():
                row = dict(elem.attrib)
                child_count = 0
                for child in list(elem):
                    if list(child):
                        continue
                    child_count += 1
                    tag = child.tag.split("}", 1)[-1] if "}" in child.tag else child.tag
                    row[tag] = child.text or ""
                if child_count and self._canonical_row(row):
                    yield row
            return
        if fmt == "xlsx":
            try:
                from openpyxl import load_workbook  # type: ignore
            except Exception as exc:
                raise UserError(
                    self.env._("XLSX import requires the optional Python dependency openpyxl on the Odoo server.")
                ) from exc
            workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
            sheet = workbook[workbook.sheetnames[0]]
            rows = sheet.iter_rows(values_only=True)
            try:
                headers = [str(value or "").strip() for value in next(rows)]
            except StopIteration:
                return
            for values in rows:
                if not values or not any(value not in (None, "") for value in values):
                    continue
                yield {
                    headers[index]: value
                    for index, value in enumerate(values)
                    if index < len(headers) and headers[index]
                }
            return
        raise UserError(self.env._("Unsupported import format: %(format)s", format=fmt))

    @staticmethod
    def _canonical_row(row):
        result = {}
        for key, value in row.items():
            normalized_key = re.sub(r"[^0-9a-zա-ֆ]+", "_", str(key or "").strip().lower()).strip("_")
            target = _ALIAS_TO_CANONICAL.get(normalized_key, normalized_key)
            if target in _CANONICAL_ALIASES:
                if isinstance(value, datetime):
                    result[target] = value.date().isoformat()
                elif isinstance(value, date):
                    result[target] = value.isoformat()
                else:
                    result[target] = "" if value is None else str(value).strip()
        return result

    @staticmethod
    def _normalize_account(value):
        return "".join((value or "").split())

    @staticmethod
    def _parse_amount(value):
        text = str(value or "0").replace(" ", "")
        if "," in text and "." not in text:
            text = text.replace(",", ".")
        elif "," in text and "." in text:
            text = text.replace(",", "")
        return float(text or 0)

    def _parse_date(self, value):
        value = (value or "").strip()
        if not value:
            return False
        for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
            try:
                return datetime.strptime(value, fmt).date().isoformat()
            except ValueError:
                continue
        raise UserError(self.env._("Invalid document date: %(date)s", date=value))
