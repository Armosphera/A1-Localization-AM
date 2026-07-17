from odoo import api, fields, models
from odoo.exceptions import AccessError

from .constants import INSTALL_RECEIPT_CONTEXT


class A1StockLockdownReceipt(models.Model):
    _name = "a1.stock.lockdown.receipt"
    _description = "A1 Stock Lockdown Installation Receipt"
    _order = "installed_at desc, id desc"

    installed_at = fields.Datetime(
        string="Installed At", required=True, readonly=True, default=fields.Datetime.now
    )
    bootstrap_row_count = fields.Integer(
        string="Removed Bootstrap Rows", required=True, readonly=True
    )
    bootstrap_rows_sha256 = fields.Char(
        string="Bootstrap Rows SHA-256", required=True, readonly=True, size=64
    )
    source_module_version = fields.Char(
        string="Odoo Stock Accounting Version", required=True, readonly=True
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su or not self.env.context.get(INSTALL_RECEIPT_CONTEXT):
            raise AccessError(self.env._("Stock lockdown receipts are system-generated."))
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(self.env._("Stock lockdown receipts are immutable."))

    def unlink(self):
        raise AccessError(self.env._("Stock lockdown receipts are immutable."))
