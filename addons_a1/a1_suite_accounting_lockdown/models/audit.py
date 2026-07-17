from __future__ import annotations

import logging

from odoo import SUPERUSER_ID, api, fields, models
from odoo.exceptions import AccessError

from .constants import AUDIT_WRITE_CONTEXT, OPERATION_SELECTION


_logger = logging.getLogger(__name__)


class A1LockdownAudit(models.Model):
    _name = "a1.lockdown.audit"
    _description = "A1 Suite Blocked Accounting Attempt"
    _order = "occurred_at desc, id desc"
    _rec_name = "model_name"

    occurred_at = fields.Datetime(
        string="Occurred At",
        required=True,
        readonly=True,
        default=fields.Datetime.now,
        index=True,
    )
    user_id = fields.Many2one(
        "res.users",
        string="User",
        readonly=True,
        ondelete="set null",
        index=True,
    )
    user_ref_id = fields.Integer(
        string="User Reference ID",
        required=True,
        readonly=True,
        default=lambda self: self.env.uid,
        index=True,
    )
    user_login = fields.Char(string="User Login", required=True, readonly=True)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        readonly=True,
        ondelete="set null",
        index=True,
    )
    company_ref_id = fields.Integer(
        string="Company Reference ID",
        required=True,
        readonly=True,
        default=lambda self: self.env.company.id,
        index=True,
    )
    company_name = fields.Char(
        string="Company Name",
        required=True,
        readonly=True,
        default=lambda self: self.env.company.display_name,
    )
    model_name = fields.Char(string="Model", required=True, readonly=True, index=True)
    operation = fields.Selection(
        OPERATION_SELECTION,
        string="Blocked Operation",
        required=True,
        readonly=True,
        index=True,
    )
    record_ids = fields.Json(string="Record IDs", required=True, readonly=True)
    attempt_size = fields.Integer(
        string="Attempt Size",
        required=True,
        readonly=True,
        default=1,
    )
    source = fields.Selection(
        (("server", "Server"), ("http", "HTTP Request")),
        string="Source",
        required=True,
        readonly=True,
    )
    request_path = fields.Char(string="Request Path", readonly=True)
    outcome = fields.Selection(
        (("blocked", "Blocked"),),
        string="Outcome",
        required=True,
        readonly=True,
        default="blocked",
        index=True,
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su or not self.env.context.get(AUDIT_WRITE_CONTEXT):
            raise AccessError(self.env._("Lockdown audit records are append-only."))
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(self.env._("Lockdown audit records are immutable."))

    def unlink(self):
        raise AccessError(self.env._("Lockdown audit records are immutable."))

    @api.model
    def _request_metadata(self):
        try:
            from odoo.http import request

            http_request = request and getattr(request, "httprequest", None)
            if http_request:
                return "http", (http_request.path or "")[:512]
        except (AttributeError, RuntimeError):
            pass
        return "server", False

    @api.model
    def _record_blocked_attempt(
        self,
        *,
        model_name,
        operation,
        record_ids=None,
        attempt_size=1,
    ):
        source, request_path = self._request_metadata()
        normalized_record_ids = [int(record_id) for record_id in (record_ids or [])]
        actor_user_id = self.env.uid
        actor_company = self.env.company
        payload = {
            "user_ref_id": actor_user_id,
            "user_login": (self.env.user.login or str(actor_user_id))[:256],
            "company_ref_id": actor_company.id,
            "company_name": actor_company.display_name[:256],
            "model_name": model_name,
            "operation": operation,
            "record_ids": {
                "ids": normalized_record_ids,
                "count": len(normalized_record_ids),
            },
            "attempt_size": max(int(attempt_size), 1),
            "source": source,
            "request_path": request_path,
            "outcome": "blocked",
        }
        try:
            with self.env.registry.cursor() as cursor:
                audit_env = api.Environment(cursor, SUPERUSER_ID, {})
                payload.update(
                    {
                        "user_id": (
                            actor_user_id
                            if audit_env["res.users"].browse(actor_user_id).exists()
                            else False
                        ),
                        "company_id": (
                            actor_company.id
                            if audit_env["res.company"]
                            .browse(actor_company.id)
                            .exists()
                            else False
                        ),
                    }
                )
                audit_env[self._name].with_context(
                    **{AUDIT_WRITE_CONTEXT: True}
                ).create(payload)
                cursor.commit()
            return True
        except Exception:
            _logger.exception(
                "Failed to persist A1 accounting-lockdown audit metadata "
                "for model=%s operation=%s uid=%s",
                model_name,
                operation,
                self.env.uid,
            )
            return False
