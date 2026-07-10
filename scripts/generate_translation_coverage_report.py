#!/usr/bin/env python3
"""Generate a lightweight translation coverage report for A1/Odoo PO files."""
from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from pathlib import Path

MSGID = re.compile(r'^msgid\s+"(.*)"')
MSGSTR = re.compile(r'^msgstr\s+"(.*)"')


@dataclass
class PoStats:
    file: Path
    module: str
    language: str
    strings: int = 0
    translated: int = 0
    empty: int = 0
    fuzzy: int = 0


def parse_po(path: Path, root: Path) -> PoStats:
    parts = path.relative_to(root).parts
    module = parts[0] if parts else path.parent.name
    language = path.stem
    stats = PoStats(file=path, module=module, language=language)
    current_msgid: str | None = None
    current_msgstr: str | None = None
    fuzzy_next = False

    for raw in path.read_text(encoding='utf-8', errors='replace').splitlines():
        line = raw.strip()
        if line.startswith('#,') and 'fuzzy' in line:
            fuzzy_next = True
        m_id = MSGID.match(line)
        if m_id:
            if current_msgid is not None and current_msgid != '':
                stats.strings += 1
                if fuzzy_next:
                    stats.fuzzy += 1
                if current_msgstr:
                    stats.translated += 1
                else:
                    stats.empty += 1
            current_msgid = m_id.group(1)
            current_msgstr = None
            fuzzy_next = False
            continue
        m_str = MSGSTR.match(line)
        if m_str and current_msgid is not None:
            current_msgstr = m_str.group(1)

    if current_msgid is not None and current_msgid != '':
        stats.strings += 1
        if fuzzy_next:
            stats.fuzzy += 1
        if current_msgstr:
            stats.translated += 1
        else:
            stats.empty += 1
    return stats


def find_po_files(root: Path) -> list[Path]:
    return sorted(root.rglob('*.po'))


def render(stats: list[PoStats]) -> str:
    lines = [
        '# A1 Armenian Translation Coverage Report',
        '',
        '## Conclusion',
        '',
        'This report is generated from local `.po` files. It does not replace Weblate audit or human review, but it gives the release manager a quick view of empty and fuzzy strings before UAT.',
        '',
        '| Module | Language | PO file | Strings | Translated | Empty | Fuzzy | Coverage |',
        '|---|---|---|---:|---:|---:|---:|---:|',
    ]
    for item in stats:
        coverage = (item.translated / item.strings * 100) if item.strings else 100.0
        lines.append(f'| {item.module} | {item.language} | `{item.file.as_posix()}` | {item.strings} | {item.translated} | {item.empty} | {item.fuzzy} | {coverage:.1f}% |')
    if not stats:
        lines.append('| n/a | n/a | n/a | 0 | 0 | 0 | 0 | 0.0% |')
    lines.extend([
        '',
        '## Review rule',
        '',
        'Critical finance, security, import and legal-warning strings must be manually reviewed before release.',
    ])
    return '\n'.join(lines) + '\n'


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', default='addons_a1')
    parser.add_argument('--output', required=True)
    args = parser.parse_args(argv)
    root = Path(args.root)
    stats = [parse_po(path, root) for path in find_po_files(root)]
    Path(args.output).write_text(render(stats), encoding='utf-8')
    print(f'[A1] wrote translation coverage report: {args.output}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
