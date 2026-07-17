from odoo import models

from odoo.addons.a1_suite_accounting_lockdown.models.mixins import (
    block_accounting_operation,
)


class AccountMove(models.Model):
    _inherit = "account.move"

    def unlink(self):
        return block_accounting_operation(self, "unlink")
