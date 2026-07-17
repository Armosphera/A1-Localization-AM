#!/usr/bin/env python3
"""Build a deterministic release manifest with SHA-256 hashes."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from release_files import iter_release_files
from release_files import should_exclude as _should_exclude
from release_time import release_datetime


def should_exclude(rel: Path) -> bool:
    """Compatibility wrapper for callers of the legacy manifest builder."""
    return _should_exclude(rel)


def default_version(root: Path) -> str:
    version_file = root / 'VERSION'
    if version_file.exists():
        version = version_file.read_text(encoding='utf-8').strip()
        if version:
            return version
    return '1.0.0'


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def iter_files(root: Path):
    for path, _relative in iter_release_files(root):
        yield path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', default='.', help='Repository root')
    parser.add_argument('--version', default=None, help='Release version; defaults to VERSION file content')
    parser.add_argument('--output', default='RELEASE_MANIFEST.json')
    args = parser.parse_args()
    root = Path(args.root).resolve()
    version = args.version or default_version(root)
    files = []
    for path in iter_files(root):
        stat = path.stat()
        files.append({
            'path': path.relative_to(root).as_posix(),
            'size': stat.st_size,
            'sha256': sha256(path),
        })
    payload = {
        'project': 'A1 Suite, built on Odoo Community 19',
        'version': version,
        'generated_at': release_datetime(root).isoformat().replace('+00:00', 'Z'),
        'file_count': len(files),
        'files': files,
    }
    (root / args.output).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: payload[k] for k in ['project', 'version', 'generated_at', 'file_count']}, indent=2))
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
