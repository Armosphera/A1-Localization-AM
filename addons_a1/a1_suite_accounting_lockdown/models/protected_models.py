from odoo import api, models

from .mixins import block_accounting_operation


class AccountAccount(models.Model):
    _inherit = "account.account"

    @api.model_create_multi
    def create(self, vals_list):
        return block_accounting_operation(self, "create", attempt_size=len(vals_list))

    def write(self, vals):
        if not self:
            return super().write(vals)
        return block_accounting_operation(self, "write")

    def unlink(self):
        if not self:
            return super().unlink()
        return block_accounting_operation(self, "unlink")


class AccountJournal(models.Model):
    _inherit = "account.journal"

    @api.model_create_multi
    def create(self, vals_list):
        return block_accounting_operation(self, "create", attempt_size=len(vals_list))

    def write(self, vals):
        if not self:
            return super().write(vals)
        return block_accounting_operation(self, "write")

    def unlink(self):
        if not self:
            return super().unlink()
        return block_accounting_operation(self, "unlink")


class AccountMove(models.Model):
    _inherit = "account.move"

    @api.model_create_multi
    def create(self, vals_list):
        return block_accounting_operation(self, "create", attempt_size=len(vals_list))

    def write(self, vals):
        if not self:
            return super().write(vals)
        return block_accounting_operation(self, "write")

    def unlink(self):
        if not self:
            return super().unlink()
        return block_accounting_operation(self, "unlink")

    def action_register_payment(self):
        return block_accounting_operation(self, "payment")

    def action_force_register_payment(self):
        return block_accounting_operation(self, "payment")

    def action_reverse(self):
        return block_accounting_operation(self, "reverse")

    def action_post(self):
        return block_accounting_operation(self, "post")

    def action_validate_moves_with_confirmation(self):
        return block_accounting_operation(self, "post")

    def button_draft(self):
        return block_accounting_operation(self, "draft")

    def button_cancel(self):
        return block_accounting_operation(self, "cancel")

    def button_request_cancel(self):
        return block_accounting_operation(self, "cancel")

    def button_hash(self):
        return block_accounting_operation(self, "secure")

    def action_toggle_block_payment(self):
        return block_accounting_operation(self, "payment")

    def action_delete_duplicates(self):
        return block_accounting_operation(self, "unlink")


class AccountMoveLine(models.Model):
    _inherit = "account.move.line"

    @api.model_create_multi
    def create(self, vals_list):
        return block_accounting_operation(self, "create", attempt_size=len(vals_list))

    def write(self, vals):
        if not self:
            return super().write(vals)
        return block_accounting_operation(self, "write")

    def unlink(self):
        if not self:
            return super().unlink()
        return block_accounting_operation(self, "unlink")

    def action_payment_items_register_payment(self):
        return block_accounting_operation(self, "payment")

    def action_register_payment(self, ctx=None):
        return block_accounting_operation(self, "payment")

    def reconcile(self):
        return block_accounting_operation(self, "reconcile")

    def remove_move_reconcile(self):
        if not self:
            return super().remove_move_reconcile()
        return block_accounting_operation(self, "unreconcile")

    def action_unreconcile_match_entries(self):
        return block_accounting_operation(self, "unreconcile")

    def action_automatic_entry(self, default_action=None):
        return block_accounting_operation(self, "automatic_entry")


class AccountPayment(models.Model):
    _inherit = "account.payment"

    @api.model_create_multi
    def create(self, vals_list):
        return block_accounting_operation(self, "create", attempt_size=len(vals_list))

    def write(self, vals):
        if not self:
            return super().write(vals)
        return block_accounting_operation(self, "write")

    def unlink(self):
        if not self:
            return super().unlink()
        return block_accounting_operation(self, "unlink")

    def action_post(self):
        return block_accounting_operation(self, "post")

    def action_validate(self):
        return block_accounting_operation(self, "post")

    def action_reject(self):
        return block_accounting_operation(self, "cancel")

    def action_cancel(self):
        return block_accounting_operation(self, "cancel")

    def button_request_cancel(self):
        return block_accounting_operation(self, "cancel")

    def action_draft(self):
        return block_accounting_operation(self, "draft")


class AccountBankStatement(models.Model):
    _inherit = "account.bank.statement"

    @api.model_create_multi
    def create(self, vals_list):
        return block_accounting_operation(self, "create", attempt_size=len(vals_list))

    def write(self, vals):
        if not self:
            return super().write(vals)
        return block_accounting_operation(self, "write")

    def unlink(self):
        if not self:
            return super().unlink()
        return block_accounting_operation(self, "unlink")


class AccountBankStatementLine(models.Model):
    _inherit = "account.bank.statement.line"

    @api.model_create_multi
    def create(self, vals_list):
        return block_accounting_operation(self, "create", attempt_size=len(vals_list))

    def write(self, vals):
        if not self:
            return super().write(vals)
        return block_accounting_operation(self, "write")

    def unlink(self):
        if not self:
            return super().unlink()
        return block_accounting_operation(self, "unlink")

    def action_undo_reconciliation(self):
        return block_accounting_operation(self, "unreconcile")


class AccountFullReconcile(models.Model):
    _inherit = "account.full.reconcile"

    @api.model_create_multi
    def create(self, vals_list):
        return block_accounting_operation(self, "create", attempt_size=len(vals_list))

    def write(self, vals):
        if not self:
            return super().write(vals)
        return block_accounting_operation(self, "write")

    def unlink(self):
        if not self:
            return super().unlink()
        return block_accounting_operation(self, "unlink")


class AccountPartialReconcile(models.Model):
    _inherit = "account.partial.reconcile"

    @api.model_create_multi
    def create(self, vals_list):
        return block_accounting_operation(self, "create", attempt_size=len(vals_list))

    def write(self, vals):
        if not self:
            return super().write(vals)
        return block_accounting_operation(self, "write")

    def unlink(self):
        if not self:
            return super().unlink()
        return block_accounting_operation(self, "unlink")


class AccountReconcileModel(models.Model):
    _inherit = "account.reconcile.model"

    @api.model_create_multi
    def create(self, vals_list):
        return block_accounting_operation(self, "create", attempt_size=len(vals_list))

    def write(self, vals):
        if not self:
            return super().write(vals)
        return block_accounting_operation(self, "write")

    def unlink(self):
        if not self:
            return super().unlink()
        return block_accounting_operation(self, "unlink")


class AccountReconcileModelLine(models.Model):
    _inherit = "account.reconcile.model.line"

    @api.model_create_multi
    def create(self, vals_list):
        return block_accounting_operation(self, "create", attempt_size=len(vals_list))

    def write(self, vals):
        if not self:
            return super().write(vals)
        return block_accounting_operation(self, "write")

    def unlink(self):
        if not self:
            return super().unlink()
        return block_accounting_operation(self, "unlink")


class PaymentTransaction(models.Model):
    _inherit = "payment.transaction"

    @api.model_create_multi
    def create(self, vals_list):
        return block_accounting_operation(self, "create", attempt_size=len(vals_list))

    def write(self, vals):
        if not self:
            return super().write(vals)
        return block_accounting_operation(self, "write")

    def unlink(self):
        if not self:
            return super().unlink()
        return block_accounting_operation(self, "unlink")

    def action_capture(self):
        return block_accounting_operation(self, "payment")

    def action_void(self):
        return block_accounting_operation(self, "cancel")

    def action_refund(self, amount_to_refund=None):
        return block_accounting_operation(self, "payment")


class PaymentToken(models.Model):
    _inherit = "payment.token"

    @api.model_create_multi
    def create(self, vals_list):
        return block_accounting_operation(self, "create", attempt_size=len(vals_list))

    def write(self, vals):
        if not self:
            return super().write(vals)
        return block_accounting_operation(self, "write")

    def unlink(self):
        if not self:
            return super().unlink()
        return block_accounting_operation(self, "unlink")
