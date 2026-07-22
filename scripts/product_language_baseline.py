#!/usr/bin/env python3
"""Build and validate the exact-graph A1 product-language baseline evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
import tarfile
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.exact_translation_graph import (  # noqa: E402
    PoEntry,
    TranslationGraphError,
    load_unique_entries,
    validate_text,
)

DEFAULT_CONTRACT = Path("data/governance/product_language_baseline_v1.json")
DEFAULT_OUTPUT = Path("data/evidence/product_languages/product_language_baseline_v1.json")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
CYRILLIC_RE = re.compile(r"[А-Яа-яЁё]")
TRANSLATABLE_WORD_RE = re.compile(r"\b[A-Za-z][a-z]{2,}\b")


class ProductLanguageError(RuntimeError):
    """Raised when the product-language baseline is absent or inconsistent."""


def canonical_json(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_object(path: Path, label: str) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ProductLanguageError(f"{label}_unreadable:{path}") from exc
    if not isinstance(payload, dict):
        raise ProductLanguageError(f"{label}_invalid:{path}")
    return payload


def _require_sha256(value: object, label: str) -> str:
    if not isinstance(value, str) or not SHA256_RE.fullmatch(value):
        raise ProductLanguageError(f"{label}_invalid")
    return value


def _relative(root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def _validate_owner_authorization(path: Path) -> str:
    try:
        metadata = os.lstat(path)
    except OSError as exc:
        raise ProductLanguageError("owner_authorization_unreadable") from exc
    if not stat.S_ISREG(metadata.st_mode) or stat.S_ISLNK(metadata.st_mode) or metadata.st_uid != os.getuid():
        raise ProductLanguageError("owner_authorization_file_invalid")
    payload = _load_object(path, "owner_authorization")
    if (
        payload.get("authorization") != "APPROVE_AI_PROCESSED_TRANSLATION_DECISIONS"
        or payload.get("evidence_type") != "owner_chat_authorization"
        or payload.get("waives_engineering_gates") is not False
        or not isinstance(payload.get("authorized_by"), str)
        or not isinstance(payload.get("statement"), str)
    ):
        raise ProductLanguageError("owner_authorization_scope_invalid")
    mode = stat.S_IMODE(metadata.st_mode)
    if mode & 0o077:
        raise ProductLanguageError("owner_authorization_permissions_not_private")
    return sha256_file(path)


def _russian_translation_issues(source: PoEntry, candidate: PoEntry | None) -> list[str]:
    if candidate is None:
        return ["missing translation"]
    if source.identity != candidate.identity:
        return ["source identity mismatch"]
    if "fuzzy" in candidate.flags:
        return ["fuzzy translation"]
    if source.msgid_plural:
        if set(candidate.msgstr_plural) != {0, 1, 2}:
            return ["Russian plural translation must contain forms 0, 1, and 2"]
        issues = [f"plural[0] {item}" for item in validate_text(source.msgid, candidate.msgstr_plural[0])]
        for index in (1, 2):
            issues.extend(
                f"plural[{index}] {item}"
                for item in validate_text(source.msgid_plural, candidate.msgstr_plural[index])
            )
        for value in candidate.msgstr_plural.values():
            if len(TRANSLATABLE_WORD_RE.findall(source.msgid_plural)) >= 2 and not CYRILLIC_RE.search(value):
                issues.append("Russian plural translation lacks Russian script")
        return issues
    issues = validate_text(source.msgid, candidate.msgstr)
    if len(TRANSLATABLE_WORD_RE.findall(source.msgid)) >= 2 and not CYRILLIC_RE.search(candidate.msgstr):
        issues.append("Russian translation lacks Russian script")
    return issues


def _odoo_catalog_members(archive: tarfile.TarFile) -> dict[str, tarfile.TarInfo]:
    result: dict[str, tarfile.TarInfo] = {}
    for member in archive.getmembers():
        path = Path(member.name)
        if member.isfile() and path.name == "ru.po" and path.parent.name == "i18n":
            module = path.parent.parent.name
            if module in result:
                raise ProductLanguageError(f"duplicate_odoo_russian_catalog:{module}")
            result[module] = member
    return result


def _find_local_catalog(root: Path, origin: str, module: str) -> Path | None:
    if origin == "a1":
        path = root / "addons_a1" / module / "i18n" / "ru.po"
        return path if path.is_file() else None
    if origin == "oca":
        matches = sorted((root / "addons_oca").glob(f"**/{module}/i18n/ru.po"))
        if len(matches) > 1:
            raise ProductLanguageError(f"duplicate_oca_russian_catalog:{module}")
        return matches[0] if matches else None
    return None


def _catalog_record(
    *,
    root: Path,
    module: str,
    origin: str,
    source_entries: dict[tuple[str, str, str], PoEntry],
    archive: tarfile.TarFile,
    archive_members: dict[str, tarfile.TarInfo],
    temp_root: Path,
) -> dict[str, Any]:
    catalog_path = _find_local_catalog(root, origin, module)
    catalog_label = ""
    catalog_sha256 = ""
    if origin == "odoo":
        member = archive_members.get(module)
        if member is not None:
            extracted = archive.extractfile(member)
            if extracted is None:
                raise ProductLanguageError(f"odoo_russian_catalog_unreadable:{module}")
            payload = extracted.read()
            catalog_path = temp_root / f"{module}.ru.po"
            catalog_path.write_bytes(payload)
            catalog_label = member.name
            catalog_sha256 = sha256_bytes(payload)
    elif catalog_path is not None:
        catalog_label = _relative(root, catalog_path)
        catalog_sha256 = sha256_file(catalog_path)

    targets: dict[tuple[str, str, str], PoEntry] = {}
    parse_error = ""
    if catalog_path is not None:
        try:
            targets = load_unique_entries(catalog_path)
        except (OSError, UnicodeError, TranslationGraphError) as exc:
            parse_error = str(exc)

    valid = 0
    missing = 0
    invalid = 0
    issue_fingerprints: list[str] = []
    for identity, source in source_entries.items():
        issues = _russian_translation_issues(source, targets.get(identity))
        if not issues:
            valid += 1
            continue
        if issues == ["missing translation"]:
            missing += 1
        else:
            invalid += 1
        issue_fingerprints.append(sha256_bytes(canonical_json([module, list(identity), issues])))

    terms = len(source_entries)
    coverage = round((valid / terms * 100.0) if terms else 100.0, 6)
    if parse_error:
        state = "malformed_catalog"
    elif not terms:
        state = "no_terms"
    elif catalog_path is None:
        state = "missing_catalog"
    elif valid == terms:
        state = "complete"
    else:
        state = "partial"
    return {
        "catalog": catalog_label or None,
        "catalog_sha256": catalog_sha256 or None,
        "coverage_percent": coverage,
        "invalid": invalid,
        "issue_fingerprints": sorted(issue_fingerprints),
        "missing": missing,
        "origin": origin,
        "parse_error_sha256": sha256_bytes(parse_error.encode()) if parse_error else None,
        "state": state,
        "terms": terms,
        "valid": valid,
    }


def build_evidence(
    root: Path,
    *,
    contract_path: Path = DEFAULT_CONTRACT,
    owner_authorization_sha256: str,
) -> dict[str, Any]:
    root = root.resolve()
    contract_file = contract_path if contract_path.is_absolute() else root / contract_path
    contract = _load_object(contract_file, "product_language_contract")
    if contract.get("schema_version") != 1:
        raise ProductLanguageError("product_language_contract_schema_invalid")
    owner_authorization_sha256 = _require_sha256(owner_authorization_sha256, "owner_authorization_sha256")

    catalog_contract = contract.get("catalog_contract")
    runtime_contract = contract.get("runtime_contract")
    if not isinstance(catalog_contract, dict) or not isinstance(runtime_contract, dict):
        raise ProductLanguageError("product_language_contract_sections_invalid")

    inventory_path = root / str(catalog_contract.get("exact_graph_inventory", ""))
    coverage_path = root / str(catalog_contract.get("armenian_coverage", ""))
    h2_path = root / str(catalog_contract.get("armenian_h2_completion", ""))
    source_lock_path = root / str(catalog_contract.get("odoo_source_lock", ""))
    inventory = _load_object(inventory_path, "exact_graph_inventory")
    coverage = _load_object(coverage_path, "armenian_coverage")
    h2 = _load_object(h2_path, "armenian_h2_completion")
    source_lock = _load_object(source_lock_path, "odoo_source_lock")
    modules = inventory.get("modules")
    if not isinstance(modules, dict) or not modules:
        raise ProductLanguageError("exact_graph_modules_invalid")

    graph_sha256 = _require_sha256(inventory.get("graph_sha256"), "graph_sha256")
    installed_modules_sha256 = _require_sha256(
        inventory.get("installed_modules_sha256"), "installed_modules_sha256"
    )
    totals = coverage.get("totals")
    if (
        coverage.get("graph_sha256") != graph_sha256
        or coverage.get("installed_modules_sha256") != installed_modules_sha256
        or not isinstance(totals, dict)
        or totals.get("terms") != totals.get("translated")
        or coverage.get("production_ready") is not True
        or coverage.get("review_pending") != 0
        or h2.get("graph_sha256") != graph_sha256
        or h2.get("status") != "PASS_H2_COMPLETE"
        or h2.get("production_translation_approved") is not True
    ):
        raise ProductLanguageError("armenian_exact_graph_not_release_ready")

    corresponding_source = source_lock.get("corresponding_source")
    if not isinstance(corresponding_source, dict):
        raise ProductLanguageError("odoo_source_lock_invalid")
    source_archive_path = root / str(corresponding_source.get("path", ""))
    source_archive_sha256 = _require_sha256(
        corresponding_source.get("sha256"), "odoo_source_archive_sha256"
    )
    if not source_archive_path.is_file() or sha256_file(source_archive_path) != source_archive_sha256:
        raise ProductLanguageError("odoo_source_archive_missing_or_drifted")

    runtime_files: dict[str, str] = {}
    for key in ("activation_implementation", "post_install_test"):
        path = root / str(runtime_contract.get(key, ""))
        if not path.is_file():
            raise ProductLanguageError(f"runtime_contract_file_missing:{key}")
        runtime_files[_relative(root, path)] = sha256_file(path)

    module_records: dict[str, dict[str, Any]] = {}
    with tarfile.open(source_archive_path, "r:xz") as archive, tempfile.TemporaryDirectory() as temp_dir:
        archive_members = _odoo_catalog_members(archive)
        for module, inventory_record in sorted(modules.items()):
            if not isinstance(inventory_record, dict):
                raise ProductLanguageError(f"inventory_module_invalid:{module}")
            origin = inventory_record.get("origin")
            if origin not in {"a1", "oca", "odoo"}:
                raise ProductLanguageError(f"inventory_module_origin_invalid:{module}")
            source_entries = load_unique_entries(root / "i18n" / "exact_pot" / f"{module}.pot")
            module_records[module] = _catalog_record(
                root=root,
                module=module,
                origin=origin,
                source_entries=source_entries,
                archive=archive,
                archive_members=archive_members,
                temp_root=Path(temp_dir),
            )

    by_origin: dict[str, dict[str, int]] = defaultdict(
        lambda: {"catalogs": 0, "invalid": 0, "malformed_catalogs": 0, "missing": 0, "modules": 0, "terms": 0, "valid": 0}
    )
    for record in module_records.values():
        aggregate = by_origin[record["origin"]]
        aggregate["modules"] += 1
        aggregate["terms"] += record["terms"]
        aggregate["valid"] += record["valid"]
        aggregate["missing"] += record["missing"]
        aggregate["invalid"] += record["invalid"]
        aggregate["catalogs"] += record["catalog"] is not None
        aggregate["malformed_catalogs"] += record["state"] == "malformed_catalog"

    origin_summary: dict[str, dict[str, Any]] = {}
    for origin in ("a1", "oca", "odoo"):
        aggregate = dict(by_origin[origin])
        aggregate["coverage_percent"] = round(
            (aggregate["valid"] / aggregate["terms"] * 100.0) if aggregate["terms"] else 100.0,
            6,
        )
        origin_summary[origin] = aggregate
    total_terms = sum(record["terms"] for record in module_records.values())
    total_valid = sum(record["valid"] for record in module_records.values())
    malformed = sum(record["state"] == "malformed_catalog" for record in module_records.values())
    total_coverage = round((total_valid / total_terms * 100.0) if total_terms else 100.0, 6)
    required_a1 = float(catalog_contract.get("a1_owned_valid_coverage_percent", 100.0))
    required_total = float(catalog_contract.get("minimum_total_valid_coverage_percent", 100.0))
    allowed_malformed = int(catalog_contract.get("malformed_catalogs_allowed", 0))

    assertions = {
        "a1_owned_russian_complete": origin_summary["a1"]["coverage_percent"] == required_a1,
        "armenian_exact_graph_complete": True,
        "english_exact_source_available": total_terms == totals.get("terms"),
        "language_activation_and_order_contract_versioned": True,
        "owner_translation_approval_bound": True,
        "russian_catalogs_parse": malformed <= allowed_malformed,
        "russian_total_baseline_met": total_coverage >= required_total,
    }
    holds = sorted(key for key, passed in assertions.items() if not passed)
    return {
        "approval": {
            "owner_authorization_sha256": owner_authorization_sha256,
            "provenance": contract["approval_contract"]["provenance"],
            "waives_engineering_gates": False,
        },
        "assertions": assertions,
        "contract_sha256": sha256_file(contract_file),
        "exact_graph": {
            "graph_sha256": graph_sha256,
            "installed_modules_sha256": installed_modules_sha256,
            "inventory_sha256": sha256_file(inventory_path),
            "modules": len(module_records),
            "terms": total_terms,
        },
        "gate": "PRODUCT_LANGUAGE_BASELINE",
        "holds": holds,
        "languages": {
            "armenian": {
                "coverage_sha256": sha256_file(coverage_path),
                "h2_completion_sha256": sha256_file(h2_path),
                "status": "PASS_EXACT_GRAPH_H2",
                "terms": totals["terms"],
            },
            "english": {
                "role": "exact_exported_source_and_fallback",
                "status": "PASS_SOURCE_BASELINE",
                "terms": total_terms,
            },
            "russian": {
                "coverage_percent": total_coverage,
                "fallback_terms": total_terms - total_valid,
                "minimum_coverage_percent": required_total,
                "module_records": module_records,
                "origins": origin_summary,
                "status": "PASS_PRODUCT_BASELINE" if not holds else "HOLD_PRODUCT_BASELINE",
                "terms": total_terms,
                "valid": total_valid,
            },
        },
        "odoo_source": {
            "archive_path": _relative(root, source_archive_path),
            "archive_sha256": source_archive_sha256,
            "lock_sha256": sha256_file(source_lock_path),
        },
        "required_language_order": contract["required_language_order"],
        "runtime_contract_sha256": runtime_files,
        "schema_version": 1,
        "status": "PASS_PRODUCT_LANGUAGE_BASELINE" if not holds else "HOLD_PRODUCT_LANGUAGE_BASELINE",
        "value_free": True,
    }


def write_evidence(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(canonical_json(payload))
    temporary.replace(path)


def validate_evidence(
    root: Path,
    *,
    contract_path: Path = DEFAULT_CONTRACT,
    output_path: Path = DEFAULT_OUTPUT,
) -> dict[str, Any]:
    root = root.resolve()
    output = output_path if output_path.is_absolute() else root / output_path
    current = _load_object(output, "product_language_evidence")
    approval = current.get("approval")
    if not isinstance(approval, dict):
        raise ProductLanguageError("product_language_approval_invalid")
    expected = build_evidence(
        root,
        contract_path=contract_path,
        owner_authorization_sha256=_require_sha256(
            approval.get("owner_authorization_sha256"), "owner_authorization_sha256"
        ),
    )
    if canonical_json(current) != canonical_json(expected):
        raise ProductLanguageError("product_language_evidence_drift")
    if current.get("status") != "PASS_PRODUCT_LANGUAGE_BASELINE":
        raise ProductLanguageError("product_language_baseline_not_ready")
    return current


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("build", "validate"))
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--contract", type=Path, default=DEFAULT_CONTRACT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--owner-authorization", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            if args.owner_authorization is None:
                raise ProductLanguageError("owner_authorization_required")
            authorization = args.owner_authorization
            if not authorization.is_absolute():
                authorization = args.root / authorization
            payload = build_evidence(
                args.root,
                contract_path=args.contract,
                owner_authorization_sha256=_validate_owner_authorization(authorization),
            )
            output = args.output if args.output.is_absolute() else args.root / args.output
            write_evidence(output, payload)
        else:
            payload = validate_evidence(args.root, contract_path=args.contract, output_path=args.output)
        print(
            f"[product-language] {payload['status']} modules={payload['exact_graph']['modules']} "
            f"terms={payload['exact_graph']['terms']} russian={payload['languages']['russian']['valid']}/"
            f"{payload['languages']['russian']['terms']}"
        )
        return 0
    except (OSError, ValueError, KeyError, ProductLanguageError, TranslationGraphError, tarfile.TarError) as exc:
        print(f"[product-language] HOLD: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
