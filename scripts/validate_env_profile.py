#!/usr/bin/env python3
"""Validate A1 environment profile templates."""
from __future__ import annotations
import argparse, sys
from pathlib import Path

REQUIRED = {
    'A1_ENVIRONMENT', 'A1_PUBLIC_BASE_URL', 'A1_TLS_REQUIRED', 'A1_AUDIT_LOG_DIR',
    'A1_BACKUP_DIR', 'A1_BACKUP_ENCRYPTION_REQUIRED', 'A1_STAGING_APPLY_APPROVED',
    'A1_FINANCE_IMPORT_APPROVED', 'MCP_HTTP_AUTH_REQUIRED', 'A1_MCP_BIND_HOST',
    'ODOO_URL', 'ODOO_DB', 'ODOO_API_KEY', 'LEGACY_ERP_REAL_DISCOVERY_APPROVED',
    'LEGACY_ERP_WRITE_TOOLS_ENABLED'
}
MUST_BE_FALSE_IN_TEMPLATE = {'A1_STAGING_APPLY_APPROVED', 'A1_FINANCE_IMPORT_APPROVED', 'LEGACY_ERP_REAL_DISCOVERY_APPROVED', 'LEGACY_ERP_WRITE_TOOLS_ENABLED'}

def parse_env(path: Path) -> dict[str,str]:
    values = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        k, v = line.split('=', 1)
        values[k.strip()] = v.strip()
    return values

def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('path')
    parser.add_argument('--profile', default='production')
    parser.add_argument('--template', action='store_true')
    args = parser.parse_args(argv)
    values = parse_env(Path(args.path))
    missing = sorted(REQUIRED - set(values))
    if missing:
        print('missing keys: ' + ', '.join(missing), file=sys.stderr)
        return 2
    if args.profile == 'production' and values.get('A1_TLS_REQUIRED') != 'true':
        print('production profile must require TLS', file=sys.stderr)
        return 2
    if values.get('A1_MCP_BIND_HOST') not in {'127.0.0.1', 'localhost'}:
        print('MCP bind host must be localhost in production template', file=sys.stderr)
        return 2
    for key in MUST_BE_FALSE_IN_TEMPLATE:
        if values.get(key) != 'false':
            print(f'{key} must be false in safe template', file=sys.stderr)
            return 2
    if args.template:
        for key, val in values.items():
            if key.endswith(('PASSWORD', 'API_KEY', 'MASTER_PASSWORD')) and not any(token in val for token in ('change_me', 'do_not_commit', 'placeholder')):
                print(f'{key} must use placeholder in template', file=sys.stderr)
                return 2
    print('A1 environment profile OK')
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
