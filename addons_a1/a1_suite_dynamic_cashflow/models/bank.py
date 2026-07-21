from __future__ import annotations

import base64
import hashlib
import json
import re
import urllib.parse
from decimal import Decimal

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from ..lib import inspect_bank_xml, parse_bank_xml, validate_bank_mapping
from .api_projection import _bank_api_context, _bank_api_internal

SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")


class A1CashflowBankProvider(models.Model):
    _name = "a1.cashflow.bank.provider"
    _description = "A1 Read-Only Bank Provider Contract"
    _order = "provider, exact_version, id"

    name = fields.Char(required=True)
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    provider = fields.Selection(
        [
            ("ameriabank_xml", "Ameriabank Internet Bank XML"),
            ("ameriabank_business_api", "Ameriabank Business API"),
            ("camt053", "ISO 20022 CAMT.053"),
            ("mt940", "SWIFT MT940"),
        ],
        required=True,
        index=True,
    )
    input_mode = fields.Selection(
        [("file", "File intake"), ("api", "Read-only API")],
        required=True,
        default="file",
    )
    exact_version = fields.Char(required=True)
    schema_fingerprint = fields.Char(
        required=True,
        help="SHA-256 of the exact approved XML tag-path contract or API schema.",
    )
    mapping_json = fields.Text(
        required=True,
        default="{}",
        groups="a1_suite_dynamic_cashflow.group_a1_cashflow_bank_owner",
    )
    contract_reference = fields.Char(
        help="Owner-controlled bank agreement/evidence reference. Do not store credentials here."
    )
    endpoint_base = fields.Char(
        help="Non-secret private API base URL supplied by the bank; never an inferred or scraped endpoint."
    )
    read_only = fields.Boolean(required=True, default=True, readonly=True)
    live_sync_enabled = fields.Boolean(default=False, readonly=True)
    profile_binding_sha256 = fields.Char(
        help="SHA-256 binding of the exact owner-approved bank connector profile."
    )
    contract_sha256 = fields.Char(
        help="SHA-256 of the exact read-only bank API extraction contract."
    )
    projection_public_key_pem = fields.Text(
        groups="a1_suite_dynamic_cashflow.group_a1_cashflow_bank_owner",
        help="Owner-approved Ed25519 public key for normalized bank projection bundles.",
    )
    projection_public_key_sha256 = fields.Char(readonly=True, index=True)
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("api_candidate", "API projection candidate"),
            ("certified", "Certified contract"),
            ("disabled", "Disabled"),
        ],
        required=True,
        default="draft",
        readonly=True,
        index=True,
    )
    certified_by = fields.Many2one("res.users", readonly=True)
    certified_at = fields.Datetime(readonly=True)

    _provider_unique = models.Constraint(
        "UNIQUE (company_id, provider, exact_version, schema_fingerprint)",
        "This bank provider contract is already registered for the company.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.user.has_group("a1_suite_dynamic_cashflow.group_a1_cashflow_bank_owner"):
            raise AccessError(self.env._("Bank evidence owner access is required."))
        allowed = {
            "name",
            "company_id",
            "provider",
            "input_mode",
            "exact_version",
            "schema_fingerprint",
            "mapping_json",
            "contract_reference",
            "endpoint_base",
            "profile_binding_sha256",
            "contract_sha256",
            "projection_public_key_pem",
        }
        if any(set(vals) - allowed for vals in vals_list):
            raise AccessError(self.env._("Use the governed provider certification workflow."))
        return super().create(vals_list)

    def write(self, vals):
        governed = _bank_api_internal(self.env)
        if any(profile.state != "draft" for profile in self) and not governed:
            raise AccessError(self.env._("Prepared, certified, and disabled bank provider contracts are immutable."))
        if {
            "state",
            "read_only",
            "live_sync_enabled",
            "certified_by",
            "certified_at",
            "projection_public_key_sha256",
        } & set(vals) and not governed:
            raise AccessError(self.env._("Use the governed provider certification workflow."))
        return super().write(vals)

    def unlink(self):
        if any(profile.state != "draft" for profile in self):
            raise AccessError(self.env._("Certified and disabled bank provider contracts cannot be deleted."))
        if not self.env.user.has_group("a1_suite_dynamic_cashflow.group_a1_cashflow_bank_owner"):
            raise AccessError(self.env._("Bank evidence owner access is required."))
        return super().unlink()

    def _mapping(self):
        self.ensure_one()
        try:
            mapping = json.loads(self.mapping_json)
            validate_bank_mapping(mapping)
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            raise ValidationError(self.env._("The bank field mapping contract is invalid.")) from exc
        return mapping

    def _projection_public_key(self):
        self.ensure_one()
        try:
            payload = (self.projection_public_key_pem or "").encode("ascii")
            key = serialization.load_pem_public_key(payload)
        except (UnicodeError, TypeError, ValueError) as exc:
            raise ValidationError(self.env._("The bank projection public key is invalid.")) from exc
        canonical = key.public_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        if not isinstance(key, Ed25519PublicKey) or payload != canonical:
            raise ValidationError(self.env._("A canonical Ed25519 bank projection public key is required."))
        digest = hashlib.sha256(payload).hexdigest()
        if self.projection_public_key_sha256 and self.projection_public_key_sha256 != digest:
            raise ValidationError(self.env._("The bank projection public key fingerprint differs."))
        return payload, digest

    def action_prepare_api_projection(self):
        if not self.env.user.has_group("a1_suite_dynamic_cashflow.group_a1_cashflow_bank_owner"):
            raise AccessError(self.env._("Bank evidence owner access is required."))
        for profile in self:
            if profile.state != "draft" or profile.input_mode != "api":
                raise UserError(self.env._("Only a draft read-only API profile may be prepared."))
            if profile.provider != "ameriabank_business_api":
                raise ValidationError(self.env._("This projection contract supports the Ameriabank Business API profile."))
            if (profile.exact_version or "").strip().lower() in {"", "unknown", "pending", "tbd"}:
                raise ValidationError(self.env._("The exact bank API version is required."))
            for field_name, value in (
                ("schema", profile.schema_fingerprint),
                ("profile", profile.profile_binding_sha256),
                ("contract", profile.contract_sha256),
            ):
                if not SHA256_RE.fullmatch(value or ""):
                    raise ValidationError(
                        self.env._("An exact lowercase SHA-256 %(field)s fingerprint is required.", field=field_name)
                    )
            endpoint = urllib.parse.urlsplit(profile.endpoint_base or "")
            if (
                endpoint.scheme != "https"
                or not endpoint.hostname
                or endpoint.username
                or endpoint.password
                or endpoint.query
                or endpoint.fragment
                or endpoint.path not in {"", "/"}
            ):
                raise ValidationError(self.env._("A canonical credential-free HTTPS bank API origin is required."))
            if not profile.read_only or profile.live_sync_enabled:
                raise ValidationError(self.env._("A1 bank API projection profiles must remain read-only and disabled."))
            _public_key, public_key_sha256 = profile._projection_public_key()
            _bank_api_context(profile).write(
                {
                    "state": "api_candidate",
                    "projection_public_key_sha256": public_key_sha256,
                    "live_sync_enabled": False,
                }
            )
        return True

    def action_certify(self):
        if not self.env.user.has_group("a1_suite_dynamic_cashflow.group_a1_cashflow_bank_owner"):
            raise AccessError(self.env._("Bank evidence owner access is required."))
        for profile in self:
            if profile.state != "draft":
                raise UserError(self.env._("Only a draft bank provider contract may be certified."))
            if not SHA256_RE.fullmatch(profile.schema_fingerprint or ""):
                raise ValidationError(self.env._("An exact lowercase SHA-256 schema fingerprint is required."))
            if not profile.read_only:
                raise ValidationError(self.env._("A1 bank providers must be read-only."))
            if profile.input_mode == "api":
                raise ValidationError(
                    self.env._(
                        "Business API contracts remain blocked until the bank supplies an approved schema, sandbox evidence, and a separately signed launcher tuple."
                    )
                )
            profile._mapping()
            _bank_api_context(profile).write(
                {
                    "state": "certified",
                    "certified_by": self.env.uid,
                    "certified_at": fields.Datetime.now(),
                    "live_sync_enabled": False,
                }
            )
        return True

    def action_disable(self):
        if not self.env.user.has_group("a1_suite_dynamic_cashflow.group_a1_cashflow_bank_owner"):
            raise AccessError(self.env._("Bank evidence owner access is required."))
        _bank_api_context(self).write(
            {"state": "disabled", "live_sync_enabled": False}
        )
        return True

    def action_enable_live_sync(self):
        raise UserError(
            self.env._(
                "Live bank synchronization requires a separately signed launcher tuple, bank sandbox evidence, IP allowlisting, and secret-store receipt."
            )
        )


class A1CashflowBankBatch(models.Model):
    _name = "a1.cashflow.bank.batch"
    _description = "A1 Immutable Bank Statement Batch"
    _order = "imported_at desc, id desc"

    provider_id = fields.Many2one("a1.cashflow.bank.provider", required=True, ondelete="restrict", index=True)
    plan_id = fields.Many2one("a1.cashflow.plan", ondelete="restrict", index=True)
    company_id = fields.Many2one(related="provider_id.company_id", store=True, index=True)
    file_name = fields.Char(required=True)
    file_data = fields.Binary(
        required=True,
        attachment=True,
        groups="a1_suite_dynamic_cashflow.group_a1_cashflow_bank_owner",
    )
    file_hash = fields.Char(required=True, readonly=True, index=True)
    schema_fingerprint = fields.Char(readonly=True, index=True)
    status = fields.Selection(
        [("staged", "Staged"), ("parsed", "Parsed"), ("quarantined", "Quarantined")],
        required=True,
        default="staged",
        readonly=True,
        index=True,
    )
    imported_by = fields.Many2one("res.users", required=True, default=lambda self: self.env.user, readonly=True)
    imported_at = fields.Datetime(required=True, default=fields.Datetime.now, readonly=True)
    currency_id = fields.Many2one("res.currency", readonly=True)
    opening_balance = fields.Monetary(readonly=True, currency_field="currency_id")
    closing_balance = fields.Monetary(readonly=True, currency_field="currency_id")
    debit_total = fields.Monetary(readonly=True, currency_field="currency_id")
    credit_total = fields.Monetary(readonly=True, currency_field="currency_id")
    transaction_count = fields.Integer(readonly=True)
    reused_transaction_count = fields.Integer(readonly=True)
    issue_count = fields.Integer(readonly=True)
    issue_ids = fields.One2many("a1.cashflow.bank.issue", "batch_id", readonly=True)
    transaction_link_ids = fields.One2many("a1.cashflow.bank.transaction.batch", "batch_id", readonly=True)

    _batch_unique = models.Constraint(
        "UNIQUE (company_id, provider_id, file_hash)",
        "This bank statement file has already been staged for the provider.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.user.has_group("a1_suite_dynamic_cashflow.group_a1_cashflow_bank_owner"):
            raise AccessError(self.env._("Bank evidence owner access is required."))
        for vals in vals_list:
            unexpected = set(vals) - {"provider_id", "plan_id", "file_name", "file_data"}
            if unexpected:
                raise AccessError(self.env._("Bank batch state is controlled by deterministic validation."))
            provider = self.env["a1.cashflow.bank.provider"].browse(vals.get("provider_id")).exists()
            if not provider or provider.state != "certified" or provider.input_mode != "file":
                raise AccessError(self.env._("A certified file-based bank provider is required."))
            plan = self.env["a1.cashflow.plan"].browse(vals.get("plan_id")).exists()
            if plan and (plan.company_id != provider.company_id or plan.state not in {"draft", "rejected"}):
                raise AccessError(self.env._("The target plan must be an editable plan for the provider company."))
            try:
                content = base64.b64decode(vals.get("file_data") or "", validate=True)
            except (ValueError, TypeError) as exc:
                raise UserError(self.env._("The bank statement attachment is not valid base64 data.")) from exc
            if not content:
                raise UserError(self.env._("A bank statement attachment is required."))
            vals["file_hash"] = hashlib.sha256(content).hexdigest()
        return super().create(vals_list)

    def write(self, vals):
        if {"provider_id", "plan_id", "file_name", "file_data", "file_hash"} & set(vals):
            raise AccessError(self.env._("Staged bank statement evidence is immutable."))
        if not _bank_api_internal(self.env):
            raise AccessError(self.env._("Bank batch state is controlled by deterministic validation."))
        return super().write(vals)

    def unlink(self):
        if not self.env.user.has_group("a1_suite_dynamic_cashflow.group_a1_cashflow_bank_owner"):
            raise AccessError(self.env._("Bank evidence owner access is required."))
        if any(batch.status != "staged" for batch in self):
            raise AccessError(self.env._("Parsed and quarantined bank evidence cannot be deleted."))
        return super().unlink()

    def _issue(self, code, severity, record_index, field_name, message):
        self.ensure_one()
        fingerprint = hashlib.sha256(
            "\x1f".join(
                [
                    str(self.company_id.id),
                    str(self.plan_id.id or 0),
                    str(self.provider_id.id),
                    self.file_hash,
                    str(record_index or 0),
                    field_name or "",
                    code,
                ]
            ).encode("utf-8")
        ).hexdigest()
        existing = self.env["a1.cashflow.bank.issue"].sudo().search(
            [("fingerprint", "=", fingerprint)],
            limit=1,
        )
        if existing:
            return existing
        return _bank_api_context(self.env["a1.cashflow.bank.issue"].sudo()).create(
            {
                "batch_id": self.id,
                "plan_id": self.plan_id.id or False,
                "company_id": self.company_id.id,
                "severity": severity,
                "code": code,
                "record_index": record_index or 0,
                "source_field": field_name or "",
                "message": message,
                "fingerprint": fingerprint,
            }
        )

    def action_import(self):
        self.ensure_one()
        if self.status != "staged":
            return True
        content = base64.b64decode(self.file_data)
        try:
            inspection = inspect_bank_xml(content)
        except ValueError as exc:
            code = str(exc) if str(exc).startswith("bank_xml_") else "bank_xml_invalid"
            self._issue(
                code,
                "blocking",
                0,
                "xml",
                self.env._("The bank statement failed deterministic XML validation."),
            )
            _bank_api_context(self).write(
                {"status": "quarantined", "issue_count": 1}
            )
            return True
        _bank_api_context(self).write(
            {"schema_fingerprint": inspection["schema_fingerprint"]}
        )
        if inspection["schema_fingerprint"] != self.provider_id.schema_fingerprint:
            self._issue(
                "bank_schema_drift",
                "blocking",
                0,
                "schema",
                self.env._("The bank statement schema does not match the certified provider contract."),
            )
            _bank_api_context(self).write(
                {"status": "quarantined", "issue_count": 1}
            )
            return True
        result = parse_bank_xml(content, self.provider_id._mapping())
        for issue in result.issues:
            self._issue(
                issue.code,
                issue.severity,
                issue.record_index,
                issue.field,
                issue.message,
            )
        currency_names = sorted({transaction.currency for transaction in result.transactions})
        if len(currency_names) != 1:
            self._issue(
                "bank_statement_currency_ambiguous",
                "blocking",
                0,
                "currency",
                self.env._("A bank statement batch must contain exactly one transaction currency."),
            )
            currency = False
        else:
            currency = self.env["res.currency"].search([("name", "=", currency_names[0])], limit=1)
            if not currency:
                self._issue(
                    "currency_not_installed",
                    "blocking",
                    0,
                    "currency",
                    self.env._("The bank statement currency is not installed in A1 Suite."),
                )
        transaction_candidates = []
        for index, transaction in enumerate(result.transactions, start=1):
            existing = self.env["a1.cashflow.bank.transaction"].search(
                [
                    ("provider_id", "=", self.provider_id.id),
                    ("source_identity", "=", transaction.source_identity),
                ],
                limit=1,
            )
            if existing and existing.content_hash != transaction.content_hash:
                self._issue(
                    "bank_transaction_correction_detected",
                    "blocking",
                    index,
                    "source_identity",
                    self.env._("A previously accepted bank transaction identity now has different content."),
                )
                continue
            if existing:
                transaction_candidates.append((transaction, existing, None, None))
                continue
            if not currency:
                continue
            if currency == self.company_id.currency_id:
                fx_rate = Decimal("1")
                company_amount = transaction.amount
            elif transaction.amount_company_currency and transaction.amount_company_currency > 0:
                company_amount = transaction.amount_company_currency
                fx_rate = company_amount / transaction.amount
            elif transaction.fx_rate and transaction.fx_rate > 0:
                fx_rate = transaction.fx_rate
                company_amount = transaction.amount * fx_rate
            else:
                self._issue(
                    "bank_fx_rate_missing",
                    "blocking",
                    index,
                    "fx_rate",
                    self.env._("A foreign-currency bank transaction requires an approved AMD equivalent or FX rate."),
                )
                continue
            transaction_candidates.append((transaction, False, fx_rate, company_amount))

        blocking = self.env["a1.cashflow.bank.issue"].sudo().search_count(
            [("batch_id", "=", self.id), ("severity", "=", "blocking")]
        )
        issue_count = self.env["a1.cashflow.bank.issue"].sudo().search_count(
            [("batch_id", "=", self.id)]
        )
        summary_values = {
            "currency_id": currency.id if currency else False,
            "opening_balance": float(result.opening_balance or 0),
            "closing_balance": float(result.closing_balance or 0),
            "debit_total": float(result.debit_total),
            "credit_total": float(result.credit_total),
            "issue_count": issue_count,
        }
        if blocking:
            _bank_api_context(self).write(
                {
                    **summary_values,
                    "status": "quarantined",
                    "transaction_count": 0,
                    "reused_transaction_count": 0,
                }
            )
            if self.plan_id:
                self.plan_id._invalidate_reconciliation()
            return True

        created = 0
        reused = 0
        plan_line_vals = []
        for transaction, existing, fx_rate, company_amount in transaction_candidates:
            if existing:
                record = existing
                reused += 1
            else:
                record = _bank_api_context(self.env["a1.cashflow.bank.transaction"].sudo()).create(
                    {
                        "provider_id": self.provider_id.id,
                        "company_id": self.company_id.id,
                        "source_identity": transaction.source_identity,
                        "source_version": self.provider_id.exact_version,
                        "content_hash": transaction.content_hash,
                        "booking_date": transaction.booking_date,
                        "value_date": transaction.value_date,
                        "direction": transaction.direction,
                        "amount_currency": float(transaction.amount),
                        "currency_id": currency.id,
                        "fx_rate": float(fx_rate),
                        "amount_company_currency": float(company_amount),
                        "counterparty": transaction.counterparty,
                        "purpose": transaction.purpose,
                        "document_reference": transaction.document_reference,
                        "account_reference_masked": transaction.account_reference_masked,
                    }
                )
                created += 1
            _bank_api_context(self.env["a1.cashflow.bank.transaction.batch"].sudo()).create(
                {"batch_id": self.id, "transaction_id": record.id}
            )
            if self.plan_id and not self.env["a1.cashflow.plan.line"].search_count(
                [
                    ("plan_id", "=", self.plan_id.id),
                    ("source_type", "=", "bank_actual"),
                    ("source_identity", "=", record.source_identity),
                    ("source_version", "=", record.content_hash),
                ]
            ):
                plan_line_vals.append(
                    {
                        "plan_id": self.plan_id.id,
                        "source_type": "bank_actual",
                        "source_identity": record.source_identity,
                        "source_version": record.content_hash,
                        "event_date": record.booking_date,
                        "direction": record.direction,
                        "amount_currency": record.amount_currency,
                        "currency_id": record.currency_id.id,
                        "fx_rate": record.fx_rate,
                        "counterparty": record.counterparty,
                        "purpose": record.purpose,
                        "document_reference": record.document_reference,
                        "bucket_precision": "exact",
                        "status": "valid",
                        "bank_transaction_id": record.id,
                    }
                )
        if plan_line_vals:
            _bank_api_context(self.env["a1.cashflow.plan.line"]).create(plan_line_vals)
        _bank_api_context(self).write(
            {
                **summary_values,
                "status": "parsed",
                "transaction_count": created,
                "reused_transaction_count": reused,
            }
        )
        if self.plan_id:
            self.plan_id._invalidate_reconciliation()
        return True


class A1CashflowBankTransaction(models.Model):
    _name = "a1.cashflow.bank.transaction"
    _description = "A1 Immutable Bank Transaction Evidence"
    _order = "booking_date desc, id desc"

    provider_id = fields.Many2one("a1.cashflow.bank.provider", required=True, ondelete="restrict", index=True)
    company_id = fields.Many2one("res.company", required=True, index=True)
    source_identity = fields.Char(required=True, index=True)
    source_version = fields.Char(required=True, index=True)
    content_hash = fields.Char(required=True, readonly=True, index=True)
    booking_date = fields.Date(required=True, index=True)
    value_date = fields.Date(index=True)
    direction = fields.Selection(
        [("inflow", "Inflow"), ("outflow", "Outflow")],
        required=True,
        index=True,
    )
    amount_currency = fields.Monetary(required=True, currency_field="currency_id")
    currency_id = fields.Many2one("res.currency", required=True)
    fx_rate = fields.Float(required=True, digits=(18, 8))
    amount_company_currency = fields.Monetary(required=True, currency_field="company_currency_id")
    company_currency_id = fields.Many2one(
        related="company_id.currency_id",
        store=True,
        string="Company Currency",
    )
    counterparty = fields.Char(index=True)
    purpose = fields.Char()
    document_reference = fields.Char(index=True)
    account_reference_masked = fields.Char(readonly=True)
    batch_link_ids = fields.One2many("a1.cashflow.bank.transaction.batch", "transaction_id", readonly=True)

    _source_unique = models.Constraint(
        "UNIQUE (provider_id, source_identity)",
        "This exact bank transaction identity already exists for the provider.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not _bank_api_internal(self.env):
            raise AccessError(self.env._("Bank transactions are created only by deterministic import."))
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(self.env._("Accepted bank transaction evidence is immutable."))

    def unlink(self):
        raise AccessError(self.env._("Accepted bank transaction evidence is immutable."))


class A1CashflowBankTransactionBatch(models.Model):
    _name = "a1.cashflow.bank.transaction.batch"
    _description = "A1 Bank Transaction Batch Link"

    batch_id = fields.Many2one("a1.cashflow.bank.batch", required=True, ondelete="cascade", index=True)
    transaction_id = fields.Many2one("a1.cashflow.bank.transaction", required=True, ondelete="restrict", index=True)
    company_id = fields.Many2one(related="batch_id.company_id", store=True, index=True)

    _link_unique = models.Constraint(
        "UNIQUE (batch_id, transaction_id)",
        "This bank transaction is already linked to the statement batch.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not _bank_api_internal(self.env):
            raise AccessError(self.env._("Bank transaction links are created only by deterministic import."))
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(self.env._("Bank transaction batch links are immutable."))

    def unlink(self):
        raise AccessError(self.env._("Bank transaction batch links are immutable."))


class A1CashflowBankIssue(models.Model):
    _name = "a1.cashflow.bank.issue"
    _description = "A1 Bank Import Issue"
    _order = "severity desc, record_index, code, id"

    batch_id = fields.Many2one("a1.cashflow.bank.batch", required=True, ondelete="cascade", index=True)
    plan_id = fields.Many2one("a1.cashflow.plan", ondelete="cascade", index=True)
    company_id = fields.Many2one("res.company", required=True, index=True)
    severity = fields.Selection(
        [("warning", "Warning"), ("blocking", "Blocking")],
        required=True,
        index=True,
    )
    code = fields.Char(required=True, index=True)
    record_index = fields.Integer()
    source_field = fields.Char()
    message = fields.Char(required=True)
    fingerprint = fields.Char(required=True, readonly=True, index=True)

    _fingerprint_unique = models.Constraint(
        "UNIQUE (fingerprint)",
        "This deterministic bank issue already exists.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not _bank_api_internal(self.env):
            raise AccessError(self.env._("Bank issues are created only by deterministic validation."))
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(self.env._("Bank issues are immutable."))

    def unlink(self):
        raise AccessError(self.env._("Bank issues are immutable."))
