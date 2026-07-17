#!/usr/bin/env python3
"""Compare a post-import Odoo Armenian export with exact graph overlays."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.exact_translation_graph import (  # noqa: E402
    TranslationGraphError,
    archive_files,
    catalog_from_archive,
    load_unique_entries,
)


def validate_roundtrip(root: Path, archive_path: Path) -> dict[str, object]:
    inventory = json.loads(
        (root / "i18n/exact_pot/inventory.json").read_text(encoding="utf-8")
    )
    files = archive_files(archive_path)
    issues: list[str] = []
    compared = 0
    source_equal_normalized = 0
    with tempfile.TemporaryDirectory(prefix="a1-i18n-roundtrip-") as temporary:
        temp_root = Path(temporary)
        for module in sorted(inventory["modules"]):
            exported_path = catalog_from_archive(
                files, module, ["hy_AM.po", "hy.po"], temp_root
            )
            overlay_path = root / "i18n/overlays" / module / "hy.po"
            overlay = load_unique_entries(overlay_path)
            if exported_path is None:
                if overlay:
                    issues.append(f"{module}: round-trip archive omitted translated catalog")
                continue
            exported = load_unique_entries(exported_path)
            for identity, expected in overlay.items():
                if not expected.translated:
                    continue
                actual = exported.get(identity)
                if actual is None:
                    issues.append(f"{module}: missing imported identity {expected.msgid!r}")
                    continue
                if actual.translation != expected.translation:
                    if (
                        not expected.msgid_plural
                        and not actual.translated
                        and expected.msgstr == expected.msgid
                    ):
                        compared += 1
                        source_equal_normalized += 1
                        continue
                    if (
                        expected.msgid_plural
                        and not actual.translated
                        and expected.msgstr_plural.get(0) == expected.msgid
                        and expected.msgstr_plural.get(1) == expected.msgid_plural
                    ):
                        compared += 1
                        source_equal_normalized += 1
                        continue
                    issues.append(f"{module}: translation drift {expected.msgid!r}")
                    continue
                compared += 1
    return {
        "schema_version": 3,
        "graph_sha256": inventory.get("graph_sha256"),
        "installed_modules_sha256": inventory.get("installed_modules_sha256"),
        "modules": len(inventory["modules"]),
        "expected_entries": sum(
            record.get("translated", 0) for record in inventory["modules"].values()
        ),
        "compared_entries": compared,
        "source_equal_normalized_entries": source_equal_normalized,
        "issues": issues,
        "ok": not issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--max-printed-issues", type=int, default=50)
    args = parser.parse_args(argv)
    try:
        report = validate_roundtrip(args.root.resolve(), args.archive)
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError, TranslationGraphError) as exc:
        print(f"[i18n-roundtrip] FAIL {exc}", file=sys.stderr)
        return 2
    if args.json_out:
        args.json_out.write_text(
            json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
    if args.max_printed_issues < 0:
        parser.error("--max-printed-issues must be non-negative")
    for issue in report["issues"][: args.max_printed_issues]:
        print(f"[i18n-roundtrip] FAIL {issue}", file=sys.stderr)
    hidden = len(report["issues"]) - args.max_printed_issues
    if hidden > 0:
        print(
            f"[i18n-roundtrip] FAIL ... {hidden} additional issue(s); see JSON report",
            file=sys.stderr,
        )
    print(
        f"[i18n-roundtrip] {'PASS' if report['ok'] else 'FAIL'} "
        f"modules={report['modules']} compared_entries={report['compared_entries']}"
    )
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
