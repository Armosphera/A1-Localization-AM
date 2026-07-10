#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, re
from pathlib import Path

FLOATING = {'latest','*','x'}

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default='.')
    ap.add_argument('--production', action='store_true')
    args = ap.parse_args()
    root = Path(args.root).resolve()
    warnings = []
    errors = []
    for pkg in sorted((root/'mcp').glob('*/package.json')):
        data = json.loads(pkg.read_text(encoding='utf-8'))
        for section in ['dependencies','devDependencies']:
            for name, version in (data.get(section) or {}).items():
                v = str(version).strip()
                if v.lower() in FLOATING or v.startswith('^') or v.startswith('~'):
                    msg = f'{pkg.relative_to(root)} {section} {name}={v} is not an exact production pin'
                    (errors if args.production else warnings).append(msg)
    pins = root/'addons_oca'/'pins.yml.example'
    if pins.exists():
        txt = pins.read_text(encoding='utf-8')
        if 'commit' not in txt.lower():
            warnings.append('addons_oca/pins.yml.example should include commit hash fields before production')
    for w in warnings:
        print('WARN:', w)
    for e in errors:
        print('ERROR:', e)
    return 1 if errors else 0

if __name__ == '__main__':
    raise SystemExit(main())
