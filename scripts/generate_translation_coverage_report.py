#!/usr/bin/env python3
"""Generate a lightweight translation coverage report for A1/Odoo PO files."""
from __future__ import annotations

import argparse
import json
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
    return sorted(root.rglob('hy.po'))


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


def render_exact_graph(root: Path) -> str:
    coverage = json.loads((root / "i18n/coverage.json").read_text(encoding="utf-8"))
    totals = coverage["totals"]
    review_states = coverage.get("review_states", {})
    lines = [
        "# A1 Armenian Exact Installed-Graph Translation Report",
        "",
        "## Release conclusion",
        "",
        (
            f"The locked installed graph contains {totals['modules']} modules and "
            f"{totals['terms']} exact source identities. All {totals['translated']} "
            f"have structurally valid Armenian candidates ({totals['coverage_percent']:.1f}%)."
        ),
        "",
        (
            f"Production readiness is **{'PASS' if coverage['production_ready'] else 'HOLD'}**: "
            f"{coverage.get('review_pending', 0)} candidate(s) still require the configured "
            "human review decision. Structural coverage is not linguistic approval."
        ),
        "",
        "| Origin | Modules |",
        "|---|---:|",
        f"| A1 | {totals['a1_modules']} |",
        f"| OCA | {totals['oca_modules']} |",
        f"| Odoo Community | {totals['odoo_modules']} |",
        "",
        "## Review provenance",
        "",
        "| Review state | Entries | Production-approved |",
        "|---|---:|---|",
    ]
    approved = {"human_reviewed", "owner_reviewed_reference"}
    for state, count in sorted(review_states.items()):
        lines.append(f"| {state} | {count} | {'yes' if state in approved else 'no'} |")

    code_report_path = root / "i18n/.runtime-code-report.json"
    roundtrip_path = root / "i18n/.runtime/roundtrip.json"
    runtime_bound = False
    if code_report_path.is_file() and roundtrip_path.is_file():
        code = json.loads(code_report_path.read_text(encoding="utf-8"))
        roundtrip = json.loads(roundtrip_path.read_text(encoding="utf-8"))
        runtime_bound = (
            code.get("graph_sha256") == coverage.get("graph_sha256")
            and roundtrip.get("graph_sha256") == coverage.get("graph_sha256")
            and code.get("installed_modules_sha256")
            == coverage.get("installed_modules_sha256")
            and roundtrip.get("installed_modules_sha256")
            == coverage.get("installed_modules_sha256")
            and roundtrip.get("modules") == totals["modules"]
            and roundtrip.get("expected_entries") == totals["translated"]
            and roundtrip.get("compared_entries") == totals["translated"]
        )
    if runtime_bound:
        lines.extend(
            [
                "",
                "## Disposable runtime evidence",
                "",
                "| Check | Result |",
                "|---|---:|",
                f"| Python code translations | {code['python_entries']} exact lookups |",
                f"| JavaScript translations | {code['javascript_entries']} exact lookups |",
                f"| Post-import round-trip identities | {roundtrip['compared_entries']} |",
                (
                    "| Odoo source-equal normalizations | "
                    f"{roundtrip.get('source_equal_normalized_entries', 0)} |"
                ),
                f"| Runtime result | {'PASS' if code['ok'] and roundtrip['ok'] else 'FAIL'} |",
            ]
        )
    else:
        lines.extend(
            [
                "",
                "## Disposable runtime evidence",
                "",
                "| Check | Result |",
                "|---|---|",
                (
                    "| Runtime certification | PENDING - no complete evidence is bound to "
                    f"graph `{coverage.get('graph_sha256', 'unknown')}` |"
                ),
            ]
        )

    lines.extend(
        [
            "",
            "## Module coverage",
            "",
            "| Module | Origin | Terms | Translated | Coverage |",
            "|---|---|---:|---:|---:|",
        ]
    )
    for module, record in sorted(coverage["modules"].items()):
        lines.append(
            f"| {module} | {record['origin']} | {record['terms']} | "
            f"{record['translated']} | {record['coverage_percent']:.1f}% |"
        )
    lines.extend(
        [
            "",
            "## Delivery rule",
            "",
            "The release image installs each exact POT and `hy.po` into the module that owns "
            "the source term. Odoo and OCA working trees remain untouched. A production image "
            "build fails while `production_ready` is false; the review-pending override is "
            "limited to an explicitly approved disposable development/UAT build.",
        ]
    )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', default='addons_a1')
    parser.add_argument('--output', required=True)
    parser.add_argument('--exact-graph', action='store_true')
    args = parser.parse_args(argv)
    root = Path(args.root)
    if args.exact_graph:
        report = render_exact_graph(root)
    else:
        stats = [parse_po(path, root) for path in find_po_files(root)]
        report = render(stats)
    Path(args.output).write_text(report, encoding='utf-8')
    print(f'[A1] wrote translation coverage report: {args.output}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
