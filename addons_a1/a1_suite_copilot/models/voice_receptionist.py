from __future__ import annotations

import re

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

HEX64 = re.compile(r"[0-9a-f]{64}\Z")
SAFE_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
FORBIDDEN_CAPABILITY_PREFIXES = (
    "account.",
    "armsoft.write",
    "bank.write",
    "finance.post",
    "payment.",
    "raw.",
)
VOICE_SELECTION_SHA256 = "3e35773e0c9916c6e7d55c7668666e1ec1bf501160e822513a13aa2aea2d100d"


def _check_digest(value):
    return not value or HEX64.fullmatch(value)


def _is_voice_gateway(env):
    return env.user.has_group("a1_suite_copilot.group_a1_voice_gateway")


class A1VoiceReceptionistProfile(models.Model):
    _name = "a1.voice.receptionist.profile"
    _description = "A1 Voice Assistant Profile"
    _order = "company_id, name, id"

    name = fields.Char(required=True)
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    audience = fields.Selection(
        [
            ("external_receptionist", "External receptionist"),
            ("internal_assistant", "Internal assistant"),
        ],
        required=True,
        default="external_receptionist",
        index=True,
    )
    provider_route = fields.Selection(
        [
            ("a1_sovereign", "A1 sovereign cascade"),
            ("gemini_live", "Gemini Live native audio evaluation"),
            ("elevenlabs", "ElevenLabs managed evaluation"),
            ("azure_speech", "Azure Speech evaluation"),
        ],
        required=True,
        default="a1_sovereign",
        index=True,
    )
    preferred_language = fields.Selection(
        [("hy", "Armenian"), ("ru", "Russian"), ("en", "English"), ("ar", "Arabic")],
        required=True,
        default="hy",
    )
    web_enabled = fields.Boolean(string="Web Channel Requested", default=True)
    sip_enabled = fields.Boolean(string="SIP Channel Requested")
    telegram_enabled = fields.Boolean(string="Telegram Channel Requested")
    whatsapp_enabled = fields.Boolean(string="WhatsApp Channel Requested")
    cloud_processing_allowed = fields.Boolean(
        default=False,
        help="Explicit tenant opt-in for an evaluation route. It does not certify or activate that provider.",
    )
    raw_audio_retention = fields.Boolean(default=False, readonly=True)
    state = fields.Selection(
        [("draft", "Draft"), ("evaluation", "Evaluation only"), ("disabled", "Disabled")],
        required=True,
        default="draft",
        index=True,
    )
    selection_sha256 = fields.Char(required=True, readonly=True, default=VOICE_SELECTION_SHA256)
    session_ids = fields.One2many("a1.voice.receptionist.session", "profile_id", readonly=True)
    session_count = fields.Integer(compute="_compute_session_count")

    @api.depends("session_ids")
    def _compute_session_count(self):
        for profile in self:
            profile.session_count = len(profile.session_ids)

    @api.constrains("selection_sha256")
    def _check_selection_sha256(self):
        for profile in self:
            if not _check_digest(profile.selection_sha256):
                raise ValidationError(self.env._("The voice provider selection digest is invalid."))

    @api.constrains("provider_route", "cloud_processing_allowed", "state")
    def _check_cloud_evaluation_opt_in(self):
        for profile in self:
            if (
                profile.state == "evaluation"
                and profile.provider_route != "a1_sovereign"
                and not profile.cloud_processing_allowed
            ):
                raise ValidationError(self.env._("Cloud voice evaluation requires explicit tenant opt-in."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.user.has_group("a1_suite_copilot.group_a1_copilot_owner"):
            raise AccessError(self.env._("Only a Copilot Owner can configure voice profiles."))
        for vals in vals_list:
            vals["company_id"] = self.env.company.id
            if vals.get("selection_sha256") not in (None, VOICE_SELECTION_SHA256):
                raise ValidationError(self.env._("The voice provider selection digest is invalid."))
            vals["selection_sha256"] = VOICE_SELECTION_SHA256
            if vals.get("raw_audio_retention"):
                raise ValidationError(self.env._("Raw voice audio retention is disabled."))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.user.has_group("a1_suite_copilot.group_a1_copilot_owner"):
            raise AccessError(self.env._("Only a Copilot Owner can configure voice profiles."))
        if "company_id" in vals or "selection_sha256" in vals or vals.get("raw_audio_retention"):
            raise AccessError(self.env._("Voice profile ownership and raw-audio policy are immutable."))
        return super().write(vals)

    def unlink(self):
        raise AccessError(self.env._("Voice profiles cannot be deleted."))


class A1VoiceReceptionistSession(models.Model):
    _name = "a1.voice.receptionist.session"
    _description = "A1 Voice Assistant Session"
    _order = "started_at desc, id desc"

    session_key = fields.Char(required=True, readonly=True, index=True)
    company_id = fields.Many2one("res.company", required=True, readonly=True, index=True)
    profile_id = fields.Many2one("a1.voice.receptionist.profile", required=True, readonly=True, index=True)
    audience = fields.Selection(related="profile_id.audience", store=True, readonly=True)
    channel = fields.Selection(
        [("web", "Web"), ("sip", "Telephone / SIP"), ("telegram", "Telegram"), ("whatsapp", "WhatsApp"), ("odoo", "Odoo")],
        required=True,
        readonly=True,
        index=True,
    )
    language = fields.Selection(
        [("hy", "Armenian"), ("ru", "Russian"), ("en", "English"), ("ar", "Arabic")],
        required=True,
        readonly=True,
        index=True,
    )
    caller_hash = fields.Char(readonly=True, index=True)
    state = fields.Selection(
        [
            ("listening", "Listening"),
            ("thinking", "Thinking"),
            ("speaking", "Speaking"),
            ("handoff", "Human handoff"),
            ("completed", "Completed"),
            ("failed", "Session failed"),
        ],
        required=True,
        readonly=True,
        default="listening",
        index=True,
    )
    transcript_digest = fields.Char(readonly=True, index=True)
    event_count = fields.Integer(readonly=True)
    started_at = fields.Datetime(required=True, default=fields.Datetime.now, readonly=True, index=True)
    ended_at = fields.Datetime(readonly=True, index=True)
    action_ids = fields.One2many("a1.voice.receptionist.action", "session_id", readonly=True)
    handoff_ids = fields.One2many("a1.voice.receptionist.handoff", "session_id", readonly=True)

    _session_key_unique = models.Constraint(
        "UNIQUE (company_id, session_key)",
        "This voice session identity already exists.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get("a1_voice_receptionist_ingress") or not _is_voice_gateway(self.env):
            raise AccessError(self.env._("Voice sessions are created only by the local receptionist gateway."))
        for vals in vals_list:
            profile = self.env["a1.voice.receptionist.profile"].browse(vals.get("profile_id")).exists()
            if not profile or profile.company_id != self.env.company:
                raise ValidationError(self.env._("The voice profile does not belong to the active company."))
            vals["company_id"] = self.env.company.id
            if SAFE_KEY.fullmatch(str(vals.get("session_key") or "")) is None:
                raise ValidationError(self.env._("The voice session identity is invalid."))
            if not _check_digest(vals.get("caller_hash")) or not _check_digest(vals.get("transcript_digest")):
                raise ValidationError(self.env._("Voice session evidence contains an invalid digest."))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.context.get("a1_voice_receptionist_ingress") or not _is_voice_gateway(self.env):
            raise AccessError(self.env._("Voice sessions are updated only by the local receptionist gateway."))
        if set(vals) - {"language", "state", "transcript_digest", "event_count", "ended_at"}:
            raise AccessError(self.env._("Voice session identity is immutable."))
        if not _check_digest(vals.get("transcript_digest")):
            raise ValidationError(self.env._("Voice session evidence contains an invalid digest."))
        return super().write(vals)

    def unlink(self):
        raise AccessError(self.env._("Voice sessions cannot be deleted."))


class A1VoiceReceptionistAction(models.Model):
    _name = "a1.voice.receptionist.action"
    _description = "A1 Voice Governed Action"
    _order = "requested_at desc, id desc"

    session_id = fields.Many2one("a1.voice.receptionist.session", required=True, readonly=True, index=True)
    company_id = fields.Many2one(related="session_id.company_id", store=True, readonly=True, index=True)
    action_key = fields.Char(required=True, readonly=True, index=True)
    capability = fields.Char(required=True, readonly=True, index=True)
    idempotency_key = fields.Char(required=True, readonly=True, index=True)
    payload_digest = fields.Char(required=True, readonly=True, index=True)
    result_digest = fields.Char(readonly=True, index=True)
    state = fields.Selection(
        [
            ("ready_to_enqueue", "Ready to enqueue"),
            ("queued", "Queued"),
            ("denied", "Denied"),
            ("completed", "Completed"),
            ("failed", "Action failed"),
        ],
        required=True,
        readonly=True,
        index=True,
    )
    denial_code = fields.Char(readonly=True, index=True)
    requested_at = fields.Datetime(required=True, default=fields.Datetime.now, readonly=True, index=True)

    _action_key_unique = models.Constraint(
        "UNIQUE (company_id, action_key)",
        "This voice action identity already exists.",
    )
    _action_idempotency_unique = models.Constraint(
        "UNIQUE (company_id, idempotency_key)",
        "This voice action request already exists.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get("a1_voice_receptionist_ingress") or not _is_voice_gateway(self.env):
            raise AccessError(self.env._("Voice actions are created only by the local receptionist gateway."))
        for vals in vals_list:
            capability = str(vals.get("capability") or "")
            if SAFE_KEY.fullmatch(capability) is None or capability.startswith(FORBIDDEN_CAPABILITY_PREFIXES):
                raise AccessError(self.env._("This voice action is outside the approved capability boundary."))
            if not _check_digest(vals.get("payload_digest")) or not _check_digest(vals.get("result_digest")):
                raise ValidationError(self.env._("Voice action evidence contains an invalid digest."))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.context.get("a1_voice_receptionist_executor") or not _is_voice_gateway(self.env):
            raise AccessError(self.env._("Voice action results are updated only by an approved executor."))
        if set(vals) - {"state", "result_digest", "denial_code"}:
            raise AccessError(self.env._("Voice action identity is immutable."))
        if not _check_digest(vals.get("result_digest")):
            raise ValidationError(self.env._("Voice action evidence contains an invalid digest."))
        return super().write(vals)

    def unlink(self):
        raise AccessError(self.env._("Voice actions cannot be deleted."))


class A1VoiceReceptionistHandoff(models.Model):
    _name = "a1.voice.receptionist.handoff"
    _description = "A1 Voice Human Handoff"
    _order = "requested_at desc, id desc"

    session_id = fields.Many2one("a1.voice.receptionist.session", required=True, readonly=True, index=True)
    company_id = fields.Many2one(related="session_id.company_id", store=True, readonly=True, index=True)
    reason_code = fields.Char(required=True, readonly=True, index=True)
    target = fields.Char(required=True, readonly=True, index=True)
    state = fields.Selection(
        [("requested", "Requested"), ("connected", "Connected"), ("failed", "Handoff failed")],
        required=True,
        readonly=True,
        default="requested",
        index=True,
    )
    context_digest = fields.Char(required=True, readonly=True, index=True)
    requested_at = fields.Datetime(required=True, default=fields.Datetime.now, readonly=True, index=True)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get("a1_voice_receptionist_ingress") or not _is_voice_gateway(self.env):
            raise AccessError(self.env._("Voice handoffs are created only by the local receptionist gateway."))
        for vals in vals_list:
            if not _check_digest(vals.get("context_digest")):
                raise ValidationError(self.env._("Voice handoff evidence contains an invalid digest."))
        return super().create(vals_list)

    def write(self, vals):
        if (
            not self.env.context.get("a1_voice_receptionist_ingress")
            or not _is_voice_gateway(self.env)
            or set(vals) - {"state"}
        ):
            raise AccessError(self.env._("Voice handoffs are updated only by the local receptionist gateway."))
        return super().write(vals)

    def unlink(self):
        raise AccessError(self.env._("Voice handoff evidence cannot be deleted."))
