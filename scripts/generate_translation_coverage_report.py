#!/usr/bin/env python3
"""Generate a lightweight translation coverage report for A1/Odoo PO files."""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.validate_translations import parse_po as parse_po_entries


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
    for entry in parse_po_entries(path):
        stats.strings += 1
        if entry.fuzzy:
            stats.fuzzy += 1
        elif entry.msgstr.strip():
            stats.translated += 1
        else:
            stats.empty += 1
    return stats


def find_po_files(root: Path) -> list[Path]:
    return sorted(root.rglob('*.po'))


def render(stats: list[PoStats]) -> str:
    total_strings = sum(item.strings for item in stats)
    total_translated = sum(item.translated for item in stats)
    total_empty = sum(item.empty for item in stats)
    total_fuzzy = sum(item.fuzzy for item in stats)
    total_coverage = (total_translated / total_strings * 100) if total_strings else 100.0
    lines = [
        '# A1 Armenian Translation Coverage Report',
        '',
        '## Conclusion',
        '',
        f'The current A1-owned catalogs contain {total_strings} entries: {total_translated} translated, {total_empty} empty, and {total_fuzzy} fuzzy ({total_coverage:.1f}% automated coverage).',
        '',
        'This scope excludes Odoo Community core and OCA modules. It does not replace Weblate audit or Armenian human review.',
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
        'Critical finance, security, import and legal-warning strings must be manually reviewed before production release.',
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
