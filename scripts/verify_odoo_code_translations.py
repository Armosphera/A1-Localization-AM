#!/usr/bin/env python3
"""Verify Odoo Python and JavaScript translations from a translated addon layer."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.exact_translation_graph import (  # noqa: E402
    TranslationGraphError,
    load_unique_entries,
)


class RuntimeTranslationError(RuntimeError):
    """Raised when code-translation runtime evidence is incomplete."""


def load_graph_identity(inventory_path: Path) -> dict[str, str]:
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    graph_sha256 = inventory.get("graph_sha256")
    installed_modules_sha256 = inventory.get("installed_modules_sha256")
    if not isinstance(graph_sha256, str) or not isinstance(
        installed_modules_sha256, str
    ):
        raise RuntimeTranslationError("translation inventory has no graph identity")
    return {
        "graph_sha256": graph_sha256,
        "installed_modules_sha256": installed_modules_sha256,
    }


def collect_expectations(
    overlays_root: Path, inventory_path: Path
) -> tuple[dict[str, dict[str, str]], dict[str, dict[str, str]]]:
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    modules = inventory.get("modules")
    if not isinstance(modules, dict):
        raise RuntimeTranslationError("translation inventory has no module graph")
    python_expected: dict[str, dict[str, str]] = {}
    javascript_expected: dict[str, dict[str, str]] = {}
    for module in sorted(modules):
        overlay = overlays_root / module / "hy.po"
        for entry in load_unique_entries(overlay).values():
            if not entry.translated or not any(
                reference.startswith("code:") for reference in entry.references
            ):
                continue
            markers = set(entry.extracted_comments)
            if "odoo-python" not in markers and "odoo-javascript" not in markers:
                raise RuntimeTranslationError(
                    f"{module}: code translation {entry.msgid!r} has no Odoo runtime marker"
                )
            if entry.msgid_plural:
                raise RuntimeTranslationError(
                    f"{module}: plural code translation is unsupported: {entry.msgid!r}"
                )
            if "odoo-python" in markers:
                python_expected.setdefault(module, {})[entry.msgid] = entry.msgstr
            if "odoo-javascript" in markers:
                javascript_expected.setdefault(module, {})[entry.msgid] = entry.msgstr
    return python_expected, javascript_expected


def verify_runtime(
    config_path: Path,
    language: str,
    python_expected: dict[str, dict[str, str]],
    javascript_expected: dict[str, dict[str, str]],
) -> dict[str, Any]:
    try:
        from odoo.modules.module import initialize_sys_path
        from odoo.tools import config
        from odoo.tools.translate import code_translations
    except ImportError as exc:
        raise RuntimeTranslationError("Odoo runtime is not importable") from exc

    config.parse_config(["-c", str(config_path), "--no-http"])
    initialize_sys_path()
    issues: list[str] = []
    checked_python = checked_javascript = 0
    for module, expected in sorted(python_expected.items()):
        actual = code_translations.get_python_translations(module, language)
        for source, translation in expected.items():
            checked_python += 1
            if actual.get(source) != translation:
                issues.append(f"{module}: Python translation drift {source!r}")
    for module, expected in sorted(javascript_expected.items()):
        payload = code_translations.get_web_translations(module, language)
        actual = {row["id"]: row["string"] for row in payload["messages"]}
        for source, translation in expected.items():
            checked_javascript += 1
            if actual.get(source) != translation:
                issues.append(f"{module}: JavaScript translation drift {source!r}")
    return {
        "schema_version": 1,
        "language": language,
        "python_entries": checked_python,
        "javascript_entries": checked_javascript,
        "issues": issues,
        "ok": not issues,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--overlays", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--language", default="hy_AM")
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args(argv)
    try:
        expected = collect_expectations(args.overlays, args.inventory)
        report = verify_runtime(args.config, args.language, *expected)
        report.update(load_graph_identity(args.inventory))
    except (
        OSError,
        UnicodeError,
        ValueError,
        KeyError,
        json.JSONDecodeError,
        TranslationGraphError,
        RuntimeTranslationError,
    ) as exc:
        print(f"[i18n-runtime] FAIL {exc}", file=sys.stderr)
        return 2
    if args.json_out:
        args.json_out.write_text(
            json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
    for issue in report["issues"][:50]:
        print(f"[i18n-runtime] FAIL {issue}", file=sys.stderr)
    print(
        f"[i18n-runtime] {'PASS' if report['ok'] else 'FAIL'} "
        f"python={report['python_entries']} javascript={report['javascript_entries']}"
    )
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
