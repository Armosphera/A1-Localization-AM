#!/usr/bin/env python3
"""Build a deterministic release manifest with SHA-256 hashes."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from release_time import release_datetime

EXCLUDE_PARTS = {
    '.git',
    '.gstack',
    '.mavis',
    '.pytest_cache',
    '.remember',
    '.venv',
    '__pycache__',
    'coverage',
    'dist',
    'filestore',
    'node_modules',
    'postgres_data',
    'private',
    'secrets',
    'venv',
}
EXCLUDE_NAMES = {'.DS_Store', '.env'}


def should_exclude(rel: Path) -> bool:
    return (
        any(part in EXCLUDE_PARTS for part in rel.parts)
        or rel.name in EXCLUDE_NAMES
        or rel.suffix == '.pyc'
        or (
            rel.parent == Path('data/release')
            and rel.name.startswith('rc1_runtime_evidence_intake_')
            and rel.name != 'rc1_runtime_evidence_intake_template.json'
        )
    )


def default_version(root: Path) -> str:
    version_file = root / 'VERSION'
    if version_file.exists():
        version = version_file.read_text(encoding='utf-8').strip()
        if version:
            return version
    return '0.9'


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
        if should_exclude(rel):
            continue
        if rel.as_posix() in {'RELEASE_MANIFEST.json'}:
            continue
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
        'project': 'A1 Suite by Odoo',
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
