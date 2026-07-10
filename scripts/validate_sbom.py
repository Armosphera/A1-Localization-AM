#!/usr/bin/env python3
from __future__ import annotations
import argparse, json
from pathlib import Path

ALLOWED_TYPES = {'application', 'library', 'framework', 'container', 'file', 'operating-system'}

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('sbom')
    args = ap.parse_args()
    path = Path(args.sbom)
    data = json.loads(path.read_text(encoding='utf-8'))
    errors = []
    if data.get('bomFormat') != 'CycloneDX':
        errors.append('bomFormat must be CycloneDX')
    if str(data.get('specVersion','')) < '1.5':
        errors.append('specVersion must be at least 1.5')
    comps = data.get('components')
    if not isinstance(comps, list) or not comps:
        errors.append('components must be a non-empty list')
    seen = set()
    for i, c in enumerate(comps or []):
        for key in ['type','name','version','licenses']:
            if key not in c:
                errors.append(f'component {i} missing {key}')
        if c.get('type') not in ALLOWED_TYPES:
            errors.append(f"component {c.get('name')} has unexpected type {c.get('type')}")
        ident = (c.get('type'), c.get('name'), c.get('version'), tuple((p.get('name'), p.get('value')) for p in c.get('properties', [])))
        if ident in seen:
            errors.append(f"duplicate component identity: {ident}")
        seen.add(ident)
    if errors:
        for e in errors:
            print(f'ERROR: {e}')
        return 1
    print(f'SBOM OK: {len(comps)} components')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
