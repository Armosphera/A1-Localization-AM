import base64
import hashlib

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools.float_utils import float_compare


class A1ArmsoftImportBatch(models.Model):
    _name = "a1.armsoft.import.batch"
    _description = "A1 Armsoft Daily Journal Import Batch"
    _inherit = ["mail.thread"]
    _order = "accounting_date desc, id desc"

    source_system = fields.Selection([
        ("armsoft", "Armenian Software / Armsoft"),
        ("legacy_erp", "Legacy ERP/CRM"),
        ("manual_fixture", "Manual test fixture"),
    ], required=True, default="armsoft", tracking=True)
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
    status = fields.Selection([
        ("draft", "Draft"),
        ("validated", "Validated"),
        ("imported", "Imported"),
        ("quarantined", "Quarantined"),
        ("reversed", "Reversed"),
        ("superseded", "Superseded"),
    ], default="draft", required=True, tracking=True)
    imported_by = fields.Many2one("res.users", readonly=True)
    line_ids = fields.One2many("a1.armsoft.import.line.raw", "batch_id")
    error_ids = fields.One2many("a1.armsoft.import.error", "batch_id")
    superseded_by_id = fields.Many2one(
        "a1.armsoft.import.batch", readonly=True, ondelete="restrict",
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

    def action_validate(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(self.env._("Cannot validate an empty import batch."))
        if float_compare(self.debit_total, self.credit_total, precision_digits=2) != 0:
            return self._quarantine(self.env._("Debit total does not equal credit total."))
        unmapped = self.line_ids.filtered(lambda line: not line.account_debit or not line.account_credit)
        if unmapped:
            return self._quarantine(self.env._("All lines must have debit and credit account codes before validation."))
        self.status = "validated"
        return self._notification(
            self.env._("Batch validated"),
            self.env._("The daily journal batch is ready for reporting-ledger import."),
            "success",
        )

    def _quarantine(self, message):
        self.ensure_one()
        self.status = "quarantined"
        if not self.error_ids.filtered(lambda error: error.severity == "blocking" and error.message == message):
            self.env["a1.armsoft.import.error"].create({
                "batch_id": self.id,
                "severity": "blocking",
                "message": message,
            })
        return self._notification(self.env._("Batch quarantined"), message, "danger", sticky=True)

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
                    Ledger.create({
                        **common,
                        "entry_side": "debit",
                        "reporting_account_code": line.account_debit,
                        "amount_debit": line.debit_amount,
                        "amount_credit": 0.0,
                    })
                if line.credit_amount:
                    Ledger.create({
                        **common,
                        "entry_side": "credit",
                        "reporting_account_code": line.account_credit,
                        "amount_debit": 0.0,
                        "amount_credit": line.credit_amount,
                    })
            batch.status = "imported"
            batch.imported_by = self.env.user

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

        Ledger = self.env["a1.finance.ledger.line"]
        Ledger._assert_complete_active_projection(replacement)
        Ledger._withdraw_batch_for_supersession(self)
        self.write({
            "status": "superseded",
            "superseded_by_id": replacement.id,
            "superseded_at": fields.Datetime.now(),
            "superseded_by_user_id": self.env.user.id,
            "supersession_reason": normalized_reason,
        })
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
    account_debit = fields.Char(required=True, index=True)
    account_credit = fields.Char(required=True, index=True)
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


class A1ArmsoftImportError(models.Model):
    _name = "a1.armsoft.import.error"
    _description = "A1 Armsoft Import Error"
    _order = "id desc"

    batch_id = fields.Many2one("a1.armsoft.import.batch", required=True, ondelete="cascade")
    line_id = fields.Many2one("a1.armsoft.import.line.raw", ondelete="cascade")
    severity = fields.Selection([
        ("info", "Info"),
        ("warning", "Warning"),
        ("blocking", "Blocking"),
    ], default="blocking", required=True)
    message = fields.Text(required=True)


class A1ArmsoftImportMapping(models.Model):
    _name = "a1.armsoft.import.mapping"
    _description = "A1 Armsoft Import Mapping"

    source_field = fields.Char(required=True)
    target_field = fields.Char(required=True)
    active = fields.Boolean(default=True)
    notes = fields.Text()
