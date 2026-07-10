#!/usr/bin/env python3
"""Build a deterministic release manifest with SHA-256 hashes."""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

EXCLUDE_PARTS = {'.git', '__pycache__', 'node_modules', '.pytest_cache'}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def iter_files(root: Path):
    for path in sorted(root.rglob('*')):
        if path.is_dir():
            continue
        rel = path.relative_to(root)
        if any(part in EXCLUDE_PARTS for part in rel.parts):
            continue
        if rel.as_posix() in {'RELEASE_MANIFEST.json'}:
            continue
        yield path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', default='.', help='Repository root')
    parser.add_argument('--version', default='0.9')
    parser.add_argument('--output', default='RELEASE_MANIFEST.json')
    args = parser.parse_args()
    root = Path(args.root).resolve()
    files = []
    for path in iter_files(root):
        stat = path.stat()
        files.append({
            'path': path.relative_to(root).as_posix(),
            'size': stat.st_size,
            'sha256': sha256(path),
        })
    payload = {
        'project': 'A1 Suite by Odoo',
        'version': args.version,
        'generated_at': datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00', 'Z'),
        'file_count': len(files),
        'files': files,
    }
    (root / args.output).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: payload[k] for k in ['project', 'version', 'generated_at', 'file_count']}, indent=2))
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
