from __future__ import annotations

import hashlib
import json
import re

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from ..services.gateway_client import GatewayClient, GatewayProtocolError, GatewayUnavailable

MAX_INPUT_CHARS = 4_000
MAX_MESSAGE_CHARS = 20_000
SOURCE_ISN_RE = re.compile(r"[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}\Z")
SAFE_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
CAPABILITIES = frozenset(
    {
        "legal.answer",
        "armsoft.sync_status",
        "armsoft.supplier_balances",
        "armsoft.trace_document",
        "armsoft.reconcile",
        "armsoft.unmapped_records",
    }
)
OWNER_CAPABILITIES = frozenset(capability for capability in CAPABILITIES if capability.startswith("armsoft."))


def _json_bytes(payload):
    return (json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def _digest(payload):
    return hashlib.sha256(_json_bytes(payload)).hexdigest()


class A1CopilotConversation(models.Model):
    _name = "a1.copilot.conversation"
    _description = "A1 Copilot Conversation"
    _order = "last_message_at desc, create_date desc, id desc"

    name = fields.Char(required=True, default="New conversation")
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    user_id = fields.Many2one(
        "res.users",
        required=True,
        default=lambda self: self.env.user,
        index=True,
    )
    channel = fields.Selection(
        [("odoo", "Odoo"), ("telegram", "Telegram"), ("whatsapp", "WhatsApp")],
        required=True,
        default="odoo",
        readonly=True,
        index=True,
    )
    external_sender_hash = fields.Char(
        readonly=True,
        groups="a1_suite_copilot.group_a1_copilot_owner",
    )
    state = fields.Selection(
        [("active", "Active"), ("archived", "Archived")],
        required=True,
        default="active",
        index=True,
    )
    message_ids = fields.One2many("a1.copilot.message", "conversation_id", readonly=True)
    message_count = fields.Integer(compute="_compute_message_count")
    last_message_at = fields.Datetime(readonly=True, index=True)

    @api.depends("message_ids")
    def _compute_message_count(self):
        for conversation in self:
            conversation.message_count = len(conversation.message_ids)

    @api.model
    def _a1_copilot_is_owner(self):
        return self.env.user.has_group("a1_suite_copilot.group_a1_copilot_owner")

    @api.model
    def _a1_copilot_check_user(self):
        if self.env.user.share or not self.env.user.has_group("a1_suite_copilot.group_a1_copilot_user"):
            raise AccessError(self.env._("A1 Copilot access is required."))

    def _a1_copilot_check_conversation(self):
        self.ensure_one()
        self._a1_copilot_check_user()
        if self.company_id not in self.env.companies:
            raise AccessError(self.env._("This conversation belongs to another company."))
        if self.user_id != self.env.user and not self._a1_copilot_is_owner():
            raise AccessError(self.env._("This conversation belongs to another user."))

    @api.model_create_multi
    def create(self, vals_list):
        self._a1_copilot_check_user()
        for vals in vals_list:
            channel = vals.get("channel", "odoo")
            if channel != "odoo" and not self.env.context.get("a1_copilot_channel_ingress"):
                raise AccessError(self.env._("External copilot channels require the approved bridge."))
            vals["company_id"] = self.env.company.id
            vals["user_id"] = self.env.uid
            name = str(vals.get("name") or self.env._("New conversation")).strip()
            if not name or len(name) > 120:
                raise ValidationError(self.env._("The conversation title is invalid."))
            vals["name"] = name
        return super().create(vals_list)

    def write(self, vals):
        for conversation in self:
            conversation._a1_copilot_check_conversation()
        if set(vals) - {"name", "state"} and not self.env.context.get("a1_copilot_internal"):
            raise AccessError(self.env._("Copilot conversation identity is immutable."))
        if "name" in vals and (not str(vals["name"]).strip() or len(str(vals["name"])) > 120):
            raise ValidationError(self.env._("The conversation title is invalid."))
        return super().write(vals)

    def unlink(self):
        raise AccessError(self.env._("Copilot conversations cannot be deleted."))

    @api.model
    def _a1_copilot_client(self):
        return GatewayClient()

    @api.model
    def _a1_copilot_role(self):
        return "owner" if self._a1_copilot_is_owner() else "viewer"

    @api.model
    def _a1_copilot_audit(
        self,
        *,
        request_id,
        capability,
        outcome,
        request_hash,
        result_hash="",
        reason_code="",
        channel="odoo",
    ):
        return (
            self.env["a1.copilot.audit.event"]
            .sudo()
            .with_context(a1_copilot_audit=True)
            .create(
                {
                    "request_id": request_id,
                    "company_id": self.env.company.id,
                    "actor_id": self.env.uid,
                    "channel": channel,
                    "capability": capability,
                    "outcome": outcome,
                    "request_hash": request_hash,
                    "result_hash": result_hash,
                    "reason_code": reason_code,
                }
            )
        )

    @api.model
    def _a1_copilot_call(self, capability, payload, channel="odoo"):
        request_hash = _digest(
            {
                "actor_id": self.env.uid,
                "company_id": self.env.company.id,
                "role": self._a1_copilot_role(),
                "channel": channel,
                "capability": capability,
                "payload": payload,
            }
        )
        try:
            request_id, result = self._a1_copilot_client().call(
                capability,
                payload,
                company_id=self.env.company.id,
                actor_id=self.env.uid,
                role=self._a1_copilot_role(),
                channel=channel,
            )
        except (GatewayProtocolError, GatewayUnavailable) as exc:
            self._a1_copilot_audit(
                request_id="unavailable",
                capability=capability,
                outcome="denied",
                request_hash=request_hash,
                reason_code=type(exc).__name__,
                channel=channel,
            )
            raise UserError(self.env._("A1 Copilot is unavailable.")) from exc
        result_hash = _digest(result)
        self._a1_copilot_audit(
            request_id=request_id,
            capability=capability,
            outcome="allowed",
            request_hash=request_hash,
            result_hash=result_hash,
            channel=channel,
        )
        return request_id, result, result_hash

    @api.model
    def _a1_copilot_status(self):
        try:
            _request_id, result, _result_hash = self._a1_copilot_call("copilot.status", {})
            return {"available": True, **result["data"]}
        except UserError:
            return {
                "available": False,
                "ready": False,
                "legal_available": False,
                "armsoft_available": False,
                "model_required": False,
                "model_used": False,
                "external_channels": [],
            }

    @api.model
    def _a1_copilot_message_values(self, message):
        return {
            "id": message.id,
            "role": message.role,
            "content": message.content,
            "capability": message.capability,
            "citations": message.citations_json or [],
            "created_at": fields.Datetime.to_string(message.created_at),
            "model_used": message.model_used,
        }

    @api.model
    def a1_copilot_bootstrap(self):
        self._a1_copilot_check_user()
        conversation = self.search(
            [
                ("company_id", "=", self.env.company.id),
                ("user_id", "=", self.env.uid),
                ("channel", "=", "odoo"),
                ("state", "=", "active"),
            ],
            order="last_message_at desc, create_date desc, id desc",
            limit=1,
        )
        if not conversation:
            conversation = self.create({"name": self.env._("New conversation")})
        return {
            "conversation": {"id": conversation.id, "name": conversation.name},
            "messages": [
                self._a1_copilot_message_values(message)
                for message in conversation.message_ids.sorted("created_at")[-100:]
            ],
            "is_owner": self._a1_copilot_is_owner(),
            "status": self._a1_copilot_status(),
        }

    @api.model
    def a1_copilot_new_conversation(self):
        self._a1_copilot_check_user()
        conversation = self.create({"name": self.env._("New conversation")})
        return {"id": conversation.id, "name": conversation.name}

    @api.model
    def _a1_copilot_payload(self, capability, input_value):
        value = str(input_value or "").strip()
        if len(value) > MAX_INPUT_CHARS or "\x00" in value:
            raise ValidationError(self.env._("The copilot request is too long or invalid."))
        if capability == "legal.answer":
            if len(value) < 5:
                raise ValidationError(self.env._("Enter a legal or tax question."))
            return {"question": value}
        if capability == "armsoft.trace_document":
            if not value:
                raise ValidationError(self.env._("Enter an Armsoft document number or source identity."))
            return (
                {"source_isn": value.upper(), "limit": 100, "locale": self.env.lang}
                if SOURCE_ISN_RE.fullmatch(value.upper())
                else {"document_number": value, "limit": 100, "locale": self.env.lang}
            )
        if capability == "armsoft.reconcile":
            if value and not SAFE_KEY.fullmatch(value):
                raise ValidationError(self.env._("The Armsoft run identity is invalid."))
            return {"run_id": value} if value else {}
        if capability == "armsoft.supplier_balances":
            return {"limit": 100, "locale": self.env.lang}
        if capability == "armsoft.unmapped_records":
            return {"limit": 100}
        if capability == "armsoft.sync_status":
            return {}
        raise ValidationError(self.env._("The copilot capability is not allowed."))

    @api.model
    def _a1_copilot_prompt_label(self, capability, input_value):
        value = str(input_value or "").strip()
        if value:
            return value
        labels = {
            "armsoft.sync_status": self.env._("Show Armsoft synchronization status"),
            "armsoft.supplier_balances": self.env._("Show supplier payable balances"),
            "armsoft.reconcile": self.env._("Run Armsoft reconciliation checks"),
            "armsoft.unmapped_records": self.env._("Show unmapped and quarantined records"),
        }
        return labels.get(capability, capability)

    @api.model
    def a1_copilot_ask(self, conversation_id, capability, input_value=""):
        conversation = self.browse(conversation_id).exists()
        if not conversation:
            raise UserError(self.env._("The copilot conversation no longer exists."))
        conversation._a1_copilot_check_conversation()
        if capability not in CAPABILITIES:
            raise ValidationError(self.env._("The copilot capability is not allowed."))
        if capability in OWNER_CAPABILITIES and not self._a1_copilot_is_owner():
            raise AccessError(self.env._("This copilot capability requires owner access."))
        payload = self._a1_copilot_payload(capability, input_value)
        prompt = self._a1_copilot_prompt_label(capability, input_value)
        request_id, result, result_hash = self._a1_copilot_call(capability, payload)
        now = fields.Datetime.now()
        was_empty = not conversation.message_ids
        messages = (
            self.env["a1.copilot.message"]
            .sudo()
            .with_context(a1_copilot_message=True)
            .create(
                [
                    {
                        "conversation_id": conversation.id,
                        "role": "user",
                        "content": prompt,
                        "capability": capability,
                        "request_id": request_id,
                        "created_at": now,
                    },
                    {
                        "conversation_id": conversation.id,
                        "role": "assistant",
                        "content": result["display_text"],
                        "capability": capability,
                        "request_id": request_id,
                        "citations_json": result["citations"],
                        "result_hash": result_hash,
                        "model_used": result["model_used"],
                        "created_at": now,
                    },
                ]
            )
        )
        update_values = {"last_message_at": now}
        if was_empty and input_value:
            update_values["name"] = str(input_value).strip()[:120]
        conversation.with_context(a1_copilot_internal=True).write(update_values)
        return {
            "conversation": {"id": conversation.id, "name": conversation.name},
            "messages": [self._a1_copilot_message_values(message) for message in messages],
            "result": result,
        }

    @api.model
    def a1_copilot_request_sync(self, confirm, idempotency_key):
        self._a1_copilot_check_user()
        if not self._a1_copilot_is_owner():
            raise AccessError(self.env._("This copilot task requires owner access."))
        if confirm is not True:
            raise ValidationError(self.env._("Confirm the read-only Armsoft synchronization task."))
        if not isinstance(idempotency_key, str) or not SAFE_KEY.fullmatch(idempotency_key):
            raise ValidationError(self.env._("The task idempotency key is invalid."))
        existing = self.env["a1.copilot.task"].search(
            [
                ("company_id", "=", self.env.company.id),
                ("user_id", "=", self.env.uid),
                ("task_type", "=", "armsoft_sync"),
                ("idempotency_key", "=", idempotency_key),
            ],
            limit=1,
        )
        if existing:
            return {
                "id": existing.id,
                "state": existing.state,
                "created": False,
                "external_request_id": existing.external_request_id,
            }
        request_id, result, result_hash = self._a1_copilot_call(
            "task.armsoft_sync",
            {"confirm": True, "idempotency_key": idempotency_key},
        )
        task = (
            self.env["a1.copilot.task"]
            .sudo()
            .with_context(a1_copilot_task=True)
            .create(
                {
                    "company_id": self.env.company.id,
                    "user_id": self.env.uid,
                    "task_type": "armsoft_sync",
                    "idempotency_key": idempotency_key,
                    "request_id": request_id,
                    "external_request_id": result["data"].get("request_id", ""),
                    "state": "queued" if result["data"].get("queued") else "rejected",
                    "result_hash": result_hash,
                }
            )
        )
        return {
            "id": task.id,
            "state": task.state,
            "created": True,
            "external_request_id": task.external_request_id,
        }


class A1CopilotMessage(models.Model):
    _name = "a1.copilot.message"
    _description = "A1 Copilot Immutable Message"
    _order = "created_at, id"

    conversation_id = fields.Many2one(
        "a1.copilot.conversation",
        required=True,
        ondelete="restrict",
        index=True,
    )
    company_id = fields.Many2one(related="conversation_id.company_id", store=True, index=True)
    user_id = fields.Many2one(related="conversation_id.user_id", store=True, index=True)
    channel = fields.Selection(related="conversation_id.channel", store=True, index=True)
    role = fields.Selection(
        [("user", "User"), ("assistant", "Assistant"), ("system", "System")],
        required=True,
        readonly=True,
        index=True,
    )
    content = fields.Text(required=True, readonly=True)
    content_hash = fields.Char(required=True, readonly=True, index=True)
    capability = fields.Char(required=True, readonly=True, index=True)
    request_id = fields.Char(required=True, readonly=True, index=True)
    citations_json = fields.Json(readonly=True)
    result_hash = fields.Char(readonly=True, index=True)
    model_used = fields.Boolean(readonly=True)
    created_at = fields.Datetime(required=True, default=fields.Datetime.now, readonly=True, index=True)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get("a1_copilot_message"):
            raise AccessError(self.env._("Copilot messages are created only by the local gateway."))
        for vals in vals_list:
            content = str(vals.get("content") or "")
            if not content or len(content) > MAX_MESSAGE_CHARS or "\x00" in content:
                raise ValidationError(self.env._("The copilot message is invalid."))
            vals["content_hash"] = hashlib.sha256(content.encode("utf-8")).hexdigest()
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(self.env._("Copilot messages are immutable."))

    def unlink(self):
        raise AccessError(self.env._("Copilot messages cannot be deleted."))


class A1CopilotTask(models.Model):
    _name = "a1.copilot.task"
    _description = "A1 Copilot Governed Task"
    _order = "created_at desc, id desc"

    company_id = fields.Many2one("res.company", required=True, readonly=True, index=True)
    user_id = fields.Many2one("res.users", required=True, readonly=True, index=True)
    task_type = fields.Selection([("armsoft_sync", "Read-only Armsoft synchronization")], required=True, readonly=True)
    idempotency_key = fields.Char(required=True, readonly=True, index=True)
    request_id = fields.Char(required=True, readonly=True, index=True)
    external_request_id = fields.Char(readonly=True, index=True)
    state = fields.Selection(
        [("queued", "Queued"), ("rejected", "Rejected")],
        required=True,
        readonly=True,
        index=True,
    )
    result_hash = fields.Char(required=True, readonly=True, index=True)
    created_at = fields.Datetime(required=True, default=fields.Datetime.now, readonly=True)

    _task_idempotency_unique = models.Constraint(
        "UNIQUE (company_id, user_id, task_type, idempotency_key)",
        "This copilot task request already exists.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get("a1_copilot_task"):
            raise AccessError(self.env._("Copilot tasks are created only by the local gateway."))
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(self.env._("Copilot task evidence is immutable."))

    def unlink(self):
        raise AccessError(self.env._("Copilot task evidence cannot be deleted."))


class A1CopilotAuditEvent(models.Model):
    _name = "a1.copilot.audit.event"
    _description = "A1 Copilot Value-Free Audit Event"
    _order = "occurred_at desc, id desc"

    request_id = fields.Char(required=True, readonly=True, index=True)
    company_id = fields.Many2one("res.company", required=True, readonly=True, index=True)
    actor_id = fields.Many2one("res.users", required=True, readonly=True, index=True)
    channel = fields.Selection(
        [("odoo", "Odoo"), ("telegram", "Telegram"), ("whatsapp", "WhatsApp")],
        required=True,
        readonly=True,
        index=True,
    )
    capability = fields.Char(required=True, readonly=True, index=True)
    outcome = fields.Selection(
        [("allowed", "Allowed"), ("denied", "Denied")],
        required=True,
        readonly=True,
        index=True,
    )
    request_hash = fields.Char(required=True, readonly=True, index=True)
    result_hash = fields.Char(readonly=True, index=True)
    reason_code = fields.Char(readonly=True, index=True)
    occurred_at = fields.Datetime(required=True, default=fields.Datetime.now, readonly=True, index=True)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get("a1_copilot_audit"):
            raise AccessError(self.env._("Copilot audit events are created only by the local gateway."))
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(self.env._("Copilot audit events are immutable."))

    def unlink(self):
        raise AccessError(self.env._("Copilot audit events cannot be deleted."))
