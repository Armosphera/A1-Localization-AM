#!/usr/bin/env python3
"""Validate the offline Odoo Apps discovery and admission decision registry."""

from __future__ import annotations

import ast
import hashlib
import json
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

try:
    from scripts.fetch_oca import load_pins
except ModuleNotFoundError:  # Direct python scripts/... execution.
    from fetch_oca import load_pins


ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "data/governance/odoo_apps_marketplace_admission_v2.json"
PINS = ROOT / "addons_oca/pins.yml"
PRODUCT = "A1 Suite, built on Odoo Community 19"
EXPECTED_ADMITTED = {"report_xlsx", "web_responsive"}
EXPECTED_HELD = {"auditlog", "stock_no_negative"}
ALLOWED_LICENSES = {"AGPL-3", "Apache-2.0", "LGPL-3", "MIT"}
FORBIDDEN_LICENSES = {"OEEL-1", "OPL-1", "proprietary", "unknown", "not_certified"}
FORBIDDEN_ADMISSION_RISKS = {
    "arbitrary_database_query",
    "broad_crud_and_model_exposure",
    "destructive_admin_surface",
    "enterprise_dependency",
    "native_accounting",
    "native_accounting_and_payroll",
    "redistribution_prohibited",
}
REQUIRED_GATES = {
    "armenian_translation_graph",
    "complete_ranked_snapshot_disposition",
    "clean_install",
    "clone_upgrade",
    "corresponding_source",
    "dependency_inventory",
    "exact_commit_tree_and_content_pin",
    "finance_and_valuation_lockdown",
    "odoo_19_compatibility",
    "redistribution_license",
    "rollback",
    "runtime_profile_membership",
    "security_and_acl_review",
    "sbom_license_binding",
    "source_identity",
}
REQUIRED_TOP_LEVEL = {
    "admitted_modules",
    "candidate_decisions",
    "captured_on",
    "discovery_snapshot",
    "policy",
    "product",
    "schema_version",
    "source",
    "summary",
}
EVIDENCE_FIELDS = {
    "finance_lockdown_test",
    "install_harness_constant",
    "install_profile",
    "pack_manifest",
    "rollback_harness",
    "runtime_test",
    "sbom",
    "translation_inventory",
}
PIN_FIELDS = {
    "commit",
    "content_sha256",
    "distribution_tier",
    "license",
    "manifest_version",
    "maturity",
    "tree_sha",
}


class MarketplaceAdmissionError(ValueError):
    """Raised when marketplace discovery or admission evidence drifts."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise MarketplaceAdmissionError(message)


def _load_json(path: Path) -> dict[str, Any]:
    _require(path.is_file() and not path.is_symlink(), f"marketplace registry is missing: {path}")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MarketplaceAdmissionError(f"marketplace registry is invalid: {exc}") from exc
    _require(isinstance(payload, dict), "marketplace registry must be a JSON object")
    return payload


def _canonical_sha256(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _literal_assignment(path: Path, name: str) -> tuple[str, ...]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except (OSError, SyntaxError) as exc:
        raise MarketplaceAdmissionError(f"cannot parse marketplace evidence {path}: {exc}") from exc
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        if any(isinstance(target, ast.Name) and target.id == name for target in node.targets):
            try:
                value = ast.literal_eval(node.value)
            except ValueError as exc:
                raise MarketplaceAdmissionError(f"marketplace evidence {name} is not literal") from exc
            _require(isinstance(value, tuple), f"marketplace evidence {name} must be a tuple")
            return value
    raise MarketplaceAdmissionError(f"marketplace evidence assignment is missing: {name}")


def _manifest_dependencies(path: Path) -> set[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        manifest = ast.literal_eval(tree.body[0].value)
    except (AttributeError, IndexError, OSError, SyntaxError, ValueError) as exc:
        raise MarketplaceAdmissionError(f"cannot parse marketplace pack manifest {path}: {exc}") from exc
    _require(isinstance(manifest, dict), f"marketplace pack manifest is not a mapping: {path}")
    dependencies = manifest.get("depends")
    _require(isinstance(dependencies, list), f"marketplace pack dependencies are invalid: {path}")
    return set(dependencies)


def _sbom_components(path: Path) -> dict[str, dict[str, Any]]:
    payload = _load_json(path)
    components = payload.get("components")
    _require(isinstance(components, list), "marketplace SBOM component inventory is missing")
    return {
        component.get("name"): component
        for component in components
        if isinstance(component, dict) and isinstance(component.get("name"), str)
    }


def _marketplace_module_url(value: Any, module: str) -> bool:
    if not isinstance(value, str):
        return False
    parsed = urlparse(value)
    return (
        parsed.scheme == "https"
        and parsed.netloc == "apps.odoo.com"
        and parsed.path == f"/apps/modules/19.0/{module}"
        and not parsed.query
        and not parsed.fragment
    )


def validate(
    root: Path = ROOT,
    *,
    registry_path: Path | None = None,
    pins_path: Path | None = None,
) -> list[str]:
    root = root.resolve()
    registry_path = registry_path or root / REGISTRY.relative_to(ROOT)
    pins_path = pins_path or root / PINS.relative_to(ROOT)
    payload = _load_json(registry_path)
    _require(set(payload) == REQUIRED_TOP_LEVEL, "marketplace registry top-level fields drifted")
    _require(payload["schema_version"] == 2, "unsupported marketplace admission schema")
    _require(payload["product"] == PRODUCT, "marketplace registry product identity drifted")
    try:
        date.fromisoformat(payload["captured_on"])
    except (TypeError, ValueError) as exc:
        raise MarketplaceAdmissionError("marketplace capture date is not ISO-8601") from exc

    source = payload["source"]
    _require(isinstance(source, dict), "marketplace source metadata is missing")
    _require(
        source.get("publisher") == "Odoo S.A." and source.get("store_url") == "https://apps.odoo.com/apps",
        "marketplace source identity drifted",
    )
    parsed_filter = urlparse(source.get("official_filter_url", ""))
    _require(
        parsed_filter.scheme == "https"
        and parsed_filter.netloc == "apps.odoo.com"
        and parsed_filter.path == "/apps/modules/browse",
        "marketplace discovery URL is not the official Odoo Apps filter",
    )
    _require(
        parse_qs(parsed_filter.query) == {"order": ["Downloads"], "price": ["Free"], "series": ["19.0"]},
        "marketplace discovery filters drifted",
    )
    _require(
        source.get("filters") == {"order": "Downloads", "price": "Free", "series": "19.0"}
        and source.get("ranking_is_time_variant") is True
        and source.get("result_count_is_not_release_evidence") is True
        and source.get("purpose") == "discovery_only",
        "marketplace source boundary is incomplete",
    )

    snapshot_meta = payload["discovery_snapshot"]
    _require(isinstance(snapshot_meta, dict), "marketplace discovery snapshot metadata is missing")
    _require(
        set(snapshot_meta)
        == {
            "canonical_entries_sha256",
            "every_ranked_candidate_requires_disposition",
            "path",
            "required_rank_coverage",
        },
        "marketplace discovery snapshot metadata drifted",
    )
    raw_snapshot_path = snapshot_meta["path"]
    _require(isinstance(raw_snapshot_path, str) and raw_snapshot_path, "marketplace snapshot path is missing")
    relative_snapshot_path = Path(raw_snapshot_path)
    _require(
        not relative_snapshot_path.is_absolute() and ".." not in relative_snapshot_path.parts,
        "unsafe marketplace snapshot path",
    )
    snapshot_path = root / relative_snapshot_path
    snapshot = _load_json(snapshot_path)
    _require(snapshot.get("schema_version") == 1, "unsupported marketplace discovery snapshot schema")
    _require(snapshot.get("source_url") == source["official_filter_url"], "marketplace snapshot URL drifted")
    _require(snapshot.get("filters") == source["filters"], "marketplace snapshot filters drifted")
    _require(snapshot.get("page") == 1, "marketplace snapshot must cover the first ranked page")
    entries = snapshot.get("entries")
    _require(isinstance(entries, list), "marketplace snapshot entries are missing")
    required_rank_coverage = snapshot_meta.get("required_rank_coverage")
    _require(
        isinstance(required_rank_coverage, int)
        and not isinstance(required_rank_coverage, bool)
        and required_rank_coverage >= 20,
        "marketplace ranked coverage is too small",
    )
    _require(len(entries) == required_rank_coverage, "marketplace ranked snapshot coverage drifted")
    _require(snapshot.get("page_size") == len(entries), "marketplace snapshot page size drifted")
    _require(
        snapshot_meta.get("every_ranked_candidate_requires_disposition") is True,
        "marketplace ranked candidates must all receive dispositions",
    )
    snapshot_sha256 = _canonical_sha256(entries)
    _require(
        snapshot.get("canonical_entries_sha256") == snapshot_sha256
        and snapshot_meta.get("canonical_entries_sha256") == snapshot_sha256,
        "marketplace discovery snapshot hash drifted",
    )
    snapshot_names: list[str] = []
    for expected_rank, entry in enumerate(entries, start=1):
        _require(isinstance(entry, dict), "marketplace snapshot entry must be an object")
        module = entry.get("module")
        _require(isinstance(module, str) and module, "marketplace snapshot module is missing")
        _require(entry.get("rank") == expected_rank, "marketplace snapshot ranks are not contiguous")
        _require(module.isascii() and module.isidentifier(), "invalid snapshot module")
        for field in ("total_downloads", "last_month_downloads"):
            value = entry.get(field)
            _require(
                isinstance(value, int) and not isinstance(value, bool) and value >= 0,
                f"invalid marketplace snapshot {field}: {module}",
            )
        snapshot_names.append(module)
    _require(len(snapshot_names) == len(set(snapshot_names)), "duplicate marketplace snapshot module")

    policy = payload["policy"]
    _require(isinstance(policy, dict), "marketplace admission policy is missing")
    _require(policy.get("network_access_required_for_validation") is False, "marketplace validator must stay offline")
    _require(policy.get("popularity_can_auto_admit") is False, "popularity cannot auto-admit modules")
    _require(policy.get("exact_oca_pin_required_for_admission") is True, "exact OCA pins must be mandatory")
    _require(
        policy.get("refresh_cadence") == "monthly_release_candidate_review",
        "marketplace refresh cadence drifted",
    )
    _require(set(policy.get("allowed_distribution_licenses") or []) == ALLOWED_LICENSES, "allowed licenses drifted")
    _require(set(policy.get("required_gates") or []) == REQUIRED_GATES, "marketplace admission gates drifted")
    _require(
        set(policy.get("forbidden_admission_risks") or []) == FORBIDDEN_ADMISSION_RISKS,
        "forbidden marketplace risks drifted",
    )

    admitted = payload["admitted_modules"]
    reviewed = payload["candidate_decisions"]
    _require(isinstance(admitted, list) and isinstance(reviewed, list), "marketplace decision lists are invalid")
    admitted_names = [item.get("module") for item in admitted if isinstance(item, dict)]
    reviewed_names = [item.get("module") for item in reviewed if isinstance(item, dict)]
    _require(len(admitted_names) == len(admitted), "every admitted marketplace entry must be an object")
    _require(len(reviewed_names) == len(reviewed), "every reviewed marketplace entry must be an object")
    _require(len(admitted_names) == len(set(admitted_names)), "duplicate admitted marketplace module")
    _require(len(reviewed_names) == len(set(reviewed_names)), "duplicate reviewed marketplace candidate")
    _require(not set(admitted_names).intersection(reviewed_names), "marketplace module has conflicting decisions")
    _require(set(admitted_names) == EXPECTED_ADMITTED, "marketplace admitted-module set drifted")
    _require(
        set(snapshot_names).issubset(set(admitted_names).union(reviewed_names)),
        "ranked marketplace candidate lacks a disposition",
    )

    pin_inventory = {pin["module"]: pin for pin in load_pins(pins_path)}
    snapshot_by_module = {entry["module"]: entry for entry in entries}
    tier_counts: Counter[str] = Counter()
    for item in admitted:
        module = item["module"]
        _require(_marketplace_module_url(item.get("marketplace_url"), module), f"invalid marketplace URL for {module}")
        _require(item.get("publisher") == "Odoo Community Association (OCA)", f"untrusted publisher for {module}")
        _require(item.get("disposition") in {"integrated", "integrated_optional"}, f"invalid admission for {module}")
        _require(item.get("risk_codes") == [], f"forbidden risk admitted for {module}")
        downloads = item.get("observed_downloads")
        snapshot_entry = snapshot_by_module.get(module)
        _require(snapshot_entry is not None, f"admitted module is absent from ranked snapshot: {module}")
        _require(
            isinstance(downloads, int) and not isinstance(downloads, bool) and downloads > 0,
            f"invalid download observation for {module}",
        )
        _require(item.get("observed_rank") == snapshot_entry["rank"], f"marketplace rank drifted for {module}")
        _require(downloads == snapshot_entry["total_downloads"], f"marketplace downloads drifted for {module}")
        _require(
            item.get("observed_last_month_downloads") == snapshot_entry["last_month_downloads"],
            f"marketplace monthly downloads drifted for {module}",
        )
        pin = item.get("pin")
        _require(isinstance(pin, dict) and set(pin) == PIN_FIELDS, f"incomplete exact pin for {module}")
        _require(pin["license"] in ALLOWED_LICENSES, f"prohibited license admitted for {module}")
        _require(pin["license"] not in FORBIDDEN_LICENSES, f"prohibited license admitted for {module}")
        locked = pin_inventory.get(module)
        _require(locked is not None, f"admitted marketplace module is not exact-pinned: {module}")
        expected_pin = {field: locked[field] for field in PIN_FIELDS}
        _require(pin == expected_pin, f"marketplace pin binding drifted for {module}")
        tier = pin["distribution_tier"]
        _require(
            item["disposition"] == ("integrated" if tier == "default" else "integrated_optional"),
            f"marketplace disposition and OCA tier disagree for {module}",
        )
        _require(
            isinstance(item.get("a1_boundary"), str) and item["a1_boundary"].strip(),
            f"A1 boundary is missing for {module}",
        )

        evidence = item.get("evidence")
        _require(isinstance(evidence, dict) and set(evidence) == EVIDENCE_FIELDS, f"evidence is incomplete for {module}")
        _require(evidence["install_profile"] == tier, f"install profile disagrees with pin tier for {module}")
        expected_constant = "OCA_DEFAULT_MODULES" if tier == "default" else "OCA_OPTIONAL_SAFE_MODULES"
        _require(
            evidence["install_harness_constant"] == expected_constant,
            f"install harness tier disagrees for {module}",
        )
        evidence_paths: dict[str, Path] = {}
        for field in EVIDENCE_FIELDS - {"install_harness_constant", "install_profile"}:
            raw_path = evidence[field]
            _require(isinstance(raw_path, str) and raw_path, f"evidence path is missing for {module}: {field}")
            relative = Path(raw_path)
            _require(not relative.is_absolute() and ".." not in relative.parts, f"unsafe evidence path for {module}: {field}")
            path = root / relative
            _require(path.is_file() and not path.is_symlink(), f"evidence file is missing for {module}: {field}")
            evidence_paths[field] = path

        harness_modules = _literal_assignment(evidence_paths["rollback_harness"], expected_constant)
        _require(module in harness_modules, f"module is absent from runtime profile: {module}")
        _require(
            module in _manifest_dependencies(evidence_paths["pack_manifest"]),
            f"module is absent from declared A1 pack: {module}",
        )
        _require(
            module in evidence_paths["runtime_test"].read_text(encoding="utf-8"),
            f"module-specific runtime assertion is missing: {module}",
        )
        _require(
            "account.move" in evidence_paths["finance_lockdown_test"].read_text(encoding="utf-8"),
            f"finance-lockdown evidence is invalid for {module}",
        )

        translation = _load_json(evidence_paths["translation_inventory"])
        translation_entry = (translation.get("modules") or {}).get(module)
        _require(isinstance(translation_entry, dict), f"module is absent from Armenian graph: {module}")
        _require(
            translation_entry.get("coverage_percent") == 100.0
            and translation_entry.get("translated") == translation_entry.get("terms"),
            f"Armenian translation is incomplete for {module}",
        )

        sbom_component = _sbom_components(evidence_paths["sbom"]).get(f"OCA: {module}")
        _require(isinstance(sbom_component, dict), f"module is absent from SBOM: {module}")
        licenses = {
            license_entry.get("license", {}).get("id")
            for license_entry in sbom_component.get("licenses", [])
            if isinstance(license_entry, dict)
        }
        properties = {
            prop.get("name"): prop.get("value")
            for prop in sbom_component.get("properties", [])
            if isinstance(prop, dict)
        }
        _require(pin["license"] in licenses, f"SBOM license binding drifted for {module}")
        _require(sbom_component.get("version") == pin["manifest_version"], f"SBOM version drifted for {module}")
        _require(properties.get("a1:oca_commit") == pin["commit"], f"SBOM commit drifted for {module}")
        _require(properties.get("a1:oca_tree_sha") == pin["tree_sha"], f"SBOM tree drifted for {module}")
        _require(
            properties.get("a1:content_sha256") == pin["content_sha256"],
            f"SBOM content binding drifted for {module}",
        )
        corresponding_source = root / "addons_oca" / module / "__manifest__.py"
        _require(
            corresponding_source.is_file() and not corresponding_source.is_symlink(),
            f"corresponding source is missing for {module}",
        )
        tier_counts[tier] += 1

    rejected_reason_counts: Counter[str] = Counter()
    held_reason_counts: Counter[str] = Counter()
    held_names: set[str] = set()
    for item in reviewed:
        module = item["module"]
        _require(isinstance(module, str) and module, "reviewed marketplace module name is missing")
        _require(_marketplace_module_url(item.get("marketplace_url"), module), f"invalid marketplace URL for {module}")
        disposition = item.get("disposition")
        _require(disposition in {"held", "rejected"}, f"unadmitted marketplace candidate lacks disposition: {module}")
        reason_code = item.get("reason_code")
        reason = item.get("reason")
        _require(isinstance(reason_code, str) and reason_code, f"decision reason code is missing for {module}")
        _require(isinstance(reason, str) and len(reason.strip()) >= 24, f"decision reason is missing for {module}")
        _require(isinstance(item.get("license"), str) and item["license"], f"license disposition is missing for {module}")
        if disposition == "held":
            held_names.add(module)
            held_reason_counts[reason_code] += 1
        else:
            rejected_reason_counts[reason_code] += 1

    _require(held_names == EXPECTED_HELD, "marketplace held-module set drifted")
    default_harness = set(_literal_assignment(root / "scripts/run_odoo_install_harness.py", "OCA_DEFAULT_MODULES"))
    optional_harness = set(
        _literal_assignment(root / "scripts/run_odoo_install_harness.py", "OCA_OPTIONAL_SAFE_MODULES")
    )
    translation_modules = (_load_json(root / "i18n/overlays/inventory.json").get("modules") or {})
    _require("auditlog" not in default_harness | optional_harness, "held auditlog entered a runtime profile")
    _require("stock_no_negative" in optional_harness, "held stock_no_negative lost its optional runtime evidence")
    _require("auditlog" not in translation_modules, "auditlog hold no longer matches translation evidence")
    _require(
        "stock_no_negative" not in translation_modules,
        "stock_no_negative hold no longer matches translation evidence",
    )

    summary = payload["summary"]
    _require(isinstance(summary, dict), "marketplace summary is missing")
    _require(
        summary.get("ranked_candidates_dispositioned") == len(snapshot_names),
        "marketplace ranked disposition count does not reconcile",
    )
    _require(summary.get("admitted") == len(admitted), "marketplace admitted count does not reconcile")
    _require(summary.get("admitted_default") == tier_counts["default"], "marketplace default count does not reconcile")
    _require(summary.get("admitted_optional") == tier_counts["optional"], "marketplace optional count does not reconcile")
    _require(summary.get("held") == sum(held_reason_counts.values()), "marketplace held count does not reconcile")
    _require(summary.get("rejected") == sum(rejected_reason_counts.values()), "marketplace rejected count does not reconcile")
    _require(summary.get("reviewed") == len(reviewed), "marketplace reviewed count does not reconcile")
    _require(
        summary.get("held_by_reason") == dict(sorted(held_reason_counts.items())),
        "marketplace hold reasons do not reconcile",
    )
    _require(
        summary.get("rejected_by_reason") == dict(sorted(rejected_reason_counts.items())),
        "marketplace rejection reasons do not reconcile",
    )

    return [
        "marketplace admission registry valid: "
        f"{len(admitted)} integrated, {sum(held_reason_counts.values())} held, "
        f"{sum(rejected_reason_counts.values())} rejected",
        f"marketplace integrated tiers: {tier_counts['default']} default, {tier_counts['optional']} optional",
    ]


def main() -> int:
    try:
        messages = validate()
    except MarketplaceAdmissionError as exc:
        raise SystemExit(f"marketplace admission validation failed: {exc}") from exc
    for message in messages:
        print(f"[A1] {message}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
