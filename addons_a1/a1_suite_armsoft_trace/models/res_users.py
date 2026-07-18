from __future__ import annotations

import re

from odoo import api, models
from odoo.exceptions import AccessError, UserError

from ..services.gateway_client import (
    GatewayAmbiguousDocument,
    GatewayClient,
    GatewayProtocolError,
    GatewayUnavailable,
)

SAFE_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
SOURCE_MODES = frozenset({"file_import", "database_mirror", "online_api", "hybrid"})
SOURCE_ISN_RE = re.compile(
    r"[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}\Z"
)


class ResUsers(models.Model):
    _inherit = "res.users"

    @api.model
    def _a1_armsoft_check_owner(self):
        user = self.env.user
        if user.share or not user.has_group("a1_suite_armsoft_trace.group_a1_armsoft_owner"):
            raise AccessError(self.env._("Armsoft trace owner access is required."))

    @api.model
    def _a1_armsoft_client(self):
        return GatewayClient()

    @api.model
    def _a1_armsoft_limit(self, limit):
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise UserError(self.env._("The requested result limit is invalid."))
        return limit

    @api.model
    def _a1_armsoft_key(self, value, label):
        if not isinstance(value, str) or not SAFE_KEY.fullmatch(value.strip()):
            raise UserError(self.env._("The %(label)s is invalid.", label=label))
        return value.strip()

    @api.model
    def _a1_armsoft_call(self, action, payload):
        self._a1_armsoft_check_owner()
        try:
            return self._a1_armsoft_client().call(
                action,
                payload,
                company_id=self.env.company.id,
                actor_id=self.env.uid,
            )
        except GatewayAmbiguousDocument as exc:
            raise UserError(
                self.env._(
                    "More than one Armsoft document uses this number. Search by the exact source identity (fISN)."
                )
            ) from exc
        except (GatewayProtocolError, GatewayUnavailable) as exc:
            raise UserError(self.env._("Armsoft source trace is unavailable.")) from exc

    @api.model
    def a1_armsoft_sync_status(self):
        self._a1_armsoft_check_owner()
        try:
            return self._a1_armsoft_client().call(
                "sync_status",
                {},
                company_id=self.env.company.id,
                actor_id=self.env.uid,
            )
        except (GatewayProtocolError, GatewayUnavailable):
            return {
                "schema_version": 1,
                "tool": "a1.armsoft.sync_status",
                "available": False,
                "latest_run": None,
                "latest_publication": None,
                "latest_issue_count": 0,
                "sync_request_counts": {},
            }

    @api.model
    def a1_armsoft_source_mode_status(self):
        self._a1_armsoft_check_owner()
        try:
            return self._a1_armsoft_client().call(
                "source_mode_status",
                {},
                company_id=self.env.company.id,
                actor_id=self.env.uid,
            )
        except (GatewayProtocolError, GatewayUnavailable):
            return {
                "schema_version": 1,
                "tool": "a1.armsoft.source_mode_status",
                "available": False,
                "configured_mode": None,
                "configured_mode_has_publication": False,
                "latest_request": None,
                "request_available": False,
                "request_changes_configuration": False,
                "request_stores_credentials": False,
                "request_activates_connector": False,
                "modes": [
                    {
                        "mode": mode,
                        "configured": False,
                        "requestable": False,
                        "customer_certification_required": True,
                    }
                    for mode in ("file_import", "database_mirror", "online_api", "hybrid")
                ],
            }

    @api.model
    def a1_armsoft_request_source_mode(self, mode, confirm, idempotency_key):
        if confirm is not True:
            raise UserError(self.env._("Confirm the Armsoft connection-mode request."))
        if not isinstance(mode, str) or mode not in SOURCE_MODES:
            raise UserError(self.env._("The requested Armsoft connection mode is invalid."))
        key = self._a1_armsoft_key(idempotency_key, self.env._("idempotency key"))
        return self._a1_armsoft_call(
            "request_source_mode",
            {"confirm": True, "mode": mode, "idempotency_key": key},
        )

    @api.model
    def a1_armsoft_sync_now(self, confirm, idempotency_key):
        if confirm is not True:
            raise UserError(self.env._("Confirm the Armsoft synchronization request."))
        key = self._a1_armsoft_key(idempotency_key, self.env._("idempotency key"))
        return self._a1_armsoft_call(
            "sync_now",
            {"confirm": True, "idempotency_key": key},
        )

    @api.model
    def a1_armsoft_supplier_balances(self, limit=200):
        return self._a1_armsoft_call(
            "supplier_balances",
            {"limit": self._a1_armsoft_limit(limit), "locale": self.env.lang},
        )

    @api.model
    def a1_armsoft_trace_supplier(self, partner_key, limit=300, balance_key=None):
        key = self._a1_armsoft_key(partner_key, self.env._("supplier identity"))
        payload = {
            "partner_key": key,
            "limit": self._a1_armsoft_limit(limit),
            "locale": self.env.lang,
        }
        if balance_key is not None:
            payload["balance_key"] = self._a1_armsoft_key(
                balance_key, self.env._("supplier identity")
            )
        return self._a1_armsoft_call(
            "trace_supplier",
            payload,
        )

    @api.model
    def a1_armsoft_trace_document(self, document_reference, limit=300):
        reference = self._a1_armsoft_key(
            document_reference, self.env._("document number or source identity")
        )
        payload = {"limit": self._a1_armsoft_limit(limit), "locale": self.env.lang}
        if SOURCE_ISN_RE.fullmatch(reference.upper()):
            payload["source_isn"] = reference.upper()
        else:
            payload["document_number"] = reference
        return self._a1_armsoft_call(
            "trace_document",
            payload,
        )

    @api.model
    def a1_armsoft_reconcile(self, run_id=None):
        payload = {}
        if run_id is not None:
            payload["run_id"] = self._a1_armsoft_key(run_id, self.env._("run identity"))
        return self._a1_armsoft_call("reconcile", payload)

    @api.model
    def a1_armsoft_unmapped_records(self, limit=200):
        return self._a1_armsoft_call(
            "unmapped_records",
            {"limit": self._a1_armsoft_limit(limit)},
        )
