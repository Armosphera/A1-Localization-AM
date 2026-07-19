from __future__ import annotations

import base64
import hashlib
from datetime import datetime, timezone
from decimal import Decimal

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from ..lib.projection_contract import (
    ProjectionContractError,
    canonical_json,
    verify_projection_bundle,
)

_BANK_API_INTERNAL_CONTEXT = "a1_bank_api_internal_token"
_BANK_API_INTERNAL_TOKEN = object()


def _bank_api_internal(env):
    return env.context.get(_BANK_API_INTERNAL_CONTEXT) is _BANK_API_INTERNAL_TOKEN


def _bank_api_context(recordset, **values):
    return recordset.with_context(
        **{
            _BANK_API_INTERNAL_CONTEXT: _BANK_API_INTERNAL_TOKEN,
            **values,
        }
    )


def _odoo_datetime(value: str) -> str:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return fields.Datetime.to_string(parsed.astimezone(timezone.utc).replace(tzinfo=None))


def _amount(value: str) -> float:
    return float(Decimal(value))


class A1CashflowBankApiBatch(models.Model):
    _name = "a1.cashflow.bank.api.batch"
    _description = "A1 Immutable Bank API Projection Batch"
    _rec_name = "bundle_name"
    _order = "imported_at desc, id desc"

    provider_id = fields.Many2one("a1.cashflow.bank.provider", required=True, ondelete="restrict", index=True)
    plan_id = fields.Many2one("a1.cashflow.plan", ondelete="restrict", index=True)
    company_id = fields.Many2one(related="provider_id.company_id", store=True, index=True)
    bundle_name = fields.Char(required=True)
    bundle_data = fields.Binary(
        required=True,
        attachment=True,
        groups="a1_suite_dynamic_cashflow.group_a1_cashflow_bank_owner",
    )
    bundle_sha256 = fields.Char(required=True, readonly=True, index=True)
    status = fields.Selection(
        [("staged", "Staged"), ("projected", "Projected"), ("quarantined", "Quarantined")],
        required=True,
        default="staged",
        readonly=True,
        index=True,
    )
    imported_by = fields.Many2one("res.users", required=True, default=lambda self: self.env.user, readonly=True)
    imported_at = fields.Datetime(required=True, default=fields.Datetime.now, readonly=True)
    projected_at = fields.Datetime(readonly=True)
    source_run_id = fields.Char(readonly=True, index=True)
    publication_key = fields.Char(readonly=True, index=True)
    raw_bundle_id = fields.Char(readonly=True, index=True)
    raw_manifest_sha256 = fields.Char(readonly=True, index=True)
    raw_content_sha256 = fields.Char(readonly=True, index=True)
    reconciliation_sha256 = fields.Char(readonly=True, index=True)
    profile_binding_sha256 = fields.Char(readonly=True, index=True)
    contract_sha256 = fields.Char(readonly=True, index=True)
    cursor_before = fields.Date(readonly=True)
    cursor_after = fields.Date(readonly=True)
    window_from = fields.Date(readonly=True)
    window_to = fields.Date(readonly=True)
    source_completed_at = fields.Datetime(readonly=True)
    manifest_json = fields.Text(
        readonly=True,
        groups="a1_suite_dynamic_cashflow.group_a1_cashflow_bank_owner",
    )
    currency_id = fields.Many2one("res.currency", readonly=True)
    debit_total = fields.Monetary(readonly=True, currency_field="currency_id")
    credit_total = fields.Monetary(readonly=True, currency_field="currency_id")
    debit_total_text = fields.Char(readonly=True)
    credit_total_text = fields.Char(readonly=True)
    account_count = fields.Integer(readonly=True)
    transaction_count = fields.Integer(readonly=True)
    reused_account_count = fields.Integer(readonly=True)
    reused_transaction_count = fields.Integer(readonly=True)
    issue_count = fields.Integer(readonly=True)
    account_link_ids = fields.One2many("a1.cashflow.bank.api.account.batch", "batch_id", readonly=True)
    transaction_link_ids = fields.One2many("a1.cashflow.bank.api.transaction.batch", "batch_id", readonly=True)
    issue_ids = fields.One2many("a1.cashflow.bank.api.issue", "batch_id", readonly=True)

    _bundle_unique = models.Constraint(
        "UNIQUE (provider_id, bundle_sha256)",
        "This signed bank projection bundle has already been staged for the provider.",
    )
    _publication_unique = models.Constraint(
        "UNIQUE (publication_key)",
        "This bank synchronization run has already been projected.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.user.has_group("a1_suite_dynamic_cashflow.group_a1_cashflow_bank_owner"):
            raise AccessError(self.env._("Bank evidence owner access is required."))
        for vals in vals_list:
            unexpected = set(vals) - {"provider_id", "plan_id", "bundle_name", "bundle_data"}
            if unexpected:
                raise AccessError(self.env._("Bank API projection state is controlled by deterministic validation."))
            provider = self.env["a1.cashflow.bank.provider"].browse(vals.get("provider_id")).exists()
            if not provider or provider.state != "api_candidate" or provider.input_mode != "api":
                raise AccessError(self.env._("A prepared read-only API projection profile is required."))
            plan = self.env["a1.cashflow.plan"].browse(vals.get("plan_id")).exists()
            if plan and (plan.company_id != provider.company_id or plan.state not in {"draft", "rejected"}):
                raise AccessError(self.env._("The target plan must be an editable plan for the provider company."))
            try:
                payload = base64.b64decode(vals.get("bundle_data") or b"", validate=True)
            except (TypeError, ValueError) as exc:
                raise UserError(self.env._("The bank projection attachment is not valid base64 data.")) from exc
            if not payload:
                raise UserError(self.env._("A signed bank projection bundle is required."))
            vals["bundle_sha256"] = hashlib.sha256(payload).hexdigest()
        return super().create(vals_list)

    def write(self, vals):
        evidence_fields = {
            "provider_id",
            "plan_id",
            "bundle_name",
            "bundle_data",
            "bundle_sha256",
            "imported_by",
            "imported_at",
        }
        if evidence_fields & set(vals):
            raise AccessError(self.env._("Staged bank API projection evidence is immutable."))
        if not _bank_api_internal(self.env):
            raise AccessError(self.env._("Bank API projection state is controlled by deterministic validation."))
        return super().write(vals)

    def unlink(self):
        raise AccessError(self.env._("Signed bank API projection evidence cannot be deleted."))

    def _issue(self, code, record_kind, source_identity, record_index, field_name, message):
        self.ensure_one()
        fingerprint = hashlib.sha256(
            "\x1f".join(
                [
                    str(self.company_id.id),
                    str(self.provider_id.id),
                    self.bundle_sha256,
                    record_kind or "bundle",
                    source_identity or "",
                    str(record_index or 0),
                    field_name or "",
                    code,
                ]
            ).encode("utf-8")
        ).hexdigest()
        existing = self.env["a1.cashflow.bank.api.issue"].sudo().search(
            [("fingerprint", "=", fingerprint)], limit=1
        )
        if existing:
            return existing
        return _bank_api_context(self.env["a1.cashflow.bank.api.issue"].sudo()).create(
            {
                "batch_id": self.id,
                "plan_id": self.plan_id.id or False,
                "company_id": self.company_id.id,
                "severity": "blocking",
                "code": code,
                "record_kind": record_kind or "bundle",
                "source_identity": source_identity or "",
                "record_index": record_index or 0,
                "source_field": field_name or "",
                "message": message,
                "fingerprint": fingerprint,
            }
        )

    def _manifest_values(self, manifest):
        currency = self.env["res.currency"].search([("name", "=", manifest["currencies"][0])], limit=1)
        return {
            "source_run_id": manifest["run_id"],
            "raw_bundle_id": manifest["raw_bundle_id"],
            "raw_manifest_sha256": manifest["raw_manifest_sha256"],
            "raw_content_sha256": manifest["raw_content_sha256"],
            "reconciliation_sha256": manifest["reconciliation_sha256"],
            "profile_binding_sha256": manifest["profile_binding_sha256"],
            "contract_sha256": manifest["contract_sha256"],
            "cursor_before": manifest["cursor_before"] or False,
            "cursor_after": manifest["cursor_after"],
            "window_from": manifest["from_date"],
            "window_to": manifest["to_date"],
            "source_completed_at": _odoo_datetime(manifest["completed_at"]),
            "manifest_json": canonical_json(manifest),
            "currency_id": currency.id if currency else False,
            "debit_total": _amount(manifest["debit_total"]),
            "credit_total": _amount(manifest["credit_total"]),
            "debit_total_text": manifest["debit_total"],
            "credit_total_text": manifest["credit_total"],
            "account_count": manifest["account_version_count"],
            "transaction_count": manifest["transaction_version_count"],
        }

    def _quarantine(self, issues, manifest=None):
        self.ensure_one()
        for issue in issues:
            self._issue(*issue)
        values = {
            "status": "quarantined",
            "issue_count": self.env["a1.cashflow.bank.api.issue"].sudo().search_count(
                [("batch_id", "=", self.id)]
            ),
            "reused_account_count": 0,
            "reused_transaction_count": 0,
        }
        if manifest:
            values.update(self._manifest_values(manifest))
        _bank_api_context(self).write(values)
        if self.plan_id:
            self.plan_id._invalidate_reconciliation()
        return True

    def action_project(self):
        self.ensure_one()
        if not self.env.user.has_group("a1_suite_dynamic_cashflow.group_a1_cashflow_bank_owner"):
            raise AccessError(self.env._("Bank evidence owner access is required."))
        if self.status != "staged":
            return True
        provider = self.provider_id
        if provider.state != "api_candidate" or provider.input_mode != "api" or provider.live_sync_enabled:
            return self._quarantine(
                [
                    (
                        "bank_api_provider_ineligible",
                        "bundle",
                        "",
                        0,
                        "provider",
                        self.env._("The bank API projection profile is not an eligible disabled candidate."),
                    )
                ]
            )
        try:
            bundle = base64.b64decode(self.bundle_data, validate=True)
            public_key, _public_key_sha256 = provider._projection_public_key()
            verified = verify_projection_bundle(
                bundle,
                expected_public_key_pem=public_key,
                expected_profile_binding_sha256=provider.profile_binding_sha256,
                expected_contract_sha256=provider.contract_sha256,
            )
        except ProjectionContractError as exc:
            return self._quarantine(
                [
                    (
                        exc.code,
                        "bundle",
                        "",
                        0,
                        "bundle",
                        self.env._("The signed bank projection bundle failed deterministic validation."),
                    )
                ]
            )

        manifest = verified.manifest
        issues = []
        expected_currency = self.company_id.currency_id.name
        if manifest["currencies"] != [expected_currency]:
            for currency_name in manifest["currencies"]:
                issues.append(
                    (
                        "bank_api_fx_rate_missing",
                        "bundle",
                        currency_name,
                        0,
                        "currency",
                        self.env._(
                            "Only company-currency bank projections may enter cash flow until exact FX evidence is approved."
                        ),
                    )
                )
        if self.plan_id and self.plan_id.state not in {"draft", "rejected"}:
            issues.append(
                (
                    "bank_api_plan_locked",
                    "bundle",
                    manifest["run_id"],
                    0,
                    "plan",
                    self.env._("The target cash-flow plan is no longer editable."),
                )
            )
        publication_key = f"{provider.id}:{manifest['run_id']}"
        if self.search_count([("publication_key", "=", publication_key)]):
            issues.append(
                (
                    "bank_api_run_already_projected",
                    "bundle",
                    manifest["run_id"],
                    0,
                    "run_id",
                    self.env._("This bank synchronization run is already projected."),
                )
            )

        account_decisions = []
        for index, record in enumerate(verified.accounts, start=1):
            payload = record["payload"]
            identity = payload["source_account_id"]
            versions = self.env["a1.cashflow.bank.api.account.version"].sudo()
            latest = versions.search(
                [("provider_id", "=", provider.id), ("source_account_id", "=", identity)],
                order="as_of desc, id desc",
                limit=1,
            )
            exact = versions.search(
                [
                    ("provider_id", "=", provider.id),
                    ("source_account_id", "=", identity),
                    ("content_hash", "=", record["content_hash"]),
                ],
                limit=1,
            )
            if exact and latest != exact:
                issues.append(
                    (
                        "bank_api_account_version_stale",
                        "account",
                        identity,
                        index,
                        "as_of",
                        self.env._("The bank account projection regressed to an older accepted version."),
                    )
                )
            elif not exact and latest and payload["as_of"] <= fields.Date.to_string(latest.as_of):
                issues.append(
                    (
                        "bank_api_account_version_ambiguous",
                        "account",
                        identity,
                        index,
                        "as_of",
                        self.env._("Changed bank account content requires a strictly newer as-of date."),
                    )
                )
            account_decisions.append((record, exact or False, latest or False))

        transaction_decisions = []
        for index, record in enumerate(verified.transactions, start=1):
            payload = record["payload"]
            identity = payload["source_transaction_id"]
            versions = self.env["a1.cashflow.bank.api.transaction.version"].sudo()
            latest = versions.search(
                [("provider_id", "=", provider.id), ("source_transaction_id", "=", identity)],
                order="source_updated_at_exact desc, id desc",
                limit=1,
            )
            exact = versions.search(
                [
                    ("provider_id", "=", provider.id),
                    ("source_transaction_id", "=", identity),
                    ("content_hash", "=", record["content_hash"]),
                ],
                limit=1,
            )
            if exact and latest != exact:
                issues.append(
                    (
                        "bank_api_transaction_version_stale",
                        "transaction",
                        identity,
                        index,
                        "updated_at",
                        self.env._("The bank transaction projection regressed to an older accepted version."),
                    )
                )
            elif not exact and latest and record["updated_at"] <= latest.source_updated_at_exact:
                issues.append(
                    (
                        "bank_api_transaction_version_ambiguous",
                        "transaction",
                        identity,
                        index,
                        "updated_at",
                        self.env._("Changed bank transaction content requires a strictly newer source timestamp."),
                    )
                )
            transaction_decisions.append((record, exact or False, latest or False))

        if issues:
            return self._quarantine(issues, manifest=manifest)

        account_versions = {}
        reused_accounts = 0
        for record, exact, latest in account_decisions:
            payload = record["payload"]
            if exact:
                version = exact
                reused_accounts += 1
            else:
                version = _bank_api_context(
                    self.env["a1.cashflow.bank.api.account.version"].sudo()
                ).create(
                    {
                        "provider_id": provider.id,
                        "company_id": self.company_id.id,
                        "source_account_id": payload["source_account_id"],
                        "content_hash": record["content_hash"],
                        "observed_at": _odoo_datetime(record["observed_at"]),
                        "source_observed_at": record["observed_at"],
                        "as_of": payload["as_of"],
                        "currency_id": self.company_id.currency_id.id,
                        "account_reference_masked": payload["account_reference_masked"],
                        "opening_balance": _amount(payload["opening_balance"]),
                        "closing_balance": _amount(payload["closing_balance"]),
                        "available_balance": _amount(payload["available_balance"]),
                        "opening_balance_text": payload["opening_balance"],
                        "closing_balance_text": payload["closing_balance"],
                        "available_balance_text": payload["available_balance"],
                        "source_payload_json": canonical_json(payload),
                        "supersedes_id": latest.id if latest else False,
                    }
                )
            account_versions[payload["source_account_id"]] = version
            _bank_api_context(self.env["a1.cashflow.bank.api.account.batch"].sudo()).create(
                {"batch_id": self.id, "account_version_id": version.id}
            )

        reused_transactions = 0
        plan_line_values = []
        for record, exact, latest in transaction_decisions:
            payload = record["payload"]
            if exact:
                version = exact
                reused_transactions += 1
            else:
                debit = Decimal(payload["debit"])
                credit = Decimal(payload["credit"])
                direction = "outflow" if debit > 0 else "inflow"
                version = _bank_api_context(
                    self.env["a1.cashflow.bank.api.transaction.version"].sudo()
                ).create(
                    {
                        "provider_id": provider.id,
                        "company_id": self.company_id.id,
                        "account_version_id": account_versions[payload["source_account_id"]].id,
                        "source_transaction_id": payload["source_transaction_id"],
                        "source_account_id": payload["source_account_id"],
                        "content_hash": record["content_hash"],
                        "observed_at": _odoo_datetime(record["observed_at"]),
                        "source_observed_at": record["observed_at"],
                        "source_updated_at": _odoo_datetime(record["updated_at"]),
                        "source_updated_at_exact": record["updated_at"],
                        "booking_date": payload["booking_date"],
                        "value_date": payload["value_date"] or False,
                        "currency_id": self.company_id.currency_id.id,
                        "debit": float(debit),
                        "credit": float(credit),
                        "debit_text": payload["debit"],
                        "credit_text": payload["credit"],
                        "direction": direction,
                        "amount": float(debit or credit),
                        "counterparty": payload["counterparty"],
                        "purpose": payload["purpose"],
                        "document_reference": payload["document_reference"],
                        "source_payload_json": canonical_json(payload),
                        "supersedes_id": latest.id if latest else False,
                    }
                )
            _bank_api_context(self.env["a1.cashflow.bank.api.transaction.batch"].sudo()).create(
                {"batch_id": self.id, "transaction_version_id": version.id}
            )
            if self.plan_id:
                source_identity = f"{provider.profile_binding_sha256}:{payload['source_transaction_id']}"
                exact_line = self.env["a1.cashflow.plan.line"].search(
                    [
                        ("plan_id", "=", self.plan_id.id),
                        ("source_type", "=", "bank_actual"),
                        ("source_identity", "=", source_identity),
                        ("source_version", "=", record["content_hash"]),
                    ],
                    limit=1,
                )
                superseded_lines = self.env["a1.cashflow.plan.line"].search(
                    [
                        ("plan_id", "=", self.plan_id.id),
                        ("source_type", "=", "bank_actual"),
                        ("source_identity", "=", source_identity),
                        ("source_version", "!=", record["content_hash"]),
                        ("status", "=", "valid"),
                    ]
                )
                if superseded_lines:
                    _bank_api_context(superseded_lines).write(
                        {"status": "quarantined", "issue_code": "bank_api_superseded"}
                    )
                if not exact_line:
                    debit = Decimal(payload["debit"])
                    credit = Decimal(payload["credit"])
                    plan_line_values.append(
                        {
                            "plan_id": self.plan_id.id,
                            "source_type": "bank_actual",
                            "source_identity": source_identity,
                            "source_version": record["content_hash"],
                            "event_date": payload["booking_date"],
                            "direction": "outflow" if debit > 0 else "inflow",
                            "amount_currency": float(debit or credit),
                            "currency_id": self.company_id.currency_id.id,
                            "fx_rate": 1,
                            "counterparty": payload["counterparty"],
                            "purpose": payload["purpose"],
                            "document_reference": payload["document_reference"],
                            "bucket_precision": "exact",
                            "status": "valid",
                            "bank_api_transaction_version_id": version.id,
                        }
                    )
        if plan_line_values:
            _bank_api_context(self.env["a1.cashflow.plan.line"]).create(plan_line_values)

        values = self._manifest_values(manifest)
        values.update(
            {
                "status": "projected",
                "projected_at": fields.Datetime.now(),
                "publication_key": publication_key,
                "reused_account_count": reused_accounts,
                "reused_transaction_count": reused_transactions,
                "issue_count": 0,
            }
        )
        _bank_api_context(self).write(values)
        if self.plan_id:
            self.plan_id._invalidate_reconciliation()
        return True


class A1CashflowBankApiAccountVersion(models.Model):
    _name = "a1.cashflow.bank.api.account.version"
    _description = "A1 Immutable Bank API Account Version"
    _rec_name = "source_account_id"
    _order = "as_of desc, id desc"

    provider_id = fields.Many2one("a1.cashflow.bank.provider", required=True, ondelete="restrict", index=True)
    company_id = fields.Many2one("res.company", required=True, index=True)
    source_account_id = fields.Char(required=True, index=True)
    content_hash = fields.Char(required=True, readonly=True, index=True)
    observed_at = fields.Datetime(required=True, readonly=True)
    source_observed_at = fields.Char(required=True, readonly=True)
    as_of = fields.Date(required=True, readonly=True, index=True)
    currency_id = fields.Many2one("res.currency", required=True, readonly=True)
    account_reference_masked = fields.Char(required=True, readonly=True)
    opening_balance = fields.Monetary(required=True, readonly=True, currency_field="currency_id")
    closing_balance = fields.Monetary(required=True, readonly=True, currency_field="currency_id")
    available_balance = fields.Monetary(required=True, readonly=True, currency_field="currency_id")
    opening_balance_text = fields.Char(required=True, readonly=True)
    closing_balance_text = fields.Char(required=True, readonly=True)
    available_balance_text = fields.Char(required=True, readonly=True)
    source_payload_json = fields.Text(
        required=True,
        readonly=True,
        groups="a1_suite_dynamic_cashflow.group_a1_cashflow_evidence_owner",
    )
    supersedes_id = fields.Many2one("a1.cashflow.bank.api.account.version", ondelete="restrict", readonly=True)
    successor_ids = fields.One2many("a1.cashflow.bank.api.account.version", "supersedes_id", readonly=True)
    batch_link_ids = fields.One2many("a1.cashflow.bank.api.account.batch", "account_version_id", readonly=True)

    _source_unique = models.Constraint(
        "UNIQUE (provider_id, source_account_id, content_hash)",
        "This exact bank account version is already accepted.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not _bank_api_internal(self.env):
            raise AccessError(self.env._("Bank API account versions are created only by deterministic projection."))
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(self.env._("Accepted bank API account versions are immutable."))

    def unlink(self):
        raise AccessError(self.env._("Accepted bank API account versions are immutable."))


class A1CashflowBankApiTransactionVersion(models.Model):
    _name = "a1.cashflow.bank.api.transaction.version"
    _description = "A1 Immutable Bank API Transaction Version"
    _rec_name = "source_transaction_id"
    _order = "booking_date desc, source_updated_at desc, id desc"

    provider_id = fields.Many2one("a1.cashflow.bank.provider", required=True, ondelete="restrict", index=True)
    company_id = fields.Many2one("res.company", required=True, index=True)
    account_version_id = fields.Many2one(
        "a1.cashflow.bank.api.account.version", required=True, ondelete="restrict", index=True
    )
    source_transaction_id = fields.Char(required=True, index=True)
    source_account_id = fields.Char(required=True, index=True)
    content_hash = fields.Char(required=True, readonly=True, index=True)
    observed_at = fields.Datetime(required=True, readonly=True)
    source_observed_at = fields.Char(required=True, readonly=True)
    source_updated_at = fields.Datetime(required=True, readonly=True, index=True)
    source_updated_at_exact = fields.Char(required=True, readonly=True, index=True)
    booking_date = fields.Date(required=True, readonly=True, index=True)
    value_date = fields.Date(readonly=True, index=True)
    currency_id = fields.Many2one("res.currency", required=True, readonly=True)
    debit = fields.Monetary(required=True, readonly=True, currency_field="currency_id")
    credit = fields.Monetary(required=True, readonly=True, currency_field="currency_id")
    debit_text = fields.Char(required=True, readonly=True)
    credit_text = fields.Char(required=True, readonly=True)
    direction = fields.Selection([("inflow", "Inflow"), ("outflow", "Outflow")], required=True, readonly=True)
    amount = fields.Monetary(required=True, readonly=True, currency_field="currency_id")
    counterparty = fields.Char(readonly=True, index=True)
    purpose = fields.Char(readonly=True)
    document_reference = fields.Char(readonly=True, index=True)
    source_payload_json = fields.Text(
        required=True,
        readonly=True,
        groups="a1_suite_dynamic_cashflow.group_a1_cashflow_evidence_owner",
    )
    supersedes_id = fields.Many2one("a1.cashflow.bank.api.transaction.version", ondelete="restrict", readonly=True)
    successor_ids = fields.One2many("a1.cashflow.bank.api.transaction.version", "supersedes_id", readonly=True)
    batch_link_ids = fields.One2many("a1.cashflow.bank.api.transaction.batch", "transaction_version_id", readonly=True)
    plan_line_ids = fields.One2many("a1.cashflow.plan.line", "bank_api_transaction_version_id", readonly=True)

    _source_unique = models.Constraint(
        "UNIQUE (provider_id, source_transaction_id, content_hash)",
        "This exact bank transaction version is already accepted.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not _bank_api_internal(self.env):
            raise AccessError(self.env._("Bank API transaction versions are created only by deterministic projection."))
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(self.env._("Accepted bank API transaction versions are immutable."))

    def unlink(self):
        raise AccessError(self.env._("Accepted bank API transaction versions are immutable."))


class A1CashflowBankApiAccountBatch(models.Model):
    _name = "a1.cashflow.bank.api.account.batch"
    _description = "A1 Bank API Account Batch Link"

    batch_id = fields.Many2one("a1.cashflow.bank.api.batch", required=True, ondelete="restrict", index=True)
    account_version_id = fields.Many2one(
        "a1.cashflow.bank.api.account.version", required=True, ondelete="restrict", index=True
    )
    company_id = fields.Many2one(related="batch_id.company_id", store=True, index=True)

    _link_unique = models.Constraint(
        "UNIQUE (batch_id, account_version_id)",
        "This bank account version is already linked to the projection batch.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not _bank_api_internal(self.env):
            raise AccessError(self.env._("Bank API account links are created only by deterministic projection."))
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(self.env._("Bank API account batch links are immutable."))

    def unlink(self):
        raise AccessError(self.env._("Bank API account batch links are immutable."))


class A1CashflowBankApiTransactionBatch(models.Model):
    _name = "a1.cashflow.bank.api.transaction.batch"
    _description = "A1 Bank API Transaction Batch Link"

    batch_id = fields.Many2one("a1.cashflow.bank.api.batch", required=True, ondelete="restrict", index=True)
    transaction_version_id = fields.Many2one(
        "a1.cashflow.bank.api.transaction.version", required=True, ondelete="restrict", index=True
    )
    company_id = fields.Many2one(related="batch_id.company_id", store=True, index=True)

    _link_unique = models.Constraint(
        "UNIQUE (batch_id, transaction_version_id)",
        "This bank transaction version is already linked to the projection batch.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not _bank_api_internal(self.env):
            raise AccessError(self.env._("Bank API transaction links are created only by deterministic projection."))
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(self.env._("Bank API transaction batch links are immutable."))

    def unlink(self):
        raise AccessError(self.env._("Bank API transaction batch links are immutable."))


class A1CashflowBankApiIssue(models.Model):
    _name = "a1.cashflow.bank.api.issue"
    _description = "A1 Bank API Projection Issue"
    _rec_name = "code"
    _order = "record_kind, record_index, code, id"

    batch_id = fields.Many2one("a1.cashflow.bank.api.batch", required=True, ondelete="restrict", index=True)
    plan_id = fields.Many2one("a1.cashflow.plan", ondelete="restrict", index=True)
    company_id = fields.Many2one("res.company", required=True, index=True)
    severity = fields.Selection([("blocking", "Blocking")], required=True, default="blocking", index=True)
    code = fields.Char(required=True, index=True)
    record_kind = fields.Selection(
        [("bundle", "Bundle"), ("account", "Account"), ("transaction", "Transaction")],
        required=True,
        index=True,
    )
    source_identity = fields.Char(index=True)
    record_index = fields.Integer()
    source_field = fields.Char()
    message = fields.Char(required=True)
    fingerprint = fields.Char(required=True, readonly=True, index=True)

    _fingerprint_unique = models.Constraint(
        "UNIQUE (fingerprint)",
        "This deterministic bank API issue already exists.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not _bank_api_internal(self.env):
            raise AccessError(self.env._("Bank API issues are created only by deterministic validation."))
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(self.env._("Bank API issues are immutable."))

    def unlink(self):
        raise AccessError(self.env._("Bank API issues are immutable."))
