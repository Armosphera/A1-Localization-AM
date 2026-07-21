from __future__ import annotations

import calendar
import hashlib
import json
import uuid
from datetime import timedelta
from decimal import Decimal

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from .api_projection import _bank_api_internal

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


class A1CashflowPlan(models.Model):
    _name = "a1.cashflow.plan"
    _description = "A1 Dynamic Cash-Flow Plan"
    _inherit = ["tier.validation", "mail.thread", "mail.activity.mixin"]
    _order = "horizon_start desc, plan_code, version_no desc"
    _tier_validation_manual_config = False
    _state_from = ["submitted"]
    _state_to = ["approved"]
    _cancel_state = "rejected"

    name = fields.Char(required=True, tracking=True)
    plan_code = fields.Char(required=True, index=True, tracking=True)
    version_no = fields.Integer(required=True, default=1, readonly=True, index=True)
    parent_version_id = fields.Many2one("a1.cashflow.plan", readonly=True, ondelete="restrict")
    revision_ids = fields.One2many("a1.cashflow.plan", "parent_version_id", readonly=True)
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    company_currency_id = fields.Many2one(
        related="company_id.currency_id",
        store=True,
        string="Company Currency",
    )
    horizon_start = fields.Date(required=True, tracking=True)
    horizon_end = fields.Date(required=True, tracking=True)
    granularity = fields.Selection(
        [("day", "Day"), ("week", "Week"), ("month", "Month")],
        required=True,
        default="week",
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
        default="13w",
    )
    opening_balance = fields.Monetary(required=True, currency_field="company_currency_id")
    minimum_liquidity = fields.Monetary(currency_field="company_currency_id")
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
        readonly=True,
        tracking=True,
        index=True,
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
    reconciled_content_hash = fields.Char(readonly=True, copy=False)
    reconciliation_hash = fields.Char(readonly=True, index=True, copy=False)
    reconciled_at = fields.Datetime(readonly=True, copy=False)
    closing_balance = fields.Monetary(readonly=True, currency_field="company_currency_id", copy=False)
    minimum_projected_balance = fields.Monetary(
        readonly=True,
        currency_field="company_currency_id",
        copy=False,
    )
    liquidity_gap = fields.Monetary(readonly=True, currency_field="company_currency_id", copy=False)
    source_freshness_at = fields.Datetime(readonly=True, copy=False)
    notes = fields.Text()
    line_ids = fields.One2many("a1.cashflow.plan.line", "plan_id", copy=False)
    facility_ids = fields.One2many("a1.cashflow.facility", "plan_id", copy=False)
    bucket_ids = fields.One2many("a1.cashflow.bucket", "plan_id", readonly=True, copy=False)
    import_batch_ids = fields.One2many("a1.cashflow.import.batch", "plan_id", readonly=True, copy=False)
    bank_batch_ids = fields.One2many("a1.cashflow.bank.batch", "plan_id", readonly=True, copy=False)
    bank_api_batch_ids = fields.One2many("a1.cashflow.bank.api.batch", "plan_id", readonly=True, copy=False)
    audit_event_ids = fields.One2many("a1.cashflow.audit.event", "plan_id", readonly=True, copy=False)
    inflow_total = fields.Monetary(compute="_compute_totals", currency_field="company_currency_id")
    outflow_total = fields.Monetary(compute="_compute_totals", currency_field="company_currency_id")

    _version_unique = models.Constraint(
        "UNIQUE (company_id, plan_code, version_no)",
        "The cash-flow plan code and version must be unique for this company.",
    )

    @api.depends("line_ids.direction", "line_ids.amount_company_currency", "line_ids.status")
    def _compute_totals(self):
        for plan in self:
            valid = plan.line_ids.filtered(lambda line: line.status == "valid")
            plan.inflow_total = sum(valid.filtered(lambda line: line.direction == "inflow").mapped("amount_company_currency"))
            plan.outflow_total = sum(valid.filtered(lambda line: line.direction == "outflow").mapped("amount_company_currency"))

    @api.constrains("horizon_start", "horizon_end")
    def _check_horizon(self):
        for plan in self:
            if plan.horizon_start and plan.horizon_end and plan.horizon_start > plan.horizon_end:
                raise ValidationError(self.env._("The cash-flow horizon start must not follow its end."))
            if plan.horizon_start and plan.horizon_end and (plan.horizon_end - plan.horizon_start).days > 3_660:
                raise ValidationError(self.env._("A cash-flow plan cannot exceed ten years."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.user.has_group("a1_suite_budgeting.group_a1_budget_planner"):
            raise AccessError(self.env._("Planning access is required."))
        return super().create(vals_list)

    def write(self, vals):
        if "state" in vals and not self.env.context.get("a1_cashflow_transition"):
            raise AccessError(self.env._("Use the governed cash-flow workflow to change state."))
        business_fields = set(vals) - MAIL_WRITE_FIELDS
        if business_fields and any(plan.state in {"approved", "superseded"} for plan in self):
            if not self.env.context.get("a1_cashflow_transition"):
                raise AccessError(self.env._("Approved and superseded cash-flow plans are immutable."))
        return super().write(vals)

    def unlink(self):
        if not self.env.user.has_group("a1_suite_budgeting.group_a1_budget_owner"):
            raise AccessError(self.env._("Only a planning owner may delete a draft cash-flow plan."))
        if any(plan.state not in {"draft", "rejected"} for plan in self):
            raise AccessError(self.env._("Submitted, approved, and superseded cash-flow plans cannot be deleted."))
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
        self.env["a1.cashflow.audit.event"].sudo().with_context(a1_cashflow_audit=True).create(
            {
                "plan_id": self.id,
                "company_id": self.company_id.id,
                "event_type": event_type,
                "actor_id": self.env.uid,
                "content_hash": content_hash or self.immutable_hash,
            }
        )

    def _content_payload(self):
        self.ensure_one()
        lines = []
        for line in self.line_ids.sorted(
            key=lambda item: (
                item.event_date,
                item.source_type,
                item.source_identity,
                item.source_version,
            )
        ):
            lines.append(
                {
                    "event_date": fields.Date.to_string(line.event_date),
                    "source_type": line.source_type,
                    "source_identity": line.source_identity,
                    "source_version": line.source_version,
                    "source_content_hash": line.source_content_hash,
                    "direction": line.direction,
                    "amount_currency": _decimal_text(line.amount_currency),
                    "currency": line.currency_id.name,
                    "fx_rate": _decimal_text(line.fx_rate),
                    "amount_company_currency": _decimal_text(line.amount_company_currency),
                    "status": line.status,
                    "facility_identity": line.facility_id.source_identity or "",
                }
            )
        return {
            "schema_version": 1,
            "company_id": self.company_id.id,
            "company_currency": self.company_currency_id.name,
            "plan_code": self.plan_code,
            "version_no": self.version_no,
            "horizon_start": fields.Date.to_string(self.horizon_start),
            "horizon_end": fields.Date.to_string(self.horizon_end),
            "granularity": self.granularity,
            "rolling_window": self.rolling_window,
            "opening_balance": _decimal_text(self.opening_balance),
            "minimum_liquidity": _decimal_text(self.minimum_liquidity),
            "lines": lines,
        }

    def _content_hash(self):
        self.ensure_one()
        return hashlib.sha256(
            json.dumps(
                self._content_payload(),
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()

    def _invalidate_reconciliation(self):
        for plan in self.filtered(lambda item: item.state in {"draft", "rejected"}):
            plan.with_context(a1_cashflow_transition=True).write(
                {
                    "reconciled_content_hash": False,
                    "reconciliation_hash": False,
                    "reconciled_at": False,
                    "closing_balance": 0,
                    "minimum_projected_balance": 0,
                    "liquidity_gap": 0,
                    "source_freshness_at": False,
                }
            )
            plan.bucket_ids.sudo().with_context(a1_cashflow_bucket=True).unlink()

    def _blocking_issues(self):
        self.ensure_one()
        return self.env["a1.cashflow.import.issue"].sudo().search_count(
            [("plan_id", "=", self.id), ("severity", "=", "blocking")]
        ) + self.env["a1.cashflow.bank.issue"].sudo().search_count(
            [("plan_id", "=", self.id), ("severity", "=", "blocking")]
        ) + self.env["a1.cashflow.bank.api.issue"].sudo().search_count(
            [("plan_id", "=", self.id), ("severity", "=", "blocking")]
        )

    def _bucket_ranges(self):
        self.ensure_one()
        cursor = self.horizon_start
        while cursor <= self.horizon_end:
            if self.granularity == "day":
                bucket_end = cursor
            elif self.granularity == "week":
                bucket_end = min(cursor + timedelta(days=6), self.horizon_end)
            else:
                bucket_end = min(
                    cursor.replace(day=calendar.monthrange(cursor.year, cursor.month)[1]),
                    self.horizon_end,
                )
            yield cursor, bucket_end
            cursor = bucket_end + timedelta(days=1)

    def action_reconcile(self):
        for plan in self:
            if plan.state not in {"draft", "rejected"}:
                raise UserError(self.env._("Only a draft or rejected cash-flow plan may be reconciled."))
            unresolved_lines = plan.line_ids.filtered(
                lambda line: line.status == "quarantined" and line.issue_code != "bank_api_superseded"
            )
            if plan._blocking_issues() or unresolved_lines:
                raise ValidationError(self.env._("Resolve all blocking cash-flow issues before reconciliation."))
            in_horizon = plan.line_ids.filtered(
                lambda line: plan.horizon_start <= line.event_date <= plan.horizon_end and line.status == "valid"
            )
            if not in_horizon:
                raise ValidationError(self.env._("At least one valid cash-flow event is required in the horizon."))
            plan.bucket_ids.sudo().with_context(a1_cashflow_bucket=True).unlink()
            running = plan.opening_balance
            minimum_balance = running
            bucket_payload = []
            for bucket_start, bucket_end in plan._bucket_ranges():
                lines = in_horizon.filtered(lambda line: bucket_start <= line.event_date <= bucket_end)
                inflow = sum(lines.filtered(lambda line: line.direction == "inflow").mapped("amount_company_currency"))
                outflow = sum(lines.filtered(lambda line: line.direction == "outflow").mapped("amount_company_currency"))
                opening = running
                closing = opening + inflow - outflow
                gap = max(0, plan.minimum_liquidity - closing)
                payload = {
                    "bucket_start": fields.Date.to_string(bucket_start),
                    "bucket_end": fields.Date.to_string(bucket_end),
                    "opening": _decimal_text(opening),
                    "inflow": _decimal_text(inflow),
                    "outflow": _decimal_text(outflow),
                    "closing": _decimal_text(closing),
                    "gap": _decimal_text(gap),
                }
                bucket_hash = hashlib.sha256(
                    json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
                ).hexdigest()
                self.env["a1.cashflow.bucket"].sudo().with_context(a1_cashflow_bucket=True).create(
                    {
                        "plan_id": plan.id,
                        "company_id": plan.company_id.id,
                        "bucket_start": bucket_start,
                        "bucket_end": bucket_end,
                        "opening_balance": opening,
                        "inflow": inflow,
                        "outflow": outflow,
                        "closing_balance": closing,
                        "liquidity_gap": gap,
                        "content_hash": bucket_hash,
                    }
                )
                bucket_payload.append(payload)
                running = closing
                minimum_balance = min(minimum_balance, closing)
            content_hash = plan._content_hash()
            reconciliation_hash = hashlib.sha256(
                json.dumps(
                    {"content_hash": content_hash, "buckets": bucket_payload},
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8")
            ).hexdigest()
            freshness_values = [
                value
                for value in plan.import_batch_ids.mapped("imported_at")
                + plan.bank_batch_ids.mapped("imported_at")
                + plan.bank_api_batch_ids.filtered(lambda batch: batch.status == "projected").mapped("projected_at")
                if value
            ]
            freshness = max(freshness_values) if freshness_values else False
            plan.with_context(a1_cashflow_transition=True).write(
                {
                    "reconciled_content_hash": content_hash,
                    "reconciliation_hash": reconciliation_hash,
                    "reconciled_at": fields.Datetime.now(),
                    "closing_balance": running,
                    "minimum_projected_balance": minimum_balance,
                    "liquidity_gap": max(0, plan.minimum_liquidity - minimum_balance),
                    "source_freshness_at": freshness,
                }
            )
            plan._audit("reconciled", reconciliation_hash)
        return True

    def action_submit(self):
        for plan in self:
            if plan.state not in {"draft", "rejected"}:
                raise UserError(self.env._("Only a draft or rejected cash-flow plan may be submitted."))
            content_hash = plan._content_hash()
            if not plan.reconciliation_hash or plan.reconciled_content_hash != content_hash:
                raise ValidationError(self.env._("Reconcile the current cash-flow content before submission."))
            if plan._blocking_issues():
                raise ValidationError(self.env._("Resolve all blocking cash-flow issues before submission."))
            plan.with_context(a1_cashflow_transition=True).write(
                {
                    "state": "submitted",
                    "submitted_by": self.env.uid,
                    "submitted_at": fields.Datetime.now(),
                    "approved_by": False,
                    "approved_at": False,
                    "immutable_hash": content_hash,
                }
            )
            if plan.review_ids:
                plan.restart_validation()
            plan.request_validation()
            plan._audit("submitted", content_hash)
        return True

    def action_mark_rejected(self):
        if not self.env.user.has_group("a1_suite_budgeting.group_a1_budget_reviewer"):
            raise AccessError(self.env._("Planning reviewer access is required."))
        for plan in self:
            if plan.state != "submitted" or plan.validation_status != "rejected":
                raise UserError(self.env._("Reject the pending tier review before returning this cash-flow plan."))
            plan.with_context(a1_cashflow_transition=True).write({"state": "rejected"})
            plan._audit("rejected")
        return True

    def action_reopen(self):
        for plan in self:
            if plan.state != "rejected":
                raise UserError(self.env._("Only a rejected cash-flow plan may be reopened."))
            plan.with_context(a1_cashflow_transition=True).write(
                {
                    "state": "draft",
                    "immutable_hash": False,
                    "submitted_by": False,
                    "submitted_at": False,
                }
            )
            plan._audit("reopened")
        return True

    def action_approve(self):
        if not self.env.user.has_group("a1_suite_budgeting.group_a1_budget_owner"):
            raise AccessError(self.env._("Only a planning owner may grant final approval."))
        for plan in self:
            if plan.state != "submitted" or plan.validation_status != "validated":
                raise UserError(self.env._("The cash-flow plan must complete tier validation before owner approval."))
            content_hash = plan._content_hash()
            if content_hash != plan.immutable_hash or content_hash != plan.reconciled_content_hash:
                raise ValidationError(self.env._("The submitted cash-flow content changed; reconcile and submit it again."))
            plan.with_context(a1_cashflow_transition=True).write(
                {
                    "state": "approved",
                    "approved_by": self.env.uid,
                    "approved_at": fields.Datetime.now(),
                }
            )
            plan._audit("approved", content_hash)
            parent = plan.parent_version_id
            if parent and parent.state == "approved":
                parent.with_context(a1_cashflow_transition=True).write({"state": "superseded"})
                parent._audit("superseded", parent.immutable_hash)
        return True

    def action_create_revision(self):
        self.ensure_one()
        if not self.env.user.has_group("a1_suite_budgeting.group_a1_budget_owner"):
            raise AccessError(self.env._("Only a planning owner may create a cash-flow revision."))
        if self.state != "approved":
            raise UserError(self.env._("A revision must start from an approved cash-flow plan."))
        latest = self.search(
            [("company_id", "=", self.company_id.id), ("plan_code", "=", self.plan_code)],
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
                "reconciled_content_hash": False,
                "reconciliation_hash": False,
                "reconciled_at": False,
                "line_ids": False,
                "facility_ids": False,
                "bucket_ids": False,
                "review_ids": False,
            }
        )
        facility_map = {}
        for facility in self.facility_ids:
            copied = facility.with_context(a1_cashflow_import=True).copy({"plan_id": revision.id})
            facility_map[facility.id] = copied.id
        for line in self.line_ids:
            line.with_context(a1_cashflow_import=True).copy(
                {
                    "plan_id": revision.id,
                    "facility_id": facility_map.get(line.facility_id.id, False),
                }
            )
        revision._audit("revision_created")
        return {
            "type": "ir.actions.act_window",
            "res_model": "a1.cashflow.plan",
            "res_id": revision.id,
            "view_mode": "form",
        }


class A1CashflowPlanLine(models.Model):
    _name = "a1.cashflow.plan.line"
    _description = "A1 Cash-Flow Event"
    _order = "event_date, direction, id"

    plan_id = fields.Many2one("a1.cashflow.plan", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="plan_id.company_id", store=True, index=True)
    company_currency_id = fields.Many2one(
        related="plan_id.company_currency_id",
        store=True,
        string="Company Currency",
    )
    source_type = fields.Selection(
        [
            ("manual_assumption", "Manual approved assumption"),
            ("budget_assumption", "Budget assumption"),
            ("creditor_schedule", "Creditor schedule"),
            ("loan_installment", "Loan installment"),
            ("external_finance", "Accepted external finance"),
            ("bank_actual", "Bank actual"),
        ],
        required=True,
        default="manual_assumption",
        index=True,
    )
    source_identity = fields.Char(
        required=True,
        default=lambda self: f"manual:{uuid.uuid4().hex}",
        index=True,
    )
    source_version = fields.Char(required=True, default="1", index=True)
    source_content_hash = fields.Char(compute="_compute_source_content_hash", store=True, index=True)
    event_date = fields.Date(required=True, index=True)
    direction = fields.Selection(
        [("inflow", "Inflow"), ("outflow", "Outflow")],
        required=True,
        index=True,
    )
    amount_currency = fields.Monetary(required=True, currency_field="currency_id")
    currency_id = fields.Many2one(
        "res.currency",
        required=True,
        default=lambda self: self.env.company.currency_id,
    )
    fx_rate = fields.Float(required=True, default=1.0, digits=(18, 8))
    amount_company_currency = fields.Monetary(
        compute="_compute_amount_company_currency",
        store=True,
        currency_field="company_currency_id",
    )
    counterparty = fields.Char(index=True)
    purpose = fields.Char()
    document_reference = fields.Char(index=True)
    reporting_account_code = fields.Char(index=True)
    department = fields.Char(index=True)
    project = fields.Char(index=True)
    product_code = fields.Char(index=True)
    location_code = fields.Char(index=True)
    warehouse_code = fields.Char(index=True)
    bucket_precision = fields.Selection(
        [("exact", "Exact date"), ("day", "Day"), ("week", "Week"), ("month", "Month"), ("year", "Year")],
        required=True,
        default="exact",
    )
    status = fields.Selection(
        [("valid", "Valid"), ("quarantined", "Quarantined")],
        required=True,
        default="valid",
        index=True,
    )
    issue_code = fields.Char(readonly=True)
    facility_id = fields.Many2one("a1.cashflow.facility", ondelete="restrict", index=True)
    import_batch_id = fields.Many2one("a1.cashflow.import.batch", ondelete="restrict", index=True)
    bank_transaction_id = fields.Many2one("a1.cashflow.bank.transaction", ondelete="restrict", index=True)
    bank_api_transaction_version_id = fields.Many2one(
        "a1.cashflow.bank.api.transaction.version",
        ondelete="restrict",
        index=True,
    )

    _source_unique = models.Constraint(
        "UNIQUE (plan_id, source_type, source_identity, source_version)",
        "This cash-flow source event is already present in the plan.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get("a1_cashflow_import") and not _bank_api_internal(self.env) and not self.env.user.has_group(
            "a1_suite_budgeting.group_a1_budget_planner"
        ):
            raise AccessError(self.env._("Planning access is required."))
        for vals in vals_list:
            if vals.get("source_type") == "bank_actual" and not _bank_api_internal(self.env):
                raise AccessError(self.env._("Bank actuals are created only by deterministic bank projection."))
            plan = self.env["a1.cashflow.plan"].browse(vals.get("plan_id")).exists()
            if not plan or plan.state not in {"draft", "rejected"}:
                raise AccessError(self.env._("Cash-flow events may be added only to a draft or rejected plan."))
            if not vals.get("source_identity") and vals.get("source_type", "manual_assumption") == "manual_assumption":
                vals["source_identity"] = f"manual:{uuid.uuid4().hex}"
        records = super().create(vals_list)
        records.mapped("plan_id")._invalidate_reconciliation()
        return records

    def write(self, vals):
        if (
            (any(line.source_type == "bank_actual" for line in self) or vals.get("source_type") == "bank_actual")
            and not _bank_api_internal(self.env)
        ):
            raise AccessError(self.env._("Derived bank actuals are changed only by deterministic bank projection."))
        if any(line.plan_id.state not in {"draft", "rejected"} for line in self):
            raise AccessError(self.env._("Submitted and approved cash-flow events are immutable."))
        result = super().write(vals)
        self.mapped("plan_id")._invalidate_reconciliation()
        return result

    def unlink(self):
        if any(line.source_type == "bank_actual" for line in self) and not _bank_api_internal(self.env):
            raise AccessError(self.env._("Derived bank actuals cannot be deleted."))
        if any(line.plan_id.state not in {"draft", "rejected"} for line in self):
            raise AccessError(self.env._("Submitted and approved cash-flow events cannot be deleted."))
        plans = self.mapped("plan_id")
        result = super().unlink()
        plans._invalidate_reconciliation()
        return result

    @api.constrains("amount_currency", "fx_rate", "source_identity", "source_version")
    def _check_values(self):
        for line in self:
            if line.amount_currency <= 0:
                raise ValidationError(self.env._("Cash-flow event amounts must be positive."))
            if line.fx_rate <= 0:
                raise ValidationError(self.env._("Cash-flow event FX rates must be positive."))
            if len(line.source_identity or "") > 200 or len(line.source_version or "") > 128:
                raise ValidationError(self.env._("Cash-flow source identities are too long."))

    @api.depends("amount_currency", "fx_rate")
    def _compute_amount_company_currency(self):
        for line in self:
            line.amount_company_currency = line.amount_currency * line.fx_rate

    @api.depends(
        "source_type",
        "source_identity",
        "source_version",
        "event_date",
        "direction",
        "amount_currency",
        "currency_id",
        "fx_rate",
        "counterparty",
        "purpose",
        "document_reference",
    )
    def _compute_source_content_hash(self):
        for line in self:
            payload = {
                "amount": _decimal_text(line.amount_currency),
                "counterparty": line.counterparty or "",
                "currency": line.currency_id.name or "",
                "date": fields.Date.to_string(line.event_date),
                "direction": line.direction or "",
                "document": line.document_reference or "",
                "fx_rate": _decimal_text(line.fx_rate),
                "purpose": line.purpose or "",
                "source_identity": line.source_identity or "",
                "source_type": line.source_type or "",
                "source_version": line.source_version or "",
            }
            line.source_content_hash = hashlib.sha256(
                json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
            ).hexdigest()


class A1CashflowFacility(models.Model):
    _name = "a1.cashflow.facility"
    _description = "A1 Loan or Lease Facility"
    _order = "lender, contract_reference, id"

    plan_id = fields.Many2one("a1.cashflow.plan", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one(related="plan_id.company_id", store=True, index=True)
    source_identity = fields.Char(required=True, index=True)
    source_version = fields.Char(required=True, index=True)
    lender = fields.Char(required=True, index=True)
    borrower = fields.Char(required=True, index=True)
    operation_code = fields.Char(index=True)
    contract_reference = fields.Char(required=True, index=True)
    interest_rate = fields.Float(digits=(12, 6))
    currency_id = fields.Many2one("res.currency", required=True)
    issue_date = fields.Date()
    maturity_date = fields.Date()
    original_principal = fields.Monetary(currency_field="currency_id")
    installment_ids = fields.One2many("a1.cashflow.plan.line", "facility_id", readonly=True)

    _source_unique = models.Constraint(
        "UNIQUE (plan_id, source_identity, source_version)",
        "This facility source version is already present in the plan.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get("a1_cashflow_import") and not self.env.user.has_group(
            "a1_suite_budgeting.group_a1_budget_planner"
        ):
            raise AccessError(self.env._("Planning access is required."))
        for vals in vals_list:
            plan = self.env["a1.cashflow.plan"].browse(vals.get("plan_id")).exists()
            if not plan or plan.state not in {"draft", "rejected"}:
                raise AccessError(self.env._("Facilities may be added only to a draft or rejected plan."))
        return super().create(vals_list)

    def write(self, vals):
        if any(facility.plan_id.state not in {"draft", "rejected"} for facility in self):
            raise AccessError(self.env._("Submitted and approved facilities are immutable."))
        result = super().write(vals)
        self.mapped("plan_id")._invalidate_reconciliation()
        return result

    def unlink(self):
        if any(facility.plan_id.state not in {"draft", "rejected"} for facility in self):
            raise AccessError(self.env._("Submitted and approved facilities cannot be deleted."))
        plans = self.mapped("plan_id")
        result = super().unlink()
        plans._invalidate_reconciliation()
        return result


class A1CashflowBucket(models.Model):
    _name = "a1.cashflow.bucket"
    _description = "A1 Reconciled Cash-Flow Bucket"
    _order = "bucket_start, id"

    plan_id = fields.Many2one("a1.cashflow.plan", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one("res.company", required=True, index=True)
    company_currency_id = fields.Many2one(related="plan_id.company_currency_id", store=True)
    bucket_start = fields.Date(required=True, index=True)
    bucket_end = fields.Date(required=True, index=True)
    opening_balance = fields.Monetary(required=True, currency_field="company_currency_id")
    inflow = fields.Monetary(required=True, currency_field="company_currency_id")
    outflow = fields.Monetary(required=True, currency_field="company_currency_id")
    closing_balance = fields.Monetary(required=True, currency_field="company_currency_id")
    liquidity_gap = fields.Monetary(required=True, currency_field="company_currency_id")
    content_hash = fields.Char(required=True, readonly=True, index=True)

    _bucket_unique = models.Constraint(
        "UNIQUE (plan_id, bucket_start, bucket_end)",
        "This cash-flow bucket already exists.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get("a1_cashflow_bucket"):
            raise AccessError(self.env._("Cash-flow buckets are created only by reconciliation."))
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(self.env._("Reconciled cash-flow buckets are immutable."))

    def unlink(self):
        if not self.env.context.get("a1_cashflow_bucket"):
            raise AccessError(self.env._("Reconciled cash-flow buckets are immutable."))
        return super().unlink()


class A1CashflowAuditEvent(models.Model):
    _name = "a1.cashflow.audit.event"
    _description = "A1 Cash-Flow Workflow Audit Event"
    _order = "event_at desc, id desc"

    plan_id = fields.Many2one("a1.cashflow.plan", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one("res.company", required=True, index=True)
    event_type = fields.Selection(
        [
            ("reconciled", "Reconciled"),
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
        if not self.env.context.get("a1_cashflow_audit"):
            raise AccessError(self.env._("Cash-flow audit events are created only by the governed workflow."))
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(self.env._("Cash-flow audit events are immutable."))

    def unlink(self):
        raise AccessError(self.env._("Cash-flow audit events are immutable."))


class TierDefinition(models.Model):
    _inherit = "tier.definition"

    @api.model
    def _get_tier_validation_model_names(self):
        names = super()._get_tier_validation_model_names()
        if "a1.cashflow.plan" not in names:
            names.append("a1.cashflow.plan")
        return names
