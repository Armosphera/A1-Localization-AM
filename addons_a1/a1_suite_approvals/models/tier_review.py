from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain


class TierReview(models.Model):
    _inherit = "tier.review"

    a1_step_name = fields.Char(readonly=True)
    a1_snapshot_principal_ids = fields.Many2many(
        "res.users",
        "a1_approval_review_principal_rel",
        "review_id",
        "user_id",
        readonly=True,
        string="Snapshot principals",
    )
    a1_exclusive = fields.Boolean(readonly=True)
    a1_final_owner = fields.Boolean(readonly=True)
    a1_allow_delegation = fields.Boolean(readonly=True)
    a1_policy_hash = fields.Char(readonly=True)
    a1_acted_for_user_id = fields.Many2one("res.users", readonly=True)
    a1_delegation_id = fields.Many2one("a1.approval.delegation", readonly=True)
    a1_visibility_user_ids = fields.Many2many(
        "res.users",
        "a1_approval_review_visibility_rel",
        "review_id",
        "user_id",
        readonly=True,
        string="Allowed viewers",
    )

    def _get_reviewer_fields(self):
        return super()._get_reviewer_fields() + ["a1_snapshot_principal_ids"]

    def _get_reviewers(self):
        self.ensure_one()
        if self.model == "a1.approval.request" and self.a1_snapshot_principal_ids:
            return self.a1_snapshot_principal_ids
        return super()._get_reviewers()

    def _a1_actor_binding(self, user, *, strict=True):
        self.ensure_one()
        if self.model != "a1.approval.request":
            return user, self.env["a1.approval.delegation"]
        if user in self.a1_snapshot_principal_ids:
            return user, self.env["a1.approval.delegation"]
        if not self.a1_allow_delegation:
            if strict:
                raise AccessError(self.env._("You are not assigned to this approval step."))
            return self.env["res.users"], self.env["a1.approval.delegation"]

        today = fields.Date.context_today(self)
        delegations = self.env["a1.approval.delegation"].sudo().search(
            Domain("company_id", "=", self.company_id.id)
            & Domain("principal_id", "in", self.a1_snapshot_principal_ids.ids)
            & Domain("delegate_id", "=", user.id)
            & Domain("active", "=", True)
            & Domain("valid_from", "<=", today)
            & (Domain("valid_until", "=", False) | Domain("valid_until", ">=", today))
        )
        requested_principal_id = self.env.context.get("a1_delegate_principal_id")
        if requested_principal_id:
            delegations = delegations.filtered(
                lambda item: item.principal_id.id == int(requested_principal_id)
            )
        if len(delegations) == 1:
            return delegations.principal_id, delegations
        if strict and len(delegations) > 1:
            raise UserError(
                self.env._(
                    "This reviewer has more than one active delegation for the step; select the principal explicitly."
                )
            )
        if strict:
            raise AccessError(self.env._("No active delegation authorizes this approval decision."))
        return self.env["res.users"], self.env["a1.approval.delegation"]

    def _a1_user_can_act(self, user):
        self.ensure_one()
        if self.status not in {"waiting", "pending"}:
            return False
        principal, _delegation = self._a1_actor_binding(user, strict=False)
        return bool(principal)

    @api.model_create_multi
    def create(self, vals_list):
        if any(
            vals.get("model") == "a1.approval.request" for vals in vals_list
        ) and not self.env.context.get("a1_approval_review_transition"):
            raise AccessError(
                self.env._("A1 approval reviews are created only by the governed workflow.")
            )
        return super().create(vals_list)

    def write(self, vals):
        protected = self.filtered(lambda item: item.model == "a1.approval.request")
        if (
            protected
            and not self.env.context.get("a1_approval_review_transition")
            and (
                set(vals) != {"comment"}
                or any(not item._a1_user_can_act(self.env.user) for item in protected)
            )
        ):
            raise AccessError(
                self.env._(
                    "A1 approval review evidence is immutable outside decision actions."
                )
            )
        return super().write(vals)

    def unlink(self):
        if self.filtered(lambda item: item.model == "a1.approval.request") and not self.env.context.get(
            "a1_approval_review_transition"
        ):
            raise AccessError(self.env._("A1 approval review evidence cannot be deleted."))
        return super().unlink()
