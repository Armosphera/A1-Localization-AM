#!/usr/bin/env python3
"""Build and verify module-owned Armenian catalogs for A1 add-ons."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.validate_translations import parse_po, validate_po  # noqa: E402

DEFAULT_ADDONS = ROOT / "addons_a1"
DEFAULT_MEMORY = (
    DEFAULT_ADDONS
    / "a1_hy_translation_pack"
    / "glossary"
    / "a1_hy_translation_memory.json"
)
MSGSTR_EMPTY_RE = re.compile(r'^msgstr ""$', re.MULTILINE)


def load_memory(path: Path) -> dict[str, str]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    translations = payload.get("translations")
    if not isinstance(translations, dict):
        raise ValueError(f"{path}: translations must be an object")
    invalid = [key for key, value in translations.items() if not isinstance(key, str) or not isinstance(value, str) or not value.strip()]
    if invalid:
        raise ValueError(f"{path}: invalid or empty translation entries: {invalid[:5]}")
    return translations


def catalog_header(module: str) -> str:
    return "\n".join(
        [
            "# Translation of A1 Suite, built on Odoo Community 19.",
            "# This file contains the translation of the following modules:",
            f"# \t* {module}",
            "#",
            'msgid ""',
            'msgstr ""',
            '"Project-Id-Version: A1 Suite, built on Odoo Community 19\\n"',
            '"Report-Msgid-Bugs-To: \\n"',
            '"PO-Revision-Date: YEAR-MO-DA HO:MI+ZONE\\n"',
            '"Last-Translator: \\n"',
            '"Language-Team: Armenian\\n"',
            '"Language: hy\\n"',
            '"MIME-Version: 1.0\\n"',
            '"Content-Type: text/plain; charset=UTF-8\\n"',
            '"Content-Transfer-Encoding: 8bit\\n"',
            '"Plural-Forms: nplurals=2; plural=(n != 1);\\n"',
        ]
    )


def build_catalog(pot_path: Path, translations: dict[str, str]) -> str:
    module = pot_path.parent.parent.name
    entries = parse_po(pot_path)
    chunks = [chunk for chunk in pot_path.read_text(encoding="utf-8").strip().split("\n\n") if chunk.strip()]
    body_chunks = chunks[1:] if chunks else []
    if len(entries) != len(body_chunks):
        raise ValueError(
            f"{pot_path}: expected {len(entries)} entry chunks, found {len(body_chunks)}"
        )

    rendered = [catalog_header(module)]
    for entry, chunk in zip(entries, body_chunks, strict=True):
        translation = translations.get(entry.msgid)
        if translation is None:
            raise KeyError(f"{pot_path}: missing Armenian translation for {entry.msgid!r}")
        replacement = f"msgstr {json.dumps(translation, ensure_ascii=False)}"
        chunk, count = MSGSTR_EMPTY_RE.subn(lambda _match: replacement, chunk, count=1)
        if count != 1:
            raise ValueError(f"{pot_path}:{entry.line}: expected one empty msgstr")
        rendered.append(chunk)
    return "\n\n".join(rendered) + "\n"


def expected_catalogs(addons_root: Path, translations: dict[str, str]) -> tuple[dict[Path, str], set[str]]:
    catalogs: dict[Path, str] = {}
    used_msgids: set[str] = set()
    for pot_path in sorted(addons_root.glob("*/i18n/*.pot")):
        entries = parse_po(pot_path)
        if not entries:
            continue
        used_msgids.update(entry.msgid for entry in entries)
        catalogs[pot_path.with_name("hy.po")] = build_catalog(pot_path, translations)
    return catalogs, used_msgids


def synchronize(addons_root: Path, memory_path: Path, *, write: bool) -> list[str]:
    translations = load_memory(memory_path)
    catalogs, used_msgids = expected_catalogs(addons_root, translations)
    messages: list[str] = []

    missing = sorted(used_msgids - translations.keys())
    extra = sorted(translations.keys() - used_msgids)
    if missing:
        raise ValueError(f"translation memory is missing {len(missing)} POT terms: {missing[:5]}")
    if extra:
        raise ValueError(f"translation memory has {len(extra)} stale terms: {extra[:5]}")

    forbidden_variants = sorted(addons_root.glob("*/i18n/hy_AM.po"))
    if forbidden_variants:
        raise ValueError(
            "hy_AM.po is not canonical for Odoo language hy_AM with ISO code hy: "
            + ", ".join(str(path) for path in forbidden_variants)
        )

    for path, expected in catalogs.items():
        if write:
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists() or path.read_text(encoding="utf-8") != expected:
                path.write_text(expected, encoding="utf-8")
                messages.append(f"wrote {path.relative_to(ROOT)}")
        elif not path.exists():
            raise ValueError(f"missing generated catalog: {path}")
        elif path.read_text(encoding="utf-8") != expected:
            raise ValueError(f"catalog is out of sync with POT/translation memory: {path}")

        issues = validate_po(path, allow_empty=False)
        blocking = [issue for issue in issues if issue.severity == "blocking"]
        fuzzy = [entry.msgid for entry in parse_po(path) if entry.fuzzy]
        if blocking:
            raise ValueError(f"{path}: {len(blocking)} blocking translation QA issue(s)")
        if fuzzy:
            raise ValueError(f"{path}: fuzzy translations are not release-ready: {fuzzy[:5]}")

    unexpected = sorted(
        path
        for path in addons_root.glob("*/i18n/hy.po")
        if path not in catalogs
    )
    if unexpected:
        raise ValueError(
            "module has Armenian catalog but no translatable POT terms: "
            + ", ".join(str(path) for path in unexpected)
        )

    messages.append(
        f"verified {len(catalogs)} module catalog(s), {len(used_msgids)} unique terms, locale=hy_AM, catalog=hy"
    )
    return messages


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--addons-root", type=Path, default=DEFAULT_ADDONS)
    parser.add_argument("--memory", type=Path, default=DEFAULT_MEMORY)
    parser.add_argument("--write", action="store_true", help="Regenerate module hy.po files.")
    args = parser.parse_args(argv)
    try:
        messages = synchronize(args.addons_root, args.memory, write=args.write)
    except (KeyError, OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"[A1] Armenian catalog sync failed: {exc}", file=sys.stderr)
        return 1
    for message in messages:
        print(f"[A1] {message}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
