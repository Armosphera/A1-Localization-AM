#!/usr/bin/env python3
# tools/i18n/coverage_report.py
#
# Walks every custom-addons/*/i18n/hy.po and runs msgfmt --statistics
# to produce a per-module coverage report. Output is written to
# docs/armenian-translation-coverage-latest.md.
#
# Implements acceptance criterion A-A1-5 from
# docs/armenian-translation-audit.md.
#
# Usage:
#   tools/i18n/coverage_report.py                # default output path
#   tools/i18n/coverage_report.py --out PATH    # custom output path
#
# Exit codes:
#   0   report generated (even if some modules have 0% coverage)
#   1   msgfmt not on PATH

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_OUT = PROJECT_ROOT / "docs" / "armenian-translation-coverage-latest.md"

# msgfmt --statistics output looks like:
#   N translated messages, M fuzzy translations, K untranslated messages
#
# Modern (gettext 0.21+) msgfmt can emit either of:
#   "25 translated messages, 2 fuzzy translations."               (no untranslated if 0)
#   "21 translated messages, 1 fuzzy translation, 0 untranslated." (full triplet)
#
# Use a tolerant regex that captures all three numbers when present,
# defaulting missing fields to 0.
STAT_RE = re.compile(
    r"(?P<translated>\d+)\s+translated"
    r"(?:.*?,\s*(?P<fuzzy>\d+)\s+fuzzy)?"
    r"(?:.*?,\s*(?P<untranslated>\d+)\s+untranslated)?"
)


@dataclass
class ModuleStats:
    module: str
    path: Path
    translated: int
    fuzzy: int
    untranslated: int

    @property
    def total(self) -> int:
        return self.translated + self.fuzzy + self.untranslated

    @property
    def pct(self) -> float:
        if self.total == 0:
            return 0.0
        return round(self.translated * 100.0 / self.total, 1)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help=f"Output markdown path (default: {DEFAULT_OUT.relative_to(PROJECT_ROOT)})",
    )
    p.add_argument(
        "--addons-root",
        type=Path,
        default=PROJECT_ROOT / "custom-addons",
        help="Root of the addons path (default: custom-addons)",
    )
    return p.parse_args()


def gather_po_files(addons_root: Path) -> list[Path]:
    return sorted(addons_root.glob("*/i18n/hy.po"))


def msgfmt_stats(po_path: Path, msgfmt_bin: str) -> tuple[int, int, int]:
    """Run msgfmt --statistics on a .po file. Returns (translated, fuzzy, untranslated)."""
    try:
        result = subprocess.run(
            [msgfmt_bin, "--statistics", "-o", "/dev/null", str(po_path)],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except subprocess.TimeoutExpired as e:
        print(f"[warn] msgfmt timed out on {po_path}: {e}", file=sys.stderr)
        return 0, 0, 0
    # msgfmt writes stats to stderr on success.
    text = (result.stderr or "") + (result.stdout or "")
    m = STAT_RE.search(text)
    if not m:
        # Empty PO or header-only — msgfmt may print "0 translated messages".
        # Tolerate that and return zeros.
        empty_match = re.search(r"(?P<n>\d+)\s+translated", text)
        if empty_match and int(empty_match.group("n")) == 0:
            return 0, 0, 0
        return 0, 0, 0
    translated = int(m.group("translated") or 0)
    fuzzy = int(m.group("fuzzy") or 0)
    untranslated = int(m.group("untranslated") or 0)
    return translated, fuzzy, untranslated


def render_markdown(modules: list[ModuleStats], out: Path, source_root: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M %Z")

    total_translated = sum(m.translated for m in modules)
    total_fuzzy = sum(m.fuzzy for m in modules)
    total_untranslated = sum(m.untranslated for m in modules)
    total_all = total_translated + total_fuzzy + total_untranslated
    total_pct = round(total_translated * 100.0 / total_all, 1) if total_all else 0.0

    lines: list[str] = []
    lines.append("# Armenian Translation Coverage — A1 Suite")
    lines.append("")
    lines.append(f"_Generated: {now}._")
    lines.append("")
    lines.append(
        "Per-module Armenian (`hy.po`) translation coverage for every A1 "
        "Suite module under `custom-addons/`. Produced by "
        "`tools/i18n/coverage_report.py` via `msgfmt --statistics`."
    )
    lines.append("")
    lines.append("## Rollup")
    lines.append("")
    lines.append(f"- Translated: **{total_translated}** ({total_pct}%)")
    lines.append(f"- Fuzzy: **{total_fuzzy}**")
    lines.append(f"- Untranslated: **{total_untranslated}**")
    lines.append(f"- Modules covered: **{len(modules)}**")
    lines.append(f"- Total strings across modules: **{total_all}**")
    lines.append("")
    lines.append("## Per-module coverage")
    lines.append("")
    lines.append("| Module | Translated | Fuzzy | Untranslated | Total | % |")
    lines.append("|---|---:|---:|---:|---:|---:|")

    # Sort by coverage % descending so the most-translated modules lead.
    sorted_modules = sorted(modules, key=lambda m: (-m.pct, m.module))
    for m in sorted_modules:
        rel = m.path.relative_to(source_root)
        lines.append(
            f"| `{m.module}` | {m.translated} | {m.fuzzy} | "
            f"{m.untranslated} | {m.total} | {m.pct}% |"
        )
    lines.append("")
    lines.append("## Notes")
    lines.append("")
    lines.append("- `%` is **translated / (translated + fuzzy + untranslated)**.")
    lines.append("- Fuzzy entries are real strings that an editor marked "
                 "`#, fuzzy` — usually because a source string changed and "
                 "needs human review.")
    lines.append("- Untranslated entries are strings that have no Armenian "
                 "translation yet; they fall back to English at runtime.")
    lines.append("- Coverage numbers are computed at the time of this report "
                 "from `custom-addons/*/i18n/hy.po`. The report does NOT "
                 "include vendor translations under `vendor/translations/` "
                 "yet — those are pulled by `tools/i18n/pull_weblate.sh`.")
    lines.append("")

    out.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    args = parse_args()
    msgfmt_bin = shutil.which("msgfmt")
    if not msgfmt_bin:
        print("[fail] msgfmt not on PATH — install gettext", file=sys.stderr)
        return 1

    po_files = gather_po_files(args.addons_root)
    if not po_files:
        print(f"[warn] no hy.po files under {args.addons_root}", file=sys.stderr)

    modules: list[ModuleStats] = []
    for po in po_files:
        module = po.parent.parent.name
        t, f, u = msgfmt_stats(po, msgfmt_bin)
        modules.append(ModuleStats(module=module, path=po, translated=t, fuzzy=f, untranslated=u))

    render_markdown(modules, args.out, args.addons_root)
    print(f"wrote {args.out.relative_to(PROJECT_ROOT)} ({len(modules)} modules)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
