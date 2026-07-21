#!/usr/bin/env python3
from __future__ import annotations

import argparse
import re
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('workflow')
    args = ap.parse_args()
    path = Path(args.workflow)
    text = path.read_text(encoding='utf-8')
    errors = []
    if 'pull_request_target' in text:
        errors.append('pull_request_target is forbidden for this repository')
    if 'self-hosted' in text:
        errors.append('self-hosted runner is forbidden in default CI')
    if '172.16.10.111' in text or 'SPAYKACRM' in text:
        errors.append('CI must not reference local legacy ERP')
    if not re.search(r'^permissions:\s*\n\s+contents:\s+read', text, flags=re.M):
        errors.append('workflow must define top-level permissions: contents: read')
    if not re.search(
        r'^\s*-\s+uses:\s+actions/checkout@v4\s*\n\s+with:\s*\n(?:\s+#.*\n)*\s+fetch-depth:\s+0\s*$',
        text,
        flags=re.M,
    ):
        errors.append('checkout must fetch full history for signed-source merge identity')
    if 'LEGACY_ERP_PASSWORD' in text:
        errors.append('workflow must not reference legacy ERP password')
    if errors:
        for e in errors:
            print(f'ERROR: {e}')
        return 1
    print('CI workflow controls OK')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
