"""Persistent audit log for blocked ``account.move`` /
``account.journal`` attempts.

Stored as a regular ``models.Model`` (not TransientModel) so it
survives across requests — the operator UI surfaces the last 50
entries on the company form. Created with ``sudo()`` so a blocked
write never fails before the audit row is persisted.
"""

import json

from odoo import _, api, fields, models


class A1AccountingAuditLog(models.Model):
    _name = "a1.accounting.audit.log"
    _description = "A1 Accounting Contract Audit Log"
    _order = "timestamp desc, id desc"
    _log_access = False

    timestamp = fields.Datetime(
        default=fields.Datetime.now, required=True, index=True
    )
    user_id = fields.Many2one("res.users", string="User")
    company_id = fields.Many2one("res.company", string="Company")
    attempted_model = fields.Char(required=True, index=True)
    attempted_operation = fields.Char(required=True)
    blocked = fields.Boolean(default=True)
    caller_module = fields.Char(index=True)
    payload = fields.Text()  # JSON; redacted — never contains passwords

    def _redact_payload(self, raw):
        """Best-effort JSON redactor — never raises."""
        try:
            data = json.loads(raw) if isinstance(raw, str) else dict(raw or {})
        except (TypeError, ValueError):
            return "{}"
        # Strip obvious sensitive keys
        sensitive = {"password", "passwd", "secret", "token", "api_key"}
        for key in list(data.keys()):
            if any(s in key.lower() for s in sensitive):
                data[key] = "***REDACTED***"
        try:
            return json.dumps(data, default=str, ensure_ascii=False)
        except (TypeError, ValueError):
            return "{}"

    @api.model
    def record_blocked_attempt(
        self,
        attempted_model,
        attempted_operation,
        caller_module,
        raw_payload,
        company=None,
    ):
        """Persist one audit row. Always ``sudo()`` so blocked writes can never
        silently drop the log line.
        """
        payload_json = self._redact_payload(raw_payload)
        vals = {
            "attempted_model": str(attempted_model),
            "attempted_operation": str(attempted_operation),
            "caller_module": str(caller_module or ""),
            "blocked": True,
            "payload": payload_json,
            "user_id": self.env.user.id,
            "company_id": (company or self.env.company).id,
        }
        return self.sudo().create(vals)