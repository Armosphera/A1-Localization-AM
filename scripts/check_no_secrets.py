#!/usr/bin/env python3
"""Fail the build when obvious secrets were accidentally committed."""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

DEFAULT_EXCLUDES = {
    '.git',
    'node_modules',
    'dist',
    '__pycache__',
    '.pytest_cache',
    '.mavis',
    '.gstack',
    '.remember',
    '.runtime-addons',
    '.venv',
    'venv',
    'site-packages',
    'private',
    'secrets',
    'data/discovery/local',
    'data/staging/local',
    'addons_oca',
}
EXCLUDED_PATH_PREFIXES = (
    'docs/v0.6/',
    'i18n/.export/',
    'i18n/.runtime/',
    'i18n/.work/',
)
SUSPICIOUS = [
    re.compile(r'LEGACY_ERP_PASSWORD\s*=\s*(?!change_me|\$\{|$).+', re.I),
    re.compile(r'ODOO_API_KEY\s*=\s*(?!change_me|\$\{|$).+', re.I),
    re.compile(r'password\s*[:=]\s*["\']?(?!<)[^"\'\n\s]{8,}', re.I),
]
ALLOWED_FILES = {'.env.example', 'security.md'}
SAFE_TOKENS = ('change_me', '${', 'process.env', '***REDACTED***', 'do_not_commit', 'placeholder', 's3cr3t', 'config.legacyPassword', '<value>', '<placeholder>', 'REDACTED_VALUE')

def scan(root: Path) -> list[str]:
    findings: list[str] = []
    for path in root.rglob('*'):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if any(part in DEFAULT_EXCLUDES for part in Path(rel).parts):
            continue
        if any(rel.startswith(prefix) for prefix in EXCLUDED_PATH_PREFIXES):
            continue
        if path.name in ALLOWED_FILES:
            continue
        try:
            text = path.read_text(encoding='utf-8')
        except UnicodeDecodeError:
            continue
        for idx, line in enumerate(text.splitlines(), start=1):
            normalized = line.strip()
            if any(token in normalized for token in SAFE_TOKENS):
                continue
            for pattern in SUSPICIOUS:
                if pattern.search(normalized):
                    findings.append(f'{rel}:{idx}: suspicious secret-like content')
    return findings

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('root', nargs='?', default='.')
    args = parser.parse_args(argv)
    findings = scan(Path(args.root).resolve())
    if findings:
        print('\n'.join(findings), file=sys.stderr)
        return 2
    print('No obvious committed secrets found')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
