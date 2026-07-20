import hashlib
import json

from odoo import api, fields, models
from odoo.exceptions import AccessError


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
        if not self.env.context.get("a1_admin_override"):
            raise AccessError(self.env._(
                "Reporting ledger lines are immutable. Use reversal/reimport workflow, not edits."
            ))
        return super().write(vals)

    def unlink(self):
        if not self.env.context.get("a1_admin_override"):
            raise AccessError(self.env._(
                "Reporting ledger lines are immutable. Use reversal/reimport workflow, not deletion."
            ))
        return super().unlink()

    @staticmethod
    def _hash_vals(vals):
        keys = [
            "company_id", "source_batch_id", "source_line_id", "accounting_date", "entry_side",
            "reporting_account_code", "partner_code", "department", "project", "amount_debit", "amount_credit", "memo"
        ]
        basis = {key: vals.get(key, "") for key in keys}
        return hashlib.sha256(json.dumps(basis, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()
