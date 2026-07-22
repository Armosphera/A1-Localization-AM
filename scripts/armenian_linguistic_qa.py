#!/usr/bin/env python3
"""Audit Armenian catalogs for deterministic linguistic release defects."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.exact_translation_graph import (  # noqa: E402
    PoEntry,
    canonical_json,
    parse_po,
    sha256_bytes,
    sha256_file,
)

POLICY_PATH = Path("data/governance/armenian_linguistic_quality_v1.json")
REPORT_PATH = Path("data/evidence/armenian_linguistic_qa_v1.json")
ARMENIAN_RE = re.compile(r"[\u0531-\u0587]")
LATIN_WORD_RE = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z][A-Za-z'-]{2,}(?![A-Za-z0-9_])")
TAG_RE = re.compile(r"<[^>]*>")
USER_ATTRIBUTE_RE = re.compile(
    r"\b(?:title|aria-label|placeholder)=(?:\"([^\"]*)\"|'([^']*)')",
    re.I,
)
URL_OR_ID_RE = re.compile(
    r"^(?:https?://|urn:|[\w.+-]+@[\w.-]+|[A-Za-z_][A-Za-z0-9_.:-]*$)",
    re.I,
)
TIMEZONE_RE = re.compile(
    r"^(?:Africa|America|Antarctica|Arctic|Asia|Atlantic|Australia|Brazil|Canada|Chile|Etc|Europe|Indian|Mexico|Pacific|US)/[A-Za-z0-9_+./-]+$"
)
STANDARD_RE = re.compile(
    r"^(?:ISO|UBL|BIS|SG BIS|SI-UBL|Factur-x|XRechnung|PEPPOL|VATEX|UN/CEFACT|EAS|CII|CAMT|SEPA)\b",
    re.I,
)


class ArmenianLinguisticQAError(ValueError):
    """Raised when the policy, graph, or persisted report is invalid."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ArmenianLinguisticQAError(message)


def _strict_json(path: Path, *, maximum: int = 16 * 1024 * 1024) -> dict[str, Any]:
    _require(path.is_file() and not path.is_symlink(), f"JSON file is missing or symbolic: {path}")
    payload = path.read_bytes()
    _require(0 < len(payload) <= maximum, f"JSON file size is invalid: {path}")

    def no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            _require(key not in result, f"duplicate JSON key in {path}: {key}")
            result[key] = value
        return result

    try:
        value = json.loads(payload, object_pairs_hook=no_duplicates)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ArmenianLinguisticQAError(f"invalid JSON: {path}") from exc
    _require(isinstance(value, dict), f"JSON root must be an object: {path}")
    return value


def load_policy(root: Path = ROOT) -> dict[str, Any]:
    path = root / POLICY_PATH
    policy = _strict_json(path)
    _require(policy.get("schema_version") == 1, "unsupported Armenian linguistic policy schema")
    required = policy.get("required_targets")
    forbidden = policy.get("forbidden_target_fragments")
    ranges = policy.get("unexpected_script_ranges")
    repairs = policy.get("target_fragment_repairs")
    _require(isinstance(required, list) and required, "required target rules are missing")
    _require(isinstance(forbidden, list), "forbidden target rules are invalid")
    _require(isinstance(ranges, list) and ranges, "unexpected-script ranges are missing")
    _require(isinstance(repairs, list), "target fragment repair rules are invalid")

    ids: set[str] = set()
    for rule in required:
        _require(isinstance(rule, dict), "required target rule must be an object")
        rule_id = rule.get("id")
        _require(isinstance(rule_id, str) and rule_id and rule_id not in ids, "required target rule id is invalid")
        ids.add(rule_id)
        _require(
            isinstance(rule.get("source"), str)
            and bool(rule["source"])
            and isinstance(rule.get("target"), str)
            and bool(rule["target"]),
            f"required target rule {rule_id} is incomplete",
        )
        modules = rule.get("modules")
        _require(
            modules is None
            or (isinstance(modules, list) and modules and all(isinstance(item, str) and item for item in modules)),
            f"required target rule {rule_id} modules are invalid",
        )
    for rule in forbidden:
        _require(
            isinstance(rule, dict)
            and isinstance(rule.get("fragment"), str)
            and bool(rule["fragment"])
            and isinstance(rule.get("rationale"), str)
            and bool(rule["rationale"]),
            "forbidden target rule is invalid",
        )
    range_names: set[str] = set()
    for item in ranges:
        _require(isinstance(item, dict), "unexpected-script range must be an object")
        name = item.get("name")
        _require(isinstance(name, str) and name and name not in range_names, "unexpected-script range name is invalid")
        range_names.add(name)
        try:
            start = int(item["start"], 16)
            end = int(item["end"], 16)
        except (KeyError, TypeError, ValueError) as exc:
            raise ArmenianLinguisticQAError(f"unexpected-script range {name} is invalid") from exc
        _require(0 <= start <= end <= 0x10FFFF, f"unexpected-script range {name} is out of bounds")
    return policy


def _catalogs(root: Path, coverage: dict[str, Any]) -> list[tuple[str, str, Path]]:
    modules = coverage.get("modules")
    _require(isinstance(modules, dict) and modules, "exact translation coverage has no modules")
    result: list[tuple[str, str, Path]] = []
    for module in sorted(modules):
        path = root / "i18n/overlays" / module / "hy.po"
        _require(path.is_file() and not path.is_symlink(), f"exact Armenian overlay is missing: {module}")
        result.append(("exact_graph", module, path))
    exact_modules = set(modules)
    for path in sorted((root / "addons_a1").glob("*/i18n/hy.po")):
        module = path.parents[1].name
        if module not in exact_modules:
            result.append(("a1_supplemental", module, path))
    return result


def _forms(entry: PoEntry) -> Iterable[tuple[str, str, str]]:
    if entry.msgid_plural:
        yield "plural[0]", entry.msgid, entry.msgstr_plural.get(0, "")
        yield "plural[1]", entry.msgid_plural, entry.msgstr_plural.get(1, "")
    else:
        yield "singular", entry.msgid, entry.msgstr


def _visible_text(value: str) -> str:
    attributes: list[str] = []
    for tag in TAG_RE.findall(value):
        for match in USER_ATTRIBUTE_RE.finditer(tag):
            attributes.append(match.group(1) or match.group(2) or "")
    return " ".join([TAG_RE.sub(" ", value), *attributes])


def _safe_invariant(source: str, visible: str) -> bool:
    stripped = source.strip()
    if not stripped or TIMEZONE_RE.fullmatch(stripped) or URL_OR_ID_RE.match(stripped):
        return True
    if STANDARD_RE.match(stripped) and len(stripped) <= 100:
        return True
    return not re.search(r"[a-z]{3}", visible)


def _issue(
    *,
    code: str,
    severity: str,
    scope: str,
    module: str,
    path: Path,
    entry: PoEntry,
    form: str,
    source: str,
    target: str,
    detail: str,
    root: Path,
) -> dict[str, Any]:
    identity = [code, scope, module, entry.msgctxt, entry.msgid, entry.msgid_plural, form, target, detail]
    return {
        "code": code,
        "detail": detail,
        "fingerprint": sha256_bytes(canonical_json(identity)),
        "form": form,
        "line": entry.line,
        "module": module,
        "path": path.relative_to(root).as_posix(),
        "scope": scope,
        "severity": severity,
        "source": source,
        "source_sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
        "target": target,
        "target_sha256": hashlib.sha256(target.encode("utf-8")).hexdigest(),
    }


def build_report(root: Path = ROOT) -> dict[str, Any]:
    root = root.resolve()
    policy = load_policy(root)
    coverage_path = root / "i18n/coverage.json"
    coverage = _strict_json(coverage_path)
    graph_sha256 = coverage.get("graph_sha256")
    _require(isinstance(graph_sha256, str) and len(graph_sha256) == 64, "exact graph hash is invalid")
    glossary_path = root / str(policy["glossary"])
    glossary = _strict_json(glossary_path)
    translations = glossary.get("translations")
    _require(isinstance(translations, dict), "Armenian glossary translations are invalid")

    required_by_source: dict[str, list[dict[str, Any]]] = {}
    for rule in policy["required_targets"]:
        required_by_source.setdefault(rule["source"], []).append(rule)
    required_seen = Counter()
    issues: list[dict[str, Any]] = []
    scope_counts: Counter[str] = Counter()
    module_counts: Counter[str] = Counter()
    entry_count = 0
    form_count = 0
    ranges = [
        (item["name"], int(item["start"], 16), int(item["end"], 16))
        for item in policy["unexpected_script_ranges"]
    ]

    for scope, module, path in _catalogs(root, coverage):
        scope_counts[scope] += 1
        module_counts[module] += 1
        for entry in parse_po(path):
            entry_count += 1
            for form, source, target in _forms(entry):
                form_count += 1
                for rule in required_by_source.get(source, []):
                    modules = rule.get("modules")
                    if modules is not None and module not in modules:
                        continue
                    required_seen[rule["id"]] += 1
                    if target != rule["target"]:
                        issues.append(
                            _issue(
                                code="required_target_mismatch",
                                severity="blocking",
                                scope=scope,
                                module=module,
                                path=path,
                                entry=entry,
                                form=form,
                                source=source,
                                target=target,
                                detail=f"{rule['id']}: expected {rule['target']!r}",
                                root=root,
                            )
                        )
                for rule in policy["forbidden_target_fragments"]:
                    if rule["fragment"] in target:
                        issues.append(
                            _issue(
                                code="forbidden_target_fragment",
                                severity="blocking",
                                scope=scope,
                                module=module,
                                path=path,
                                entry=entry,
                                form=form,
                                source=source,
                                target=target,
                                detail=f"{rule['fragment']}: {rule['rationale']}",
                                root=root,
                            )
                        )
                for name, start, end in ranges:
                    unexpected = sorted({char for char in target if start <= ord(char) <= end and char not in source})
                    if unexpected:
                        issues.append(
                            _issue(
                                code="unexpected_script",
                                severity="blocking",
                                scope=scope,
                                module=module,
                                path=path,
                                entry=entry,
                                form=form,
                                source=source,
                                target=target,
                                detail=f"{name}: {''.join(unexpected)}",
                                root=root,
                            )
                        )
                visible_source = _visible_text(source)
                visible_target = _visible_text(target)
                if (
                    source == target
                    and len(LATIN_WORD_RE.findall(visible_source)) >= 2
                    and not ARMENIAN_RE.search(visible_target)
                    and not _safe_invariant(source, visible_source)
                ):
                    issues.append(
                        _issue(
                            code="untranslated_visible_prose",
                            severity="advisory",
                            scope=scope,
                            module=module,
                            path=path,
                            entry=entry,
                            form=form,
                            source=source,
                            target=target,
                            detail="source and target are identical visible Latin prose",
                            root=root,
                        )
                    )
                latin_words = LATIN_WORD_RE.findall(visible_target)
                if ARMENIAN_RE.search(visible_target) and len(latin_words) >= policy["latin_word_advisory_threshold"]:
                    issues.append(
                        _issue(
                            code="mixed_script_prose",
                            severity="advisory",
                            scope=scope,
                            module=module,
                            path=path,
                            entry=entry,
                            form=form,
                            source=source,
                            target=target,
                            detail=f"Latin words retained in Armenian prose: {', '.join(latin_words[:8])}",
                            root=root,
                        )
                    )
                expected = translations.get(source)
                if form == "singular" and isinstance(expected, str) and expected != target:
                    issues.append(
                        _issue(
                            code="glossary_divergence",
                            severity="advisory",
                            scope=scope,
                            module=module,
                            path=path,
                            entry=entry,
                            form=form,
                            source=source,
                            target=target,
                            detail=f"glossary candidate differs: {expected!r}",
                            root=root,
                        )
                    )
                if "Enterprise" in source or "Enterprise" in target or "Էնթերպրայզ" in target:
                    issues.append(
                        _issue(
                            code="enterprise_reference",
                            severity="advisory",
                            scope=scope,
                            module=module,
                            path=path,
                            entry=entry,
                            form=form,
                            source=source,
                            target=target,
                            detail="review Community visibility; technical source identities may remain protected",
                            root=root,
                        )
                    )

    for rule in policy["required_targets"]:
        if rule.get("must_exist", True) and required_seen[rule["id"]] == 0:
            placeholder = PoEntry(line=0, msgid=rule["source"])
            issues.append(
                _issue(
                    code="required_source_missing",
                    severity="blocking",
                    scope="policy",
                    module="*",
                    path=root / POLICY_PATH,
                    entry=placeholder,
                    form="singular",
                    source=rule["source"],
                    target="",
                    detail=f"{rule['id']}: required source is absent from audited catalogs",
                    root=root,
                )
            )

    issues.sort(key=lambda item: (item["severity"] != "blocking", item["code"], item["module"], item["line"], item["fingerprint"]))
    severity_counts = Counter(item["severity"] for item in issues)
    code_counts = Counter(item["code"] for item in issues)
    blocking = severity_counts["blocking"]
    return {
        "catalogs": sum(scope_counts.values()),
        "code_counts": dict(sorted(code_counts.items())),
        "coverage_sha256": sha256_file(coverage_path),
        "entries": entry_count,
        "forms": form_count,
        "gate": "ARMENIAN_LINGUISTIC_QA",
        "graph_sha256": graph_sha256,
        "issues": issues,
        "modules": len(module_counts),
        "policy_sha256": sha256_file(root / POLICY_PATH),
        "release_effect": "PASS" if blocking == 0 else "HOLD",
        "schema_version": 1,
        "scope_counts": dict(sorted(scope_counts.items())),
        "severity_counts": dict(sorted(severity_counts.items())),
        "status": "PASS_ARMENIAN_LINGUISTIC_POLICY" if blocking == 0 else "HOLD_ARMENIAN_LINGUISTIC_POLICY",
        "value_free": True,
    }


def _atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    temporary.write_bytes(payload)
    os.replace(temporary, path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    commands = parser.add_subparsers(dest="command", required=True)
    audit = commands.add_parser("audit", help="audit catalogs and optionally write the canonical report")
    audit.add_argument("--output", type=Path)
    audit.add_argument("--allow-blockers", action="store_true")
    commands.add_parser("check", help="reproduce and validate the committed report")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        report = build_report(root)
        payload = canonical_json(report)
        if args.command == "check":
            report_path = root / REPORT_PATH
            _require(report_path.is_file() and not report_path.is_symlink(), "Armenian linguistic QA report is missing")
            _require(report_path.read_bytes() == payload, "Armenian linguistic QA report drifted")
        elif args.output:
            output = args.output if args.output.is_absolute() else root / args.output
            _atomic_write(output, payload)
        counts = report["severity_counts"]
        print(
            "[armenian-linguistic-qa] "
            f"{report['status']} modules={report['modules']} forms={report['forms']} "
            f"blocking={counts.get('blocking', 0)} advisory={counts.get('advisory', 0)}"
        )
        if report["release_effect"] != "PASS" and not getattr(args, "allow_blockers", False):
            return 1
        return 0
    except (OSError, ArmenianLinguisticQAError) as exc:
        print(f"[armenian-linguistic-qa] FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
