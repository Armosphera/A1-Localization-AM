#!/usr/bin/env python3
"""Minimal offline QA for Odoo/OCA Armenian .po files.

The script does not replace Weblate/msgfmt. It catches common release-blocking
issues early: broken Python placeholders, broken brace placeholders, and missing
HTML/XML tags in translated strings.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

PRINTF_RE = re.compile(r"%(?:\([^)]+\))?[#0 +\-]?(?:\d+|\*)?(?:\.\d+)?[hlL]?[diouxXeEfFgGcrs%]")
BRACE_RE = re.compile(r"\{[A-Za-z_][A-Za-z0-9_]*(?:![rsa])?(?::[^{}]+)?\}")
TAG_RE = re.compile(r"</?([A-Za-z][A-Za-z0-9:_-]*)(?:\s[^>]*)?>")
CRITICAL_RE = re.compile(r"\b(menu|action|account|journal|tax|ledger|import|export|partner|sale|purchase|stock)\b", re.I)

@dataclass
class TranslationIssue:
    file: str
    line: int
    severity: str
    code: str
    message: str
    msgid: str

@dataclass
class PoEntry:
    line: int
    msgid: str
    msgstr: str


def unquote_po(value: str) -> str:
    value = value.strip()
    if not value.startswith('"'):
        return ""
    try:
        return bytes(value[1:-1], "utf-8").decode("unicode_escape")
    except UnicodeDecodeError:
        return value[1:-1]


def parse_po(path: Path) -> list[PoEntry]:
    entries: list[PoEntry] = []
    current: dict[str, object] | None = None
    active: str | None = None
    with path.open("r", encoding="utf-8") as f:
        for lineno, raw in enumerate(f, start=1):
            line = raw.rstrip("\n")
            if line.startswith("msgid "):
                if current is not None and current.get("msgid") not in (None, ""):
                    entries.append(PoEntry(int(current["line"]), str(current.get("msgid", "")), str(current.get("msgstr", ""))))
                current = {"line": lineno, "msgid": unquote_po(line[5:].strip()), "msgstr": ""}
                active = "msgid"
            elif line.startswith("msgstr ") and current is not None:
                current["msgstr"] = unquote_po(line[6:].strip())
                active = "msgstr"
            elif line.strip().startswith('"') and current is not None and active:
                current[active] = str(current.get(active, "")) + unquote_po(line.strip())
            elif not line.strip() and current is not None:
                if current.get("msgid") not in (None, ""):
                    entries.append(PoEntry(int(current["line"]), str(current.get("msgid", "")), str(current.get("msgstr", ""))))
                current = None
                active = None
        if current is not None and current.get("msgid") not in (None, ""):
            entries.append(PoEntry(int(current["line"]), str(current.get("msgid", "")), str(current.get("msgstr", ""))))
    return entries


def placeholders(text: str) -> tuple[list[str], list[str], list[str]]:
    printf = [p for p in PRINTF_RE.findall(text) if p != "%%"]
    brace = BRACE_RE.findall(text)
    tags = TAG_RE.findall(text)
    return sorted(printf), sorted(brace), sorted(tags)


def validate_po(path: Path, *, allow_empty: bool = True) -> list[TranslationIssue]:
    issues: list[TranslationIssue] = []
    for entry in parse_po(path):
        msgid = entry.msgid
        msgstr = entry.msgstr
        if not allow_empty and not msgstr.strip():
            issues.append(TranslationIssue(str(path), entry.line, "blocking", "empty_translation", "Empty translation.", msgid[:120]))
            continue
        if not msgstr.strip():
            if CRITICAL_RE.search(msgid):
                issues.append(TranslationIssue(str(path), entry.line, "warning", "empty_critical_translation", "Critical source string has empty translation.", msgid[:120]))
            continue
        src_printf, src_brace, src_tags = placeholders(msgid)
        dst_printf, dst_brace, dst_tags = placeholders(msgstr)
        if src_printf != dst_printf:
            issues.append(TranslationIssue(str(path), entry.line, "blocking", "printf_placeholder_mismatch", f"Source placeholders {src_printf} != target {dst_printf}.", msgid[:120]))
        if src_brace != dst_brace:
            issues.append(TranslationIssue(str(path), entry.line, "blocking", "brace_placeholder_mismatch", f"Source brace placeholders {src_brace} != target {dst_brace}.", msgid[:120]))
        if src_tags != dst_tags:
            issues.append(TranslationIssue(str(path), entry.line, "blocking", "html_tag_mismatch", f"Source tags {src_tags} != target {dst_tags}.", msgid[:120]))
    return issues


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate Armenian .po files for A1/Odoo translation QA.")
    parser.add_argument("paths", nargs="+", help="PO files or directories.")
    parser.add_argument("--strict-empty", action="store_true", help="Treat empty translations as blocking.")
    parser.add_argument("--json", action="store_true", help="Output JSON report.")
    args = parser.parse_args(argv)

    files: list[Path] = []
    for raw in args.paths:
        p = Path(raw)
        if p.is_dir():
            files.extend(sorted(p.rglob("*.po")))
        else:
            files.append(p)
    issues: list[TranslationIssue] = []
    for path in files:
        issues.extend(validate_po(path, allow_empty=not args.strict_empty))
    payload = {"file_count": len(files), "issue_count": len(issues), "issues": [asdict(i) for i in issues]}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for issue in issues:
            print(f"{issue.severity.upper()} {issue.file}:{issue.line} {issue.code}: {issue.message}")
        print(f"Validated {len(files)} file(s), issue_count={len(issues)}")
    return 1 if any(i.severity == "blocking" for i in issues) else 0


if __name__ == "__main__":
    raise SystemExit(main())
