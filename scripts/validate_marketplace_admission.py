#!/usr/bin/env python3
"""Validate the offline Odoo Apps discovery and admission decision registry."""

from __future__ import annotations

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
REGISTRY = ROOT / "data/governance/odoo_apps_marketplace_admission_v1.json"
PINS = ROOT / "addons_oca/pins.yml"
PRODUCT = "A1 Suite, built on Odoo Community 19"
EXPECTED_ADMITTED = {"auditlog", "report_xlsx", "stock_no_negative", "web_responsive"}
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
    "clean_install",
    "clone_upgrade",
    "corresponding_source",
    "dependency_inventory",
    "exact_commit_tree_and_content_pin",
    "finance_and_valuation_lockdown",
    "odoo_19_compatibility",
    "redistribution_license",
    "rollback",
    "security_and_acl_review",
    "source_identity",
}
REQUIRED_TOP_LEVEL = {
    "admitted_modules",
    "captured_on",
    "policy",
    "product",
    "reviewed_candidates",
    "schema_version",
    "source",
    "summary",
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
    _require(payload["schema_version"] == 1, "unsupported marketplace admission schema")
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
    reviewed = payload["reviewed_candidates"]
    _require(isinstance(admitted, list) and isinstance(reviewed, list), "marketplace decision lists are invalid")
    admitted_names = [item.get("module") for item in admitted if isinstance(item, dict)]
    reviewed_names = [item.get("module") for item in reviewed if isinstance(item, dict)]
    _require(len(admitted_names) == len(admitted), "every admitted marketplace entry must be an object")
    _require(len(reviewed_names) == len(reviewed), "every reviewed marketplace entry must be an object")
    _require(len(admitted_names) == len(set(admitted_names)), "duplicate admitted marketplace module")
    _require(len(reviewed_names) == len(set(reviewed_names)), "duplicate reviewed marketplace candidate")
    _require(not set(admitted_names).intersection(reviewed_names), "marketplace module has conflicting decisions")
    _require(set(admitted_names) == EXPECTED_ADMITTED, "marketplace admitted-module set drifted")

    pin_inventory = {pin["module"]: pin for pin in load_pins(pins_path)}
    tier_counts: Counter[str] = Counter()
    for item in admitted:
        module = item["module"]
        _require(_marketplace_module_url(item.get("marketplace_url"), module), f"invalid marketplace URL for {module}")
        _require(item.get("publisher") == "Odoo Community Association (OCA)", f"untrusted publisher for {module}")
        _require(item.get("disposition") in {"integrated", "integrated_optional"}, f"invalid admission for {module}")
        _require(item.get("risk_codes") == [], f"forbidden risk admitted for {module}")
        downloads = item.get("observed_downloads")
        _require(
            isinstance(downloads, int) and not isinstance(downloads, bool) and downloads > 0,
            f"invalid download observation for {module}",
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
        tier_counts[tier] += 1

    reason_counts: Counter[str] = Counter()
    for item in reviewed:
        module = item["module"]
        _require(isinstance(module, str) and module, "reviewed marketplace module name is missing")
        _require(_marketplace_module_url(item.get("marketplace_url"), module), f"invalid marketplace URL for {module}")
        _require(item.get("disposition") == "rejected", f"unadmitted marketplace candidate lacks rejection: {module}")
        reason_code = item.get("reason_code")
        reason = item.get("reason")
        _require(isinstance(reason_code, str) and reason_code, f"rejection reason code is missing for {module}")
        _require(isinstance(reason, str) and len(reason.strip()) >= 24, f"rejection reason is missing for {module}")
        _require(isinstance(item.get("license"), str) and item["license"], f"license disposition is missing for {module}")
        reason_counts[reason_code] += 1

    summary = payload["summary"]
    _require(isinstance(summary, dict), "marketplace summary is missing")
    _require(summary.get("admitted") == len(admitted), "marketplace admitted count does not reconcile")
    _require(summary.get("admitted_default") == tier_counts["default"], "marketplace default count does not reconcile")
    _require(summary.get("admitted_optional") == tier_counts["optional"], "marketplace optional count does not reconcile")
    _require(summary.get("rejected") == len(reviewed), "marketplace rejected count does not reconcile")
    _require(
        summary.get("rejected_by_reason") == dict(sorted(reason_counts.items())),
        "marketplace rejection reasons do not reconcile",
    )

    return [
        f"marketplace admission registry valid: {len(admitted)} integrated, {len(reviewed)} rejected",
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
