#!/usr/bin/env python3
"""Apply an exact, correction-free H2 receipt to Armenian overlay metadata."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import build_translation_h2_packet as packet_builder  # noqa: E402
from scripts import translation_h2_carryforward  # noqa: E402
from scripts.exact_translation_graph import (  # noqa: E402
    APPROVED_REVIEW_STATES,
    PROVENANCE_PREFIX,
    REVIEW_STATE_PREFIX,
    load_unique_entries,
    refresh_overlay_inventory,
    sha256_file,
    validate,
    validate_translation,
    write_overlay,
)

COMPLETION_PATH = Path("data/review/translation_h2_completion.json")
HISTORY_ROOT = Path("data/review/translation_h2_history")
CHROME_MENU_DELTA_PATH = Path("data/review/chrome_menu_repair_delta.json")
LINGUISTIC_DELTA_PATH = Path("data/review/armenian_linguistic_repair_delta.json")
OWNER_REVIEW_STATE = "owner_reviewed_reference"
SHA256_RE = re.compile(r"[0-9a-f]{64}")
MECHANICAL_ONLY_SCOPE = "owner_authorized_mechanical_placeholder_repair_only"
MECHANICAL_AND_CHROME_SCOPE = (
    "owner_authorized_mechanical_placeholder_and_chrome_menu_repairs"
)
MECHANICAL_CHROME_LINGUISTIC_SCOPE = (
    "owner_authorized_mechanical_placeholder_chrome_menu_and_linguistic_repairs"
)


class TranslationH2ApplicationError(ValueError):
    """Raised when H2 approval cannot be applied without ambiguity."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise TranslationH2ApplicationError(message)


def _strict_json(path: Path, *, maximum: int = 8 * 1024 * 1024) -> dict[str, Any]:
    _require(path.is_file() and not path.is_symlink(), f"evidence is missing or symbolic: {path}")
    payload = path.read_bytes()
    _require(0 < len(payload) <= maximum, f"evidence size is invalid: {path}")

    def no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            _require(key not in result, f"duplicate JSON key in {path}: {key}")
            result[key] = value
        return result

    try:
        value = json.loads(payload, object_pairs_hook=no_duplicates)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise TranslationH2ApplicationError(f"invalid JSON evidence: {path}") from exc
    _require(isinstance(value, dict), f"JSON evidence must be an object: {path}")
    return value


def _metadata(entry, prefix: str, *, module: str) -> str:
    values = [comment.removeprefix(prefix) for comment in entry.extracted_comments if comment.startswith(prefix)]
    _require(len(values) == 1 and bool(values[0]), f"{module}: entry metadata is missing or duplicated")
    return values[0]


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _sha256_json(value: Any) -> str:
    return _sha256_bytes(packet_builder.canonical_bytes(value))


def _validate_chrome_menu_delta(
    completion: dict[str, Any],
    chrome_delta: dict[str, Any],
    *,
    manifest_sha256: str,
) -> None:
    repairs = chrome_delta.get("repairs")
    repair_count = chrome_delta.get("repair_count")
    binding_graph_sha256 = completion.get(
        "chrome_menu_delta_graph_sha256",
        completion.get("graph_sha256"),
    )
    _require(
        chrome_delta.get("schema_version") == 1
        and chrome_delta.get("gate") == "TRANSLATION_CHROME_MENU_DELTA"
        and chrome_delta.get("status") == "PASS_CHROME_MENU_DELTA"
        and chrome_delta.get("release_effect") == "PASS"
        and chrome_delta.get("graph_sha256") == binding_graph_sha256
        and isinstance(repair_count, int)
        and not isinstance(repair_count, bool)
        and repair_count > 0
        and isinstance(repairs, list)
        and len(repairs) == repair_count
        and isinstance(chrome_delta.get("repair_set_sha256"), str)
        and SHA256_RE.fullmatch(chrome_delta["repair_set_sha256"])
        and isinstance(chrome_delta.get("owner_authorization_sha256"), str)
        and SHA256_RE.fullmatch(chrome_delta["owner_authorization_sha256"]),
        "public H2 chrome-menu delta state is invalid",
    )
    _require(
        all(
            isinstance(record, dict)
            and all(
                isinstance(record.get(field), str) and bool(record[field])
                for field in ("module", "msgid", "before", "after", "rationale")
            )
            and record["before"] != record["after"]
            and record.get("source_sha256")
            == _sha256_bytes(record["msgid"].encode("utf-8"))
            and record.get("before_target_sha256")
            == _sha256_bytes(record["before"].encode("utf-8"))
            and record.get("after_target_sha256")
            == _sha256_bytes(record["after"].encode("utf-8"))
            for record in repairs
        ),
        "public H2 chrome-menu repair records are invalid",
    )
    identities = [(record["module"], record["msgid"]) for record in repairs]
    _require(
        identities == sorted(set(identities))
        and chrome_delta["repair_set_sha256"]
        == _sha256_json(
            [
                [record["module"], record["msgid"], record["before"], record["after"]]
                for record in repairs
            ]
        ),
        "public H2 chrome-menu repair set differs",
    )
    _require(
        completion.get("chrome_menu_delta_applied") is True
        and completion.get("chrome_menu_delta_count") == repair_count
        and completion.get("chrome_menu_delta_manifest_sha256") == manifest_sha256
        and isinstance(completion.get("chrome_menu_delta_receipt_sha256"), str)
        and SHA256_RE.fullmatch(completion["chrome_menu_delta_receipt_sha256"])
        and completion.get("superseded_completion_sha256")
        == chrome_delta.get("superseded_completion_sha256"),
        "public H2 chrome-menu delta binding differs",
    )


def _validate_chrome_menu_repairs_present(root: Path, repairs: list[dict[str, Any]]) -> None:
    by_module: dict[str, list[dict[str, Any]]] = {}
    for repair in repairs:
        by_module.setdefault(repair["module"], []).append(repair)
    for module, module_repairs in sorted(by_module.items()):
        overlay_path = root / "i18n" / "overlays" / module / "hy.po"
        _require(overlay_path.is_file(), f"{module}: chrome-menu overlay is missing")
        entries = list(load_unique_entries(overlay_path).values())
        for repair in module_repairs:
            matches = [entry for entry in entries if entry.msgid == repair["msgid"]]
            _require(
                matches and all(entry.msgstr == repair["after"] for entry in matches),
                f"{module}: inherited chrome-menu repair differs: {repair['msgid']!r}",
            )


def _validate_linguistic_delta(
    completion: dict[str, Any],
    delta: dict[str, Any],
    *,
    root: Path,
    manifest_sha256: str,
) -> None:
    repairs = delta.get("repairs")
    repair_count = delta.get("repair_count")
    _require(
        delta.get("schema_version") == 1
        and delta.get("gate") == "ARMENIAN_LINGUISTIC_REPAIR"
        and delta.get("status") == "PASS_ARMENIAN_LINGUISTIC_DELTA"
        and delta.get("release_effect") == "PASS"
        and delta.get("graph_sha256_before") == completion.get("graph_sha256")
        and delta.get("graph_sha256_after") == completion.get("graph_sha256")
        and isinstance(repair_count, int)
        and not isinstance(repair_count, bool)
        and repair_count > 0
        and isinstance(repairs, list)
        and len(repairs) == repair_count
        and isinstance(delta.get("repair_set_sha256"), str)
        and SHA256_RE.fullmatch(delta["repair_set_sha256"])
        and isinstance(delta.get("authorization_sha256"), str)
        and SHA256_RE.fullmatch(delta["authorization_sha256"])
        and isinstance(delta.get("linguistic_qa_report_sha256"), str)
        and SHA256_RE.fullmatch(delta["linguistic_qa_report_sha256"]),
        "public Armenian linguistic delta state is invalid",
    )
    _require(
        all(
            isinstance(record, dict)
            and isinstance(record.get("module"), str)
            and bool(record["module"])
            and isinstance(record.get("source"), str)
            and bool(record["source"])
            and isinstance(record.get("before"), str)
            and isinstance(record.get("after"), str)
            and record["before"] != record["after"]
            and record.get("source_sha256")
            == _sha256_bytes(record["source"].encode("utf-8"))
            and record.get("before_sha256")
            == _sha256_bytes(record["before"].encode("utf-8"))
            and record.get("after_sha256")
            == _sha256_bytes(record["after"].encode("utf-8"))
            and isinstance(record.get("rules"), list)
            and bool(record["rules"])
            and all(isinstance(rule, str) and rule for rule in record["rules"])
            for record in repairs
        ),
        "public Armenian linguistic repair records are invalid",
    )
    identities = [
        [record["module"], record["source_sha256"], record["before_sha256"], record["after_sha256"]]
        for record in repairs
    ]
    _require(
        identities == sorted(identities)
        and len({tuple(identity) for identity in identities}) == repair_count
        and delta["repair_set_sha256"] == _sha256_json(identities),
        "public Armenian linguistic repair set differs",
    )
    _require(
        sha256_file(root / "data/governance/armenian_linguistic_quality_v1.json")
        == delta.get("policy_sha256")
        and sha256_file(root / "data/evidence/armenian_linguistic_qa_v1.json")
        == delta.get("linguistic_qa_report_sha256"),
        "Armenian linguistic policy or report binding differs",
    )
    by_module: dict[str, list[dict[str, Any]]] = {}
    for record in repairs:
        by_module.setdefault(record["module"], []).append(record)
    for module, module_repairs in sorted(by_module.items()):
        overlay_path = root / "i18n/overlays" / module / "hy.po"
        _require(overlay_path.is_file(), f"{module}: Armenian linguistic overlay is missing")
        entries = list(load_unique_entries(overlay_path).values())
        for record in module_repairs:
            matches = [
                entry
                for entry in entries
                if _sha256_bytes(entry.msgid.encode("utf-8")) == record["source_sha256"]
            ]
            _require(
                len(matches) == 1
                and matches[0].msgstr == record["after"]
                and _metadata(matches[0], REVIEW_STATE_PREFIX, module=module) == OWNER_REVIEW_STATE,
                f"{module}: approved Armenian linguistic repair differs",
            )
    _require(
        completion.get("linguistic_delta_applied") is True
        and completion.get("linguistic_delta_count") == repair_count
        and completion.get("linguistic_delta_manifest_sha256") == manifest_sha256
        and isinstance(completion.get("linguistic_delta_receipt_sha256"), str)
        and SHA256_RE.fullmatch(completion["linguistic_delta_receipt_sha256"])
        and completion.get("linguistic_delta_superseded_completion_sha256")
        == delta.get("superseded_completion_sha256"),
        "public H2 Armenian linguistic delta binding differs",
    )


def _authorization(
    path: Path,
    *,
    packet: dict[str, Any],
    full_inventory: dict[str, Any],
) -> dict[str, Any]:
    value = _strict_json(path, maximum=256 * 1024)
    expected_fields = {
        "authorization_date",
        "authorization_id",
        "authorized_actions",
        "binding",
        "decision",
        "gate",
        "owner_identity",
        "owner_statement",
        "provenance",
        "schema_version",
    }
    optional_fields = {"source_owner_authorization_sha256"}
    _require(
        frozenset(value) in {frozenset(expected_fields), frozenset(expected_fields | optional_fields)},
        "owner authorization fields drifted",
    )
    binding = value.get("binding")
    _require(isinstance(binding, dict), "owner authorization binding is missing")
    manifest = packet["manifest"]
    carryforward = full_inventory["carryforward"]
    _require(
        value["schema_version"] == 1
        and value["decision"] == "APPROVE_H2_AND_AUTHORIZE_LOCAL_SIGNED_SUCCESSOR_TUPLE"
        and value["gate"] == "TRANSLATION_H2_AND_SUCCESSOR_RELEASE_TUPLE"
        and isinstance(value["owner_identity"], str)
        and bool(value["owner_identity"].strip())
        and isinstance(value["owner_statement"], str)
        and bool(value["owner_statement"].strip())
        and isinstance(value["provenance"], str)
        and bool(value["provenance"].strip()),
        "owner authorization decision is invalid",
    )
    _require(
        binding.get("graph_sha256") == manifest["graph_sha256"]
        and binding.get("packet_set_sha256") == manifest["packet_set_sha256"]
        and binding.get("remaining_decisions") == manifest["decision_count"]
        and binding.get("remaining_occurrences") == manifest["occurrence_count"]
        and binding.get("carryforward_covered_decisions") == carryforward["covered_decisions"]
        and binding.get("carryforward_covered_occurrences") == carryforward["covered_occurrences"]
        and binding.get("total_exact_decisions") == len(full_inventory["decisions"])
        and binding.get("exact_graph_review_pending_occurrences") == len(full_inventory["occurrences"]),
        "owner authorization is not bound to the exact H2 packet",
    )
    if "source_owner_authorization_sha256" in value:
        _require(
            isinstance(value["source_owner_authorization_sha256"], str)
            and SHA256_RE.fullmatch(value["source_owner_authorization_sha256"]),
            "source owner authorization hash is invalid",
        )
    return value


def _validated_inputs(
    *,
    root: Path,
    reviewed_workbook: Path,
    signoff: Path,
    receipt: Path,
    authorization: Path,
) -> dict[str, Any]:
    packet = packet_builder.build_packet(root)
    packet_builder.check_public_files(root, packet=packet)
    expected_receipt = packet_builder.validate_reviewed(reviewed_workbook, signoff, root=root)
    actual_receipt = _strict_json(receipt, maximum=256 * 1024)
    _require(actual_receipt == expected_receipt, "H2 receipt differs from the standard validator result")
    _require(
        receipt.read_bytes() == packet_builder.canonical_bytes(actual_receipt),
        "H2 receipt is not canonical JSON",
    )
    _require(
        actual_receipt.get("status") == "PASS_H2_REVIEW"
        and actual_receipt.get("correction_count") == 0
        and actual_receipt.get("outcomes") == {"APPROVE": packet["manifest"]["decision_count"]},
        "only a correction-free exact H2 approval may be applied",
    )
    full = packet_builder.load_full_pending_inventory(root)
    carryforward = translation_h2_carryforward.validate_public_manifest(full, root=root)
    full["carryforward"] = carryforward
    owner_authorization = _authorization(
        authorization,
        packet=packet,
        full_inventory=full,
    )
    current_ids = {item["decision_id"] for item in packet["inventory"]["decisions"]}
    carried_ids = set(carryforward["covered_decision_ids"])
    all_ids = {item["decision_id"] for item in full["decisions"]}
    _require(current_ids.isdisjoint(carried_ids), "current and carried H2 decision sets overlap")
    _require(current_ids | carried_ids == all_ids, "signed H2 evidence does not cover the exact pending graph")
    return {
        "authorization": owner_authorization,
        "authorization_sha256": sha256_file(authorization),
        "source_owner_authorization_sha256": owner_authorization.get(
            "source_owner_authorization_sha256",
            sha256_file(authorization),
        ),
        "carryforward": carryforward,
        "full": full,
        "packet": packet,
        "receipt": actual_receipt,
        "receipt_sha256": sha256_file(receipt),
    }


def _stage_overlays(root: Path, validated: dict[str, Any], staging: Path) -> dict[str, Any]:
    full = validated["full"]
    occurrence_to_decision = {
        item["occurrence_id"]: item["decision_id"]
        for item in full["occurrences"]
    }
    approved_ids = {item["decision_id"] for item in full["decisions"]}
    modules = full["coverage"]["modules"]
    staged: dict[str, dict[str, Any]] = {}
    changed_occurrences = 0
    for module in sorted(modules):
        pot_path = root / "i18n/exact_pot" / f"{module}.pot"
        overlay_path = root / "i18n/overlays" / module / "hy.po"
        source_entries = load_unique_entries(pot_path)
        target_entries = load_unique_entries(overlay_path)
        _require(set(source_entries) == set(target_entries), f"{module}: source and target identities drifted")
        translations = {}
        module_changes = 0
        before_values = {}
        for identity, source in source_entries.items():
            target = target_entries[identity]
            provenance = _metadata(target, PROVENANCE_PREFIX, module=module)
            review_state = _metadata(target, REVIEW_STATE_PREFIX, module=module)
            before_values[identity] = packet_builder._translation_value(target)
            if review_state not in APPROVED_REVIEW_STATES:
                occurrence_id = _sha256_json(
                    {
                        "module": module,
                        "identity": packet_builder._identity_value(source),
                        "target": packet_builder._translation_value(target),
                    }
                )
                decision_id = occurrence_to_decision.get(occurrence_id)
                _require(decision_id in approved_ids, f"{module}: pending occurrence lacks exact signed approval")
                review_state = OWNER_REVIEW_STATE
                module_changes += 1
            translations[identity] = (target, provenance, review_state)
        staged_path = staging / module / "hy.po"
        write_overlay(
            staged_path,
            module,
            source_entries.values(),
            translations,
            sha256_file(pot_path),
        )
        staged_entries = load_unique_entries(staged_path)
        _require(set(staged_entries) == set(source_entries), f"{module}: staged identity set drifted")
        for identity, source in source_entries.items():
            candidate = staged_entries[identity]
            _require(
                packet_builder._translation_value(candidate) == before_values[identity],
                f"{module}: H2 application attempted to change translation content",
            )
            _require(not validate_translation(source, candidate), f"{module}: staged translation is invalid")
            _require(
                _metadata(candidate, REVIEW_STATE_PREFIX, module=module) in APPROVED_REVIEW_STATES,
                f"{module}: staged review state remains pending",
            )
        if module_changes:
            staged[module] = {
                "path": overlay_path,
                "payload": staged_path.read_bytes(),
                "before_sha256": sha256_file(overlay_path),
                "after_sha256": sha256_file(staged_path),
                "changed_occurrences": module_changes,
            }
            changed_occurrences += module_changes
    _require(
        changed_occurrences == len(full["occurrences"]),
        "staged H2 review-state changes do not reconcile to the exact pending occurrences",
    )
    return {"modules": staged, "changed_occurrences": changed_occurrences}


def _atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    temporary.write_bytes(payload)
    os.replace(temporary, path)


def _load_successor_predecessor(root: Path, *, current_graph_sha256: str) -> dict[str, Any]:
    completion_path = root / COMPLETION_PATH
    completion = _strict_json(completion_path, maximum=256 * 1024)
    predecessor_graph = completion.get("graph_sha256")
    _require(
        completion.get("schema_version") in {1, 2, 3}
        and completion.get("status") == "PASS_H2_COMPLETE"
        and completion.get("release_effect") == "PASS"
        and completion.get("catalog_review_state_applied") is True
        and completion.get("production_translation_approved") is True
        and isinstance(predecessor_graph, str)
        and SHA256_RE.fullmatch(predecessor_graph)
        and predecessor_graph != current_graph_sha256,
        "successor H2 predecessor is invalid or matches the current graph",
    )
    history_dir = HISTORY_ROOT / predecessor_graph
    historical_completion = history_dir / "translation_h2_completion.json"
    historical_carryforward = history_dir / "translation_h2_carryforward_manifest.json"
    completion_archive_path = root / historical_completion
    carryforward_archive_path = root / historical_carryforward
    _require(
        completion_archive_path.is_file()
        and not completion_archive_path.is_symlink()
        and completion_archive_path.read_bytes() == completion_path.read_bytes(),
        "successor H2 predecessor completion is not archived byte-for-byte",
    )
    _require(
        carryforward_archive_path.is_file()
        and not carryforward_archive_path.is_symlink()
        and sha256_file(carryforward_archive_path) == completion.get("carryforward_manifest_sha256"),
        "successor H2 predecessor carry-forward archive is missing or differs",
    )
    _require(
        isinstance(completion.get("total_approved_decisions"), int)
        and completion["total_approved_decisions"] > 0
        and isinstance(completion.get("total_approved_occurrences"), int)
        and completion["total_approved_occurrences"] >= completion["total_approved_decisions"],
        "successor H2 predecessor approval counts are invalid",
    )
    return {
        "completion": completion,
        "completion_path": historical_completion.as_posix(),
        "completion_sha256": sha256_file(completion_archive_path),
        "carryforward_path": historical_carryforward.as_posix(),
        "carryforward_sha256": sha256_file(carryforward_archive_path),
        "graph_sha256": predecessor_graph,
        "review_cycle": completion.get("review_cycle", 1),
    }


def apply(
    *,
    root: Path,
    reviewed_workbook: Path,
    signoff: Path,
    receipt: Path,
    authorization: Path,
    application_receipt: Path,
    successor: bool = False,
) -> dict[str, Any]:
    root = root.resolve()
    completion_path = root / COMPLETION_PATH
    _require(
        successor is completion_path.exists(),
        "use apply-successor for a changed graph with an existing H2 completion",
    )
    _require(not application_receipt.exists(), "H2 application receipt already exists; use check")
    validated = _validated_inputs(
        root=root,
        reviewed_workbook=reviewed_workbook,
        signoff=signoff,
        receipt=receipt,
        authorization=authorization,
    )
    predecessor = (
        _load_successor_predecessor(
            root,
            current_graph_sha256=validated["packet"]["manifest"]["graph_sha256"],
        )
        if successor
        else None
    )
    with tempfile.TemporaryDirectory(prefix="a1-h2-apply-") as temporary:
        staged = _stage_overlays(root, validated, Path(temporary))
        originals = {
            module: record["path"].read_bytes()
            for module, record in staged["modules"].items()
        }
        try:
            for record in staged["modules"].values():
                _atomic_write(record["path"], record["payload"])
            status = validate(root)
            _require(not status["issues"], "applied exact translation graph has structural issues")
            _require(
                status["review_pending"] == 0 and status["production_ready"] is True,
                "applied exact translation graph is not production-ready",
            )
            coverage = refresh_overlay_inventory(root, status)
        except Exception:
            for module, payload in originals.items():
                _atomic_write(staged["modules"][module]["path"], payload)
            raise

    packet = validated["packet"]
    carryforward = validated["carryforward"]
    cycle_total_decisions = len(validated["full"]["decisions"])
    cycle_total_occurrences = len(validated["full"]["occurrences"])
    application = {
        "schema_version": 2 if predecessor else 1,
        "gate": "TRANSLATION_H2",
        "status": "PASS_H2_APPLIED_TO_EXACT_GRAPH",
        "release_effect": "PASS",
        "graph_sha256": packet["manifest"]["graph_sha256"],
        "packet_set_sha256": packet["manifest"]["packet_set_sha256"],
        "authorization_sha256": validated["authorization_sha256"],
        "source_owner_authorization_sha256": validated["source_owner_authorization_sha256"],
        "review_receipt_sha256": validated["receipt_sha256"],
        "reviewed_workbook_sha256": validated["receipt"]["reviewed_workbook_sha256"],
        "carryforward_manifest_sha256": packet["manifest"]["carryforward_manifest_sha256"],
        "carryforward_covered_decisions": carryforward["covered_decisions"],
        "carryforward_covered_occurrences": carryforward["covered_occurrences"],
        "newly_approved_decisions": packet["manifest"]["decision_count"],
        "newly_approved_occurrences": packet["manifest"]["occurrence_count"],
        "cycle_total_approved_decisions": cycle_total_decisions,
        "cycle_total_approved_occurrences": cycle_total_occurrences,
        "total_approved_decisions": cycle_total_decisions,
        "total_approved_occurrences": cycle_total_occurrences,
        "changed_module_count": len(staged["modules"]),
        "changed_occurrence_count": staged["changed_occurrences"],
        "post_apply_review_pending": coverage["review_pending"],
        "post_apply_production_ready": coverage["production_ready"],
        "coverage_sha256": sha256_file(root / "i18n/coverage.json"),
        "overlay_set_sha256": _sha256_json(
            {
                module: {
                    "before": record["before_sha256"],
                    "after": record["after_sha256"],
                    "changed_occurrences": record["changed_occurrences"],
                }
                for module, record in sorted(staged["modules"].items())
            }
        ),
        "translation_content_changed": False,
        "provenance": validated["authorization"]["provenance"],
    }
    if predecessor:
        application.update(
            {
                "predecessor_completion_path": predecessor["completion_path"],
                "predecessor_completion_sha256": predecessor["completion_sha256"],
                "predecessor_graph_sha256": predecessor["graph_sha256"],
                "review_cycle": predecessor["review_cycle"] + 1,
            }
        )
    application_path = packet_builder._write_owner_file(
        application_receipt,
        packet_builder.canonical_bytes(application),
    )
    completion = {
        "schema_version": 3 if predecessor else 1,
        "gate": "TRANSLATION_H2",
        "status": "PASS_H2_COMPLETE",
        "release_effect": "PASS",
        "human_review_required": False,
        "automated_qa_is_h2_approval": False,
        "graph_sha256": application["graph_sha256"],
        "packet_set_sha256": application["packet_set_sha256"],
        "application_receipt_sha256": sha256_file(application_path),
        "authorization_sha256": application["authorization_sha256"],
        "source_owner_authorization_sha256": application["source_owner_authorization_sha256"],
        "review_receipt_sha256": application["review_receipt_sha256"],
        "reviewed_workbook_sha256": application["reviewed_workbook_sha256"],
        "carryforward_manifest_sha256": application["carryforward_manifest_sha256"],
        "carryforward_covered_decisions": application["carryforward_covered_decisions"],
        "carryforward_covered_occurrences": application["carryforward_covered_occurrences"],
        "newly_approved_decisions": application["newly_approved_decisions"],
        "newly_approved_occurrences": application["newly_approved_occurrences"],
        "cycle_total_approved_decisions": application["cycle_total_approved_decisions"],
        "cycle_total_approved_occurrences": application["cycle_total_approved_occurrences"],
        "total_approved_decisions": (
            predecessor["completion"]["total_approved_decisions"] + application["newly_approved_decisions"]
            if predecessor
            else application["cycle_total_approved_decisions"]
        ),
        "total_approved_occurrences": (
            predecessor["completion"]["total_approved_occurrences"] + application["cycle_total_approved_occurrences"]
            if predecessor
            else application["cycle_total_approved_occurrences"]
        ),
        "exact_graph_review_pending_occurrences": 0,
        "catalog_review_state_applied": True,
        "production_translation_approved": True,
        "translation_content_changed": bool(
            predecessor and predecessor["completion"].get("translation_content_changed")
        ),
        "provenance": application["provenance"],
    }
    if predecessor:
        completion.update(
            {
                "review_cycle": application["review_cycle"],
                "predecessor_completion_path": predecessor["completion_path"],
                "predecessor_completion_sha256": predecessor["completion_sha256"],
                "predecessor_carryforward_manifest_path": predecessor["carryforward_path"],
                "predecessor_carryforward_manifest_sha256": predecessor["carryforward_sha256"],
                "predecessor_graph_sha256": predecessor["graph_sha256"],
            }
        )
        for field in (
            "mechanical_content_delta_applied",
            "mechanical_delta_count",
            "mechanical_delta_manifest_sha256",
            "mechanical_delta_receipt_sha256",
            "translation_content_change_scope",
        ):
            if field in predecessor["completion"]:
                completion[field] = predecessor["completion"][field]
        for field in (
            "chrome_menu_delta_applied",
            "chrome_menu_delta_count",
            "chrome_menu_delta_manifest_sha256",
            "chrome_menu_delta_receipt_sha256",
            "superseded_completion_sha256",
        ):
            if field in predecessor["completion"]:
                completion[field] = predecessor["completion"][field]
        if predecessor["completion"].get("chrome_menu_delta_applied") is True:
            completion["chrome_menu_delta_graph_sha256"] = predecessor["completion"].get(
                "chrome_menu_delta_graph_sha256",
                predecessor["completion"]["graph_sha256"],
            )
        for field in (
            "linguistic_delta_applied",
            "linguistic_delta_count",
            "linguistic_delta_manifest_sha256",
            "linguistic_delta_receipt_sha256",
            "linguistic_delta_superseded_completion_sha256",
        ):
            if field in predecessor["completion"]:
                completion[field] = predecessor["completion"][field]
        if predecessor["completion"].get("linguistic_delta_applied") is True:
            completion["linguistic_delta_graph_sha256"] = predecessor["completion"].get(
                "linguistic_delta_graph_sha256",
                predecessor["completion"]["graph_sha256"],
            )
    _atomic_write(completion_path, json.dumps(completion, ensure_ascii=False, indent=2, sort_keys=True).encode() + b"\n")
    return completion


def check(*, root: Path, application_receipt: Path | None = None) -> dict[str, Any]:
    root = root.resolve()
    completion_path = root / COMPLETION_PATH
    completion = _strict_json(completion_path, maximum=256 * 1024)
    status = validate(root)
    schema_version = completion.get("schema_version")
    content_changed = completion.get("translation_content_changed")
    _require(
        schema_version in {1, 2, 3}
        and completion.get("status") == "PASS_H2_COMPLETE"
        and completion.get("release_effect") == "PASS"
        and completion.get("catalog_review_state_applied") is True
        and completion.get("production_translation_approved") is True
        and type(content_changed) is bool
        and (schema_version != 1 or content_changed is False)
        and (schema_version != 2 or content_changed is True),
        "public H2 completion state is invalid",
    )
    if content_changed:
        content_scope = completion.get("translation_content_change_scope")
        _require(
            completion.get("mechanical_content_delta_applied") is True
            and completion.get("mechanical_delta_count") == 20
            and content_scope
            in {
                MECHANICAL_ONLY_SCOPE,
                MECHANICAL_AND_CHROME_SCOPE,
                MECHANICAL_CHROME_LINGUISTIC_SCOPE,
            },
            "public H2 mechanical delta state is invalid",
        )
        delta_path = root / "data/review/translation_h2_mechanical_delta.json"
        _require(
            sha256_file(delta_path) == completion.get("mechanical_delta_manifest_sha256"),
            "public H2 mechanical delta hash differs",
        )
        if content_scope in {MECHANICAL_AND_CHROME_SCOPE, MECHANICAL_CHROME_LINGUISTIC_SCOPE}:
            chrome_delta_path = root / CHROME_MENU_DELTA_PATH
            chrome_delta = _strict_json(chrome_delta_path, maximum=512 * 1024)
            _validate_chrome_menu_delta(
                completion,
                chrome_delta,
                manifest_sha256=sha256_file(chrome_delta_path),
            )
            _validate_chrome_menu_repairs_present(root, chrome_delta["repairs"])
        else:
            _require(
                completion.get("chrome_menu_delta_applied") is not True,
                "public H2 chrome-menu delta scope is missing",
            )
        if content_scope == MECHANICAL_CHROME_LINGUISTIC_SCOPE:
            linguistic_delta_path = root / LINGUISTIC_DELTA_PATH
            linguistic_delta = _strict_json(linguistic_delta_path, maximum=8 * 1024 * 1024)
            _validate_linguistic_delta(
                completion,
                linguistic_delta,
                root=root,
                manifest_sha256=sha256_file(linguistic_delta_path),
            )
        else:
            _require(
                completion.get("linguistic_delta_applied") is not True,
                "public H2 Armenian linguistic delta scope is missing",
            )
    _require(
        completion.get("graph_sha256") == status.get("graph_sha256")
        and status.get("review_pending") == 0
        and status.get("production_ready") is True
        and completion.get("exact_graph_review_pending_occurrences") == 0,
        "public H2 completion is not bound to the production-ready exact graph",
    )
    for field in (
        "application_receipt_sha256",
        "authorization_sha256",
        "review_receipt_sha256",
        "reviewed_workbook_sha256",
        "carryforward_manifest_sha256",
    ):
        _require(isinstance(completion.get(field), str) and SHA256_RE.fullmatch(completion[field]), f"invalid {field}")
    carryforward_path = root / translation_h2_carryforward.MANIFEST_PATH
    _require(
        sha256_file(carryforward_path) == completion["carryforward_manifest_sha256"],
        "public H2 carry-forward manifest hash differs from the completed evidence",
    )
    count_fields = (
        "carryforward_covered_decisions",
        "carryforward_covered_occurrences",
        "newly_approved_decisions",
        "newly_approved_occurrences",
        "total_approved_decisions",
        "total_approved_occurrences",
    )
    _require(
        all(isinstance(completion.get(field), int) and completion[field] >= 0 for field in count_fields),
        "H2 completion approval counts are invalid",
    )
    cycle_decisions = completion["carryforward_covered_decisions"] + completion["newly_approved_decisions"]
    cycle_occurrences = completion["carryforward_covered_occurrences"] + completion["newly_approved_occurrences"]
    if schema_version == 3:
        predecessor_graph = completion.get("predecessor_graph_sha256")
        _require(
            isinstance(predecessor_graph, str) and SHA256_RE.fullmatch(predecessor_graph),
            "H2 successor predecessor graph is invalid",
        )
        expected_history = HISTORY_ROOT / predecessor_graph
        expected_completion_path = (expected_history / "translation_h2_completion.json").as_posix()
        expected_carryforward_path = (expected_history / "translation_h2_carryforward_manifest.json").as_posix()
        _require(
            completion.get("predecessor_completion_path") == expected_completion_path
            and completion.get("predecessor_carryforward_manifest_path") == expected_carryforward_path,
            "H2 successor predecessor paths are invalid",
        )
        predecessor_path = root / expected_completion_path
        predecessor_carryforward_path = root / expected_carryforward_path
        predecessor = _strict_json(predecessor_path, maximum=256 * 1024)
        _require(
            sha256_file(predecessor_path) == completion.get("predecessor_completion_sha256")
            and predecessor.get("graph_sha256") == predecessor_graph
            and predecessor.get("status") == "PASS_H2_COMPLETE"
            and predecessor.get("release_effect") == "PASS"
            and sha256_file(predecessor_carryforward_path)
            == completion.get("predecessor_carryforward_manifest_sha256")
            == predecessor.get("carryforward_manifest_sha256"),
            "H2 successor predecessor evidence differs",
        )
        _require(
            completion.get("review_cycle") == predecessor.get("review_cycle", 1) + 1
            and completion.get("cycle_total_approved_decisions") == cycle_decisions
            and completion.get("cycle_total_approved_occurrences") == cycle_occurrences
            and completion.get("total_approved_decisions")
            == predecessor.get("total_approved_decisions") + completion.get("newly_approved_decisions")
            and completion.get("total_approved_occurrences")
            == predecessor.get("total_approved_occurrences") + cycle_occurrences,
            "H2 successor cumulative counts do not reconcile",
        )
    else:
        _require(
            completion.get("total_approved_occurrences") == cycle_occurrences,
            "H2 completion occurrence counts do not reconcile",
        )
        _require(
            completion.get("total_approved_decisions") == cycle_decisions,
            "H2 completion decision counts do not reconcile",
        )
    if application_receipt is not None:
        application = _strict_json(application_receipt, maximum=256 * 1024)
        _require(
            sha256_file(application_receipt) == completion["application_receipt_sha256"],
            "private H2 application receipt hash differs from the public completion",
        )
        _require(
            application.get("status") == "PASS_H2_APPLIED_TO_EXACT_GRAPH"
            and application.get("graph_sha256") == completion["graph_sha256"]
            and application.get("post_apply_review_pending") == 0
            and application.get("post_apply_production_ready") is True
            and application.get("translation_content_changed") is False,
            "private H2 application receipt is invalid",
        )
    return completion


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("apply", "apply-successor"):
        apply_parser = commands.add_parser(command)
        apply_parser.add_argument("--reviewed-workbook", type=Path, required=True)
        apply_parser.add_argument("--signoff", type=Path, required=True)
        apply_parser.add_argument("--receipt", type=Path, required=True)
        apply_parser.add_argument("--authorization", type=Path, required=True)
        apply_parser.add_argument("--application-receipt", type=Path, required=True)
    check_parser = commands.add_parser("check")
    check_parser.add_argument("--application-receipt", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command in {"apply", "apply-successor"}:
            result = apply(
                root=args.root,
                reviewed_workbook=args.reviewed_workbook,
                signoff=args.signoff,
                receipt=args.receipt,
                authorization=args.authorization,
                application_receipt=args.application_receipt,
                successor=args.command == "apply-successor",
            )
        else:
            result = check(root=args.root, application_receipt=args.application_receipt)
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    except (OSError, TranslationH2ApplicationError, packet_builder.TranslationH2PacketError) as exc:
        print(f"[translation-h2-apply] FAIL: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
