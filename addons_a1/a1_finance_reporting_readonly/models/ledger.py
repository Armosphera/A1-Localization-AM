import hashlib
import json
from collections import Counter

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError


class A1FinanceLedgerLine(models.Model):
    _name = "a1.finance.ledger.line"
    _description = "A1 Read-Only Reporting Ledger Line"
    _order = "accounting_date desc, id desc"

    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    source_batch_id = fields.Many2one("a1.armsoft.import.batch", required=True, ondelete="restrict")
    source_line_id = fields.Many2one("a1.armsoft.import.line.raw", ondelete="restrict")
    accounting_date = fields.Date(required=True, index=True)
    entry_side = fields.Selection([("debit", "Debit"), ("credit", "Credit")], required=True, index=True)
    reporting_account_code = fields.Char(required=True, index=True)
    official_coa_account_id = fields.Many2one("a1.coa.account", ondelete="restrict")
    partner_code = fields.Char(index=True)
    # Descriptive identity of the party named by partner_code. Deliberately
    # NOT part of _hash_vals: the hash is the dedup key for an accounting
    # fact, and a corrected spelling must not let the same fact import twice.
    partner_name = fields.Char(index=True)
    partner_tin = fields.Char(index=True)
    department = fields.Char(index=True)
    project = fields.Char(index=True)
    amount_debit = fields.Monetary(currency_field="company_currency_id")
    amount_credit = fields.Monetary(currency_field="company_currency_id")
    company_currency_id = fields.Many2one(related="company_id.currency_id", store=True)
    memo = fields.Text()
    immutable_hash = fields.Char(index=True, readonly=True)
    reporting_enabled = fields.Boolean(
        default=True,
        readonly=True,
        copy=False,
        index=True,
        help="Cleared when the source batch is superseded by a corrected "
             "re-import. The line is retained as evidence but must be "
             "excluded from every report, aggregate, and balance. Consumers "
             "that query this model directly (without joining the batch "
             "status) must filter on this flag.",
    )

    _immutable_hash_unique = models.Constraint(
        "UNIQUE (immutable_hash)",
        "This immutable ledger side has already been imported.",
    )

    def _check_import_context(self):
        if not self.env.context.get("a1_importer"):
            raise AccessError(self.env._("Reporting ledger is read-only. Use approved import pipeline."))

    @api.model_create_multi
    def create(self, vals_list):
        self._check_import_context()
        for vals in vals_list:
            vals.setdefault("immutable_hash", self._hash_vals(vals))
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(self.env._(
            "Reporting ledger lines are immutable. Use reversal/reimport workflow, not edits."
        ))

    def unlink(self):
        raise AccessError(self.env._(
            "Reporting ledger lines are immutable. Use reversal/reimport workflow, not deletion."
        ))

    def _assert_complete_active_projection(self, batch):
        """Return the exact active projection for ``batch`` or fail closed."""
        batch.ensure_one()
        ledger = self.sudo().search([("source_batch_id", "=", batch.id)])
        expected = Counter()
        for line in batch.line_ids:
            accounting_date = line.document_date or batch.accounting_date
            if line.debit_amount:
                expected[(
                    line.id,
                    "debit",
                    accounting_date,
                    line.account_debit,
                    batch.company_currency_id.round(line.debit_amount),
                    0.0,
                )] += 1
            if line.credit_amount:
                expected[(
                    line.id,
                    "credit",
                    accounting_date,
                    line.account_credit,
                    0.0,
                    batch.company_currency_id.round(line.credit_amount),
                )] += 1
        actual = Counter(
            (
                line.source_line_id.id,
                line.entry_side,
                line.accounting_date,
                line.reporting_account_code,
                batch.company_currency_id.round(line.amount_debit),
                batch.company_currency_id.round(line.amount_credit),
            )
            for line in ledger
        )
        if not expected or actual != expected:
            raise UserError(self.env._(
                "The batch reporting projection is incomplete or does not match its immutable source lines."
            ))
        if any(not line.reporting_enabled for line in ledger):
            raise UserError(self.env._("The batch reporting projection has already been withdrawn."))
        return ledger

    def _withdraw_batch_for_supersession(self, batch):
        """Perform the sole permitted mutation on immutable ledger evidence."""
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(self.env._("Only an administrator may withdraw superseded reporting rows."))
        if batch.status != "imported":
            raise UserError(self.env._("Only an imported batch can be withdrawn from reporting."))
        ledger = self._assert_complete_active_projection(batch)
        return super(A1FinanceLedgerLine, ledger).write({"reporting_enabled": False})

    @staticmethod
    def _hash_vals(vals):
        keys = [
            "company_id", "source_batch_id", "source_line_id", "accounting_date", "entry_side",
            "reporting_account_code", "partner_code", "department", "project", "amount_debit", "amount_credit", "memo"
        ]
        basis = {key: vals.get(key, "") for key in keys}
        return hashlib.sha256(json.dumps(basis, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()
