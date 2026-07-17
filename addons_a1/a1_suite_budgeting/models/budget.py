from __future__ import annotations

import hashlib
import json
from decimal import Decimal

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


FLOW_ACTUAL_SIGN = {
    "income": "credit_minus_debit",
    "expense": "debit_minus_credit",
    "cash_in": "debit_minus_credit",
    "cash_out": "credit_minus_debit",
    "balance": "debit_minus_credit",
}

MAIL_WRITE_FIELDS = {
    "activity_ids",
    "activity_state",
    "message_attachment_count",
    "message_follower_ids",
    "message_ids",
    "message_main_attachment_id",
}


def _decimal_text(value):
    return format(Decimal(str(value or 0)), "f")


class A1BudgetBook(models.Model):
    _name = "a1.budget.book"
    _description = "A1 Budget and Forecast Version"
    _inherit = ["tier.validation", "mail.thread", "mail.activity.mixin"]
    _order = "horizon_start desc, plan_code, scenario, version_no desc"
    _tier_validation_manual_config = False
    _state_from = ["submitted"]
    _state_to = ["approved"]
    _cancel_state = "rejected"

    name = fields.Char(required=True, tracking=True)
    plan_code = fields.Char(required=True, index=True, tracking=True)
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    currency_id = fields.Many2one(
        "res.currency",
        required=True,
        default=lambda self: self.env.company.currency_id,
    )
    scenario = fields.Selection(
        [
            ("budget", "Budget"),
            ("forecast", "Forecast"),
            ("stress", "Stress"),
        ],
        required=True,
        default="budget",
        tracking=True,
        index=True,
    )
    version_no = fields.Integer(required=True, default=1, readonly=True, index=True)
    parent_version_id = fields.Many2one("a1.budget.book", readonly=True, ondelete="restrict")
    revision_ids = fields.One2many("a1.budget.book", "parent_version_id", readonly=True)
    horizon_start = fields.Date(required=True, tracking=True)
    horizon_end = fields.Date(required=True, tracking=True)
    granularity = fields.Selection(
        [("week", "Week"), ("month", "Month")],
        required=True,
        default="month",
        tracking=True,
    )
    rolling_window = fields.Selection(
        [
            ("13w", "13 weeks"),
            ("26w", "26 weeks"),
            ("52w", "52 weeks"),
            ("12m", "12 months"),
            ("18m", "18 months"),
            ("24m", "24 months"),
            ("custom", "Custom"),
        ],
        required=True,
        default="12m",
    )
    actuals_cutoff = fields.Date(
        required=True,
        help="Only accepted external-finance actuals on or before this date enter variance analysis.",
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("submitted", "Submitted"),
            ("rejected", "Rejected"),
            ("approved", "Approved"),
            ("superseded", "Superseded"),
        ],
        required=True,
        default="draft",
        tracking=True,
        index=True,
        readonly=True,
    )
    planner_id = fields.Many2one(
        "res.users",
        required=True,
        default=lambda self: self.env.user,
        tracking=True,
    )
    submitted_by = fields.Many2one("res.users", readonly=True)
    submitted_at = fields.Datetime(readonly=True)
    approved_by = fields.Many2one("res.users", readonly=True)
    approved_at = fields.Datetime(readonly=True)
    immutable_hash = fields.Char(readonly=True, index=True, copy=False)
    notes = fields.Text()
    line_ids = fields.One2many("a1.budget.line", "book_id", copy=False)
    audit_event_ids = fields.One2many("a1.budget.audit.event", "book_id", readonly=True)
    total_budget = fields.Monetary(
        compute="_compute_totals",
        currency_field="currency_id",
    )
    total_actual = fields.Monetary(
        compute="_compute_totals",
        currency_field="currency_id",
    )
    total_variance = fields.Monetary(
        compute="_compute_totals",
        currency_field="currency_id",
    )

    _version_unique = models.Constraint(
        "UNIQUE (company_id, plan_code, scenario, version_no)",
        "The plan code, scenario, and version must be unique for this company.",
    )

    @api.depends("line_ids.budget_amount", "line_ids.actual_amount", "line_ids.variance_amount")
    def _compute_totals(self):
        for book in self:
            book.total_budget = sum(book.line_ids.mapped("budget_amount"))
            book.total_actual = sum(book.line_ids.mapped("actual_amount"))
            book.total_variance = sum(book.line_ids.mapped("variance_amount"))

    @api.constrains("horizon_start", "horizon_end", "actuals_cutoff")
    def _check_dates(self):
        for book in self:
            if book.horizon_start and book.horizon_end and book.horizon_start > book.horizon_end:
                raise ValidationError(self.env._("The budget horizon start must not follow its end."))
            if book.actuals_cutoff and book.horizon_end and book.actuals_cutoff > book.horizon_end:
                raise ValidationError(self.env._("The actuals cutoff must not follow the budget horizon."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.user.has_group("a1_suite_budgeting.group_a1_budget_planner"):
            raise AccessError(self.env._("Budget planner access is required."))
        return super().create(vals_list)

    def write(self, vals):
        if "state" in vals and not self.env.context.get("a1_budget_transition"):
            raise AccessError(self.env._("Use the governed budget workflow to change state."))
        business_fields = set(vals) - MAIL_WRITE_FIELDS
        if business_fields and any(book.state in {"approved", "superseded"} for book in self):
            if not self.env.context.get("a1_budget_transition"):
                raise AccessError(self.env._("Approved and superseded budget versions are immutable."))
        return super().write(vals)

    def unlink(self):
        if not self.env.user.has_group("a1_suite_budgeting.group_a1_budget_owner"):
            raise AccessError(self.env._("Only a budget owner may delete a draft."))
        if any(book.state not in {"draft", "rejected"} for book in self):
            raise AccessError(self.env._("Submitted, approved, and superseded budgets cannot be deleted."))
        return super().unlink()

    @api.model
    def _get_under_validation_exceptions(self):
        return super()._get_under_validation_exceptions() + [
            "state",
            "submitted_by",
            "submitted_at",
            "immutable_hash",
        ]

    @api.model
    def _get_after_validation_exceptions(self):
        return super()._get_after_validation_exceptions() + [
            "state",
            "approved_by",
            "approved_at",
            "immutable_hash",
        ]

    def _audit(self, event_type, content_hash=None):
        self.ensure_one()
        self.env["a1.budget.audit.event"].sudo().with_context(a1_budget_audit=True).create(
            {
                "book_id": self.id,
                "company_id": self.company_id.id,
                "event_type": event_type,
                "actor_id": self.env.uid,
                "content_hash": content_hash or self.immutable_hash,
            }
        )

    def _validation_errors(self):
        self.ensure_one()
        errors = []
        if not self.line_ids:
            errors.append(self.env._("At least one budget line is required."))
        for line in self.line_ids:
            if line.period_start < self.horizon_start or line.period_end > self.horizon_end:
                errors.append(self.env._("Every budget line must remain inside the plan horizon."))
                break
        return errors

    def _content_payload(self):
        self.ensure_one()
        lines = []
        for line in self.line_ids.sorted(
            key=lambda item: (
                item.period_start,
                item.period_end,
                item.reporting_account_code,
                item.dimension_key,
                item.flow_type,
            )
        ):
            lines.append(
                {
                    "period_start": fields.Date.to_string(line.period_start),
                    "period_end": fields.Date.to_string(line.period_end),
                    "reporting_account_code": line.reporting_account_code,
                    "dimension_key": line.dimension_key,
                    "flow_type": line.flow_type,
                    "actual_sign": line.actual_sign,
                    "budget_amount": _decimal_text(line.budget_amount),
                    "driver": line.driver,
                }
            )
        return {
            "schema_version": 1,
            "company_id": self.company_id.id,
            "currency_id": self.currency_id.id,
            "plan_code": self.plan_code,
            "scenario": self.scenario,
            "version_no": self.version_no,
            "horizon_start": fields.Date.to_string(self.horizon_start),
            "horizon_end": fields.Date.to_string(self.horizon_end),
            "granularity": self.granularity,
            "rolling_window": self.rolling_window,
            "actuals_cutoff": fields.Date.to_string(self.actuals_cutoff),
            "lines": lines,
        }

    def _content_hash(self):
        self.ensure_one()
        payload = json.dumps(
            self._content_payload(),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    def action_submit(self):
        for book in self:
            if book.state not in {"draft", "rejected"}:
                raise UserError(self.env._("Only a draft or rejected budget may be submitted."))
            errors = book._validation_errors()
            if errors:
                raise ValidationError("\n".join(errors))
            content_hash = book._content_hash()
            book.with_context(a1_budget_transition=True).write(
                {
                    "state": "submitted",
                    "submitted_by": self.env.uid,
                    "submitted_at": fields.Datetime.now(),
                    "approved_by": False,
                    "approved_at": False,
                    "immutable_hash": content_hash,
                }
            )
            if book.review_ids:
                book.restart_validation()
            book.request_validation()
            book._audit("submitted", content_hash)
        return True

    def action_mark_rejected(self):
        if not self.env.user.has_group("a1_suite_budgeting.group_a1_budget_reviewer"):
            raise AccessError(self.env._("Budget reviewer access is required."))
        for book in self:
            if book.state != "submitted" or book.validation_status != "rejected":
                raise UserError(self.env._("Reject the pending tier review before returning this budget."))
            book.with_context(a1_budget_transition=True).write({"state": "rejected"})
            book._audit("rejected")
        return True

    def action_reopen(self):
        for book in self:
            if book.state != "rejected":
                raise UserError(self.env._("Only a rejected budget may be reopened."))
            book.with_context(a1_budget_transition=True).write(
                {
                    "state": "draft",
                    "immutable_hash": False,
                    "submitted_by": False,
                    "submitted_at": False,
                }
            )
            book._audit("reopened")
        return True

    def action_approve(self):
        if not self.env.user.has_group("a1_suite_budgeting.group_a1_budget_owner"):
            raise AccessError(self.env._("Only a budget owner may grant final approval."))
        for book in self:
            if book.state != "submitted" or book.validation_status != "validated":
                raise UserError(self.env._("The budget must complete tier validation before owner approval."))
            content_hash = book._content_hash()
            if not book.immutable_hash or content_hash != book.immutable_hash:
                raise ValidationError(self.env._("The submitted budget content changed; submit it again."))
            book.with_context(a1_budget_transition=True).write(
                {
                    "state": "approved",
                    "approved_by": self.env.uid,
                    "approved_at": fields.Datetime.now(),
                    "immutable_hash": content_hash,
                }
            )
            book._audit("approved", content_hash)
            parent = book.parent_version_id
            if parent and parent.state == "approved":
                parent.with_context(a1_budget_transition=True).write({"state": "superseded"})
                parent._audit("superseded", parent.immutable_hash)
        return True

    def action_create_revision(self):
        self.ensure_one()
        if not self.env.user.has_group("a1_suite_budgeting.group_a1_budget_owner"):
            raise AccessError(self.env._("Only a budget owner may create a revision."))
        if self.state != "approved":
            raise UserError(self.env._("A revision must start from an approved budget."))
        latest = self.search(
            [
                ("company_id", "=", self.company_id.id),
                ("plan_code", "=", self.plan_code),
                ("scenario", "=", self.scenario),
            ],
            order="version_no desc",
            limit=1,
        )
        revision = self.copy(
            {
                "name": self.env._("%(name)s revision %(version)s", name=self.name, version=latest.version_no + 1),
                "version_no": latest.version_no + 1,
                "parent_version_id": self.id,
                "state": "draft",
                "submitted_by": False,
                "submitted_at": False,
                "approved_by": False,
                "approved_at": False,
                "immutable_hash": False,
                "review_ids": False,
            }
        )
        for line in self.line_ids:
            line.copy({"book_id": revision.id})
        revision._audit("revision_created")
        return {
            "type": "ir.actions.act_window",
            "res_model": "a1.budget.book",
            "res_id": revision.id,
            "view_mode": "form",
        }


class A1BudgetLine(models.Model):
    _name = "a1.budget.line"
    _description = "A1 Budget Line"
    _order = "period_start, reporting_account_code, id"

    book_id = fields.Many2one("a1.budget.book", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="book_id.company_id", store=True, index=True)
    currency_id = fields.Many2one(related="book_id.currency_id", store=True)
    period_start = fields.Date(required=True, index=True)
    period_end = fields.Date(required=True, index=True)
    reporting_account_code = fields.Char(required=True, index=True)
    flow_type = fields.Selection(
        [
            ("income", "Income"),
            ("expense", "Expense"),
            ("cash_in", "Cash inflow"),
            ("cash_out", "Cash outflow"),
            ("balance", "Balance target"),
        ],
        required=True,
        default="expense",
        index=True,
    )
    actual_sign = fields.Selection(
        [
            ("debit_minus_credit", "Debit minus credit"),
            ("credit_minus_debit", "Credit minus debit"),
        ],
        required=True,
        default="debit_minus_credit",
    )
    department = fields.Char(index=True)
    project = fields.Char(index=True)
    partner_code = fields.Char(index=True)
    product_code = fields.Char(index=True)
    location_code = fields.Char(index=True)
    dimension_key = fields.Char(
        compute="_compute_dimension_key",
        store=True,
        precompute=True,
        required=True,
        index=True,
    )
    budget_amount = fields.Monetary(required=True, currency_field="currency_id")
    driver = fields.Char(help="Value driver or assumption reference; do not store source credentials or raw evidence here.")
    actual_amount = fields.Monetary(compute="_compute_variance", currency_field="currency_id")
    variance_amount = fields.Monetary(compute="_compute_variance", currency_field="currency_id")
    variance_percent = fields.Float(compute="_compute_variance")
    variance_direction = fields.Selection(
        [("favorable", "Favorable"), ("unfavorable", "Unfavorable"), ("neutral", "Neutral")],
        compute="_compute_variance",
    )
    actual_source_batch_count = fields.Integer(compute="_compute_variance")

    _line_unique = models.Constraint(
        "UNIQUE (book_id, period_start, period_end, reporting_account_code, dimension_key, flow_type)",
        "This budget grain already exists in the version.",
    )

    @api.depends("department", "project", "partner_code", "product_code", "location_code")
    def _compute_dimension_key(self):
        for line in self:
            payload = {
                "department": line.department or "",
                "location": line.location_code or "",
                "partner": line.partner_code or "",
                "product": line.product_code or "",
                "project": line.project or "",
            }
            line.dimension_key = hashlib.sha256(
                json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
            ).hexdigest()

    @api.constrains("period_start", "period_end", "budget_amount")
    def _check_values(self):
        for line in self:
            if line.period_start and line.period_end and line.period_start > line.period_end:
                raise ValidationError(self.env._("The budget line period start must not follow its end."))
            if line.budget_amount < 0:
                raise ValidationError(self.env._("Budget line amounts use positive flow values."))
            if line.book_id and (
                line.period_start < line.book_id.horizon_start or line.period_end > line.book_id.horizon_end
            ):
                raise ValidationError(self.env._("The budget line must remain inside the plan horizon."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.user.has_group("a1_suite_budgeting.group_a1_budget_planner"):
            raise AccessError(self.env._("Budget planner access is required."))
        for vals in vals_list:
            book = self.env["a1.budget.book"].browse(vals.get("book_id")).exists()
            if not book or book.state not in {"draft", "rejected"}:
                raise AccessError(self.env._("Budget lines may be added only to a draft or rejected version."))
            if "actual_sign" not in vals:
                vals["actual_sign"] = FLOW_ACTUAL_SIGN.get(vals.get("flow_type", "expense"), "debit_minus_credit")
        return super().create(vals_list)

    def write(self, vals):
        if any(line.book_id.state not in {"draft", "rejected"} for line in self):
            raise AccessError(self.env._("Submitted and approved budget lines are immutable."))
        if "flow_type" in vals and "actual_sign" not in vals:
            vals["actual_sign"] = FLOW_ACTUAL_SIGN[vals["flow_type"]]
        return super().write(vals)

    def unlink(self):
        if any(line.book_id.state not in {"draft", "rejected"} for line in self):
            raise AccessError(self.env._("Submitted and approved budget lines cannot be deleted."))
        return super().unlink()

    @api.depends(
        "book_id.actuals_cutoff",
        "book_id.state",
        "period_start",
        "period_end",
        "reporting_account_code",
        "actual_sign",
        "department",
        "project",
        "partner_code",
        "budget_amount",
        "flow_type",
    )
    def _compute_variance(self):
        ledger_model = self.env["a1.finance.ledger.line"]
        for line in self:
            actual_end = min(line.period_end, line.book_id.actuals_cutoff)
            domain = [
                ("company_id", "=", line.company_id.id),
                ("accounting_date", ">=", line.period_start),
                ("accounting_date", "<=", actual_end),
                ("reporting_account_code", "=", line.reporting_account_code),
                ("source_batch_id.status", "=", "imported"),
            ]
            for field_name in ("department", "project", "partner_code"):
                value = line[field_name]
                if value:
                    domain.append((field_name, "=", value))
            ledger_lines = ledger_model.search(domain)
            debit = sum(ledger_lines.mapped("amount_debit"))
            credit = sum(ledger_lines.mapped("amount_credit"))
            if line.actual_sign == "credit_minus_debit":
                actual = credit - debit
            else:
                actual = debit - credit
            variance = actual - line.budget_amount
            if not line.budget_amount:
                percent = 0.0
            else:
                percent = variance / line.budget_amount * 100.0
            if not variance:
                direction = "neutral"
            elif line.flow_type in {"expense", "cash_out"}:
                direction = "favorable" if variance < 0 else "unfavorable"
            elif line.flow_type in {"income", "cash_in"}:
                direction = "favorable" if variance > 0 else "unfavorable"
            else:
                direction = "neutral"
            line.actual_amount = actual
            line.variance_amount = variance
            line.variance_percent = percent
            line.variance_direction = direction
            line.actual_source_batch_count = len(ledger_lines.mapped("source_batch_id"))


class A1BudgetAuditEvent(models.Model):
    _name = "a1.budget.audit.event"
    _description = "A1 Budget Workflow Audit Event"
    _order = "event_at desc, id desc"

    book_id = fields.Many2one("a1.budget.book", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one("res.company", required=True, index=True)
    event_type = fields.Selection(
        [
            ("submitted", "Submitted"),
            ("rejected", "Rejected"),
            ("reopened", "Reopened"),
            ("approved", "Approved"),
            ("superseded", "Superseded"),
            ("revision_created", "Revision created"),
        ],
        required=True,
        index=True,
    )
    actor_id = fields.Many2one("res.users", required=True, ondelete="restrict")
    event_at = fields.Datetime(required=True, default=fields.Datetime.now, readonly=True)
    content_hash = fields.Char(readonly=True, index=True)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get("a1_budget_audit"):
            raise AccessError(self.env._("Budget audit events are created only by the governed workflow."))
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(self.env._("Budget audit events are immutable."))

    def unlink(self):
        raise AccessError(self.env._("Budget audit events are immutable."))


class TierDefinition(models.Model):
    _inherit = "tier.definition"

    @api.model
    def _get_tier_validation_model_names(self):
        names = super()._get_tier_validation_model_names()
        if "a1.budget.book" not in names:
            names.append("a1.budget.book")
        return names
