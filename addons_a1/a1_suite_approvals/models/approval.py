from __future__ import annotations

import base64
import hashlib
import json
from decimal import Decimal

from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Domain

MAIL_WRITE_FIELDS = {
    "activity_ids",
    "activity_state",
    "message_attachment_count",
    "message_follower_ids",
    "message_ids",
    "message_main_attachment_id",
}
MAX_EVIDENCE_BYTES = 10 * 1024 * 1024


def _decimal_text(value):
    return format(Decimal(str(value or 0)), "f")


def _sha256(payload):
    return hashlib.sha256(payload).hexdigest()


def _json_hash(payload):
    return _sha256(
        json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    )


class A1ApprovalCategory(models.Model):
    _name = "a1.approval.category"
    _description = "A1 Approval Category"
    _order = "sequence, code, id"

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True, index=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    requester_group_id = fields.Many2one("res.groups", required=True)
    owner_group_id = fields.Many2one("res.groups", required=True)
    default_due_days = fields.Integer(default=7)
    step_ids = fields.One2many("a1.approval.category.step", "category_id", copy=True)
    field_ids = fields.One2many("a1.approval.category.field", "category_id", copy=True)

    _code_company_unique = models.Constraint(
        "UNIQUE (company_id, code)",
        "The approval category code must be unique for the company.",
    )
    _default_due_days_nonnegative = models.Constraint(
        "CHECK (default_due_days >= 0)",
        "Default due days cannot be negative.",
    )

    def _validate_policy(self):
        generic_reviewer = self.env.ref("a1_suite_approvals.group_a1_approval_reviewer")
        generic_owner = self.env.ref("a1_suite_approvals.group_a1_approval_owner")
        for category in self:
            steps = category.step_ids.filtered("active").sorted("sequence")
            if not steps:
                raise ValidationError(self.env._("An approval category requires at least one active step."))
            final_steps = steps.filtered("final_owner")
            if len(final_steps) != 1 or final_steps.id != steps[-1].id:
                raise ValidationError(
                    self.env._("Exactly one final-owner step is required and it must be the last active step.")
                )
            if final_steps.reviewer_group_id != category.owner_group_id:
                raise ValidationError(self.env._("The final-owner step must use the category owner group."))
            for step in steps:
                required_group = generic_owner if step.final_owner else generic_reviewer
                required_xmlid = (
                    "a1_suite_approvals.group_a1_approval_owner"
                    if step.final_owner
                    else "a1_suite_approvals.group_a1_approval_reviewer"
                )
                missing = step.reviewer_group_id.user_ids.filtered(
                    lambda user, xmlid=required_xmlid: not user.has_group(xmlid)
                )
                if missing:
                    raise ValidationError(
                        self.env._(
                            "Every member of approval group %(group)s must also hold the %(role)s privilege.",
                            group=step.reviewer_group_id.display_name,
                            role=required_group.display_name,
                        )
                    )
        return True


class A1ApprovalCategoryStep(models.Model):
    _name = "a1.approval.category.step"
    _description = "A1 Approval Category Step"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    category_id = fields.Many2one(
        "a1.approval.category",
        required=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(related="category_id.company_id", store=True, index=True)
    sequence = fields.Integer(default=10)
    reviewer_group_id = fields.Many2one("res.groups", required=True)
    final_owner = fields.Boolean()
    exclusive = fields.Boolean(
        help="The actor cannot decide another exclusive step on the same request."
    )
    allow_delegation = fields.Boolean(default=True)
    active = fields.Boolean(default=True)
    tier_definition_id = fields.Many2one("tier.definition", readonly=True, ondelete="restrict")

    _category_sequence_unique = models.Constraint(
        "UNIQUE (category_id, sequence)",
        "Approval step sequences must be unique within a category.",
    )

    def _tier_values(self):
        self.ensure_one()
        model = self.env["ir.model"]._get("a1.approval.request")
        return {
            "name": f"{self.category_id.code}: {self.name}",
            "model_id": model.id,
            "review_type": "group",
            "reviewer_group_id": self.reviewer_group_id.id,
            "definition_domain": repr([("category_id", "=", self.category_id.id)]),
            "company_id": self.company_id.id,
            "sequence": 100000 - self.sequence,
            "approve_sequence": True,
            "has_comment": True,
            "active": self.active and self.category_id.active,
        }

    def _sync_tier_definition(self):
        for step in self:
            values = step._tier_values()
            if step.tier_definition_id:
                step.tier_definition_id.sudo().write(values)
            else:
                definition = self.env["tier.definition"].sudo().create(values)
                step.with_context(a1_approval_policy_sync=True).write(
                    {"tier_definition_id": definition.id}
                )

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._sync_tier_definition()
        return records

    def write(self, vals):
        result = super().write(vals)
        if not self.env.context.get("a1_approval_policy_sync") and set(vals).intersection(
            {
                "name",
                "category_id",
                "sequence",
                "reviewer_group_id",
                "active",
            }
        ):
            self._sync_tier_definition()
        return result

    def unlink(self):
        definitions = self.mapped("tier_definition_id")
        result = super().unlink()
        definitions.sudo().write({"active": False})
        return result


class A1ApprovalCategoryField(models.Model):
    _name = "a1.approval.category.field"
    _description = "A1 Approval Category Field"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True)
    category_id = fields.Many2one(
        "a1.approval.category",
        required=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(related="category_id.company_id", store=True, index=True)
    sequence = fields.Integer(default=10)
    value_type = fields.Selection(
        [
            ("text", "Text"),
            ("number", "Number"),
            ("date", "Date"),
            ("boolean", "Yes/No"),
        ],
        required=True,
        default="text",
    )
    required = fields.Boolean(default=False)
    active = fields.Boolean(default=True)

    _category_field_code_unique = models.Constraint(
        "UNIQUE (category_id, code)",
        "Approval field codes must be unique within a category.",
    )


class A1ApprovalRequest(models.Model):
    _name = "a1.approval.request"
    _description = "A1 Approval Request"
    _inherit = ["tier.validation", "mail.thread", "mail.activity.mixin"]
    _order = "create_date desc, reference desc"
    _tier_validation_manual_config = False
    _state_from = ["submitted"]
    _state_to = ["approved"]
    _cancel_state = "cancelled"

    reference = fields.Char(required=True, readonly=True, copy=False, default="New", index=True)
    name = fields.Char(required=True, tracking=True)
    category_id = fields.Many2one(
        "a1.approval.category",
        required=True,
        ondelete="restrict",
        tracking=True,
        index=True,
    )
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    requester_id = fields.Many2one(
        "res.users",
        required=True,
        default=lambda self: self.env.user,
        tracking=True,
        index=True,
    )
    currency_id = fields.Many2one(
        "res.currency",
        required=True,
        default=lambda self: self.env.company.currency_id,
    )
    amount = fields.Monetary(currency_field="currency_id", tracking=True)
    description = fields.Text(required=True)
    priority = fields.Selection(
        [("0", "Normal"), ("1", "High"), ("2", "Urgent")],
        default="0",
        required=True,
        tracking=True,
    )
    due_date = fields.Date(tracking=True)
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("submitted", "Submitted"),
            ("rejected", "Rejected"),
            ("approved", "Approved"),
            ("cancelled", "Cancelled"),
        ],
        required=True,
        default="draft",
        readonly=True,
        tracking=True,
        index=True,
    )
    parent_request_id = fields.Many2one(
        "a1.approval.request", readonly=True, ondelete="restrict"
    )
    revision_no = fields.Integer(default=1, readonly=True)
    revision_ids = fields.One2many(
        "a1.approval.request", "parent_request_id", readonly=True
    )
    submitted_by = fields.Many2one("res.users", readonly=True)
    submitted_at = fields.Datetime(readonly=True)
    approved_by = fields.Many2one("res.users", readonly=True)
    approved_at = fields.Datetime(readonly=True)
    rejected_by = fields.Many2one("res.users", readonly=True)
    rejected_at = fields.Datetime(readonly=True)
    content_hash = fields.Char(readonly=True, index=True, copy=False)
    policy_hash = fields.Char(readonly=True, index=True, copy=False)
    answer_ids = fields.One2many("a1.approval.answer", "request_id", copy=False)
    evidence_ids = fields.One2many("a1.approval.evidence", "request_id", copy=False)
    audit_event_ids = fields.One2many(
        "a1.approval.audit.event", "request_id", readonly=True
    )
    reviewer_user_ids = fields.Many2many(
        "res.users",
        "a1_approval_request_reviewer_rel",
        "request_id",
        "user_id",
        readonly=True,
        copy=False,
    )
    delegate_user_ids = fields.Many2many(
        "res.users",
        "a1_approval_request_delegate_rel",
        "request_id",
        "user_id",
        readonly=True,
        copy=False,
    )
    is_overdue = fields.Boolean(
        compute="_compute_is_overdue",
        search="_search_is_overdue",
    )

    @api.depends("due_date", "state")
    def _compute_is_overdue(self):
        today = fields.Date.context_today(self)
        for request in self:
            request.is_overdue = bool(
                request.due_date
                and request.due_date < today
                and request.state == "submitted"
            )

    @api.model
    def _search_is_overdue(self, operator, value):
        overdue = Domain("due_date", "<", fields.Date.context_today(self)) & Domain(
            "state", "=", "submitted"
        )
        wants_overdue = (operator in {"=", "=="} and bool(value)) or (
            operator in {"!=", "<>"} and not bool(value)
        )
        return overdue if wants_overdue else ~overdue

    @api.onchange("category_id")
    def _onchange_category_id(self):
        for request in self:
            if request.category_id and request.state == "draft" and not request.answer_ids:
                request.answer_ids = [
                    Command.create({"field_id": definition.id})
                    for definition in request.category_id.field_ids.filtered("active").sorted("sequence")
                ]

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.user.has_group("a1_suite_approvals.group_a1_approval_user"):
            raise AccessError(self.env._("Approval request access is required."))
        prepared = []
        sequence = self.env["ir.sequence"]
        for original in vals_list:
            vals = dict(original)
            if vals.get("reference", "New") == "New":
                vals["reference"] = sequence.next_by_code("a1.approval.request") or "New"
            category = self.env["a1.approval.category"].browse(vals.get("category_id"))
            if category and not vals.get("answer_ids") and not self.env.context.get(
                "a1_skip_default_answers"
            ):
                vals["answer_ids"] = [
                    Command.create({"field_id": definition.id})
                    for definition in category.field_ids.filtered("active").sorted("sequence")
                ]
            prepared.append(vals)
        return super().create(prepared)

    def write(self, vals):
        if "state" in vals and not self.env.context.get("a1_approval_transition"):
            raise AccessError(self.env._("Use the governed approval workflow to change state."))
        business_fields = set(vals) - MAIL_WRITE_FIELDS
        if (
            business_fields
            and any(request.state != "draft" for request in self)
            and not self.env.context.get("a1_approval_transition")
        ):
            raise AccessError(self.env._("Submitted approval requests are immutable."))
        return super().write(vals)

    def _tier_validation_check_state_on_write(self, vals):
        if self.env.context.get("a1_approval_transition"):
            return
        return super()._tier_validation_check_state_on_write(vals)

    def unlink(self):
        if any(request.state != "draft" for request in self):
            raise AccessError(self.env._("Only draft approval requests can be deleted."))
        if not self.env.user.has_group("a1_suite_approvals.group_a1_approval_manager") and any(
            request.requester_id != self.env.user for request in self
        ):
            raise AccessError(self.env._("Only the requester or an approval manager may delete a draft."))
        return super().unlink()

    @api.model
    def _get_under_validation_exceptions(self):
        return super()._get_under_validation_exceptions() + [
            "state",
            "approved_by",
            "approved_at",
            "rejected_by",
            "rejected_at",
            "reviewer_user_ids",
            "delegate_user_ids",
        ]

    @api.model
    def _get_after_validation_exceptions(self):
        return super()._get_after_validation_exceptions() + [
            "state",
            "approved_by",
            "approved_at",
            "reviewer_user_ids",
            "delegate_user_ids",
        ]

    def _answer_payload(self):
        self.ensure_one()
        return [answer._value_payload() for answer in self.answer_ids.sorted("field_id.sequence")]

    def _content_payload(self):
        self.ensure_one()
        return {
            "schema_version": 1,
            "reference": self.reference,
            "revision_no": self.revision_no,
            "company_id": self.company_id.id,
            "category_code": self.category_id.code,
            "requester_id": self.requester_id.id,
            "name": self.name,
            "description": self.description,
            "currency": self.currency_id.name,
            "amount": _decimal_text(self.amount),
            "priority": self.priority,
            "due_date": fields.Date.to_string(self.due_date) if self.due_date else None,
            "answers": self._answer_payload(),
            "evidence": [
                {
                    "name": evidence.name,
                    "mimetype": evidence.mimetype,
                    "byte_size": evidence.byte_size,
                    "sha256": evidence.sha256,
                }
                for evidence in self.evidence_ids.sorted(lambda item: (item.name, item.sha256))
            ],
        }

    def _policy_payload(self):
        self.ensure_one()
        return {
            "schema_version": 1,
            "category_code": self.category_id.code,
            "company_id": self.company_id.id,
            "steps": [
                {
                    "name": step.name,
                    "sequence": step.sequence,
                    "group_id": step.reviewer_group_id.id,
                    "principal_ids": sorted(
                        user.id
                        for user in step.reviewer_group_id.user_ids
                        if self.company_id in user.company_ids and user.active and not user.share
                    ),
                    "exclusive": step.exclusive,
                    "final_owner": step.final_owner,
                    "allow_delegation": step.allow_delegation,
                }
                for step in self.category_id.step_ids.filtered("active").sorted("sequence")
            ],
        }

    def _validate_answers(self):
        self.ensure_one()
        answers_by_field = {answer.field_id.id: answer for answer in self.answer_ids}
        for definition in self.category_id.field_ids.filtered("active"):
            answer = answers_by_field.get(definition.id)
            if not answer:
                raise ValidationError(
                    self.env._("The approval request is missing field: %s", definition.name)
                )
            if definition.required and not answer._has_value():
                raise ValidationError(
                    self.env._("The approval field is required: %s", definition.name)
                )

    def _validate_submission(self):
        self.ensure_one()
        if not self.category_id.active:
            raise ValidationError(self.env._("The selected approval category is inactive."))
        if self.category_id.company_id != self.company_id:
            raise ValidationError(self.env._("The approval category must belong to the request company."))
        self.category_id._validate_policy()
        if not self.env.user.has_group("a1_suite_approvals.group_a1_approval_manager") and (
            self.requester_id != self.env.user
            or self.env.user not in self.category_id.requester_group_id.user_ids
        ):
            raise AccessError(self.env._("The requester is not authorized for this approval category."))
        self._validate_answers()

    def _prepare_tier_review_vals(self, definition, sequence):
        self.ensure_one()
        values = super()._prepare_tier_review_vals(definition, sequence)
        step = self.category_id.step_ids.filtered(
            lambda item: item.active and item.tier_definition_id == definition
        )
        if len(step) != 1:
            raise ValidationError(self.env._("The approval policy step is missing or ambiguous."))
        principals = step.reviewer_group_id.user_ids.filtered(
            lambda user: user.active and not user.share and self.company_id in user.company_ids
        )
        if not principals:
            raise ValidationError(
                self.env._("Approval step %s has no active internal reviewer for this company.", step.name)
            )
        values.update(
            {
                "a1_step_name": step.name,
                "a1_snapshot_principal_ids": [Command.set(principals.ids)],
                "a1_exclusive": step.exclusive,
                "a1_final_owner": step.final_owner,
                "a1_allow_delegation": step.allow_delegation,
                "a1_policy_hash": self.policy_hash,
                "a1_visibility_user_ids": [
                    Command.set(
                        (
                            principals
                            | self.requester_id
                            | self.env.ref("a1_suite_approvals.group_a1_approval_manager").user_ids
                        ).ids
                    )
                ],
            }
        )
        return values

    def _refresh_access_users(self):
        today = fields.Date.context_today(self)
        for request in self:
            principals = request.review_ids.mapped("a1_snapshot_principal_ids")
            delegations = self.env["a1.approval.delegation"].sudo().search(
                Domain("company_id", "=", request.company_id.id)
                & Domain("principal_id", "in", principals.ids)
                & Domain("active", "=", True)
                & Domain("valid_from", "<=", today)
                & (Domain("valid_until", "=", False) | Domain("valid_until", ">=", today))
            )
            request.with_context(a1_approval_transition=True).write(
                {
                    "reviewer_user_ids": [Command.set(principals.ids)],
                    "delegate_user_ids": [Command.set(delegations.delegate_id.ids)],
                }
            )
            visibility = (
                principals
                | delegations.delegate_id
                | request.requester_id
                | self.env.ref("a1_suite_approvals.group_a1_approval_manager").user_ids
            )
            request.review_ids.with_context(a1_approval_review_transition=True).write(
                {"a1_visibility_user_ids": [Command.set(visibility.ids)]}
            )

    @api.model
    def _cron_refresh_delegated_access(self):
        self.search([("state", "=", "submitted")])._refresh_access_users()

    def _audit(self, event_type, *, review=None, principal=None, delegation=None, comment=None):
        self.ensure_one()
        self.env["a1.approval.audit.event"].sudo().with_context(a1_approval_audit=True).create(
            {
                "request_id": self.id,
                "company_id": self.company_id.id,
                "event_type": event_type,
                "actor_id": self.env.uid,
                "principal_id": principal.id if principal else False,
                "delegation_id": delegation.id if delegation else False,
                "review_id": review.id if review else False,
                "content_hash": self.content_hash,
                "policy_hash": self.policy_hash,
                "comment": comment,
            }
        )

    def action_submit(self):
        for request in self:
            if request.state != "draft":
                raise UserError(self.env._("Only a draft approval request can be submitted."))
            request._validate_submission()
            due_date = request.due_date
            if not due_date and request.category_id.default_due_days:
                due_date = fields.Date.add(
                    fields.Date.context_today(request),
                    days=request.category_id.default_due_days,
                )
                request.with_context(a1_approval_transition=True).write({"due_date": due_date})
            content_hash = _json_hash(request._content_payload())
            policy_hash = _json_hash(request._policy_payload())
            request.with_context(a1_approval_transition=True).write(
                {
                    "state": "submitted",
                    "submitted_by": self.env.uid,
                    "submitted_at": fields.Datetime.now(),
                    "due_date": due_date,
                    "content_hash": content_hash,
                    "policy_hash": policy_hash,
                }
            )
            reviews = request.with_context(a1_approval_review_transition=True).request_validation()
            if not reviews:
                raise ValidationError(self.env._("The approval policy produced no review steps."))
            request._refresh_access_users()
            request._audit("submitted")
        return True

    def _get_sequences_to_approve(self, user):
        self.ensure_one()
        reviews = self.review_ids.filtered(lambda item: item.status in {"waiting", "pending"})
        mine = reviews.filtered(lambda item: item._a1_user_can_act(user))
        sequences = mine.filtered(lambda item: not item.approve_sequence).mapped("sequence")
        ordered = mine.filtered("approve_sequence").mapped("sequence")
        if ordered:
            my_sequence = min(ordered)
            if my_sequence <= min(reviews.mapped("sequence")):
                sequences.append(my_sequence)
        return sequences

    def validate_tier(self):
        self.ensure_one()
        sequences = self._get_sequences_to_approve(self.env.user)
        reviews = self.review_ids.filtered(
            lambda item: item.sequence in sequences and item.status in {"waiting", "pending"}
        )
        if not reviews:
            raise AccessError(self.env._("No current approval step is assigned to you."))
        if any(reviews.mapped("has_comment")):
            return self._add_comment("validate", reviews)
        self._validate_tier(reviews)
        return True

    def _validate_tier(self, tiers=False):
        self.ensure_one()
        reviews = (tiers or self.review_ids).filtered(
            lambda item: item.status in {"waiting", "pending"} and item._a1_user_can_act(self.env.user)
        )
        if not reviews:
            raise AccessError(self.env._("No current approval step is assigned to you."))
        for review in reviews:
            if review.a1_exclusive and self.review_ids.filtered(
                lambda item, review_id=review.id: item.id != review_id
                and item.a1_exclusive
                and item.status == "approved"
                and item.done_by == self.env.user
            ):
                raise AccessError(self.env._("Exclusive approval steps require a different actor."))
            principal, delegation = review._a1_actor_binding(self.env.user)
            review.with_context(a1_approval_review_transition=True).write(
                {
                    "status": "approved",
                    "done_by": self.env.uid,
                    "reviewed_date": fields.Datetime.now(),
                    "a1_acted_for_user_id": principal.id,
                    "a1_delegation_id": delegation.id if delegation else False,
                }
            )
            self._audit(
                "step_approved",
                review=review,
                principal=principal,
                delegation=delegation,
                comment=review.comment,
            )
        self.review_ids.with_context(a1_approval_review_transition=True)._update_review_status()
        self.invalidate_recordset(["validation_status"])
        if all(review.status == "approved" for review in self.review_ids):
            final_review = self.review_ids.filtered("a1_final_owner")
            if len(final_review) != 1 or final_review.status != "approved":
                raise ValidationError(self.env._("The final owner approval is missing."))
            if _json_hash(self._content_payload()) != self.content_hash:
                raise ValidationError(self.env._("Submitted approval content no longer matches its evidence hash."))
            if _json_hash(self._policy_payload()) != self.policy_hash:
                raise ValidationError(self.env._("The approval policy changed; create and submit a revision."))
            self.with_context(a1_approval_transition=True).write(
                {
                    "state": "approved",
                    "approved_by": self.env.uid,
                    "approved_at": fields.Datetime.now(),
                }
            )
            self._audit(
                "approved",
                review=final_review,
                principal=final_review.a1_acted_for_user_id,
                delegation=final_review.a1_delegation_id,
                comment=final_review.comment,
            )
        self._refresh_access_users()

    def reject_tier(self):
        self.ensure_one()
        sequences = self._get_sequences_to_approve(self.env.user)
        reviews = self.review_ids.filtered(
            lambda item: item.sequence in sequences and item.status in {"waiting", "pending"}
        )
        if not reviews:
            raise AccessError(self.env._("No current approval step is assigned to you."))
        return self._add_comment("reject", reviews)

    def _rejected_tier(self, tiers=False):
        self.ensure_one()
        reviews = (tiers or self.review_ids).filtered(
            lambda item: item.status in {"waiting", "pending"} and item._a1_user_can_act(self.env.user)
        )
        if not reviews:
            raise AccessError(self.env._("No current approval step is assigned to you."))
        for review in reviews:
            principal, delegation = review._a1_actor_binding(self.env.user)
            review.with_context(a1_approval_review_transition=True).write(
                {
                    "status": "rejected",
                    "done_by": self.env.uid,
                    "reviewed_date": fields.Datetime.now(),
                    "a1_acted_for_user_id": principal.id,
                    "a1_delegation_id": delegation.id if delegation else False,
                }
            )
            self._audit(
                "step_rejected",
                review=review,
                principal=principal,
                delegation=delegation,
                comment=review.comment,
            )
        self.review_ids.filtered(lambda item: item.status == "waiting").with_context(
            a1_approval_review_transition=True
        ).write({"status": "cancel"})
        self.with_context(a1_approval_transition=True).write(
            {
                "state": "rejected",
                "rejected_by": self.env.uid,
                "rejected_at": fields.Datetime.now(),
            }
        )
        self._audit("rejected", comment=reviews[:1].comment)
        self._refresh_access_users()

    def action_cancel(self):
        for request in self:
            if request.state not in {"draft", "submitted"}:
                raise UserError(self.env._("Only draft or submitted approval requests can be cancelled."))
            if request.requester_id != self.env.user and not self.env.user.has_group(
                "a1_suite_approvals.group_a1_approval_manager"
            ):
                raise AccessError(self.env._("Only the requester or an approval manager may cancel the request."))
            request.review_ids.filtered(lambda item: item.status in {"waiting", "pending"}).with_context(
                a1_approval_review_transition=True
            ).write({"status": "cancel"})
            request.with_context(a1_approval_transition=True).write({"state": "cancelled"})
            request._audit("cancelled")
        return True

    def action_create_revision(self):
        self.ensure_one()
        if self.state not in {"approved", "rejected", "cancelled"}:
            raise UserError(self.env._("A revision can start only from a completed approval request."))
        if self.requester_id != self.env.user and not self.env.user.has_group(
            "a1_suite_approvals.group_a1_approval_manager"
        ):
            raise AccessError(self.env._("Only the requester or an approval manager may create a revision."))
        revision = self.with_context(a1_skip_default_answers=True).copy(
            {
                "reference": self.env["ir.sequence"].next_by_code("a1.approval.request") or "New",
                "name": self.env._("%(name)s revision %(revision)s", name=self.name, revision=self.revision_no + 1),
                "parent_request_id": self.id,
                "revision_no": self.revision_no + 1,
                "state": "draft",
                "submitted_by": False,
                "submitted_at": False,
                "approved_by": False,
                "approved_at": False,
                "rejected_by": False,
                "rejected_at": False,
                "content_hash": False,
                "policy_hash": False,
                "review_ids": False,
                "answer_ids": False,
                "evidence_ids": False,
                "reviewer_user_ids": False,
                "delegate_user_ids": False,
            }
        )
        for answer in self.answer_ids:
            answer.copy({"request_id": revision.id})
        for evidence in self.evidence_ids:
            evidence.copy({"request_id": revision.id})
        revision._audit("revision_created")
        return {
            "type": "ir.actions.act_window",
            "res_model": "a1.approval.request",
            "res_id": revision.id,
            "view_mode": "form",
        }


class A1ApprovalAnswer(models.Model):
    _name = "a1.approval.answer"
    _description = "A1 Approval Answer"
    _order = "field_id, id"

    request_id = fields.Many2one(
        "a1.approval.request", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(related="request_id.company_id", store=True, index=True)
    field_id = fields.Many2one(
        "a1.approval.category.field", required=True, ondelete="restrict"
    )
    value_type = fields.Selection(related="field_id.value_type", store=True)
    value_text = fields.Text()
    value_number = fields.Float()
    value_date = fields.Date()
    value_boolean = fields.Boolean()
    display_value = fields.Char(compute="_compute_display_value")

    _request_field_unique = models.Constraint(
        "UNIQUE (request_id, field_id)",
        "An approval request can contain only one answer for each category field.",
    )

    @api.depends("value_type", "value_text", "value_number", "value_date", "value_boolean")
    def _compute_display_value(self):
        for answer in self:
            if answer.value_type == "number":
                answer.display_value = _decimal_text(answer.value_number)
            elif answer.value_type == "date":
                answer.display_value = fields.Date.to_string(answer.value_date) if answer.value_date else ""
            elif answer.value_type == "boolean":
                answer.display_value = self.env._("Yes") if answer.value_boolean else self.env._("No")
            else:
                answer.display_value = answer.value_text or ""

    @api.constrains("field_id", "request_id")
    def _check_category(self):
        for answer in self:
            if answer.field_id.category_id != answer.request_id.category_id:
                raise ValidationError(self.env._("Approval answers must belong to the selected category."))

    def _has_value(self):
        self.ensure_one()
        if self.value_type == "text":
            return bool((self.value_text or "").strip())
        if self.value_type == "number":
            return self.value_number is not False
        if self.value_type == "date":
            return bool(self.value_date)
        return self.value_type == "boolean"

    def _value_payload(self):
        self.ensure_one()
        values = {
            "text": self.value_text or "",
            "number": _decimal_text(self.value_number),
            "date": fields.Date.to_string(self.value_date) if self.value_date else None,
            "boolean": bool(self.value_boolean),
        }
        return {
            "field_code": self.field_id.code,
            "value_type": self.value_type,
            "value": values[self.value_type],
        }

    def _check_draft(self):
        if any(answer.request_id.state != "draft" for answer in self):
            raise AccessError(self.env._("Submitted approval answers are immutable."))

    @api.model_create_multi
    def create(self, vals_list):
        requests = self.env["a1.approval.request"].browse(
            [vals.get("request_id") for vals in vals_list if vals.get("request_id")]
        )
        if any(request.state != "draft" for request in requests):
            raise AccessError(self.env._("Answers can be added only to draft approval requests."))
        return super().create(vals_list)

    def write(self, vals):
        self._check_draft()
        return super().write(vals)

    def unlink(self):
        self._check_draft()
        return super().unlink()


class A1ApprovalEvidence(models.Model):
    _name = "a1.approval.evidence"
    _description = "A1 Approval Evidence"
    _order = "name, id"

    request_id = fields.Many2one(
        "a1.approval.request", required=True, ondelete="cascade", index=True
    )
    company_id = fields.Many2one(related="request_id.company_id", store=True, index=True)
    name = fields.Char(required=True)
    data = fields.Binary(required=True, attachment=True)
    mimetype = fields.Char(required=True, default="application/octet-stream")
    sha256 = fields.Char(required=True, readonly=True, index=True)
    byte_size = fields.Integer(required=True, readonly=True)

    @api.model
    def _evidence_values(self, encoded):
        try:
            raw = base64.b64decode(encoded or b"", validate=True)
        except (ValueError, TypeError) as exc:
            raise ValidationError(self.env._("Approval evidence is not valid base64 data.")) from exc
        if not raw:
            raise ValidationError(self.env._("Approval evidence cannot be empty."))
        if len(raw) > MAX_EVIDENCE_BYTES:
            raise ValidationError(self.env._("Approval evidence exceeds the 10 MiB per-file limit."))
        return {"sha256": _sha256(raw), "byte_size": len(raw)}

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        for original in vals_list:
            vals = dict(original)
            request = self.env["a1.approval.request"].browse(vals.get("request_id"))
            if request and request.state != "draft":
                raise AccessError(self.env._("Evidence can be added only to draft approval requests."))
            vals.update(self._evidence_values(vals.get("data")))
            prepared.append(vals)
        return super().create(prepared)

    def write(self, vals):
        if any(evidence.request_id.state != "draft" for evidence in self):
            raise AccessError(self.env._("Submitted approval evidence is immutable."))
        values = dict(vals)
        if "data" in values:
            values.update(self._evidence_values(values["data"]))
        return super().write(values)

    def unlink(self):
        if any(evidence.request_id.state != "draft" for evidence in self):
            raise AccessError(self.env._("Submitted approval evidence cannot be deleted."))
        return super().unlink()


class A1ApprovalDelegation(models.Model):
    _name = "a1.approval.delegation"
    _description = "A1 Approval Delegation"
    _order = "valid_from desc, id desc"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company, index=True
    )
    principal_id = fields.Many2one("res.users", required=True, index=True)
    delegate_id = fields.Many2one("res.users", required=True, index=True)
    valid_from = fields.Date(required=True, default=fields.Date.context_today)
    valid_until = fields.Date()
    reason = fields.Char(required=True)
    active = fields.Boolean(default=True)

    @api.constrains("principal_id", "delegate_id", "valid_from", "valid_until", "company_id")
    def _check_delegation(self):
        for delegation in self:
            if delegation.principal_id == delegation.delegate_id:
                raise ValidationError(self.env._("An approver cannot delegate to the same user."))
            if delegation.valid_until and delegation.valid_until < delegation.valid_from:
                raise ValidationError(self.env._("Delegation end date cannot precede its start date."))
            for user in delegation.principal_id + delegation.delegate_id:
                if delegation.company_id not in user.company_ids or user.share:
                    raise ValidationError(
                        self.env._("Delegation users must be internal users of the selected company.")
                    )

    def _check_manager(self):
        if not self.env.user.has_group("a1_suite_approvals.group_a1_approval_manager"):
            raise AccessError(self.env._("Only an approval manager may administer delegations."))

    @api.model_create_multi
    def create(self, vals_list):
        self._check_manager()
        records = super().create(vals_list)
        self.env["a1.approval.request"].search([("state", "=", "submitted")])._refresh_access_users()
        return records

    def write(self, vals):
        self._check_manager()
        result = super().write(vals)
        self.env["a1.approval.request"].search([("state", "=", "submitted")])._refresh_access_users()
        return result

    def unlink(self):
        self._check_manager()
        result = super().unlink()
        self.env["a1.approval.request"].search([("state", "=", "submitted")])._refresh_access_users()
        return result


class A1ApprovalAuditEvent(models.Model):
    _name = "a1.approval.audit.event"
    _description = "A1 Approval Audit Event"
    _order = "event_at, id"

    request_id = fields.Many2one(
        "a1.approval.request", required=True, ondelete="restrict", index=True
    )
    company_id = fields.Many2one("res.company", required=True, index=True)
    event_at = fields.Datetime(required=True, default=fields.Datetime.now, readonly=True)
    event_type = fields.Selection(
        [
            ("submitted", "Submitted"),
            ("step_approved", "Step approved"),
            ("step_rejected", "Step rejected"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
            ("cancelled", "Cancelled"),
            ("revision_created", "Revision created"),
        ],
        required=True,
        readonly=True,
    )
    actor_id = fields.Many2one("res.users", required=True, readonly=True)
    principal_id = fields.Many2one("res.users", readonly=True)
    delegation_id = fields.Many2one("a1.approval.delegation", readonly=True)
    review_id = fields.Many2one("tier.review", readonly=True, ondelete="restrict")
    content_hash = fields.Char(readonly=True)
    policy_hash = fields.Char(readonly=True)
    comment = fields.Char(readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get("a1_approval_audit"):
            raise AccessError(self.env._("Approval audit events are created only by governed actions."))
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(self.env._("Approval audit events are immutable."))

    def unlink(self):
        raise AccessError(self.env._("Approval audit events cannot be deleted."))
