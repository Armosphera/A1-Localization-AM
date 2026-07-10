#!/usr/bin/env python3
"""Create a small backup manifest for restore-drill evidence."""
from __future__ import annotations
import argparse, hashlib, json
from datetime import datetime, timezone
from pathlib import Path

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()

def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--site', required=True)
    parser.add_argument('--release', required=True)
    parser.add_argument('--component', action='append', default=[])
    parser.add_argument('--out', required=True)
    args = parser.parse_args(argv)
    components = []
    for item in args.component:
        path = Path(item)
        components.append({
            'path': item,
            'exists': path.exists(),
            'sha256': sha256(path) if path.exists() and path.is_file() else None,
            'size': path.stat().st_size if path.exists() and path.is_file() else None,
        })
    payload = {
        'site': args.site,
        'release': args.release,
        'generated_at': datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00','Z'),
        'components': components,
        'restore_required': True,
    }
    Path(args.out).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'Wrote {args.out}')
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
