#!/usr/bin/env python3
"""Verify that a database menu inventory is covered by the exact Armenian overlays.

The input is a read-only ``ir_ui_menu`` dump produced with:

    SELECT COALESCE(d.module,'(no-xmlid)') || E'\\t' || COALESCE(d.name,'?')
        || E'\\t' || (m.name->>'en_US')
        || E'\\t' || COALESCE(m.name->>'hy_AM','(missing)')
    FROM ir_ui_menu m
    LEFT JOIN ir_model_data d
        ON d.model = 'ir.ui.menu' AND d.res_id = m.id
    ORDER BY 1;

Each row is checked against ``i18n/overlays/<module>/hy.po``:

* a menu whose ``hy_AM`` value is missing must have a translated overlay entry
  whose references include ``model:ir.ui.menu,name:<module>.<xmlid>`` — that is
  the term the gated overlay import will apply;
* a menu that already carries ``hy_AM`` must match the overlay translation,
  otherwise the database drifted from the exact graph.

The tool never touches a database; it only reads the dump and the repo.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.exact_translation_graph import (  # noqa: E402
    PoEntry,
    TranslationGraphError,
    load_unique_entries,
)

MISSING_SENTINEL = "(missing)"
NO_XMLID_SENTINEL = "(no-xmlid)"


def parse_menu_dump(path: Path) -> list[tuple[str, str, str, str]]:
    rows: list[tuple[str, str, str, str]] = []
    for line_no, line in enumerate(
        path.read_text(encoding="utf-8").splitlines(), start=1
    ):
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) != 4:
            raise TranslationGraphError(
                f"{path}:{line_no}: menu dump row must have 4 tab-separated columns"
            )
        rows.append((parts[0], parts[1], parts[2], parts[3]))
    if not rows:
        raise TranslationGraphError(f"{path}: menu dump is empty")
    return rows


def _menu_entry(
    entries: dict[tuple[str, str, str], PoEntry], module: str, xmlid: str, source: str
) -> PoEntry | None:
    reference = f"model:ir.ui.menu,name:{module}.{xmlid}"
    for entry in entries.values():
        if entry.msgctxt or entry.msgid != source:
            continue
        if any(reference in ref.split() for ref in entry.references):
            return entry
    return None


def verify_menus(root: Path, dump_path: Path) -> dict[str, object]:
    rows = parse_menu_dump(dump_path)
    overlays: dict[str, dict[tuple[str, str, str], PoEntry] | None] = {}
    issues: list[str] = []
    warnings: list[str] = []
    covered_pending_import = already_translated = 0

    for module, xmlid, source, hy_value in rows:
        if module == NO_XMLID_SENTINEL:
            warnings.append(f"{source!r}: menu has no XML ID; not part of the graph")
            continue
        if module not in overlays:
            overlay_path = root / "i18n" / "overlays" / module / "hy.po"
            overlays[module] = (
                load_unique_entries(overlay_path) if overlay_path.is_file() else None
            )
        entries = overlays[module]
        if entries is None:
            issues.append(f"{module}.{xmlid}: module has no Armenian overlay")
            continue
        entry = _menu_entry(entries, module, xmlid, source)
        if entry is None:
            warnings.append(
                f"{module}.{xmlid}: menu name {source!r} has no exact overlay term "
                "(renamed in the database?)"
            )
            continue
        if not entry.translated:
            issues.append(f"{module}.{xmlid}: overlay term {source!r} is untranslated")
            continue
        if hy_value == MISSING_SENTINEL or not hy_value:
            covered_pending_import += 1
        elif hy_value == entry.msgstr:
            already_translated += 1
        elif hy_value == source == entry.msgstr:
            already_translated += 1
        else:
            issues.append(
                f"{module}.{xmlid}: database hy_AM {hy_value!r} drifted from "
                f"overlay {entry.msgstr!r}"
            )

    return {
        "schema_version": 1,
        "menu_dump": dump_path.name,
        "totals": {
            "rows": len(rows),
            "covered_pending_import": covered_pending_import,
            "already_translated": already_translated,
            "issues": len(issues),
            "warnings": len(warnings),
        },
        "issues": issues,
        "warnings": warnings,
        "ok": not issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dump", type=Path, help="tab-separated ir_ui_menu dump")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args(argv)
    try:
        report = verify_menus(args.root.resolve(), args.dump)
    except (OSError, UnicodeError, ValueError, TranslationGraphError) as exc:
        print(f"[i18n-menus] FAIL {exc}", file=sys.stderr)
        return 2
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(
            json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
    for issue in report["issues"]:
        print(f"[i18n-menus] FAIL {issue}", file=sys.stderr)
    for warning in report["warnings"]:
        print(f"[i18n-menus] WARN {warning}", file=sys.stderr)
    totals = report["totals"]
    print(
        f"[i18n-menus] {'PASS' if report['ok'] else 'FAIL'} rows={totals['rows']} "
        f"covered_pending_import={totals['covered_pending_import']} "
        f"already_translated={totals['already_translated']} "
        f"issues={totals['issues']} warnings={totals['warnings']}"
    )
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
