#!/usr/bin/env python3
"""Compare a post-import Odoo Armenian export with exact graph overlays."""

from __future__ import annotations

import argparse
import collections
import json
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.exact_translation_graph import (  # noqa: E402
    PoEntry,
    TranslationGraphError,
    archive_files,
    catalog_from_archive,
    load_unique_entries,
)

IR_MODEL_FIELD_REFERENCE_RE = re.compile(
    r"^(model:ir\.model\.fields,(?:field_description|help):)"
    r"[^.\s]+\.(field_[^\s]+)$"
)


def _normalized_inherited_field_reference(reference: str) -> str | None:
    """Remove only Odoo's unstable owner-module prefix from field references."""

    match = IR_MODEL_FIELD_REFERENCE_RE.fullmatch(reference)
    if match is None:
        return None
    return "".join(match.groups())


def _translation_match(expected: PoEntry, actual: PoEntry) -> tuple[bool, bool]:
    if actual.translation == expected.translation:
        return True, False
    if (
        not expected.msgid_plural
        and not actual.translated
        and expected.msgstr == expected.msgid
    ):
        return True, True
    if (
        expected.msgid_plural
        and not actual.translated
        and expected.msgstr_plural.get(0) == expected.msgid
        and expected.msgstr_plural.get(1) == expected.msgid_plural
    ):
        return True, True
    return False, False


def _relocated_inherited_field_match(
    expected: PoEntry,
    exported: list[tuple[str, PoEntry]],
) -> tuple[bool, bool]:
    """Match inherited fields that Odoo exports under their defining module.

    This is deliberately narrower than a graph-global msgid fallback. Every
    expected reference must be an ``ir.model.fields`` description/help record,
    and its stable model/field external id must occur with the exact expected
    translation in the post-import export.
    """

    normalized_expected = [
        _normalized_inherited_field_reference(reference)
        for reference in expected.references
    ]
    if not normalized_expected or any(reference is None for reference in normalized_expected):
        return False, False
    expected_references = {reference for reference in normalized_expected if reference}

    exact_references: set[str] = set()
    source_equal_references: set[str] = set()
    for _module, candidate in exported:
        matches, source_equal = _translation_match(expected, candidate)
        if not matches:
            continue
        matched_references = {
            normalized
            for reference in candidate.references
            if (normalized := _normalized_inherited_field_reference(reference))
        }
        if source_equal:
            source_equal_references.update(matched_references)
        else:
            exact_references.update(matched_references)
    if expected_references <= exact_references:
        return True, False
    return expected_references <= (exact_references | source_equal_references), True


def validate_roundtrip(root: Path, archive_path: Path) -> dict[str, object]:
    inventory = json.loads(
        (root / "i18n/exact_pot/inventory.json").read_text(encoding="utf-8")
    )
    files = archive_files(archive_path)
    issues: list[str] = []
    compared = 0
    source_equal_normalized = 0
    ownership_normalized = 0
    with tempfile.TemporaryDirectory(prefix="a1-i18n-roundtrip-") as temporary:
        temp_root = Path(temporary)
        exported_by_module: dict[str, dict[tuple[str, str, str], PoEntry]] = {}
        exported_catalog_present: dict[str, bool] = {}
        exported_by_identity: dict[
            tuple[str, str, str], list[tuple[str, PoEntry]]
        ] = collections.defaultdict(list)
        for module in sorted(inventory["modules"]):
            exported_path = catalog_from_archive(
                files, module, ["hy_AM.po", "hy.po"], temp_root
            )
            exported = load_unique_entries(exported_path) if exported_path else {}
            exported_by_module[module] = exported
            exported_catalog_present[module] = exported_path is not None
            for identity, entry in exported.items():
                exported_by_identity[identity].append((module, entry))

        for module in sorted(inventory["modules"]):
            overlay_path = root / "i18n/overlays" / module / "hy.po"
            overlay = load_unique_entries(overlay_path)
            exported = exported_by_module[module]
            if not exported_catalog_present[module]:
                if overlay:
                    issues.append(f"{module}: round-trip archive omitted translated catalog")
                continue
            for identity, expected in overlay.items():
                if not expected.translated:
                    continue
                actual = exported.get(identity)
                if actual is None:
                    relocated, source_equal = _relocated_inherited_field_match(
                        expected, exported_by_identity.get(identity, [])
                    )
                    if relocated:
                        compared += 1
                        ownership_normalized += 1
                        source_equal_normalized += int(source_equal)
                        continue
                    issues.append(f"{module}: missing imported identity {expected.msgid!r}")
                    continue
                matches, source_equal = _translation_match(expected, actual)
                if not matches:
                    issues.append(f"{module}: translation drift {expected.msgid!r}")
                    continue
                compared += 1
                source_equal_normalized += int(source_equal)
    return {
        "schema_version": 4,
        "graph_sha256": inventory.get("graph_sha256"),
        "installed_modules_sha256": inventory.get("installed_modules_sha256"),
        "modules": len(inventory["modules"]),
        "expected_entries": sum(
            record.get("translated", 0) for record in inventory["modules"].values()
        ),
        "compared_entries": compared,
        "ownership_normalized_entries": ownership_normalized,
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
