from odoo import models

from ..models.mixins import block_accounting_operation


class AccountPaymentRegister(models.TransientModel):
    _inherit = "account.payment.register"

    def action_create_payments(self):
        return block_accounting_operation(self, "payment")


class AccountMoveReversal(models.TransientModel):
    _inherit = "account.move.reversal"

    def reverse_moves(self, is_modify=False):
        return block_accounting_operation(self, "reverse")

    def refund_moves(self):
        return block_accounting_operation(self, "reverse")

    def modify_moves(self):
        return block_accounting_operation(self, "reverse")


class AccountAutomaticEntryWizard(models.TransientModel):
    _inherit = "account.automatic.entry.wizard"

    def do_action(self):
        return block_accounting_operation(self, "automatic_entry")


class ValidateAccountMove(models.TransientModel):
    _inherit = "validate.account.move"

    def validate_move(self):
        return block_accounting_operation(self, "post")


class AccountResequenceWizard(models.TransientModel):
    _inherit = "account.resequence.wizard"

    def resequence(self):
        return block_accounting_operation(self, "resequence")


class AccountSecureEntriesWizard(models.TransientModel):
    _inherit = "account.secure.entries.wizard"

    def action_secure_entries(self):
        return block_accounting_operation(self, "secure")


class PaymentRefundWizard(models.TransientModel):
    _inherit = "payment.refund.wizard"

    def action_refund(self):
        return block_accounting_operation(self, "payment")
