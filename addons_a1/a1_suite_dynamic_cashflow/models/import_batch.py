from __future__ import annotations

import base64
import hashlib

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from ..lib import parse_cashflow_workbook


class A1CashflowImportBatch(models.Model):
    _name = "a1.cashflow.import.batch"
    _description = "A1 Cash-Flow Workbook Evidence Batch"
    _order = "imported_at desc, id desc"

    plan_id = fields.Many2one("a1.cashflow.plan", required=True, ondelete="restrict", index=True)
    company_id = fields.Many2one(related="plan_id.company_id", store=True, index=True)
    profile = fields.Selection(
        [("creditor", "Creditor calendar"), ("loan", "Loan schedule"), ("both", "Creditor and loan schedules")],
        required=True,
        default="both",
        index=True,
    )
    file_name = fields.Char(required=True)
    file_data = fields.Binary(
        required=True,
        attachment=True,
        groups="a1_suite_dynamic_cashflow.group_a1_cashflow_evidence_owner",
    )
    file_hash = fields.Char(required=True, readonly=True, index=True)
    creditor_sheet = fields.Char()
    loan_sheet = fields.Char()
    status = fields.Selection(
        [("staged", "Staged"), ("parsed", "Parsed"), ("quarantined", "Quarantined")],
        required=True,
        default="staged",
        readonly=True,
        index=True,
    )
    imported_by = fields.Many2one("res.users", required=True, default=lambda self: self.env.user, readonly=True)
    imported_at = fields.Datetime(required=True, default=fields.Datetime.now, readonly=True)
    event_count = fields.Integer(readonly=True)
    facility_count = fields.Integer(readonly=True)
    issue_count = fields.Integer(readonly=True)
    issue_ids = fields.One2many("a1.cashflow.import.issue", "batch_id", readonly=True)

    _batch_unique = models.Constraint(
        "UNIQUE (plan_id, profile, file_hash)",
        "This workbook has already been staged for the cash-flow plan and profile.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.user.has_group("a1_suite_budgeting.group_a1_budget_planner"):
            raise AccessError(self.env._("Planning access is required."))
        for vals in vals_list:
            plan = self.env["a1.cashflow.plan"].browse(vals.get("plan_id")).exists()
            if not plan or plan.state not in {"draft", "rejected"}:
                raise AccessError(self.env._("Workbook evidence may be staged only for a draft or rejected plan."))
            try:
                content = base64.b64decode(vals.get("file_data") or "", validate=True)
            except (ValueError, TypeError) as exc:
                raise UserError(self.env._("The workbook attachment is not valid base64 data.")) from exc
            if not content:
                raise UserError(self.env._("A workbook attachment is required."))
            vals["file_hash"] = hashlib.sha256(content).hexdigest()
        return super().create(vals_list)

    def write(self, vals):
        if {"file_name", "file_data", "file_hash", "profile", "plan_id"} & set(vals):
            raise AccessError(self.env._("Staged workbook evidence is immutable."))
        if not self.env.context.get("a1_cashflow_import"):
            raise AccessError(self.env._("Workbook batch state is controlled by the deterministic importer."))
        return super().write(vals)

    def unlink(self):
        if not self.env.user.has_group("a1_suite_dynamic_cashflow.group_a1_cashflow_evidence_owner"):
            raise AccessError(self.env._("Only an evidence owner may delete an unparsed workbook batch."))
        if any(batch.status != "staged" for batch in self):
            raise AccessError(self.env._("Parsed and quarantined workbook evidence cannot be deleted."))
        return super().unlink()

    def _issue(self, code, severity, sheet, row, field_name, message):
        self.ensure_one()
        fingerprint = hashlib.sha256(
            "\x1f".join(
                [
                    str(self.company_id.id),
                    str(self.plan_id.id),
                    self.profile,
                    self.file_hash,
                    sheet or "",
                    str(row or 0),
                    field_name or "",
                    code,
                ]
            ).encode("utf-8")
        ).hexdigest()
        existing = self.env["a1.cashflow.import.issue"].sudo().search(
            [("fingerprint", "=", fingerprint)],
            limit=1,
        )
        if existing:
            return existing
        return self.env["a1.cashflow.import.issue"].sudo().with_context(a1_cashflow_issue=True).create(
            {
                "batch_id": self.id,
                "plan_id": self.plan_id.id,
                "company_id": self.company_id.id,
                "code": code,
                "severity": severity,
                "source_sheet": sheet or "",
                "source_row": row or 0,
                "source_field": field_name or "",
                "message": message,
                "fingerprint": fingerprint,
            }
        )

    def action_parse(self):
        self.ensure_one()
        if self.status != "staged":
            return True
        if self.plan_id.state not in {"draft", "rejected"}:
            raise AccessError(self.env._("The target cash-flow plan is no longer editable."))
        content = base64.b64decode(self.file_data)
        try:
            result = parse_cashflow_workbook(
                content,
                profile=self.profile,
                creditor_sheet=self.creditor_sheet or None,
                loan_sheet=self.loan_sheet or None,
            )
        except ValueError as exc:
            code = str(exc) if str(exc).startswith("workbook_") else "workbook_parse_failed"
            self._issue(
                code,
                "blocking",
                "",
                0,
                "workbook",
                self.env._("The workbook failed deterministic container or schema validation."),
            )
            self.with_context(a1_cashflow_import=True).write(
                {"status": "quarantined", "issue_count": 1}
            )
            return True

        for issue in result.issues:
            self._issue(
                issue.code,
                issue.severity,
                issue.sheet,
                issue.row,
                issue.field,
                issue.message,
            )

        currencies = {
            currency.name: currency
            for currency in self.env["res.currency"].search(
                [("name", "in", sorted({item.currency for item in result.facilities} | {item.currency for item in result.events}))]
            )
        }
        facility_map = {}
        for facility in result.facilities:
            currency = currencies.get(facility.currency)
            if not currency:
                self._issue(
                    "currency_not_installed",
                    "blocking",
                    facility.source_sheet,
                    facility.source_row,
                    "currency",
                    self.env._("The source currency is not installed in A1 Suite."),
                )
                continue
            record = self.env["a1.cashflow.facility"].search(
                [
                    ("plan_id", "=", self.plan_id.id),
                    ("source_identity", "=", facility.source_identity),
                    ("source_version", "=", facility.source_version),
                ],
                limit=1,
            )
            if not record:
                record = self.env["a1.cashflow.facility"].with_context(a1_cashflow_import=True).create(
                    {
                        "plan_id": self.plan_id.id,
                        "source_identity": facility.source_identity,
                        "source_version": facility.source_version,
                        "lender": facility.lender,
                        "borrower": facility.borrower,
                        "operation_code": facility.operation_code,
                        "contract_reference": facility.contract_reference,
                        "interest_rate": float(facility.interest_rate),
                        "currency_id": currency.id,
                        "issue_date": facility.issue_date,
                        "maturity_date": facility.maturity_date,
                        "original_principal": float(facility.original_principal or 0),
                    }
                )
            facility_map[facility.source_identity] = record

        event_vals = []
        for event in result.events:
            currency = currencies.get(event.currency)
            if not currency:
                self._issue(
                    "currency_not_installed",
                    "blocking",
                    event.source_sheet,
                    event.source_row,
                    "currency",
                    self.env._("The source currency is not installed in A1 Suite."),
                )
                continue
            if self.env["a1.cashflow.plan.line"].search_count(
                [
                    ("plan_id", "=", self.plan_id.id),
                    ("source_type", "=", event.source_kind),
                    ("source_identity", "=", event.source_identity),
                    ("source_version", "=", event.source_version),
                ]
            ):
                continue
            event_vals.append(
                {
                    "plan_id": self.plan_id.id,
                    "source_type": event.source_kind,
                    "source_identity": event.source_identity,
                    "source_version": event.source_version,
                    "event_date": event.event_date,
                    "direction": event.direction,
                    "amount_currency": float(event.amount_currency),
                    "currency_id": currency.id,
                    "fx_rate": float(event.fx_rate),
                    "counterparty": event.counterparty,
                    "purpose": event.purpose,
                    "document_reference": event.document_reference,
                    "bucket_precision": event.bucket_precision,
                    "status": "valid",
                    "facility_id": facility_map.get(event.facility_identity, False).id
                    if facility_map.get(event.facility_identity)
                    else False,
                    "import_batch_id": self.id,
                }
            )
        if event_vals:
            self.env["a1.cashflow.plan.line"].with_context(a1_cashflow_import=True).create(event_vals)

        issue_model = self.env["a1.cashflow.import.issue"].sudo()
        blocking = issue_model.search_count(
            [("batch_id", "=", self.id), ("severity", "=", "blocking")]
        )
        issue_count = issue_model.search_count([("batch_id", "=", self.id)])
        self.with_context(a1_cashflow_import=True).write(
            {
                "status": "quarantined" if blocking else "parsed",
                "event_count": len(event_vals),
                "facility_count": len(facility_map),
                "issue_count": issue_count,
            }
        )
        self.plan_id._invalidate_reconciliation()
        return True


class A1CashflowImportIssue(models.Model):
    _name = "a1.cashflow.import.issue"
    _description = "A1 Cash-Flow Import Issue"
    _order = "severity desc, source_sheet, source_row, code, id"

    batch_id = fields.Many2one("a1.cashflow.import.batch", required=True, ondelete="cascade", index=True)
    plan_id = fields.Many2one("a1.cashflow.plan", required=True, ondelete="cascade", index=True)
    company_id = fields.Many2one("res.company", required=True, index=True)
    severity = fields.Selection(
        [("warning", "Warning"), ("blocking", "Blocking")],
        required=True,
        index=True,
    )
    code = fields.Char(required=True, index=True)
    source_sheet = fields.Char()
    source_row = fields.Integer()
    source_field = fields.Char()
    message = fields.Char(required=True)
    fingerprint = fields.Char(required=True, readonly=True, index=True)

    _fingerprint_unique = models.Constraint(
        "UNIQUE (fingerprint)",
        "This deterministic cash-flow issue already exists.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get("a1_cashflow_issue"):
            raise AccessError(self.env._("Cash-flow import issues are created only by deterministic validation."))
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(self.env._("Cash-flow import issues are immutable."))

    def unlink(self):
        raise AccessError(self.env._("Cash-flow import issues are immutable."))
