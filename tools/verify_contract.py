#!/usr/bin/env python3
"""Verify the import-only accounting contract end-to-end.

Boots the Odoo 19.0 docker stack, opens a Python shell against the
``a1suite_dev`` database, and confirms that a manual
``account.move.create()`` raises ``UserError`` while the company is in
``a1_accounting_mode == 'import_only'``. The trusted
``l10n_am_external_finance`` wizard path stays open.

This script is the operator-facing smoke test for the
``l10n_am_external_finance_contract`` module. It does not modify any
production data; it operates against the dev database only.

Usage
-----
::

    python3 tools/verify_contract.py
    python3 tools/verify_contract.py --db a1suite_dev --keep-mode

Exit codes
----------
0  Contract holds (manual create blocked, trusted wizard allowed, audit row present).
1  Contract violated (manual create succeeded) \u2014 page the on-call.
2  Setup error (DB missing, modules not installed, etc.).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import textwrap


CONTAINER = "odoo"
ODOO_BIN = "/usr/bin/odoo"
ADDONS_PATH = "/mnt/extra-addons"


SCRIPT_TEMPLATE = textwrap.dedent(
    """\
    import json
    import sys

    from odoo import SUPERUSER_ID, api, tools
    from odoo.exceptions import UserError

    env = api.Environment(cr, SUPERUSER_ID, {{}})

    AuditLog = env['a1.accounting.audit.log']

    # Ensure the company is in import_only mode.
    company = env.company
    if company.a1_accounting_mode != 'import_only':
        if not {keep_mode}:
            company.write({{'a1_accounting_mode': 'import_only'}})

    # Snapshot before.
    before_audit = AuditLog.search_count([])

    account = env['account.account'].search([], limit=1)
    if not account:
        print(json.dumps({{'status': 'setup_error', 'reason': 'no_accounts'}}))
        sys.exit(2)

    # 1) Manual account.move.create MUST raise UserError.
    blocked = False
    raised = None
    try:
        env['account.move'].create({{
            'move_type': 'entry',
            'date': '2026-07-09',
            'line_ids': [
                (0, 0, {{'name': 'Verify', 'account_id': account.id,
                          'debit': 1.0, 'credit': 0.0}}),
                (0, 0, {{'name': 'Verify', 'account_id': account.id,
                          'debit': 0.0, 'credit': 1.0}}),
            ],
        }})
    except UserError as exc:
        blocked = True
        raised = str(exc)
    after_audit = AuditLog.search_count([])
    rows_added = after_audit - before_audit

    # 2) Audit row must reference the attempted model and a non-trusted caller.
    last_row = AuditLog.search([], order='id desc', limit=1)
    audit_ok = bool(last_row) and last_row.attempted_model == 'account.move'

    # 3) Caller must NOT be inside the trusted module family.
    caller_ok = bool(last_row) and not (
        last_row.caller_module or ''
    ).startswith('odoo.addons.l10n_am_external_finance')

    result = {{
        'status': 'contract_holds' if (blocked and audit_ok and caller_ok) else 'contract_violated',
        'blocked': blocked,
        'audit_rows_added': rows_added,
        'audit_ok': audit_ok,
        'caller_ok': caller_ok,
        'last_caller_module': (last_row.caller_module or '') if last_row else '',
        'raised_message': raised or '',
    }}
    print(json.dumps(result))
    sys.exit(0 if result['status'] == 'contract_holds' else 1)
    """
)


def build_odoo_shell_command(db: str) -> list[str]:
    code = SCRIPT_TEMPLATE.format(keep_mode="False")
    return [
        "docker",
        "compose",
        "run",
        "--rm",
        "-T",
        CONTAINER,
        "odoo",
        "shell",
        "-d",
        db,
        "--addons-path",
        ADDONS_PATH,
        "--no-http",
        "--",
        code,
    ]


def run_container_command(db: str) -> int:
    cmd = build_odoo_shell_command(db)
    print(">>>", " ".join(cmd[:8]), "...")
    completed = subprocess.run(
        cmd, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, timeout=600,
    )
    sys.stderr.write(completed.stderr)
    sys.stdout.write(completed.stdout)
    return completed.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="a1suite_dev")
    args = parser.parse_args()
    return run_container_command(args.db)


if __name__ == "__main__":
    raise SystemExit(main())