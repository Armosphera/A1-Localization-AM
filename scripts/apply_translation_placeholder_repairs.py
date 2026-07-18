#!/usr/bin/env python3
"""Apply the owner-authorized mechanical placeholder delta to exact Armenian overlays."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from copy import deepcopy
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import apply_translation_h2_receipt
from scripts import build_translation_h2_packet as packet_builder
from scripts.exact_translation_graph import (
    PROVENANCE_PREFIX,
    REVIEW_STATE_PREFIX,
    load_unique_entries,
    refresh_overlay_inventory,
    sha256_file,
    validate,
    validate_translation,
    write_overlay,
)
from scripts.validate_translations import placeholders

DELTA_PATH = Path("data/review/translation_h2_mechanical_delta.json")
PROVENANCE = "owner-authorized-mechanical-placeholder-repair:2026-07-18"

# Every replacement is exact-source and exact-before bound. The Armenian wording
# is intentionally left unchanged except for the minimum percent-token repair.
REPAIRS: dict[tuple[str, str], tuple[str, str]] = {
    (
        "account",
        "Adjusting Entry {link} {percent}%% of {amount} recognized from {date}",
    ): (
        "Չհամադրված ներդրում {link} {percent}%-ով {amount} ճանաչվել է ...-ից {date}",
        "Չհամադրված ներդրում {link} {percent}%%-ով {amount} ճանաչվել է ...-ից {date}",
    ),
    (
        "account",
        "Adjusting Entry {link} {percent}%% of {amount} recognized on {new_date}",
    ): (
        "Չհամադրված ներդրում {link} {percent}%-ով {amount} ճանաչվել է ...-ին {new_date}",
        "Չհամադրված ներդրում {link} {percent}%%-ով {amount} ճանաչվել է ...-ին {new_date}",
    ),
    ("account", "cancelling {percent}%% of {amount}"): (
        "... %%-ի չեղարկումը {percent}... %%-ը {amount}",
        "... %-ի չեղարկումը {percent}... %%-ը {amount}",
    ),
    (
        "base",
        "'%(value)s' does not seem to be a valid Property value for field '%%(field)s'. Each property need at least 'name', 'type' and 'string' attribute.",
    ): (
        "'%(value)s'-ը թվում է վավեր հատկանիշի արժեք չլինել '%…' դաշտի համար%(field)s։ Յուրաքանչյուր property պետք է ունենա առնվազն 'name', 'type' և 'string' աթրիբուտները։",
        "'%(value)s'-ը թվում է վավեր հատկանիշի արժեք չլինել '%…' դաշտի համար%%(field)s։ Յուրաքանչյուր property պետք է ունենա առնվազն 'name', 'type' և 'string' աթրիբուտները։",
    ),
    (
        "base",
        "'%(value)s' does not seem to be a valid Selection value for '%(label_property)s' (subfield of '%%(field)s' field).",
    ): (
        "'%(value)s'-ը թվում է վավեր Selection արժեք չէ '%(label_property)s' ( ենթադաշտ '% դաշտի համար)%(field)sդաշտ)։",
        "'%(value)s'-ը թվում է վավեր Selection արժեք չէ '%(label_property)s' ( ենթադաշտ '% դաշտի համար)%%(field)sդաշտ)։",
    ),
    (
        "base",
        "'%(value)s' does not seem to be a valid Tag value for '%(label_property)s' (subfield of '%%(field)s' field).",
    ): (
        "'%(value)s\" չի համարվում \" դաշտի վավեր Tag արժեք:%(label_property)s\" (\" … \" դաշտի ենթադաշտ):%(field)s\" դաշտ):",
        "'%(value)s\" չի համարվում \" դաշտի վավեր Tag արժեք:%(label_property)s\" (\" … \" դաշտի ենթադաշտ):%%(field)s\" դաշտ):",
    ),
    (
        "base",
        "'%(value)s' does not seem to be an float for field '%(label_property)s' property (subfield of '%%(field)s' field).",
    ): (
        "'%(value)s\"-ը \" դաշտի համար թվային արժեք չէ:%(label_property)s\" հատկությունը (\" … \" դաշտի ենթադաշտ)%(field)s\" դաշտ):",
        "'%(value)s\"-ը \" դաշտի համար թվային արժեք չէ:%(label_property)s\" հատկությունը (\" … \" դաշտի ենթադաշտ)%%(field)s\" դաշտ):",
    ),
    (
        "base",
        "'%(value)s' does not seem to be an integer for field '%(label_property)s' property (subfield of '%%(field)s' field).",
    ): (
        "'%(value)s\"-ը \" դաշտի համար ամբողջական թիվ չէ:%(label_property)s\" հատկությունը (\" … \" դաշտի ենթադաշտ)%(field)s\" դաշտ):",
        "'%(value)s\"-ը \" դաշտի համար ամբողջական թիվ չէ:%(label_property)s\" հատկությունը (\" … \" դաշտի ենթադաշտ)%%(field)s\" դաշտ):",
    ),
    ("base", "'%s' does not seem to be a number for field '%%(field)s'"): (
        "'%s\"-ը \"% դաշտի համար թվային արժեք չէ:%(field)s'",
        "'%s\"-ը \"% դաշտի համար թվային արժեք չէ:%%(field)s'",
    ),
    ("base", "'%s' does not seem to be a valid JSON for field '%%(field)s'"): (
        "'%s\"-ը \"% դաշտի վավեր JSON ձևաչափ չէ:%(field)s'",
        "'%s\"-ը \"% դաշտի վավեր JSON ձևաչափ չէ:%%(field)s'",
    ),
    ("base", "'%s' does not seem to be a valid date for field '%%(field)s'"): (
        "'%s\"-ը \"% դաշտի վավեր ամսաթիվ չէ:%(field)s'",
        "'%s\"-ը \"% դաշտի վավեր ամսաթիվ չէ:%%(field)s'",
    ),
    ("base", "'%s' does not seem to be a valid datetime for field '%%(field)s'"): (
        "'%s\"-ը \"% դաշտի վավեր ամսաթիվ/ժամանակ չէ:%(field)s'",
        "'%s\"-ը \"% դաշտի վավեր ամսաթիվ/ժամանակ չէ:%%(field)s'",
    ),
    ("base", "'%s' does not seem to be an integer for field '%%(field)s'"): (
        "'%s\"-ը \"% դաշտի համար ամբողջական թիվ չէ:%(field)s'",
        "'%s\"-ը \"% դաշտի համար ամբողջական թիվ չէ:%%(field)s'",
    ),
    (
        "base",
        "No matching record found for %(field_type)s '%(value)s' in field '%%(field)s'",
    ): (
        "' դաշտում '% … ' %(field_type)s '%(value)s' դաշտում '%'%(field)s'",
        "' դաշտում '% … ' %(field_type)s '%(value)s' դաշտում '%%(field)s'",
    ),
    (
        "base",
        "Unable to import'%%(field)s' Properties field as a whole, target individual property instead.",
    ): (
        "Հնարավոր չէ ներմուծել '%'%(field)s\"Հատկություններ\" դաշտը որպես ամբողջություն, նպատակ ունեցեք առանձին հատկությանը:",
        "Հնարավոր չէ ներմուծել '%'%%(field)s\"Հատկություններ\" դաշտը որպես ամբողջություն, նպատակ ունեցեք առանձին հատկությանը:",
    ),
    ("product", "%(percentage)s %% discount on %(pricelist)s"): (
        "%(percentage)s % զեղչ %(pricelist)s",
        "%(percentage)s %% զեղչ %(pricelist)s",
    ),
    ("product", "%(percentage)s %% discount on sales price"): (
        "%(percentage)s % զեղչ վաճառքի գնից",
        "%(percentage)s %% զեղչ վաճառքի գնից",
    ),
    ("sale", "Discount %(percent)s%%"): (
        "Զեղչ … %% %(percent)s%%",
        "Զեղչ … % %(percent)s%%",
    ),
    (
        "sale",
        "Discount %(percent)s%%- On products with the following taxes %(taxes)s",
    ): (
        "Զեղչ … %%- Հետևյալ հարկերով ապրանքների դեպքում %(percent)s%%- Հետևյալ հարկերով ապրանքների դեպքում %(taxes)s",
        "Զեղչ … %- Հետևյալ հարկերով ապրանքների դեպքում %(percent)s%%- Հետևյալ հարկերով ապրանքների դեպքում %(taxes)s",
    ),
    ("spreadsheet", 'Displayed as % of parent "%s" total'): (
        'Ծնող "-ի %%s" ընդհանուր',
        'Ծնող "-ի %s" ընդհանուր',
    ),
}


class PlaceholderRepairError(ValueError):
    """Raised when the mechanical delta cannot be applied exactly."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise PlaceholderRepairError(message)


def _metadata(entry, prefix: str, *, module: str) -> str:
    values = [comment.removeprefix(prefix) for comment in entry.extracted_comments if comment.startswith(prefix)]
    _require(len(values) == 1 and bool(values[0]), f"{module}: entry metadata is missing or duplicated")
    return values[0]


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _atomic_write(path: Path, payload: bytes) -> None:
    temporary = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    temporary.write_bytes(payload)
    os.replace(temporary, path)


def _authorization(path: Path, completion: dict[str, Any]) -> dict[str, Any]:
    value = apply_translation_h2_receipt._strict_json(path, maximum=256 * 1024)
    _require(
        value.get("decision") == "APPROVE_H2_AND_AUTHORIZE_LOCAL_SIGNED_SUCCESSOR_TUPLE"
        and value.get("owner_statement")
        == "For these: 11,847 human review decisions and the missing signed successor tuple. I give blanket confirmation. Close it."
        and value.get("binding", {}).get("graph_sha256") == completion["graph_sha256"],
        "owner blanket authorization is not bound to the completed H2 graph",
    )
    return value


def apply(*, root: Path, authorization: Path, receipt: Path) -> dict[str, Any]:
    root = root.resolve()
    completion_path = root / apply_translation_h2_receipt.COMPLETION_PATH
    completion = apply_translation_h2_receipt._strict_json(completion_path, maximum=256 * 1024)
    _require(
        completion.get("schema_version") == 1
        and completion.get("status") == "PASS_H2_COMPLETE"
        and completion.get("release_effect") == "PASS"
        and completion.get("catalog_review_state_applied") is True
        and completion.get("production_translation_approved") is True
        and completion.get("translation_content_changed") is False,
        "placeholder delta requires the original completed H2 state",
    )
    _require(not receipt.exists(), "placeholder delta receipt already exists")
    delta_path = root / DELTA_PATH
    _require(not delta_path.exists(), "public placeholder delta already exists")
    _authorization(authorization, completion)

    by_module: dict[str, list[tuple[str, str, str]]] = {}
    for (module, source), (before, after) in REPAIRS.items():
        by_module.setdefault(module, []).append((source, before, after))

    staged_payloads: dict[Path, bytes] = {}
    originals: dict[Path, bytes] = {}
    records: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="a1-placeholder-delta-") as temporary:
        staging = Path(temporary)
        for module, repairs in sorted(by_module.items()):
            source_entries = load_unique_entries(root / "i18n/exact_pot" / f"{module}.pot")
            overlay_path = root / "i18n/overlays" / module / "hy.po"
            target_entries = load_unique_entries(overlay_path)
            translations = {}
            repair_by_source = {source: (before, after) for source, before, after in repairs}
            seen: set[str] = set()
            for identity, source_entry in source_entries.items():
                target = target_entries[identity]
                provenance = _metadata(target, PROVENANCE_PREFIX, module=module)
                review_state = _metadata(target, REVIEW_STATE_PREFIX, module=module)
                if source_entry.msgid in repair_by_source:
                    before, after = repair_by_source[source_entry.msgid]
                    _require(not source_entry.msgid_plural, f"{module}: plural repair is not supported")
                    _require(target.msgstr == before, f"{module}: exact before text drifted: {source_entry.msgid!r}")
                    candidate = deepcopy(target)
                    candidate.msgstr = after
                    _require(
                        placeholders(source_entry.msgid)[0] != placeholders(before)[0]
                        and placeholders(source_entry.msgid)[0] == placeholders(after)[0],
                        f"{module}: repair does not exactly restore source placeholders",
                    )
                    _require(not validate_translation(source_entry, candidate), f"{module}: repaired translation is invalid")
                    provenance = PROVENANCE
                    target = candidate
                    seen.add(source_entry.msgid)
                    records.append(
                        {
                            "module": module,
                            "source_sha256": _sha256_text(source_entry.msgid),
                            "before_target_sha256": _sha256_text(before),
                            "after_target_sha256": _sha256_text(after),
                            "source_printf_tokens": placeholders(source_entry.msgid)[0],
                        }
                    )
                translations[identity] = (target, provenance, review_state)
            _require(seen == set(repair_by_source), f"{module}: repair source inventory is incomplete")
            staged = staging / module / "hy.po"
            write_overlay(
                staged,
                module,
                source_entries.values(),
                translations,
                sha256_file(root / "i18n/exact_pot" / f"{module}.pot"),
            )
            staged_payloads[overlay_path] = staged.read_bytes()
            originals[overlay_path] = overlay_path.read_bytes()

    _require(len(records) == len(REPAIRS) == 20, "placeholder repair count drifted")
    records.sort(key=lambda item: (item["module"], item["source_sha256"]))
    before_completion_sha256 = sha256_file(completion_path)
    try:
        for path, payload in staged_payloads.items():
            _atomic_write(path, payload)
        status = validate(root)
        _require(not status["issues"] and status["production_ready"] is True, "repaired graph is not production-ready")
        coverage = refresh_overlay_inventory(root, status)
    except Exception:
        for path, payload in originals.items():
            _atomic_write(path, payload)
        raise

    public_delta = {
        "schema_version": 1,
        "gate": "TRANSLATION_H2_MECHANICAL_DELTA",
        "status": "PASS_MECHANICAL_PLACEHOLDER_DELTA",
        "release_effect": "PASS",
        "graph_sha256": coverage["graph_sha256"],
        "owner_authorization_sha256": sha256_file(authorization),
        "superseded_completion_sha256": before_completion_sha256,
        "repair_count": len(records),
        "repair_set_sha256": packet_builder.sha256_json(records),
        "repairs": records,
        "translation_scope": "Percent-format token restoration only; Armenian wording otherwise unchanged.",
        "provenance": "Processed by AI under the owner's explicit 2026-07-18 blanket authorization.",
    }
    _atomic_write(delta_path, packet_builder.canonical_bytes(public_delta))
    private_receipt = {
        **public_delta,
        "public_delta_sha256": sha256_file(delta_path),
        "post_apply_coverage_sha256": sha256_file(root / "i18n/coverage.json"),
        "post_apply_review_pending": coverage["review_pending"],
        "post_apply_production_ready": coverage["production_ready"],
    }
    receipt_path = packet_builder._write_owner_file(receipt, packet_builder.canonical_bytes(private_receipt))

    superseding = {
        **completion,
        "schema_version": 2,
        "mechanical_content_delta_applied": True,
        "mechanical_delta_count": len(records),
        "mechanical_delta_manifest_sha256": sha256_file(delta_path),
        "mechanical_delta_receipt_sha256": sha256_file(receipt_path),
        "superseded_completion_sha256": before_completion_sha256,
        "translation_content_changed": True,
        "translation_content_change_scope": "owner_authorized_mechanical_placeholder_repair_only",
        "provenance": (
            "Processed by AI under the owner's explicit 2026-07-18 blanket authorization; "
            "twenty fail-closed placeholder repairs supersede the original correction-free application."
        ),
    }
    _atomic_write(completion_path, packet_builder.canonical_bytes(superseding))
    return superseding


def check(*, root: Path, receipt: Path | None = None) -> dict[str, Any]:
    completion = apply_translation_h2_receipt.check(root=root)
    _require(completion.get("schema_version") == 2, "mechanical placeholder delta is not applied")
    delta_path = root / DELTA_PATH
    delta = apply_translation_h2_receipt._strict_json(delta_path, maximum=256 * 1024)
    _require(
        delta.get("status") == "PASS_MECHANICAL_PLACEHOLDER_DELTA"
        and delta.get("repair_count") == len(REPAIRS) == 20
        and sha256_file(delta_path) == completion["mechanical_delta_manifest_sha256"],
        "public mechanical placeholder delta is invalid",
    )
    if receipt is not None:
        private = apply_translation_h2_receipt._strict_json(receipt, maximum=256 * 1024)
        _require(
            sha256_file(receipt) == completion["mechanical_delta_receipt_sha256"]
            and private.get("public_delta_sha256") == completion["mechanical_delta_manifest_sha256"]
            and private.get("post_apply_review_pending") == 0
            and private.get("post_apply_production_ready") is True,
            "private mechanical placeholder receipt is invalid",
        )
    return completion


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    commands = parser.add_subparsers(dest="command", required=True)
    apply_parser = commands.add_parser("apply")
    apply_parser.add_argument("--authorization", type=Path, required=True)
    apply_parser.add_argument("--receipt", type=Path, required=True)
    check_parser = commands.add_parser("check")
    check_parser.add_argument("--receipt", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "apply":
            result = apply(root=args.root, authorization=args.authorization, receipt=args.receipt)
        else:
            result = check(root=args.root, receipt=args.receipt)
        print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    except (OSError, PlaceholderRepairError, apply_translation_h2_receipt.TranslationH2ApplicationError) as exc:
        print(f"[translation-placeholder-delta] FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
