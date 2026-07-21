#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ERROR_PATTERNS = [
    re.compile(r"\d{2}:\d{2}:\d{2},\d+\s+\d+\s+ERROR\b"),
    re.compile(r"Traceback \(most recent call last\)"),
    re.compile(r"\bCRITICAL\b"),
    re.compile(r"Database connection failure", re.I),
    re.compile(r"Failed to load registry", re.I),
    re.compile(r"Modules loading failed", re.I),
    re.compile(r"ModuleNotFoundError"),
    re.compile(r"ImportError"),
    re.compile(r"AccessError"),
]
WARNING_PATTERNS = [
    re.compile(r"\bWARNING\b"),
    re.compile(r"DeprecationWarning"),
]
# Signals that must never appear anywhere in a UAT log, no matter which
# logger emitted them: a live legacy endpoint or a credential dump is
# disqualifying even inside an enforcement message.
ABSOLUTE_BLOCKED_RUNTIME_PATTERNS = [
    re.compile(r"172\.16\.10\.111"),
    re.compile(r"LEGACY_ERP_PASSWORD\s*="),
]
# Signs of forbidden runtime *activity*. The A1 lockdown modules log the
# mutations they PREVENT ("A1 accounting mutation blocked
# model=account.move …"); such a line is evidence of enforcement, not of
# activity, so lockdown loggers are exempt from these patterns — otherwise
# the gate fails precisely because the guard demonstrably worked.
ACTIVITY_BLOCKED_RUNTIME_PATTERNS = [
    re.compile(r"enterprise", re.I),
    re.compile(r"account\.move"),
]
A1_LOCKDOWN_LOGGER_RE = re.compile(r"odoo\.addons\.a1_[a-zA-Z0-9_]*lockdown[a-zA-Z0-9_.]*:")
MODULE_RE = re.compile(r"(?:Loading module|loading)\s+(a1_[a-zA-Z0-9_]+)\b", re.I)
TEST_RE = re.compile(
    r"odoo\.addons\.(a1_[a-zA-Z0-9_]+\.tests\.[a-zA-Z0-9_]+):\s*(?:ok|Starting\s+[^.]+\.test_[^ ]+)",
    re.I,
)


def parse_log(path: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="replace")
    errors: list[dict] = []
    warnings: list[dict] = []
    blocked: list[dict] = []
    modules: list[str] = []
    tests: list[str] = []
    for idx, line in enumerate(text.splitlines(), start=1):
        if any(p.search(line) for p in ERROR_PATTERNS):
            errors.append({"line": idx, "text": line[:240]})
        elif any(p.search(line) for p in WARNING_PATTERNS):
            warnings.append({"line": idx, "text": line[:240]})
        blocked_patterns = list(ABSOLUTE_BLOCKED_RUNTIME_PATTERNS)
        if not A1_LOCKDOWN_LOGGER_RE.search(line):
            blocked_patterns += ACTIVITY_BLOCKED_RUNTIME_PATTERNS
        for pattern in blocked_patterns:
            if pattern.search(line):
                blocked.append({"line": idx, "pattern": pattern.pattern, "text": line[:160]})
        m = MODULE_RE.search(line)
        if m and m.group(1) not in modules:
            modules.append(m.group(1))
        t = TEST_RE.search(line)
        if t and t.group(1) not in tests:
            tests.append(t.group(1))
    result = {
        "schema_version": "0.9",
        "ok": not errors and not blocked,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors[:50],
        "warnings": warnings[:50],
        "a1_modules_seen": modules,
        "post_install_tests_seen": tests,
        "blocked_patterns_seen": blocked,
        "lines_scanned": len(text.splitlines()),
    }
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Parse Odoo runtime UAT logs and produce a machine-readable gate result")
    parser.add_argument("log_file")
    parser.add_argument("--json-out")
    args = parser.parse_args(argv)
    result = parse_log(Path(args.log_file))
    out = json.dumps(result, indent=2, ensure_ascii=False)
    if args.json_out:
        Path(args.json_out).write_text(out + "\n", encoding="utf-8")
    else:
        print(out)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
