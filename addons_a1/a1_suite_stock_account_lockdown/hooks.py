from __future__ import annotations

import hashlib
import json
import logging

from odoo.exceptions import UserError

from .models.constants import INSTALL_RECEIPT_CONTEXT


_logger = logging.getLogger(__name__)


def _bootstrap_rows(env):
    env.cr.execute(
        """
        SELECT id, product_id, lot_id, move_id, value, date, company_id,
               description, user_id
          FROM product_value
         ORDER BY id
        """
    )
    return [
        {
            "id": row[0],
            "product_id": row[1],
            "lot_id": row[2],
            "move_id": row[3],
            "value": str(row[4]),
            "date": str(row[5]),
            "company_id": row[6],
            "description": row[7],
            "user_id": row[8],
        }
        for row in env.cr.fetchall()
    ]


def post_init_hook(env):
    """Remove only stock_account's fresh bootstrap values, then seal the model."""
    rows = _bootstrap_rows(env)
    unexpected = [
        row
        for row in rows
        if row["description"] != "Initial cost"
        or row["lot_id"] is not None
        or row["move_id"] is not None
    ]
    if unexpected:
        raise UserError(
            env._(
                "A1 Suite cannot enable the warehouse bridge because pre-existing "
                "native stock valuation evidence was found. Review and remove the "
                "bridge outside the production database."
            )
        )

    env.cr.execute(
        """
        SELECT COUNT(*)
          FROM stock_move
         WHERE COALESCE(value, 0) <> 0
            OR account_move_id IS NOT NULL
        """
    )
    unsafe_move_count = env.cr.fetchone()[0]
    if unsafe_move_count:
        raise UserError(
            env._(
                "A1 Suite cannot enable the warehouse bridge because native-valued "
                "stock moves already exist."
            )
        )

    canonical = json.dumps(rows, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    fingerprint = hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    # product_value did not exist before stock_account. At this point every row
    # has been proven to be that module's same-transaction "Initial cost" seed.
    env.cr.execute("DELETE FROM product_value")

    source_module = env["ir.module.module"].sudo().search(
        [("name", "=", "stock_account")], limit=1
    )
    env["a1.stock.lockdown.receipt"].sudo().with_context(
        **{INSTALL_RECEIPT_CONTEXT: True}
    ).create(
        {
            "bootstrap_row_count": len(rows),
            "bootstrap_rows_sha256": fingerprint,
            "source_module_version": (
                source_module.installed_version or source_module.latest_version or "unknown"
            ),
        }
    )
    _logger.warning(
        "A1 stock-accounting bridge sealed; removed %s verified bootstrap product values",
        len(rows),
    )
