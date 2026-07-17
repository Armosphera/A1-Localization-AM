from __future__ import annotations

import logging

from odoo.exceptions import AccessError


_logger = logging.getLogger(__name__)


def block_accounting_operation(recordset, operation, *, attempt_size=None):
    size = attempt_size if attempt_size is not None else max(len(recordset), 1)
    recordset.env["a1.lockdown.audit"]._record_blocked_attempt(
        model_name=recordset._name,
        operation=operation,
        record_ids=recordset.ids,
        attempt_size=size,
    )
    _logger.warning(
        "A1 accounting mutation blocked model=%s operation=%s uid=%s",
        recordset._name,
        operation,
        recordset.env.uid,
    )
    raise AccessError(
        recordset.env._(
            "A1 Suite uses external finance only. Odoo accounting mutations "
            "are blocked; correct the source system and import a reversal or "
            "replacement."
        )
    )
