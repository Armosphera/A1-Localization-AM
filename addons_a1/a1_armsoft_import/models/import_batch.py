import base64
import hashlib
import json
from collections import Counter

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools.float_utils import float_compare

_EVIDENCE_INTERNAL_CONTEXT = "a1_armsoft_evidence_internal_token"
_EVIDENCE_INTERNAL_TOKEN = object()


def _evidence_internal(env):
    return env.context.get(_EVIDENCE_INTERNAL_CONTEXT) is _EVIDENCE_INTERNAL_TOKEN


def _evidence_context(recordset):
    return recordset.with_context(**{_EVIDENCE_INTERNAL_CONTEXT: _EVIDENCE_INTERNAL_TOKEN})


class A1ArmsoftImportBatch(models.Model):
    _name = "a1.armsoft.import.batch"
    _description = "A1 Armsoft Daily Journal Import Batch"
    _inherit = ["mail.thread"]
    _order = "accounting_date desc, id desc"

    source_system = fields.Selection(
        [
            ("armsoft", "Armenian Software / Armsoft"),
            ("legacy_erp", "Legacy ERP/CRM"),
            ("manual_fixture", "Manual test fixture"),
        ],
        required=True,
        default="armsoft",
        tracking=True,
    )
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    file_name = fields.Char(required=True)
    file_data = fields.Binary(string="Source file", attachment=True)
    file_hash = fields.Char(index=True, readonly=True)
    import_date = fields.Datetime(default=fields.Datetime.now, readonly=True)
    accounting_date = fields.Date(required=True, tracking=True)
    period = fields.Char(required=True, index=True)
    line_count = fields.Integer(compute="_compute_totals", store=True)
    debit_total = fields.Monetary(compute="_compute_totals", store=True, currency_field="company_currency_id")
    credit_total = fields.Monetary(compute="_compute_totals", store=True, currency_field="company_currency_id")
    company_currency_id = fields.Many2one(related="company_id.currency_id", store=True)
    status = fields.Selection(
        [
            ("draft", "Draft"),
            ("validated", "Validated"),
            ("imported", "Imported"),
            ("quarantined", "Quarantined"),
            ("reversed", "Reversed"),
            ("superseded", "Superseded"),
        ],
        default="draft",
        required=True,
        tracking=True,
    )
    imported_by = fields.Many2one("res.users", readonly=True)
    line_ids = fields.One2many("a1.armsoft.import.line.raw", "batch_id")
    error_ids = fields.One2many("a1.armsoft.import.error", "batch_id")
    superseded_by_id = fields.Many2one(
        "a1.armsoft.import.batch",
        readonly=True,
        ondelete="restrict",
        help="The corrected re-import that replaced this batch's reporting lines.",
    )
    superseded_at = fields.Datetime(readonly=True)
    superseded_by_user_id = fields.Many2one(
        "res.users",
        readonly=True,
        help="Administrator who approved the corrected re-import supersession.",
    )
    supersession_reason = fields.Text(
        readonly=True,
        help="Required audit reason for replacing this batch in reporting.",
    )
    evidence_hash = fields.Char(
        readonly=True,
        copy=False,
        index=True,
        help="SHA-256 seal over the source identity and complete normalized raw-row set.",
    )
    evidence_sealed_at = fields.Datetime(readonly=True, copy=False)
    evidence_legacy_gap = fields.Boolean(
        readonly=True,
        copy=False,
        help="Upgrade-only marker for historical batches that did not retain their source attachment.",
    )

    _file_hash_unique = models.Constraint(
        "UNIQUE (file_hash)",
        "This file has already been imported or staged.",
    )

    @api.depends("line_ids.debit_amount", "line_ids.credit_amount")
    def _compute_totals(self):
        for batch in self:
            batch.line_count = len(batch.line_ids)
            batch.debit_total = sum(batch.line_ids.mapped("debit_amount"))
            batch.credit_total = sum(batch.line_ids.mapped("credit_amount"))

    @api.onchange("file_data")
    def _onchange_file_data_hash(self):
        for batch in self:
            if batch.file_data:
                raw = base64.b64decode(batch.file_data)
                batch.file_hash = hashlib.sha256(raw).hexdigest()

    @api.model_create_multi
    def create(self, vals_list):
        controlled = {
            "status",
            "imported_by",
            "superseded_by_id",
            "superseded_at",
            "superseded_by_user_id",
            "supersession_reason",
            "evidence_hash",
            "evidence_sealed_at",
            "evidence_legacy_gap",
        }
        for vals in vals_list:
            supplied = controlled.intersection(vals)
            if supplied - {"status"} or vals.get("status", "draft") != "draft":
                raise AccessError(self.env._("Import batch lifecycle fields are controlled by the evidence pipeline."))
            file_data = vals.get("file_data")
            source_system = vals.get("source_system", "armsoft")
            if file_data:
                try:
                    raw = base64.b64decode(file_data, validate=True)
                except (TypeError, ValueError) as exc:
                    raise UserError(self.env._("The source attachment is not valid base64 data.")) from exc
                if not raw:
                    raise UserError(self.env._("The source attachment is empty."))
                actual_hash = hashlib.sha256(raw).hexdigest()
                if vals.get("file_hash") and vals["file_hash"] != actual_hash:
                    raise UserError(self.env._("The supplied source-file hash does not match the attachment."))
                vals["file_hash"] = actual_hash
            elif source_system != "manual_fixture":
                raise UserError(self.env._("A source attachment is required for non-fixture import batches."))
            elif not vals.get("file_hash"):
                raise UserError(self.env._("Manual fixture batches require an explicit test-only source hash."))
        return super().create(vals_list)

    def write(self, vals):
        protected = {
            "source_system",
            "company_id",
            "file_name",
            "file_data",
            "file_hash",
            "import_date",
            "accounting_date",
            "period",
            "status",
            "imported_by",
            "line_ids",
            "error_ids",
            "superseded_by_id",
            "superseded_at",
            "superseded_by_user_id",
            "supersession_reason",
            "evidence_hash",
            "evidence_sealed_at",
            "evidence_legacy_gap",
        }
        if protected.intersection(vals):
            raise AccessError(self.env._("Staged Armsoft batch evidence and lifecycle fields are immutable."))
        return super().write(vals)

    def unlink(self):
        raise AccessError(self.env._("Armsoft import batch evidence cannot be deleted."))

    def copy(self, default=None):
        raise AccessError(self.env._("Armsoft import batch evidence cannot be duplicated."))

    def _lock_evidence(self):
        self.ensure_one()
        self.env.cr.execute(
            "SELECT id FROM a1_armsoft_import_batch WHERE id = %s FOR UPDATE",
            [self.id],
        )
        self.invalidate_recordset(["status", "evidence_hash", "evidence_sealed_at"])

    def _stage_raw_lines(self, vals_list):
        """Append raw rows during controlled draft assembly only."""
        self.ensure_one()
        self._lock_evidence()
        if self.status != "draft" or self.evidence_hash:
            raise AccessError(self.env._("Raw rows may be staged only before the batch evidence is sealed."))
        prepared = []
        for vals in vals_list:
            values = dict(vals)
            if values.get("batch_id") not in (None, self.id):
                raise AccessError(self.env._("A staged raw row cannot be redirected to another batch."))
            values["batch_id"] = self.id
            prepared.append(values)
        return _evidence_context(self.env["a1.armsoft.import.line.raw"]).create(prepared)

    def _evidence_payload(self):
        self.ensure_one()
        rows = []
        for line in self.line_ids:
            rows.append(
                {
                    "source_row_no": line.source_row_no,
                    "journal_code": line.journal_code or "",
                    "document_no": line.document_no or "",
                    "document_date": fields.Date.to_string(line.document_date) if line.document_date else "",
                    "account_debit": line.account_debit or "",
                    "account_credit": line.account_credit or "",
                    "debit_amount": line.debit_amount,
                    "credit_amount": line.credit_amount,
                    "currency": line.currency_id.name or "",
                    "fx_rate": line.fx_rate,
                    "partner_code": line.partner_code or "",
                    "partner_name": line.partner_name or "",
                    "partner_tin": line.partner_tin or "",
                    "cost_center": line.cost_center or "",
                    "department": line.department or "",
                    "project": line.project or "",
                    "memo": line.memo or "",
                    "raw_payload": line.raw_payload or "",
                }
            )
        rows.sort(key=lambda row: json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")))
        return {
            "source_system": self.source_system,
            "company_id": self.company_id.id,
            "file_name": self.file_name,
            "file_hash": self.file_hash or "",
            "accounting_date": fields.Date.to_string(self.accounting_date),
            "period": self.period,
            "rows": rows,
        }

    def _current_evidence_hash(self, *, allow_missing_attachment=False):
        self.ensure_one()
        if self.file_data:
            try:
                raw = base64.b64decode(self.file_data, validate=True)
            except (TypeError, ValueError) as exc:
                raise UserError(self.env._("The stored source attachment is not valid base64 data.")) from exc
            if hashlib.sha256(raw).hexdigest() != self.file_hash:
                raise UserError(self.env._("The stored source attachment no longer matches its immutable hash."))
        elif self.source_system != "manual_fixture" and not allow_missing_attachment:
            raise UserError(self.env._("The immutable source attachment is missing."))
        payload = json.dumps(
            self._evidence_payload(),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    def _seal_evidence(self, *, migration=False):
        self.ensure_one()
        self._lock_evidence()
        if self.evidence_hash:
            self._assert_evidence_integrity()
            return self.evidence_hash
        if self.status != "draft" and not migration:
            raise AccessError(self.env._("Only draft evidence can be sealed by the import pipeline."))
        legacy_gap = bool(self.source_system != "manual_fixture" and not self.file_data)
        evidence_hash = self._current_evidence_hash(
            allow_missing_attachment=migration and legacy_gap,
        )
        super().write(
            {
                "evidence_hash": evidence_hash,
                "evidence_sealed_at": fields.Datetime.now(),
                "evidence_legacy_gap": legacy_gap,
            }
        )
        return evidence_hash

    def _assert_evidence_integrity(self):
        self.ensure_one()
        if not self.evidence_hash:
            raise UserError(self.env._("The batch evidence has not been sealed."))
        if self.evidence_legacy_gap:
            raise UserError(
                self.env._(
                    "This upgraded legacy batch is missing its original source attachment and cannot be promoted."
                )
            )
        if self._current_evidence_hash() != self.evidence_hash:
            raise UserError(self.env._("The sealed batch evidence no longer matches its source rows."))
        return True

    def _transition(self, target, values=None):
        self.ensure_one()
        allowed = {
            "draft": {"validated", "quarantined"},
            "validated": {"imported"},
            "imported": {"superseded"},
        }
        if target not in allowed.get(self.status, set()):
            raise UserError(
                self.env._(
                    "The import batch cannot move from %(source)s to %(target)s.",
                    source=self.status,
                    target=target,
                )
            )
        self._assert_evidence_integrity()
        transition_fields = {
            "validated": set(),
            "quarantined": set(),
            "imported": {"imported_by"},
            "superseded": {
                "superseded_by_id",
                "superseded_at",
                "superseded_by_user_id",
                "supersession_reason",
            },
        }
        values = dict(values or {})
        unexpected = set(values) - transition_fields[target]
        if unexpected:
            raise AccessError(self.env._("Unexpected fields were supplied to the controlled batch transition."))
        values["status"] = target
        return super().write(values)

    def _record_issue(self, code, message, *, line=None, field_name=""):
        self.ensure_one()
        line = line or self.env["a1.armsoft.import.line.raw"]
        if line:
            line.ensure_one()
            if line.batch_id != self:
                raise AccessError(self.env._("An import issue cannot reference a row from another batch."))
        normalized_code = (code or "").strip().lower()
        if not normalized_code:
            raise UserError(self.env._("An import issue code is required."))
        row_number = line.source_row_no if line else 0
        fingerprint = hashlib.sha256(
            "\x1f".join(
                [
                    self.file_hash or "",
                    normalized_code,
                    str(row_number),
                    field_name or "",
                ]
            ).encode("utf-8")
        ).hexdigest()
        existing = self.error_ids.filtered(lambda error: error.fingerprint == fingerprint)
        if existing:
            return existing[:1]
        return _evidence_context(self.env["a1.armsoft.import.error"]).create(
            {
                "batch_id": self.id,
                "line_id": line.id or False,
                "severity": "blocking",
                "code": normalized_code,
                "field_name": field_name or "",
                "message": message,
                "fingerprint": fingerprint,
            }
        )

    def action_validate(self):
        self.ensure_one()
        if self.status != "draft":
            raise UserError(self.env._("Only a draft import batch can be validated."))
        if not self.line_ids:
            self._seal_evidence()
            return self._quarantine("empty_batch", self.env._("Cannot validate an empty import batch."))
        self._seal_evidence()
        if float_compare(self.debit_total, self.credit_total, precision_digits=2) != 0:
            return self._quarantine("debit_credit_mismatch", self.env._("Debit total does not equal credit total."))
        invalid = False
        duplicate_rows = Counter(self.line_ids.mapped("source_row_no"))
        for line in self.line_ids:
            if duplicate_rows[line.source_row_no] > 1:
                self._record_issue(
                    "duplicate_source_row",
                    self.env._("Source row %(row)s is duplicated.", row=line.source_row_no),
                    line=line,
                    field_name="source_row_no",
                )
                invalid = True
            for field_name in ("account_debit", "account_credit"):
                if not line[field_name]:
                    self._record_issue(
                        "missing_required_field",
                        self.env._(
                            "Row %(row)s is missing required field %(field)s.",
                            row=line.source_row_no,
                            field=field_name,
                        ),
                        line=line,
                        field_name=field_name,
                    )
                    invalid = True
        if invalid:
            return self._transition_to_quarantine_notification(
                self.env._("All rows need unique identities and required account codes before validation.")
            )
        self._transition("validated")
        return self._notification(
            self.env._("Batch validated"),
            self.env._("The daily journal batch is ready for reporting-ledger import."),
            "success",
        )

    def _transition_to_quarantine_notification(self, message):
        self.ensure_one()
        if self.status == "draft":
            self._transition("quarantined")
        return self._notification(self.env._("Batch quarantined"), message, "danger", sticky=True)

    def _quarantine(self, code, message, *, line=None, field_name=""):
        self.ensure_one()
        if not self.evidence_hash:
            self._seal_evidence()
        self._record_issue(code, message, line=line, field_name=field_name)
        return self._transition_to_quarantine_notification(message)

    @staticmethod
    def _notification(title, message, notification_type, sticky=False):
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": title,
                "message": message,
                "type": notification_type,
                "sticky": sticky,
            },
        }

    def action_import_to_reporting_ledger(self):
        Ledger = self.env["a1.finance.ledger.line"].with_context(a1_importer=True)
        for batch in self:
            if batch.status != "validated":
                raise UserError(self.env._("Only validated batches can be imported into reporting ledger."))
            batch._assert_evidence_integrity()
            for line in batch.line_ids:
                common = {
                    "company_id": batch.company_id.id,
                    "source_batch_id": batch.id,
                    "source_line_id": line.id,
                    "accounting_date": line.document_date or batch.accounting_date,
                    "partner_code": line.partner_code,
                    "partner_name": line.partner_name,
                    "partner_tin": line.partner_tin,
                    "department": line.department,
                    "project": line.project,
                    "memo": line.memo,
                }
                if line.debit_amount:
                    Ledger.create(
                        {
                            **common,
                            "entry_side": "debit",
                            "reporting_account_code": line.account_debit,
                            "amount_debit": line.debit_amount,
                            "amount_credit": 0.0,
                        }
                    )
                if line.credit_amount:
                    Ledger.create(
                        {
                            **common,
                            "entry_side": "credit",
                            "reporting_account_code": line.account_credit,
                            "amount_debit": 0.0,
                            "amount_credit": line.credit_amount,
                        }
                    )
            batch._transition("imported", {"imported_by": self.env.user.id})

    def action_supersede(self, replacement, reason):
        """Retire this batch's reporting lines in favour of a corrected re-import.

        Armsoft reissues corrected exports; an imported batch sometimes has to
        stop being the reporting truth. Nothing is deleted — the batch, its raw
        lines, and its ledger lines all remain as evidence. The batch moves to
        the terminal ``superseded`` status, so it stops matching the
        ``source_batch_id.status == "imported"`` filter reporting consumers use,
        and its ledger lines are also withdrawn via ``reporting_enabled`` as a
        direct line-level signal for consumers that query the ledger without
        joining the batch. ("reversed" is deliberately NOT reused: a reversal
        means a counter-entry was posted, which is a different event.)

        Not a view button (it takes the replacement batch as an argument);
        called from the approved import pipeline, Odoo shell, or server actions.
        """
        self.ensure_one()
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(self.env._("Only an administrator may supersede import batches."))
        if not replacement:
            raise UserError(self.env._("A superseding batch is required."))
        replacement.ensure_one()
        normalized_reason = " ".join((reason or "").split())
        if len(normalized_reason) < 10:
            raise UserError(self.env._("A meaningful supersession reason of at least 10 characters is required."))
        if len(normalized_reason) > 1000:
            raise UserError(self.env._("The supersession reason must not exceed 1000 characters."))
        if self.status != "imported" or replacement.status != "imported":
            raise UserError(self.env._("Both the original and superseding batches must be imported."))
        if replacement.id == self.id:
            raise UserError(self.env._("A batch cannot supersede itself."))
        if replacement.company_id != self.company_id:
            raise UserError(self.env._("The superseding batch belongs to another company."))
        if replacement.source_system != self.source_system:
            raise UserError(self.env._("The superseding batch has a different source system."))
        if replacement.period != self.period or replacement.accounting_date != self.accounting_date:
            raise UserError(self.env._("The superseding batch must cover the same accounting date and period."))
        if not self.file_hash or not replacement.file_hash or replacement.file_hash == self.file_hash:
            raise UserError(self.env._("The superseding batch must have a distinct source-file hash."))

        self._assert_evidence_integrity()
        replacement._assert_evidence_integrity()
        Ledger = self.env["a1.finance.ledger.line"]
        Ledger._assert_complete_active_projection(replacement)
        Ledger._withdraw_batch_for_supersession(self)
        self._transition(
            "superseded",
            {
                "superseded_by_id": replacement.id,
                "superseded_at": fields.Datetime.now(),
                "superseded_by_user_id": self.env.user.id,
                "supersession_reason": normalized_reason,
            },
        )
        return True


class A1ArmsoftImportLineRaw(models.Model):
    _name = "a1.armsoft.import.line.raw"
    _description = "A1 Armsoft Raw Import Line"
    _order = "batch_id, source_row_no"

    batch_id = fields.Many2one("a1.armsoft.import.batch", required=True, ondelete="cascade")
    source_row_no = fields.Integer(required=True)
    journal_code = fields.Char()
    document_no = fields.Char(index=True)
    document_date = fields.Date(index=True)
    account_debit = fields.Char(index=True)
    account_credit = fields.Char(index=True)
    debit_amount = fields.Monetary(currency_field="currency_id")
    credit_amount = fields.Monetary(currency_field="currency_id")
    currency_id = fields.Many2one("res.currency", default=lambda self: self.env.company.currency_id)
    fx_rate = fields.Float(default=1.0)
    partner_code = fields.Char(index=True)
    # Armsoft identifies a counterparty by code; the name and TIN travel with
    # it so the reporting ledger can be queried the way people actually ask.
    partner_name = fields.Char(index=True)
    partner_tin = fields.Char(index=True)
    cost_center = fields.Char(index=True)
    department = fields.Char(index=True)
    project = fields.Char(index=True)
    memo = fields.Text()
    raw_payload = fields.Text()

    @api.model_create_multi
    def create(self, vals_list):
        if not _evidence_internal(self.env):
            raise AccessError(self.env._("Raw Armsoft rows can be created only by the controlled staging pipeline."))
        for vals in vals_list:
            batch = self.env["a1.armsoft.import.batch"].browse(vals.get("batch_id")).exists()
            if not batch or batch.status != "draft" or batch.evidence_hash:
                raise AccessError(self.env._("Raw Armsoft rows can be attached only to unsealed draft batches."))
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(self.env._("Raw Armsoft source rows are immutable."))

    def unlink(self):
        raise AccessError(self.env._("Raw Armsoft source rows cannot be deleted."))

    def copy(self, default=None):
        raise AccessError(self.env._("Raw Armsoft source rows cannot be duplicated."))


class A1ArmsoftImportError(models.Model):
    _name = "a1.armsoft.import.error"
    _description = "A1 Armsoft Import Error"
    _order = "id desc"

    batch_id = fields.Many2one("a1.armsoft.import.batch", required=True, ondelete="cascade")
    line_id = fields.Many2one("a1.armsoft.import.line.raw", ondelete="cascade")
    severity = fields.Selection(
        [
            ("info", "Info"),
            ("warning", "Warning"),
            ("blocking", "Blocking"),
        ],
        default="blocking",
        required=True,
    )
    code = fields.Char(readonly=True, index=True)
    field_name = fields.Char(readonly=True)
    message = fields.Text(required=True)
    fingerprint = fields.Char(readonly=True, index=True)

    _fingerprint_unique = models.Constraint(
        "UNIQUE (fingerprint)",
        "This deterministic import issue is already recorded.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not _evidence_internal(self.env):
            raise AccessError(self.env._("Import issues can be created only by deterministic validation."))
        for vals in vals_list:
            if not vals.get("code") or not vals.get("fingerprint"):
                raise AccessError(self.env._("Import issues require a stable code and fingerprint."))
            batch = self.env["a1.armsoft.import.batch"].browse(vals.get("batch_id")).exists()
            line = self.env["a1.armsoft.import.line.raw"].browse(vals.get("line_id")).exists()
            if not batch or (line and line.batch_id != batch):
                raise AccessError(self.env._("Import issue identity does not match its evidence batch."))
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(self.env._("Armsoft import issues are immutable."))

    def unlink(self):
        raise AccessError(self.env._("Armsoft import issues cannot be deleted."))

    def copy(self, default=None):
        raise AccessError(self.env._("Armsoft import issues cannot be duplicated."))

    def _bind_legacy_identity(self):
        """Bind pre-1.4 issues during the versioned upgrade only."""
        for error in self:
            if error.code and error.fingerprint:
                continue
            code = error.code or "legacy_issue"
            fingerprint = hashlib.sha256(
                "\x1f".join(
                    [
                        error.batch_id.file_hash or "",
                        code,
                        str(error.line_id.source_row_no if error.line_id else 0),
                        error.field_name or "",
                        hashlib.sha256((error.message or "").encode("utf-8")).hexdigest(),
                    ]
                ).encode("utf-8")
            ).hexdigest()
            super(A1ArmsoftImportError, error).write(
                {
                    "code": code,
                    "fingerprint": fingerprint,
                }
            )


class A1ArmsoftImportMapping(models.Model):
    _name = "a1.armsoft.import.mapping"
    _description = "A1 Armsoft Import Mapping"

    source_field = fields.Char(required=True)
    target_field = fields.Char(required=True)
    active = fields.Boolean(default=True)
    notes = fields.Text()


class IrAttachment(models.Model):
    _inherit = "ir.attachment"

    @staticmethod
    def _a1_armsoft_target(values, attachment=None):
        model = values.get("res_model", attachment.res_model if attachment else False)
        record_id = values.get("res_id", attachment.res_id if attachment else False)
        field_name = values.get("res_field", attachment.res_field if attachment else False)
        if model == "a1.armsoft.import.batch" and field_name == "file_data":
            return record_id
        return False

    def _a1_armsoft_source_attachments(self):
        return self.filtered(
            lambda attachment: attachment.res_model == "a1.armsoft.import.batch" and attachment.res_field == "file_data"
        )

    def _assert_a1_armsoft_target_available(self, batch_id):
        batch = self.env["a1.armsoft.import.batch"].browse(batch_id).exists()
        if not batch:
            return
        batch._lock_evidence()
        existing = self.sudo().search_count(
            [
                ("res_model", "=", batch._name),
                ("res_id", "=", batch.id),
                ("res_field", "=", "file_data"),
                ("id", "not in", self.ids),
            ],
            limit=1,
        )
        if batch.evidence_hash or existing:
            raise AccessError(self.env._("Sealed Armsoft source attachments are immutable."))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            batch_id = self._a1_armsoft_target(vals)
            if batch_id:
                self._assert_a1_armsoft_target_available(batch_id)
        return super().create(vals_list)

    def write(self, vals):
        if self._a1_armsoft_source_attachments():
            raise AccessError(self.env._("Armsoft source attachments are immutable."))
        for attachment in self:
            batch_id = self._a1_armsoft_target(vals, attachment)
            if batch_id:
                attachment._assert_a1_armsoft_target_available(batch_id)
        return super().write(vals)

    def unlink(self):
        if self._a1_armsoft_source_attachments():
            raise AccessError(self.env._("Armsoft source attachments cannot be deleted."))
        return super().unlink()
