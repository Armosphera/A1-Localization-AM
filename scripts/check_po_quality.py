#!/usr/bin/env python3
"""Lightweight PO quality checks without external dependencies."""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

PLACEHOLDER_RE = re.compile(r'%(?:\([^)]+\))?[sd]|\{[A-Za-z_][A-Za-z0-9_]*\}')

def quoted_value(line: str) -> str:
    if '"' not in line:
        return ''
    return line.split('"', 1)[1].rsplit('"', 1)[0]

def scan(path: Path) -> list[str]:
    issues: list[str] = []
    current_msgid: list[str] = []
    current_msgstr: list[str] = []
    state = None

    def flush(line_no: int):
        if not current_msgid:
            return
        src = ''.join(current_msgid)
        dst = ''.join(current_msgstr)
        src_ph = sorted(PLACEHOLDER_RE.findall(src))
        dst_ph = sorted(PLACEHOLDER_RE.findall(dst))
        if dst and src_ph != dst_ph:
            issues.append(f'{path}:{line_no}: placeholder mismatch: {src_ph} != {dst_ph}')

    for idx, line in enumerate(path.read_text(encoding='utf-8').splitlines(), start=1):
        if line.startswith('msgid '):
            flush(idx)
            current_msgid = [quoted_value(line)]
            current_msgstr = []
            state = 'msgid'
        elif line.startswith('msgstr '):
            current_msgstr = [quoted_value(line)]
            state = 'msgstr'
        elif line.startswith('"'):
            if state == 'msgid':
                current_msgid.append(quoted_value(line))
            elif state == 'msgstr':
                current_msgstr.append(quoted_value(line))
    flush(10**9)
    return issues

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('paths', nargs='+')
    args = parser.parse_args(argv)
    issues: list[str] = []
    for item in args.paths:
        path = Path(item)
        if path.is_dir():
            for po in path.rglob('*.po'):
                issues.extend(scan(po))
        else:
            issues.extend(scan(path))
    if issues:
        print('\n'.join(issues), file=sys.stderr)
        return 2
    print('PO quality checks passed')
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
