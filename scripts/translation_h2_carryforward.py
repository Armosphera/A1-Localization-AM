#!/usr/bin/env python3
"""Validate exact-content H2 carry-forward from protected signed evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
POLICY_PATH = Path("data/review/translation_h2_carryforward_policy.json")
MANIFEST_PATH = Path("data/review/translation_h2_carryforward_manifest.json")
MAX_JSON_BYTES = 2 * 1024 * 1024
MAX_WORKBOOK_BYTES = 64 * 1024 * 1024
SHA256_LENGTH = 64


class TranslationH2CarryforwardError(ValueError):
    """Raised when signed H2 carry-forward evidence is incomplete or drifts."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise TranslationH2CarryforwardError(message)


def canonical_bytes(value: Any) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def sha256_json(value: Any) -> str:
    return sha256_bytes(canonical_bytes(value))


def _strict_json_bytes(raw: bytes, *, label: str) -> dict[str, Any]:
    _require(0 < len(raw) <= MAX_JSON_BYTES, f"{label} size is invalid")
    duplicate = False

    def pairs_hook(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        nonlocal duplicate
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                duplicate = True
            result[key] = value
        return result

    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs_hook)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise TranslationH2CarryforwardError(f"{label} is not valid JSON") from exc
    _require(not duplicate and isinstance(value, dict), f"{label} JSON shape is invalid")
    return value


def load_json(path: Path, *, label: str | None = None) -> dict[str, Any]:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise TranslationH2CarryforwardError(f"{label or path.name} cannot be read") from exc
    return _strict_json_bytes(raw, label=label or path.name)


def _is_sha256(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == SHA256_LENGTH
        and all(character in "0123456789abcdef" for character in value)
    )


def load_policy(root: Path = ROOT) -> dict[str, Any]:
    policy = load_json(root / POLICY_PATH, label="translation H2 carry-forward policy")
    _require(
        set(policy) == {
            "delegation",
            "gate",
            "matching_rule",
            "provenance_rule",
            "schema_version",
            "sources",
        },
        "translation H2 carry-forward policy fields drifted",
    )
    _require(
        policy["schema_version"] == 1
        and policy["gate"] == "TRANSLATION_H2_CONTENT_CARRYFORWARD"
        and policy["matching_rule"] == "exact_context_source_plural_and_armenian_candidate",
        "translation H2 carry-forward policy identity drifted",
    )
    delegation = policy["delegation"]
    _require(
        isinstance(delegation, dict)
        and set(delegation) == {"file", "sha256"}
        and delegation["file"] == "owner_delegation.json"
        and _is_sha256(delegation["sha256"]),
        "translation H2 delegation policy is invalid",
    )
    sources = policy["sources"]
    _require(isinstance(sources, list) and len(sources) == 4, "translation H2 source policy is incomplete")
    expected_fields = {
        "approved_armenian_rows",
        "approved_content_set_sha256",
        "approved_rows",
        "approved_unique_content",
        "delegated",
        "id",
        "kind",
        "receipt_file",
        "receipt_sha256",
        "scope",
        "signature_file",
        "signature_sha256",
        "workbook_file",
        "workbook_sha256",
    }
    identifiers: set[str] = set()
    filenames: set[str] = {delegation["file"]}
    for source in sources:
        _require(isinstance(source, dict) and set(source) == expected_fields, "translation H2 source fields drifted")
        _require(
            isinstance(source["id"], str)
            and source["id"] not in identifiers
            and source["kind"] in {"rc2", "delta", "optional"}
            and isinstance(source["delegated"], bool)
            and isinstance(source["approved_rows"], int)
            and isinstance(source["approved_armenian_rows"], int)
            and isinstance(source["approved_unique_content"], int)
            and 0 < source["approved_unique_content"] <= source["approved_armenian_rows"] <= source["approved_rows"]
            and _is_sha256(source["approved_content_set_sha256"]),
            "translation H2 source identity is invalid",
        )
        identifiers.add(source["id"])
        for field in ("workbook_file", "signature_file", "receipt_file"):
            filename = source[field]
            _require(
                isinstance(filename, str)
                and Path(filename).name == filename
                and filename not in filenames,
                "translation H2 private evidence filename is invalid or duplicated",
            )
            filenames.add(filename)
        for field in ("workbook_sha256", "signature_sha256", "receipt_sha256"):
            _require(_is_sha256(source[field]), f"translation H2 {field} is invalid")
    return policy


def _private_file(path: Path, *, label: str, maximum: int) -> bytes:
    try:
        metadata = path.lstat()
    except OSError as exc:
        raise TranslationH2CarryforwardError(f"{label} is unavailable") from exc
    _require(
        not path.is_symlink()
        and stat.S_ISREG(metadata.st_mode)
        and metadata.st_uid == os.getuid()
        and stat.S_IMODE(metadata.st_mode) == 0o600
        and 0 < metadata.st_size <= maximum,
        f"{label} must be an owner-only mode 0600 regular file",
    )
    try:
        return path.read_bytes()
    except OSError as exc:
        raise TranslationH2CarryforwardError(f"{label} cannot be read") from exc


def _private_json(path: Path, *, label: str) -> tuple[dict[str, Any], bytes]:
    raw = _private_file(path, label=label, maximum=MAX_JSON_BYTES)
    return _strict_json_bytes(raw, label=label), raw


def _cell_text(cell: Any, *, label: str) -> str:
    _require(getattr(cell, "data_type", None) != "f", f"{label} contains a formula")
    value = cell.value
    _require(value is None or isinstance(value, (str, int, float)), f"{label} contains an unsupported value")
    return "" if value is None else str(value)


def _content_key(
    context: str,
    source: str,
    source_plural: str,
    singular: str,
    plural_0: str,
    plural_1: str,
) -> str:
    return sha256_json(
        {
            "context": context,
            "source": source,
            "source_plural": source_plural,
            "translation": {
                "singular": singular,
                "plural": [[0, plural_0], [1, plural_1]] if source_plural else [],
            },
        }
    )


def decision_content_key(decision: dict[str, Any]) -> str:
    return _content_key(
        decision["context"],
        decision["source"],
        decision["source_plural"],
        decision["candidate_armenian"],
        decision["candidate_plural_0"],
        decision["candidate_plural_1"],
    )


def _load_workbook(path: Path, raw: bytes, *, label: str) -> Any:
    try:
        import io

        import openpyxl

        workbook = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=False, keep_links=False)
    except (ImportError, OSError, ValueError) as exc:
        raise TranslationH2CarryforwardError(f"{label} cannot be opened") from exc
    _require(not getattr(workbook, "_external_links", []), f"{label} contains external links")
    return workbook


def _extract_review_items(workbook: Any, source: dict[str, Any]) -> set[str]:
    expected_header = (
        [
            "Priority",
            "Domains",
            "English Source",
            "English Plural",
            "Armenian Singular",
            "Armenian Plural 0",
            "Armenian Plural 1",
            "Reviewer Status",
            "Corrected Armenian",
            "Corrected Plural 0",
            "Corrected Plural 1",
            "Reviewer Comment",
            "Modules",
            "Context",
            "Occurrences",
            "Provenance",
            "Machine State",
            "Item ID",
            "Source Identity",
        ]
        if source["kind"] == "rc2"
        else [
            "Priority",
            "Delta Sources",
            "Domains",
            "English Source",
            "English Plural",
            "Armenian Singular",
            "Armenian Plural 0",
            "Armenian Plural 1",
            "Reviewer Status",
            "Corrected Armenian",
            "Corrected Plural 0",
            "Corrected Plural 1",
            "Reviewer Comment",
            "Modules",
            "Context",
            "Occurrences",
            "Provenance",
            "Machine State",
            "Item ID",
            "Source Identity",
        ]
    )
    _require("Review Items" in workbook.sheetnames, f"{source['id']} workbook lacks Review Items")
    sheet = workbook["Review Items"]
    header = [_cell_text(cell, label=f"{source['id']} header") for cell in next(sheet.iter_rows(min_row=1, max_row=1))]
    _require(header == expected_header, f"{source['id']} workbook header drifted")
    rows = list(sheet.iter_rows(min_row=2))
    _require(len(rows) == source["approved_rows"], f"{source['id']} workbook row count drifted")
    shift = 0 if source["kind"] == "rc2" else 1
    keys: set[str] = set()
    for row_number, row in enumerate(rows, start=2):
        values = [_cell_text(cell, label=f"{source['id']} row {row_number}") for cell in row]
        status = values[7 + shift].strip()
        corrections = values[8 + shift : 11 + shift]
        _require(status == "Approved", f"{source['id']} row {row_number} is not approved")
        _require(not any(value.strip() for value in corrections), f"{source['id']} row {row_number} retains a correction")
        key = _content_key(
            values[13 + shift],
            values[2 + shift],
            values[3 + shift],
            values[4 + shift],
            values[5 + shift],
            values[6 + shift],
        )
        keys.add(key)
    return keys


def _strict_plural(value: str, *, label: str) -> dict[str, str]:
    duplicate = False

    def pairs_hook(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        nonlocal duplicate
        result: dict[str, Any] = {}
        for key, item in pairs:
            if key in result:
                duplicate = True
            result[key] = item
        return result

    try:
        parsed = json.loads(value or "{}", object_pairs_hook=pairs_hook)
    except json.JSONDecodeError as exc:
        raise TranslationH2CarryforwardError(f"{label} plural JSON is invalid") from exc
    _require(
        not duplicate
        and isinstance(parsed, dict)
        and set(parsed) <= {"0", "1"}
        and all(isinstance(item, str) for item in parsed.values()),
        f"{label} plural JSON shape is invalid",
    )
    return parsed


def _extract_optional(workbook: Any, source: dict[str, Any]) -> set[str]:
    expected_header = [
        "Priority",
        "Module",
        "Domain",
        "English source",
        "English plural",
        "Translation",
        "Plural translations JSON",
        "Context",
        "Occurrences",
        "Item ID",
        "Source SHA-256",
        "Translation SHA-256",
        "Reviewer status",
        "Corrected translation JSON",
        "Reviewer comment",
    ]
    keys: set[str] = set()
    for sheet_name in ("Armenian", "Russian"):
        _require(sheet_name in workbook.sheetnames, f"{source['id']} workbook lacks {sheet_name}")
        sheet = workbook[sheet_name]
        header = [_cell_text(cell, label=f"{source['id']} {sheet_name} header") for cell in next(sheet.iter_rows(min_row=1, max_row=1))]
        _require(header == expected_header, f"{source['id']} {sheet_name} header drifted")
        rows = list(sheet.iter_rows(min_row=2))
        _require(
            len(rows) == source["approved_armenian_rows"],
            f"{source['id']} {sheet_name} row count drifted",
        )
        for row_number, row in enumerate(rows, start=2):
            values = [_cell_text(cell, label=f"{source['id']} {sheet_name} row {row_number}") for cell in row]
            _require(values[12].strip() == "Approved", f"{source['id']} {sheet_name} row {row_number} is not approved")
            _require(not values[13].strip(), f"{source['id']} {sheet_name} row {row_number} retains a correction")
            if sheet_name == "Armenian":
                plural = _strict_plural(values[6], label=f"{source['id']} Armenian row {row_number}")
                keys.add(_content_key(values[7], values[3], values[4], values[5], plural.get("0", ""), plural.get("1", "")))
    return keys


def _validate_rc2(source: dict[str, Any], signature: dict[str, Any], receipt: dict[str, Any]) -> None:
    _require(
        signature.get("schema_version") == 1
        and signature.get("gate") == "H2"
        and signature.get("reviewed_workbook_sha256") == source["workbook_sha256"]
        and signature.get("validator_receipt_sha256") == source["receipt_sha256"]
        and signature.get("approved_rows") == source["approved_rows"]
        and signature.get("pending_rows") == 0
        and signature.get("correction_required_rows") == 0,
        "RC2 H2 signature contract drifted",
    )
    _require(
        receipt.get("schema_version") == 1
        and receipt.get("review_status") == "ready_for_signed_h2_evidence"
        and receipt.get("reviewed_workbook_sha256") == source["workbook_sha256"]
        and receipt.get("critical_items") == source["approved_rows"]
        and receipt.get("reviewer_status_counts") == {"Approved": source["approved_rows"]}
        and receipt.get("critical_item_set_sha256") == signature.get("critical_item_set_sha256"),
        "RC2 H2 validator receipt contract drifted",
    )


def _validate_delegated(
    source: dict[str, Any],
    signature: dict[str, Any],
    receipt: dict[str, Any],
    delegation: dict[str, Any],
    delegation_sha256: str,
) -> None:
    _require(
        delegation.get("schema_version") == 1
        and delegation.get("event") == "OWNER_BLANKET_DELEGATION"
        and isinstance(delegation.get("delegated_items"), dict)
        and "2_h2_armenian" in delegation["delegated_items"],
        "owner H2 delegation contract drifted",
    )
    expected_counts = (
        {"armenian_rows": source["approved_armenian_rows"], "russian_rows": source["approved_armenian_rows"]}
        if source["kind"] == "optional"
        else {"review_items": source["approved_rows"]}
    )
    _require(
        signature.get("schema_version") == 2
        and signature.get("gate") == "H2"
        and signature.get("scope") == source["scope"]
        and signature.get("reviewed_workbook_sha256") == source["workbook_sha256"]
        and signature.get("validator_receipt_sha256") == source["receipt_sha256"]
        and signature.get("delegation_sha256") == delegation_sha256
        and signature.get("decision_provenance") == "AI_PROCESSED_UNDER_OWNER_DELEGATION"
        and signature.get("counts") == expected_counts
        and signature.get("pending_rows") == 0
        and signature.get("correction_required_rows") == 0,
        f"{source['id']} delegated signature contract drifted",
    )
    expected_status = {
        "development_pending_delta": "signed_delegated_h2_delta_evidence",
        "odoo19_source_candidate": "signed_delegated_h2_source_candidate_evidence",
        "post_rc3_optional_bilingual": "signed_delegated_optional_h2_evidence",
    }[source["id"]]
    approved = receipt.get("approved_items") if source["kind"] == "optional" else receipt.get("review_items")
    _require(
        receipt.get("schema_version") == 1
        and receipt.get("review_status") == expected_status
        and receipt.get("reviewed_workbook_sha256") == source["workbook_sha256"]
        and receipt.get("delegation_sha256") == delegation_sha256
        and receipt.get("decision_provenance") == "AI_PROCESSED_UNDER_OWNER_DELEGATION"
        and receipt.get("human_signature_still_required") is False
        and approved == source["approved_rows"]
        and receipt.get("reviewer_status_counts", {"Approved": source["approved_rows"]})
        == {"Approved": source["approved_rows"]},
        f"{source['id']} delegated validator receipt contract drifted",
    )


def _full_inventory_identity(inventory: dict[str, Any]) -> str:
    return sha256_json(
        {
            "decisions": [item["static_row_sha256"] for item in inventory["decisions"]],
            "occurrences": [item["occurrence_sha256"] for item in inventory["occurrences"]],
        }
    )


def build_manifest(
    inventory: dict[str, Any],
    evidence_root: Path,
    *,
    root: Path = ROOT,
) -> dict[str, Any]:
    policy = load_policy(root)
    evidence_root = evidence_root.expanduser().resolve()
    _require(evidence_root.is_dir() and not evidence_root.is_symlink(), "H2 carry-forward evidence root is invalid")
    delegation_policy = policy["delegation"]
    delegation_path = evidence_root / delegation_policy["file"]
    delegation, delegation_raw = _private_json(delegation_path, label="owner H2 delegation")
    delegation_sha256 = sha256_bytes(delegation_raw)
    _require(delegation_sha256 == delegation_policy["sha256"], "owner H2 delegation hash drifted")

    current_by_content: dict[str, dict[str, Any]] = {}
    occurrences_by_decision: dict[str, int] = {}
    for decision in inventory["decisions"]:
        content_key = decision_content_key(decision)
        _require(content_key not in current_by_content, "current H2 content identity collided")
        current_by_content[content_key] = decision
        occurrences_by_decision[decision["decision_id"]] = decision["occurrence_count"]

    source_matches: list[dict[str, Any]] = []
    covered_ids: set[str] = set()
    for source in policy["sources"]:
        workbook_path = evidence_root / source["workbook_file"]
        signature_path = evidence_root / source["signature_file"]
        receipt_path = evidence_root / source["receipt_file"]
        workbook_raw = _private_file(workbook_path, label=f"{source['id']} workbook", maximum=MAX_WORKBOOK_BYTES)
        signature, signature_raw = _private_json(signature_path, label=f"{source['id']} signature")
        receipt, receipt_raw = _private_json(receipt_path, label=f"{source['id']} receipt")
        _require(sha256_bytes(workbook_raw) == source["workbook_sha256"], f"{source['id']} workbook hash drifted")
        _require(sha256_bytes(signature_raw) == source["signature_sha256"], f"{source['id']} signature hash drifted")
        _require(sha256_bytes(receipt_raw) == source["receipt_sha256"], f"{source['id']} receipt hash drifted")
        if source["delegated"]:
            _validate_delegated(source, signature, receipt, delegation, delegation_sha256)
        else:
            _validate_rc2(source, signature, receipt)
        workbook = _load_workbook(workbook_path, workbook_raw, label=f"{source['id']} workbook")
        try:
            approved_keys = (
                _extract_optional(workbook, source)
                if source["kind"] == "optional"
                else _extract_review_items(workbook, source)
            )
        finally:
            workbook.close()
        approved_sorted = sorted(approved_keys)
        _require(
            len(approved_sorted) == source["approved_unique_content"]
            and sha256_json(approved_sorted) == source["approved_content_set_sha256"],
            f"{source['id']} approved content set drifted",
        )
        matches = sorted(current_by_content[key]["decision_id"] for key in approved_keys & current_by_content.keys())
        covered_ids.update(matches)
        source_matches.append(
            {
                "approved_armenian_rows": source["approved_armenian_rows"],
                "approved_content_keys": approved_sorted,
                "approved_content_set_sha256": source["approved_content_set_sha256"],
                "approved_unique_content": len(approved_sorted),
                "id": source["id"],
                "matched_decision_ids": matches,
                "matched_decisions": len(matches),
                "matched_occurrences": sum(occurrences_by_decision[item] for item in matches),
                "receipt_sha256": source["receipt_sha256"],
                "signature_sha256": source["signature_sha256"],
                "workbook_sha256": source["workbook_sha256"],
            }
        )
    all_decision_ids = {item["decision_id"] for item in inventory["decisions"]}
    all_occurrences = len(inventory["occurrences"])
    covered_occurrences = sum(occurrences_by_decision[item] for item in covered_ids)
    covered_sorted = sorted(covered_ids)
    return {
        "covered_decision_ids": covered_sorted,
        "covered_decision_set_sha256": sha256_json(covered_sorted),
        "covered_decisions": len(covered_sorted),
        "covered_occurrences": covered_occurrences,
        "full_decision_count": len(all_decision_ids),
        "full_inventory_sha256": _full_inventory_identity(inventory),
        "full_occurrence_count": all_occurrences,
        "graph_sha256": inventory["coverage"]["graph_sha256"],
        "matching_rule": policy["matching_rule"],
        "policy_sha256": sha256_file(root / POLICY_PATH),
        "release_effect": "HOLD_PENDING_UNCOVERED_H2",
        "schema_version": 1,
        "source_matches": source_matches,
        "status": "SIGNED_CONTENT_CARRYFORWARD_PARTIAL",
        "uncovered_decisions": len(all_decision_ids - covered_ids),
        "uncovered_occurrences": all_occurrences - covered_occurrences,
    }


def validate_public_manifest(inventory: dict[str, Any], *, root: Path = ROOT) -> dict[str, Any]:
    policy = load_policy(root)
    manifest = load_json(root / MANIFEST_PATH, label="translation H2 carry-forward manifest")
    expected_fields = {
        "covered_decision_ids",
        "covered_decision_set_sha256",
        "covered_decisions",
        "covered_occurrences",
        "full_decision_count",
        "full_inventory_sha256",
        "full_occurrence_count",
        "graph_sha256",
        "matching_rule",
        "policy_sha256",
        "release_effect",
        "schema_version",
        "source_matches",
        "status",
        "uncovered_decisions",
        "uncovered_occurrences",
    }
    _require(set(manifest) == expected_fields, "translation H2 carry-forward manifest fields drifted")
    _require(
        manifest["schema_version"] == 1
        and manifest["status"] == "SIGNED_CONTENT_CARRYFORWARD_PARTIAL"
        and manifest["release_effect"] == "HOLD_PENDING_UNCOVERED_H2"
        and manifest["matching_rule"] == policy["matching_rule"]
        and manifest["policy_sha256"] == sha256_file(root / POLICY_PATH)
        and manifest["graph_sha256"] == inventory["coverage"]["graph_sha256"]
        and manifest["full_inventory_sha256"] == _full_inventory_identity(inventory),
        "translation H2 carry-forward manifest identity drifted",
    )
    decision_by_id = {item["decision_id"]: item for item in inventory["decisions"]}
    _require(len(decision_by_id) == len(inventory["decisions"]), "current H2 decision identities collided")
    covered = manifest["covered_decision_ids"]
    _require(
        isinstance(covered, list)
        and covered == sorted(set(covered))
        and all(item in decision_by_id for item in covered)
        and manifest["covered_decision_set_sha256"] == sha256_json(covered),
        "translation H2 covered decision set drifted",
    )
    expected_source_fields = {
        "approved_armenian_rows",
        "approved_content_keys",
        "approved_content_set_sha256",
        "approved_unique_content",
        "id",
        "matched_decision_ids",
        "matched_decisions",
        "matched_occurrences",
        "receipt_sha256",
        "signature_sha256",
        "workbook_sha256",
    }
    policy_by_id = {item["id"]: item for item in policy["sources"]}
    current_by_content = {decision_content_key(item): item for item in inventory["decisions"]}
    _require(len(current_by_content) == len(inventory["decisions"]), "current H2 content identities collided")
    matches = manifest["source_matches"]
    _require(isinstance(matches, list) and len(matches) == len(policy_by_id), "translation H2 source matches are incomplete")
    union: set[str] = set()
    for source_match in matches:
        _require(isinstance(source_match, dict) and set(source_match) == expected_source_fields, "translation H2 source match fields drifted")
        source = policy_by_id.get(source_match["id"])
        ids = source_match["matched_decision_ids"]
        approved_keys = source_match["approved_content_keys"]
        expected_ids = sorted(
            current_by_content[key]["decision_id"] for key in approved_keys if key in current_by_content
        )
        _require(
            source is not None
            and isinstance(approved_keys, list)
            and approved_keys == sorted(set(approved_keys))
            and all(_is_sha256(item) for item in approved_keys)
            and len(approved_keys) == source["approved_unique_content"]
            and source_match["approved_unique_content"] == source["approved_unique_content"]
            and source_match["approved_content_set_sha256"] == source["approved_content_set_sha256"]
            and sha256_json(approved_keys) == source["approved_content_set_sha256"]
            and ids == sorted(set(ids))
            and ids == expected_ids
            and all(item in decision_by_id for item in ids)
            and source_match["approved_armenian_rows"] == source["approved_armenian_rows"]
            and source_match["workbook_sha256"] == source["workbook_sha256"]
            and source_match["signature_sha256"] == source["signature_sha256"]
            and source_match["receipt_sha256"] == source["receipt_sha256"]
            and source_match["matched_decisions"] == len(ids)
            and source_match["matched_occurrences"] == sum(decision_by_id[item]["occurrence_count"] for item in ids),
            f"translation H2 source match drifted: {source_match.get('id')}",
        )
        union.update(ids)
    _require(sorted(union) == covered, "translation H2 source matches do not reconcile to covered decisions")
    covered_occurrences = sum(decision_by_id[item]["occurrence_count"] for item in covered)
    _require(
        manifest["full_decision_count"] == len(inventory["decisions"])
        and manifest["full_occurrence_count"] == len(inventory["occurrences"])
        and manifest["covered_decisions"] == len(covered)
        and manifest["covered_occurrences"] == covered_occurrences
        and manifest["uncovered_decisions"] == len(inventory["decisions"]) - len(covered)
        and manifest["uncovered_occurrences"] == len(inventory["occurrences"]) - covered_occurrences,
        "translation H2 carry-forward counts do not reconcile",
    )
    return manifest


def write_manifest(manifest: dict[str, Any], *, root: Path = ROOT) -> Path:
    path = root / MANIFEST_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.tmp")
    temporary.write_bytes(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True).encode("utf-8") + b"\n")
    os.replace(temporary, path)
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="validate the public exact-content carry-forward manifest")
    check.add_argument("--evidence-root", type=Path, help="also reproduce the manifest from protected evidence")
    build = commands.add_parser("build", help="reproduce the manifest from protected evidence")
    build.add_argument("--evidence-root", required=True, type=Path)
    build.add_argument("--write-public", action="store_true")
    args = parser.parse_args(argv)
    try:
        completion_path = ROOT / "data/review/translation_h2_completion.json"
        if completion_path.is_file():
            from scripts import apply_translation_h2_receipt
            from scripts import build_translation_h2_packet as packet_builder

            completion = packet_builder._strict_json(completion_path)
            coverage = packet_builder._strict_json(ROOT / "i18n/coverage.json", maximum=8 * 1024 * 1024)
            if completion.get("graph_sha256") == coverage.get("graph_sha256"):
                _require(args.command == "check", "exact H2 is already complete; carry-forward rebuild is disabled")
                completion = apply_translation_h2_receipt.check(root=ROOT)
                print(
                    "[translation-h2-carryforward] PASS status=PASS_H2_ALREADY_COMPLETE "
                    f"covered={completion['carryforward_covered_decisions']} "
                    f"total={completion['total_approved_decisions']}"
                )
                return 0
            _require(
                isinstance(coverage.get("review_pending"), int) and coverage["review_pending"] > 0,
                "completed H2 graph changed without a reviewable successor delta",
            )
        else:
            from scripts import build_translation_h2_packet as packet_builder

        inventory = packet_builder.load_full_pending_inventory()
        if args.command == "build":
            manifest = build_manifest(inventory, args.evidence_root)
            if args.write_public:
                write_manifest(manifest)
        else:
            manifest = validate_public_manifest(inventory)
            if args.evidence_root:
                rebuilt = build_manifest(inventory, args.evidence_root)
                _require(rebuilt == manifest, "protected H2 evidence differs from the public carry-forward manifest")
        print(
            "[translation-h2-carryforward] PASS "
            f"covered={manifest['covered_decisions']}/{manifest['full_decision_count']} "
            f"remaining={manifest['uncovered_decisions']}"
        )
        return 0
    except (OSError, TranslationH2CarryforwardError) as exc:
        print(f"[translation-h2-carryforward] FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
