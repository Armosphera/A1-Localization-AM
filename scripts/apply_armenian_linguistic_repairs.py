#!/usr/bin/env python3
"""Apply an exact, owner-authorized Armenian linguistic repair set."""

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

from scripts import apply_translation_h2_receipt as h2_application  # noqa: E402
from scripts import armenian_linguistic_qa as linguistic_qa  # noqa: E402
from scripts.exact_translation_graph import (  # noqa: E402
    PROVENANCE_PREFIX,
    REVIEW_STATE_PREFIX,
    canonical_json,
    load_unique_entries,
    refresh_overlay_inventory,
    sha256_file,
    sha256_json,
    validate,
    validate_translation,
    write_overlay,
)

DELTA_PATH = Path("data/review/armenian_linguistic_repair_delta.json")
VALIDATION_STATUS_PATH = Path("i18n/validation_status.json")
OVERLAY_INVENTORY_PATH = Path("i18n/overlays/inventory.json")
AUTHORIZATION_DECISION = "APPROVE_ARMENIAN_LINGUISTIC_REPAIR_SET"
REVIEW_STATE = "automated_qa_only"


class ArmenianLinguisticRepairError(ValueError):
    """Raised when a linguistic repair cannot be applied exactly."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ArmenianLinguisticRepairError(message)


def _metadata(entry, prefix: str, *, module: str) -> str:
    values = [comment.removeprefix(prefix) for comment in entry.extracted_comments if comment.startswith(prefix)]
    _require(len(values) == 1 and bool(values[0]), f"{module}: entry metadata is missing or duplicated")
    return values[0]


def _atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    temporary.write_bytes(payload)
    os.replace(temporary, path)


def _source_sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _repair_rules(policy: dict[str, Any], *, module: str, source: str) -> list[dict[str, Any]]:
    result = []
    for rule in policy["required_targets"]:
        modules = rule.get("modules")
        if source == rule["source"] and (modules is None or module in modules):
            result.append({"kind": "required_target", **rule})
    source_sha256 = _source_sha256(source)
    for rule in policy["target_fragment_repairs"]:
        if module == rule["module"] and source_sha256 == rule["source_sha256"]:
            result.append({"kind": "target_fragment", **rule})
    return result


def stage_repairs(root: Path, *, date: str) -> tuple[dict[Path, tuple[bytes, bytes]], list[dict[str, Any]]]:
    policy = linguistic_qa.load_policy(root)
    coverage = linguistic_qa._strict_json(root / "i18n/coverage.json")
    modules = coverage.get("modules")
    _require(isinstance(modules, dict) and modules, "exact graph module inventory is invalid")
    staged: dict[Path, tuple[bytes, bytes]] = {}
    records: list[dict[str, Any]] = []

    with tempfile.TemporaryDirectory(prefix="a1-armenian-linguistic-repair-") as temporary:
        staging = Path(temporary)
        for module in sorted(modules):
            pot_path = root / "i18n/exact_pot" / f"{module}.pot"
            overlay_path = root / "i18n/overlays" / module / "hy.po"
            source_entries = load_unique_entries(pot_path)
            target_entries = load_unique_entries(overlay_path)
            translations = {}
            changed = False
            for identity, source_entry in source_entries.items():
                target = target_entries[identity]
                provenance = _metadata(target, PROVENANCE_PREFIX, module=module)
                review_state = _metadata(target, REVIEW_STATE_PREFIX, module=module)
                candidate = deepcopy(target)
                applied_rules: list[str] = []
                before = target.msgstr
                for rule in _repair_rules(policy, module=module, source=source_entry.msgid):
                    _require(not source_entry.msgid_plural, f"{module}: plural linguistic repair is not supported")
                    if rule["kind"] == "required_target":
                        if candidate.msgstr != rule["target"]:
                            candidate.msgstr = rule["target"]
                            applied_rules.append(rule["id"])
                    else:
                        old = rule["before"]
                        new = rule["after"]
                        if old in candidate.msgstr:
                            _require(candidate.msgstr.count(old) == 1, f"{module}: repair fragment is ambiguous")
                            candidate.msgstr = candidate.msgstr.replace(old, new)
                            applied_rules.append(f"fragment:{rule['source_sha256'][:12]}")
                        else:
                            _require(new in candidate.msgstr, f"{module}: repair fragment drifted")
                if candidate.msgstr != before:
                    issues = validate_translation(source_entry, candidate)
                    _require(not issues, f"{module}: repaired translation is structurally invalid: {issues}")
                    provenance = f"owner-authorized-linguistic-repair:{date}"
                    review_state = REVIEW_STATE
                    changed = True
                    records.append(
                        {
                            "after": candidate.msgstr,
                            "after_sha256": _source_sha256(candidate.msgstr),
                            "before": before,
                            "before_sha256": _source_sha256(before),
                            "module": module,
                            "rules": sorted(applied_rules),
                            "source": source_entry.msgid,
                            "source_sha256": _source_sha256(source_entry.msgid),
                        }
                    )
                    target = candidate
                translations[identity] = (target, provenance, review_state)
            if not changed:
                continue
            staged_path = staging / module / "hy.po"
            write_overlay(
                staged_path,
                module,
                source_entries.values(),
                translations,
                sha256_file(pot_path),
            )
            staged[overlay_path] = (overlay_path.read_bytes(), staged_path.read_bytes())
    records.sort(key=lambda item: (item["module"], item["source_sha256"]))
    return staged, records


def build_plan(root: Path = ROOT, *, date: str = "dry-run") -> dict[str, Any]:
    root = root.resolve()
    coverage = linguistic_qa._strict_json(root / "i18n/coverage.json")
    staged, records = stage_repairs(root, date=date)
    repair_identity = [
        [record["module"], record["source_sha256"], record["before_sha256"], record["after_sha256"]]
        for record in records
    ]
    return {
        "gate": "ARMENIAN_LINGUISTIC_REPAIR",
        "graph_sha256": coverage["graph_sha256"],
        "modules": sorted({record["module"] for record in records}),
        "policy_sha256": sha256_file(root / linguistic_qa.POLICY_PATH),
        "repair_count": len(records),
        "repair_set_sha256": sha256_json(repair_identity),
        "repairs": records,
        "schema_version": 1,
        "staged_overlays": {
            path.relative_to(root).as_posix(): {
                "after_sha256": hashlib.sha256(after).hexdigest(),
                "before_sha256": hashlib.sha256(before).hexdigest(),
            }
            for path, (before, after) in sorted(staged.items())
        },
    }


def _authorization(path: Path, *, plan: dict[str, Any]) -> dict[str, Any]:
    value = linguistic_qa._strict_json(path, maximum=256 * 1024)
    expected = {
        "binding",
        "date",
        "decision",
        "gate",
        "owner_identity",
        "owner_statement",
        "provenance",
        "schema_version",
    }
    _require(set(value) == expected, "owner authorization fields drifted")
    binding = value.get("binding")
    _require(
        value.get("schema_version") == 1
        and value.get("gate") == "ARMENIAN_LINGUISTIC_REPAIR"
        and value.get("decision") == AUTHORIZATION_DECISION
        and isinstance(value.get("owner_identity"), str)
        and bool(value["owner_identity"].strip())
        and isinstance(value.get("owner_statement"), str)
        and bool(value["owner_statement"].strip())
        and isinstance(value.get("provenance"), str)
        and bool(value["provenance"].strip())
        and isinstance(binding, dict),
        "owner authorization is invalid",
    )
    date = value.get("date")
    _require(isinstance(date, str) and len(date) == 10 and date[4] == "-" and date[7] == "-", "date must be YYYY-MM-DD")
    _require(
        binding
        == {
            "graph_sha256": plan["graph_sha256"],
            "policy_sha256": plan["policy_sha256"],
            "repair_count": plan["repair_count"],
            "repair_set_sha256": plan["repair_set_sha256"],
        },
        "owner authorization is not bound to the exact repair plan",
    )
    return value


def apply(root: Path, *, authorization: Path, receipt: Path) -> dict[str, Any]:
    root = root.resolve()
    delta_path = root / DELTA_PATH
    _require(not delta_path.exists(), "Armenian linguistic repair delta already exists")
    _require(not receipt.exists(), "private linguistic repair receipt already exists")
    plan = build_plan(root)
    _require(plan["repair_count"] > 0, "there are no exact linguistic repairs to apply")
    value = _authorization(authorization, plan=plan)
    staged, dated_records = stage_repairs(root, date=value["date"])
    _require(len(dated_records) == plan["repair_count"], "dated repair plan count drifted")
    coverage_path = root / "i18n/coverage.json"
    validation_path = root / VALIDATION_STATUS_PATH
    overlay_inventory_path = root / OVERLAY_INVENTORY_PATH
    snapshots = {
        coverage_path: coverage_path.read_bytes(),
        validation_path: validation_path.read_bytes(),
        overlay_inventory_path: overlay_inventory_path.read_bytes(),
    }
    try:
        for path, (_before, after) in staged.items():
            _atomic_write(path, after)
        status = validate(root)
        _require(not status["issues"], "repaired exact graph has structural translation defects")
        _require(status["review_pending"] == plan["repair_count"], "successor H2 pending count does not match repairs")
        coverage = refresh_overlay_inventory(root, status)
        _atomic_write(validation_path, canonical_json(status))
        post_report = linguistic_qa.build_report(root)
        _require(post_report["release_effect"] == "PASS", "linguistic blockers remain after the exact repair set")
    except Exception:
        for path, (before, _after) in staged.items():
            _atomic_write(path, before)
        for path, payload in snapshots.items():
            _atomic_write(path, payload)
        raise

    public = {
        **plan,
        "authorization_sha256": sha256_file(authorization),
        "graph_sha256_before": plan.pop("graph_sha256"),
        "graph_sha256_after": coverage["graph_sha256"],
        "provenance": f"Processed by AI under the owner's explicit {value['date']} blanket translation authorization.",
        "release_effect": "HOLD_SUCCESSOR_H2",
        "repair_state": REVIEW_STATE,
        "repairs": dated_records,
        "status": "PASS_REPAIRS_APPLIED_PENDING_H2",
    }
    _atomic_write(delta_path, canonical_json(public))
    private = {
        **public,
        "delta_sha256": sha256_file(delta_path),
        "post_coverage_sha256": sha256_file(coverage_path),
        "post_review_pending": coverage["review_pending"],
    }
    _atomic_write(receipt, canonical_json(private))
    os.chmod(receipt, 0o600)
    return finalize(root, authorization=authorization, receipt=receipt)


def _stage_owner_review(
    root: Path,
    records: list[dict[str, Any]],
    *,
    date: str,
) -> dict[Path, tuple[bytes, bytes]]:
    by_module: dict[str, dict[str, dict[str, Any]]] = {}
    for record in records:
        source_sha256 = record.get("source_sha256")
        module = record.get("module")
        _require(isinstance(module, str) and isinstance(source_sha256, str), "repair identity is invalid")
        _require(source_sha256 not in by_module.setdefault(module, {}), f"{module}: duplicate repair source")
        by_module[module][source_sha256] = record

    staged: dict[Path, tuple[bytes, bytes]] = {}
    with tempfile.TemporaryDirectory(prefix="a1-armenian-linguistic-review-") as temporary:
        staging = Path(temporary)
        for module, module_records in sorted(by_module.items()):
            pot_path = root / "i18n/exact_pot" / f"{module}.pot"
            overlay_path = root / "i18n/overlays" / module / "hy.po"
            source_entries = load_unique_entries(pot_path)
            target_entries = load_unique_entries(overlay_path)
            translations = {}
            seen: set[str] = set()
            for identity, source_entry in source_entries.items():
                target = target_entries[identity]
                provenance = _metadata(target, PROVENANCE_PREFIX, module=module)
                review_state = _metadata(target, REVIEW_STATE_PREFIX, module=module)
                source_sha256 = _source_sha256(source_entry.msgid)
                record = module_records.get(source_sha256)
                if record is not None:
                    _require(target.msgstr == record["after"], f"{module}: repaired target drifted")
                    provenance = f"owner-authorized-linguistic-repair:{date}"
                    review_state = h2_application.OWNER_REVIEW_STATE
                    seen.add(source_sha256)
                translations[identity] = (target, provenance, review_state)
            _require(seen == set(module_records), f"{module}: approved repair inventory is incomplete")
            staged_path = staging / module / "hy.po"
            write_overlay(
                staged_path,
                module,
                source_entries.values(),
                translations,
                sha256_file(pot_path),
            )
            staged[overlay_path] = (overlay_path.read_bytes(), staged_path.read_bytes())
    return staged


def finalize(root: Path, *, authorization: Path, receipt: Path) -> dict[str, Any]:
    root = root.resolve()
    delta_path = root / DELTA_PATH
    completion_path = root / h2_application.COMPLETION_PATH
    report_path = root / linguistic_qa.REPORT_PATH
    delta = linguistic_qa._strict_json(delta_path)
    private = linguistic_qa._strict_json(receipt)
    _require(
        delta.get("status") == "PASS_REPAIRS_APPLIED_PENDING_H2"
        and delta.get("release_effect") == "HOLD_SUCCESSOR_H2"
        and private.get("delta_sha256") == sha256_file(delta_path)
        and private.get("repair_set_sha256") == delta.get("repair_set_sha256"),
        "pending Armenian linguistic repair evidence is invalid",
    )
    plan = {
        "graph_sha256": delta["graph_sha256_before"],
        "policy_sha256": delta["policy_sha256"],
        "repair_count": delta["repair_count"],
        "repair_set_sha256": delta["repair_set_sha256"],
    }
    value = _authorization(authorization, plan=plan)
    _require(delta.get("authorization_sha256") == sha256_file(authorization), "authorization hash differs")
    completion = linguistic_qa._strict_json(completion_path, maximum=256 * 1024)
    _require(
        completion.get("status") == "PASS_H2_COMPLETE"
        and completion.get("graph_sha256") == delta.get("graph_sha256_before")
        and completion.get("production_translation_approved") is True,
        "existing H2 completion is invalid",
    )
    staged = _stage_owner_review(root, delta["repairs"], date=value["date"])
    coverage_path = root / "i18n/coverage.json"
    validation_path = root / VALIDATION_STATUS_PATH
    overlay_inventory_path = root / OVERLAY_INVENTORY_PATH
    paths = [
        coverage_path,
        validation_path,
        overlay_inventory_path,
        completion_path,
        delta_path,
        receipt,
        report_path,
    ]
    snapshots: dict[Path, bytes | None] = {path: path.read_bytes() if path.exists() else None for path in paths}
    before_completion_sha256 = sha256_file(completion_path)
    try:
        for path, (_before, after) in staged.items():
            _atomic_write(path, after)
        status = validate(root)
        _require(
            not status["issues"] and status["review_pending"] == 0 and status["production_ready"] is True,
            "owner-reviewed Armenian linguistic graph is not production-ready",
        )
        coverage = refresh_overlay_inventory(root, status)
        _atomic_write(validation_path, canonical_json(status))
        qa_report = linguistic_qa.build_report(root)
        _require(qa_report["release_effect"] == "PASS", "Armenian linguistic blockers remain")
        _atomic_write(report_path, canonical_json(qa_report))

        public = {
            key: item
            for key, item in delta.items()
            if key not in {"graph_sha256", "release_effect", "repair_state", "status"}
        }
        public.update(
            {
                "graph_sha256_after": coverage["graph_sha256"],
                "linguistic_qa_report_sha256": sha256_file(report_path),
                "post_coverage_sha256": sha256_file(coverage_path),
                "provenance": (
                    f"Processed by AI under the owner's explicit {value['date']} blanket translation authorization; "
                    "all exact repairs remain bound to the unchanged engineering validators."
                ),
                "release_effect": "PASS",
                "repair_state": h2_application.OWNER_REVIEW_STATE,
                "status": "PASS_ARMENIAN_LINGUISTIC_DELTA",
                "superseded_completion_sha256": before_completion_sha256,
            }
        )
        _atomic_write(delta_path, canonical_json(public))
        final_private = {
            **public,
            "delta_sha256": sha256_file(delta_path),
            "post_apply_production_ready": coverage["production_ready"],
            "post_apply_review_pending": coverage["review_pending"],
        }
        _atomic_write(receipt, canonical_json(final_private))
        os.chmod(receipt, 0o600)

        superseding = {
            **completion,
            "linguistic_delta_applied": True,
            "linguistic_delta_count": public["repair_count"],
            "linguistic_delta_graph_sha256": coverage["graph_sha256"],
            "linguistic_delta_manifest_sha256": sha256_file(delta_path),
            "linguistic_delta_receipt_sha256": sha256_file(receipt),
            "linguistic_delta_superseded_completion_sha256": before_completion_sha256,
            "provenance": (
                f"Processed by AI under the owner's explicit {value['date']} blanket translation authorization; "
                "the exact linguistic delta extends the prior H2 completion without waiving validators."
            ),
            "translation_content_change_scope": h2_application.MECHANICAL_CHROME_LINGUISTIC_SCOPE,
            "translation_content_changed": True,
        }
        _atomic_write(completion_path, canonical_json(superseding))
        h2_application.check(root=root)
    except Exception:
        for path, (before, _after) in staged.items():
            _atomic_write(path, before)
        for path, payload in snapshots.items():
            if payload is None:
                path.unlink(missing_ok=True)
            else:
                _atomic_write(path, payload)
        raise
    return final_private


def refresh_evidence(root: Path, *, authorization: Path, receipt: Path) -> dict[str, Any]:
    """Rebind final QA evidence after deterministic catalog synchronization."""
    root = root.resolve()
    delta_path = root / DELTA_PATH
    completion_path = root / h2_application.COMPLETION_PATH
    report_path = root / linguistic_qa.REPORT_PATH
    coverage_path = root / "i18n/coverage.json"
    delta = linguistic_qa._strict_json(delta_path)
    private = linguistic_qa._strict_json(receipt)
    completion = linguistic_qa._strict_json(completion_path, maximum=256 * 1024)
    current_delta_sha256 = sha256_file(delta_path)
    current_receipt_sha256 = sha256_file(receipt)
    _require(
        delta.get("status") == "PASS_ARMENIAN_LINGUISTIC_DELTA"
        and delta.get("release_effect") == "PASS"
        and private.get("delta_sha256") == current_delta_sha256
        and private.get("repair_set_sha256") == delta.get("repair_set_sha256")
        and completion.get("status") == "PASS_H2_COMPLETE"
        and completion.get("linguistic_delta_manifest_sha256") == current_delta_sha256
        and completion.get("linguistic_delta_receipt_sha256") == current_receipt_sha256,
        "final Armenian linguistic repair evidence is invalid",
    )
    plan = {
        "graph_sha256": delta["graph_sha256_before"],
        "policy_sha256": delta["policy_sha256"],
        "repair_count": delta["repair_count"],
        "repair_set_sha256": delta["repair_set_sha256"],
    }
    value = _authorization(authorization, plan=plan)
    _require(delta.get("authorization_sha256") == sha256_file(authorization), "authorization hash differs")
    _require(
        completion.get("graph_sha256") == delta.get("graph_sha256_before")
        and completion.get("linguistic_delta_graph_sha256") == delta.get("graph_sha256_after")
        and completion.get("linguistic_delta_superseded_completion_sha256")
        == delta.get("superseded_completion_sha256"),
        "final H2 Armenian linguistic graph binding differs",
    )

    staged = _stage_owner_review(root, delta["repairs"], date=value["date"])
    _require(
        all(before == after for before, after in staged.values()),
        "approved Armenian linguistic repair content or review metadata drifted",
    )
    status = validate(root)
    _require(
        not status["issues"] and status["review_pending"] == 0 and status["production_ready"] is True,
        "owner-reviewed Armenian linguistic graph is not production-ready",
    )
    coverage = linguistic_qa._strict_json(coverage_path)
    _require(
        coverage.get("graph_sha256") == status.get("graph_sha256")
        and coverage.get("review_pending") == 0
        and coverage.get("production_ready") is True,
        "exact translation coverage evidence drifted",
    )

    snapshots: dict[Path, bytes] = {
        path: path.read_bytes() for path in (report_path, delta_path, receipt, completion_path)
    }
    try:
        qa_report = linguistic_qa.build_report(root)
        _require(qa_report["release_effect"] == "PASS", "Armenian linguistic blockers remain")
        _atomic_write(report_path, canonical_json(qa_report))

        public = {
            **delta,
            "linguistic_qa_report_sha256": sha256_file(report_path),
            "post_coverage_sha256": sha256_file(coverage_path),
            "provenance": (
                f"Processed by AI under the owner's explicit {value['date']} blanket translation authorization; "
                "the final synchronized catalogs were re-audited without weakening validators."
            ),
        }
        _atomic_write(delta_path, canonical_json(public))
        final_private = {
            **public,
            "delta_sha256": sha256_file(delta_path),
            "post_apply_production_ready": coverage["production_ready"],
            "post_apply_review_pending": coverage["review_pending"],
        }
        _atomic_write(receipt, canonical_json(final_private))
        os.chmod(receipt, 0o600)

        superseding = {
            **completion,
            "linguistic_delta_manifest_sha256": sha256_file(delta_path),
            "linguistic_delta_receipt_sha256": sha256_file(receipt),
            "provenance": (
                f"Processed by AI under the owner's explicit {value['date']} blanket translation authorization; "
                "the exact linguistic delta and final synchronized catalogs passed the unchanged validators."
            ),
        }
        _atomic_write(completion_path, canonical_json(superseding))
        h2_application.check(root=root)
    except Exception:
        for path, payload in snapshots.items():
            _atomic_write(path, payload)
        raise
    return final_private


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    commands = parser.add_subparsers(dest="command", required=True)
    plan_parser = commands.add_parser("plan", help="print the current exact repair plan")
    plan_parser.add_argument("--json", action="store_true")
    apply_parser = commands.add_parser("apply", help="apply an exact owner-authorized repair plan")
    apply_parser.add_argument("--authorization", type=Path, required=True)
    apply_parser.add_argument("--receipt", type=Path, required=True)
    finalize_parser = commands.add_parser("finalize", help="finalize an already-applied exact repair delta")
    finalize_parser.add_argument("--authorization", type=Path, required=True)
    finalize_parser.add_argument("--receipt", type=Path, required=True)
    refresh_parser = commands.add_parser(
        "refresh-evidence",
        help="rebind final evidence after deterministic catalog synchronization",
    )
    refresh_parser.add_argument("--authorization", type=Path, required=True)
    refresh_parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        if args.command == "plan":
            result = build_plan(root)
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
            else:
                print(
                    "[armenian-linguistic-repair] PLAN "
                    f"repairs={result['repair_count']} modules={len(result['modules'])} "
                    f"set={result['repair_set_sha256']}"
                )
        elif args.command == "apply":
            authorization = args.authorization if args.authorization.is_absolute() else root / args.authorization
            receipt = args.receipt if args.receipt.is_absolute() else root / args.receipt
            result = apply(root, authorization=authorization, receipt=receipt)
            print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
        elif args.command == "finalize":
            authorization = args.authorization if args.authorization.is_absolute() else root / args.authorization
            receipt = args.receipt if args.receipt.is_absolute() else root / args.receipt
            result = finalize(root, authorization=authorization, receipt=receipt)
            print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
        else:
            authorization = args.authorization if args.authorization.is_absolute() else root / args.authorization
            receipt = args.receipt if args.receipt.is_absolute() else root / args.receipt
            result = refresh_evidence(root, authorization=authorization, receipt=receipt)
            print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    except (
        OSError,
        ArmenianLinguisticRepairError,
        linguistic_qa.ArmenianLinguisticQAError,
        h2_application.TranslationH2ApplicationError,
    ) as exc:
        print(f"[armenian-linguistic-repair] FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
