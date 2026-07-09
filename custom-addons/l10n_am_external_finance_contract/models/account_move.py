"""Runtime contract for ``account.move``.

Overrides ``create`` and ``write`` so that — when a company's
``a1_accounting_mode == 'import_only'`` — any caller outside
``odoo.addons.l10n_am_external_finance.*`` raises ``UserError`` and
writes one audit row. Internal ORM flows (e.g. ``account.move.copy``
fan-outs during demo) are protected the same way; the import wizard
is the single trusted writer.
"""

import json
import logging

from odoo import _, api, models
from odoo.exceptions import UserError

from .contract_guard import (
    first_external_finance_caller_module,
    is_external_finance_caller,
)

_logger = logging.getLogger(__name__)


_SEEDED_JOURNAL_ALLOWLIST = {
    # Codes that may be created even in import_only mode (seed/import
    # helpers use these; manually-created journals with other codes
    # are blocked).
    "MISC",
    "EXFIN-IMPORT",
}


def _redact_vals(vals):
    """Strip keys we never want to log in audit (binary, large text)."""
    if not isinstance(vals, (list, tuple)):
        payload_source = [vals]
    else:
        payload_source = list(vals)
    safe = []
    for entry in payload_source:
        if not isinstance(entry, dict):
            safe.append({"_non_dict": repr(entry)[:200]})
            continue
        cleaned = {}
        for k, v in entry.items():
            if k in ("line_ids", "invoice_line_ids", "tax_line_ids"):
                cleaned[k] = "<many2many/one2many — {} records>".format(
                    len(v) if hasattr(v, "__len__") else "n"
                )
            elif isinstance(v, bytes):
                cleaned[k] = "<binary, {} bytes>".format(len(v))
            else:
                try:
                    json.dumps(v)
                    cleaned[k] = v
                except (TypeError, ValueError):
                    cleaned[k] = repr(v)[:200]
        safe.append(cleaned)
    return safe


class AccountMove(models.Model):
    _inherit = "account.move"

    def _a1_contract_enforce(self, operation, vals):
        """Apply the import-only contract to ``operation`` (``create``/``write``).

        Walks the call stack once. Returns None if the call is allowed;
        raises ``UserError`` if blocked. Always writes an audit row when
        blocked (using sudo so the row lands even on rollback-free paths).
        """
        if not vals:
            return None
        # Trust the import wizard unconditionally.
        if is_external_finance_caller():
            return None
        # Check per-company mode. We may be invoked on a recordset that
        # touches several companies; only enforce against companies that
        # are in import_only mode.
        companies = self.env["res.company"].sudo()
        if self and self.env.context.get("force_company"):
            companies |= self.env["res.company"].browse(
                self.env.context["force_company"]
            )
        if "company_id" in (vals[0] if isinstance(vals, list) else vals):
            v = vals[0] if isinstance(vals, list) else vals
            companies |= self.env["res.company"].browse(v["company_id"])
        if not self and isinstance(vals, list) and vals:
            v0 = vals[0] if isinstance(vals, list) else vals
            cid = v0.get("company_id") if isinstance(v0, dict) else None
            if cid:
                companies |= self.env["res.company"].browse(cid)
        # Always include the env.company as a candidate.
        companies |= self.env["res.company"].browse(self.env.company.id)
        modes = {
            c.id: (c.a1_accounting_mode or "import_only")
            for c in companies.exists()
        }
        if "import_only" not in modes.values():
            return None
        # Block + audit.
        caller_module = first_external_finance_caller_module()
        # Best-effort audit; we use sudo so the create never collides
        # with the user's access rights on the audit model.
        try:
            self.env["a1.accounting.audit.log"].sudo().record_blocked_attempt(
                attempted_model=self._name,
                attempted_operation=operation,
                caller_module=caller_module or "unknown",
                raw_payload=_redact_vals(vals),
                company=self.env.company,
            )
        except Exception:  # pragma: no cover — never let audit fail the gate
            _logger.exception(
                "A1 contract audit row write failed for %s.%s",
                self._name,
                operation,
            )
        raise UserError(
            _(
                "A1 accounting contract forbids %(operation)s on %(model)s "
                "while a1_accounting_mode='import_only'. The current "
                "call originates from '%(caller)s' which is not in the "
                "trusted l10n_am_external_finance module family. "
                "Switch the company's a1_accounting_mode to 'dual' (CPA "
                "override) to permit manual postings."
            )
            % {
                "operation": operation,
                "model": self._name,
                "caller": caller_module or "unknown",
            }
        )

    @api.model_create_multi
    def create(self, vals_list):
        vals_list = list(vals_list)
        # Walk once for the whole create batch.
        if vals_list:
            self._a1_contract_enforce("create", vals_list)
        return super().create(vals_list)

    def write(self, vals):
        if vals:
            self._a1_contract_enforce("write", vals)
        return super().write(vals)