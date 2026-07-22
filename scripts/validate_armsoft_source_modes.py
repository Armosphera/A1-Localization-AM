#!/usr/bin/env python3
"""Validate the owner-approved selectable Armsoft source-mode contract."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "data/governance/armsoft_source_modes_v1.json"
CONNECTOR = ROOT / "connectors/a1_armsoft_mirror"
EXPECTED_MODES = {"database_mirror", "file_import", "hybrid", "online_api"}
sys.path.insert(0, str(CONNECTOR))

from a1_armsoft_mirror.errors import ContractError  # noqa: E402
from a1_armsoft_mirror.profile_admission import ProfileAdmissionPolicy  # noqa: E402
from a1_armsoft_mirror.source_modes import SOURCE_MODE_CAPABILITIES, source_mode_status  # noqa: E402


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f"duplicate JSON key: {key}")
        value[key] = item
    return value


def load_registry(path: Path = REGISTRY) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_strict_object)


def validate(path: Path = REGISTRY) -> list[str]:
    problems: list[str] = []
    try:
        registry = load_registry(path)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        return [f"Armsoft source-mode registry cannot be loaded: {exc}"]
    try:
        admission_policy = ProfileAdmissionPolicy.load()
    except ContractError as exc:
        problems.append(f"Armsoft profile admission policy cannot be loaded: {exc}")
        admission_policy = None

    if registry.get("schema_version") != 1:
        problems.append("Armsoft source-mode schema version is invalid")
    if registry.get("decision_status") != "owner_accepted_product_requirement":
        problems.append("Armsoft source-mode decision is not owner accepted")

    selection = registry.get("selection_policy")
    if not isinstance(selection, dict):
        problems.append("Armsoft source-mode selection policy is missing")
    else:
        required_selection = {
            "selected_by": "customer_owner",
            "automatic_mode_switch": False,
            "change_requires_new_profile": True,
            "change_requires_full_reconciliation": True,
            "exact_profile_admission_required_for_new_profiles": True,
            "selection_schema_version": 2,
            "admission_binding_required_for_signed_activation": True,
            "legacy_v1_signed_activation": False,
            "unsupported_modes_are_visible_with_reason": True,
        }
        for key, expected in required_selection.items():
            if selection.get(key) != expected:
                problems.append(f"Armsoft source-mode selection control drifted: {key}")

    invariants = registry.get("global_invariants")
    if not isinstance(invariants, dict):
        problems.append("Armsoft source-mode global invariants are missing")
    else:
        required_true = {
            "exact_product_version_contract_required",
            "immutable_raw_evidence",
            "quarantine_and_reconciliation_required",
        }
        required_false = {
            "armsoft_writes",
            "credentials_in_git",
            "credentials_in_logs",
            "credentials_in_odoo",
            "native_odoo_accounting_writes",
            "native_odoo_valuation_writes",
            "profile_admission_enables_production",
            "silent_failover",
        }
        for key in required_true:
            if invariants.get(key) is not True:
                problems.append(f"Armsoft source-mode invariant must remain enabled: {key}")
        for key in required_false:
            if invariants.get(key) is not False:
                problems.append(f"Armsoft source-mode invariant must remain disabled: {key}")

    modes = registry.get("modes")
    if not isinstance(modes, dict) or set(modes) != EXPECTED_MODES:
        problems.append("Armsoft source-mode registry must expose the exact four selectable modes")
        modes = {}
    for mode_id, mode in modes.items():
        if not isinstance(mode, dict):
            problems.append(f"Armsoft source mode is not an object: {mode_id}")
            continue
        if mode.get("armsoft_writes") is not False:
            problems.append(f"Armsoft writes are enabled for source mode: {mode_id}")
        if mode.get("native_odoo_accounting_writes") is not False:
            problems.append(f"native Odoo accounting writes are enabled for source mode: {mode_id}")
        if mode.get("automatic_failover") is not False:
            problems.append(f"automatic failover is enabled for source mode: {mode_id}")

    runtime_capabilities = {item.mode: item for item in SOURCE_MODE_CAPABILITIES}
    if set(runtime_capabilities) != EXPECTED_MODES:
        problems.append("Armsoft runtime source-mode capabilities are incomplete")
    for mode_id, capability in runtime_capabilities.items():
        governed = modes.get(mode_id, {})
        if (
            governed.get("adapter_id") != capability.adapter_id
            or governed.get("availability") != capability.implementation_status
            or governed.get("runtime") != capability.runtime
            or governed.get("label") != capability.label
        ):
            problems.append(f"Armsoft runtime and governance source-mode contracts drifted: {mode_id}")
        if capability.production_enabled_by_default or not capability.customer_certification_required:
            problems.append(f"Armsoft source mode bypasses customer certification: {mode_id}")

    runtime_status = source_mode_status()
    if (
        runtime_status.get("selected_by") != "customer_owner"
        or runtime_status.get("automatic_mode_switch") is not False
        or runtime_status.get("mode_change_requires_new_profile") is not True
        or runtime_status.get("mode_change_requires_full_reconciliation") is not True
        or runtime_status.get("profile_admission_required_for_new_profiles") is not True
        or runtime_status.get("signed_activation_requires_admission_bound_selection") is not True
        or runtime_status.get("legacy_selection_activation_allowed") is not False
        or runtime_status.get("rolling_recent_version_window_years") != 2
        or runtime_status.get("legacy_online_and_hybrid_admission") is not False
        or runtime_status.get("profile_admission_enables_production") is not False
    ):
        problems.append("Armsoft runtime source-mode selection controls drifted")
    runtime_modes = runtime_status.get("modes", [])
    supported_workers = {
        item.get("mode") for item in runtime_modes if isinstance(item, dict) and item.get("mirror_worker_supported")
    }
    if supported_workers != {"database_mirror"}:
        problems.append("Armsoft SQL mirror worker exposed an uncertified source mode")
    if admission_policy is not None:
        if set(admission_policy.mode_contracts) != EXPECTED_MODES:
            problems.append("Armsoft profile admission mode set is incomplete")
        if admission_policy.rolling_recent_window_years != 2:
            problems.append("Armsoft profile admission recent-version window drifted")
        accountant = admission_policy.product_families.get("accountant", {})
        if set(accountant.get("legacy_modes", ())) != {"database_mirror", "file_import"}:
            problems.append("legacy Accountant admission must remain file/SQL only")

    governed_admission = registry.get("profile_admission")
    if not isinstance(governed_admission, dict):
        problems.append("Armsoft profile admission governance is missing")
    elif admission_policy is not None:
        expected_admission = {
            "policy_id": admission_policy.policy_id,
            "policy_path": "connectors/a1_armsoft_mirror/profile_admission_policy.json",
            "rolling_recent_window_years": admission_policy.rolling_recent_window_years,
            "recent_policy": "exact_release_date_within_rolling_window_and_vendor_support_evidence",
            "legacy_policy": "exact_customer_profile_with_explicit_exception_evidence_file_or_database_only",
            "effect": "candidate_for_customer_certification_only",
            "production_enabled": False,
            "publication_enabled": False,
            "scheduling_enabled": False,
        }
        for key, expected in expected_admission.items():
            if governed_admission.get(key) != expected:
                problems.append(f"Armsoft profile admission governance drifted: {key}")

    database = modes.get("database_mirror", {})
    if (
        database.get("availability") != "implemented_development_candidate"
        or database.get("runtime") != "a1_armsoft_mirror.ReadOnlySqlExtractor"
    ):
        problems.append("current database-mirror implementation identity drifted")

    online = modes.get("online_api", {})
    adapters = online.get("adapters") if isinstance(online, dict) else None
    if not isinstance(adapters, dict):
        problems.append("online Armsoft adapters are missing")
    else:
        rest = adapters.get("accountant9_rest_v1", {})
        soap = adapters.get("accountant7_soap", {})
        if (
            rest.get("authentication")
            != "api_key_created_by_admin_and_bound_to_dedicated_user"
            or rest.get("read_policy")
            != "exact_method_and_path_allowlist_including_read_only_post_reports"
        ):
            problems.append("Accountant 9 REST least-privilege contract drifted")
        if (
            soap.get("status") != "blocked_for_new_production_activation"
            or soap.get("deprecated_since") != "2026-01-01"
        ):
            problems.append("deprecated Accountant 7 SOAP route was re-enabled")

    hybrid = modes.get("hybrid", {})
    if (
        hybrid.get("publication_contract")
        != "sql_authoritative_exact_key_linkage_no_cross_source_row_coalescing_publish_only_after_full_customer_reconciliation"
    ):
        problems.append("hybrid source authority and reconciliation contract drifted")

    probe = registry.get("required_capability_probe")
    required_probe = {
        "available_read_only_user_permissions",
        "exact_product_edition_version_build",
        "full_reconciliation_baseline",
        "licensed_interfaces_and_entitlement",
        "source_release_date_and_support_evidence",
    }
    if not isinstance(probe, list) or not required_probe.issubset(set(probe)):
        problems.append("Armsoft customer capability probe is incomplete")
    return problems


def main() -> int:
    problems = validate()
    if problems:
        for problem in problems:
            print(f"ERROR: {problem}", file=sys.stderr)
        return 1
    registry = load_registry()
    print(
        "Armsoft source modes OK: "
        + ", ".join(sorted(registry["modes"]))
        + "; exact profile admission is required and write paths remain disabled"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
