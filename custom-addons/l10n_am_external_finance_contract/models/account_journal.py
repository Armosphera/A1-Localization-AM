"""Runtime contract for ``account.journal``.

Blocks manual journal creation in import_only mode unless the journal
code is on the seeded allowlist (e.g. ``MISC``, ``EXFIN-IMPORT``).
"""

import json
import logging

from odoo import _, api, models
from odoo.exceptions import UserError

from .account_move import _SEEDED_JOURNAL_ALLOWLIST, _redact_vals
from .contract_guard import (
    _JOURNAL_TRUSTED_CALLER_PREFIXES,
    first_external_finance_caller_module,
    is_external_finance_caller,
)

_logger = logging.getLogger(__name__)


class AccountJournal(models.Model):
    _inherit = "account.journal"

    def _a1_contract_enforce(self, vals_list):
        if not vals_list:
            return None
        if is_external_finance_caller(prefixes=_JOURNAL_TRUSTED_CALLER_PREFIXES):
            return None
        # Determine which companies are in import_only.
        target_companies = self.env["res.company"].browse(
            [
                v["company_id"]
                for v in vals_list
                if isinstance(v, dict) and v.get("company_id")
            ]
            or [self.env.company.id]
        )
        import_only_companies = target_companies.filtered(
            lambda c: (c.a1_accounting_mode or "import_only") == "import_only"
        )
        if not import_only_companies:
            return None
        # Allow only seeded codes.
        blocked_entries = []
        for entry in vals_list:
            if not isinstance(entry, dict):
                continue
            code = (entry.get("code") or "").upper().strip()
            if code in _SEEDED_JOURNAL_ALLOWLIST:
                continue
            blocked_entries.append(entry)
        if not blocked_entries:
            return None
        caller_module = first_external_finance_caller_module(
            prefixes=_JOURNAL_TRUSTED_CALLER_PREFIXES
        )
        try:
            self.env["a1.accounting.audit.log"].sudo().record_blocked_attempt(
                attempted_model="account.journal",
                attempted_operation="create",
                caller_module=caller_module or "unknown",
                raw_payload=_redact_vals(blocked_entries),
                company=self.env.company,
            )
        except Exception:  # pragma: no cover
            _logger.exception("A1 contract audit row write failed for journal")
        raise UserError(
            _(
                "A1 accounting contract forbids manual journal creation "
                "while a1_accounting_mode='import_only'. Allowed seed "
                "codes: %(allowed)s. Caller: %(caller)s."
            )
            % {
                "allowed": ", ".join(sorted(_SEEDED_JOURNAL_ALLOWLIST)),
                "caller": caller_module or "unknown",
            }
        )

    @api.model_create_multi
    def create(self, vals_list):
        vals_list = list(vals_list)
        self._a1_contract_enforce(vals_list)
        return super().create(vals_list)