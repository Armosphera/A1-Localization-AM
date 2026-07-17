#!/usr/bin/env python3
"""Validate OCA distribution tiers and the external-finance module boundary."""

from __future__ import annotations

import ast
from pathlib import Path

import yaml

try:
    from scripts.fetch_oca import load_pins
except ModuleNotFoundError:  # Direct `python scripts/...` execution.
    from fetch_oca import load_pins


ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "release" / "module_policy.yml"
CORE_PACK = (
    ROOT
    / "addons_a1"
    / "a1_suite_pack_core_operations"
    / "__manifest__.py"
)
GUARD = (
    ROOT
    / "addons_a1"
    / "a1_suite_accounting_lockdown"
    / "models"
    / "ir_module_module.py"
)
DEFAULT_PACK = (
    ROOT
    / "addons_a1"
    / "a1_suite_pack_sales_procurement_warehouse"
    / "__manifest__.py"
)
OPTIONAL_PACK = (
    ROOT
    / "addons_a1"
    / "a1_suite_pack_sales_procurement_warehouse_optional"
    / "__manifest__.py"
)
MANUFACTURING_PACK = (
    ROOT
    / "addons_a1"
    / "a1_suite_pack_manufacturing"
    / "__manifest__.py"
)
QUALITY_OPTIONAL_PACK = (
    ROOT
    / "addons_a1"
    / "a1_suite_pack_manufacturing_quality_optional"
    / "__manifest__.py"
)
PROJECT_SERVICE_PACK = (
    ROOT
    / "addons_a1"
    / "a1_suite_pack_project_service"
    / "__manifest__.py"
)
PROJECT_SERVICE_OPTIONAL_PACK = (
    ROOT
    / "addons_a1"
    / "a1_suite_pack_project_service_optional"
    / "__manifest__.py"
)
BARCODE_OPTIONAL_PACK = (
    ROOT
    / "addons_a1"
    / "a1_suite_pack_barcode_optional"
    / "__manifest__.py"
)
STOCK_GUARD = (
    ROOT
    / "addons_a1"
    / "a1_suite_stock_account_lockdown"
    / "__manifest__.py"
)
class ModulePolicyError(RuntimeError):
    """Raised when the capability graph could bypass A1 finance controls."""


def load_yaml(path: Path) -> dict:
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise ModulePolicyError(f"policy document is not a mapping: {path}")
    return document


def load_manifest(path: Path) -> dict:
    try:
        manifest = ast.literal_eval(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError, ValueError) as exc:
        raise ModulePolicyError(f"cannot parse manifest {path}: {exc}") from exc
    if not isinstance(manifest, dict):
        raise ModulePolicyError(f"manifest is not a mapping: {path}")
    return manifest


def frozen_guard_modules(path: Path = GUARD) -> frozenset[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        if not any(
            isinstance(target, ast.Name)
            and target.id == "DISABLED_AUTO_INSTALL_MODULES"
            for target in node.targets
        ):
            continue
        value = node.value
        if (
            isinstance(value, ast.Call)
            and isinstance(value.func, ast.Name)
            and value.func.id == "frozenset"
            and len(value.args) == 1
        ):
            value = value.args[0]
        return frozenset(ast.literal_eval(value))
    raise ModulePolicyError("DISABLED_AUTO_INSTALL_MODULES is missing")


def dependency_closure_holds(
    root: Path, modules: set[str], native_bridges: set[str]
) -> set[str]:
    dependencies = {
        module: set(
            load_manifest(root / "addons_oca" / module / "__manifest__.py").get(
                "depends"
            )
            or []
        )
        for module in modules
    }
    held: set[str] = set()
    changed = True
    while changed:
        changed = False
        for module, module_dependencies in dependencies.items():
            if module in held:
                continue
            if module_dependencies.intersection(native_bridges | held):
                held.add(module)
                changed = True
    return held


def validate(root: Path = ROOT) -> list[str]:
    policy = load_yaml(root / POLICY.relative_to(ROOT))
    if policy.get("schema_version") != 1:
        raise ModulePolicyError("unsupported module-policy schema")

    pins = load_pins(root / "addons_oca" / "pins.yml")
    non_default_pins = {
        pin["module"]
        for pin in pins
        if pin["distribution_tier"] in {"optional", "held"}
    }
    policy_disabled = set(policy.get("disable_auto_install") or [])
    expected_guard = policy_disabled | non_default_pins
    actual_guard = set(
        frozen_guard_modules(
            root
            / "addons_a1"
            / "a1_suite_accounting_lockdown"
            / "models"
            / "ir_module_module.py"
        )
    )
    if actual_guard != expected_guard:
        raise ModulePolicyError(
            "runtime auto-install guard drift: "
            f"guard-only={sorted(actual_guard - expected_guard)} "
            f"policy-only={sorted(expected_guard - actual_guard)}"
        )

    forbidden = set(policy.get("forbidden_oca_modules") or [])
    admitted_forbidden = forbidden.intersection(pin["module"] for pin in pins)
    if admitted_forbidden:
        raise ModulePolicyError(
            f"finance/valuation modules entered the OCA lock: {sorted(admitted_forbidden)}"
        )

    core_pack = load_manifest(
        root
        / "addons_a1"
        / "a1_suite_pack_core_operations"
        / "__manifest__.py"
    )
    default_pack = load_manifest(
        root
        / "addons_a1"
        / "a1_suite_pack_sales_procurement_warehouse"
        / "__manifest__.py"
    )
    optional_pack = load_manifest(
        root
        / "addons_a1"
        / "a1_suite_pack_sales_procurement_warehouse_optional"
        / "__manifest__.py"
    )
    manufacturing_pack = load_manifest(
        root
        / "addons_a1"
        / "a1_suite_pack_manufacturing"
        / "__manifest__.py"
    )
    quality_optional_pack = load_manifest(
        root
        / "addons_a1"
        / "a1_suite_pack_manufacturing_quality_optional"
        / "__manifest__.py"
    )
    project_service_pack = load_manifest(
        root
        / "addons_a1"
        / "a1_suite_pack_project_service"
        / "__manifest__.py"
    )
    project_service_optional_pack = load_manifest(
        root
        / "addons_a1"
        / "a1_suite_pack_project_service_optional"
        / "__manifest__.py"
    )
    barcode_optional_pack = load_manifest(
        root
        / "addons_a1"
        / "a1_suite_pack_barcode_optional"
        / "__manifest__.py"
    )
    stock_guard = load_manifest(
        root
        / "addons_a1"
        / "a1_suite_stock_account_lockdown"
        / "__manifest__.py"
    )
    core_dependencies = set(core_pack.get("depends") or [])
    default_dependencies = set(default_pack.get("depends") or [])
    optional_dependencies = set(optional_pack.get("depends") or [])
    manufacturing_dependencies = set(manufacturing_pack.get("depends") or [])
    quality_optional_dependencies = set(quality_optional_pack.get("depends") or [])
    project_service_dependencies = set(project_service_pack.get("depends") or [])
    project_service_optional_dependencies = set(
        project_service_optional_pack.get("depends") or []
    )
    barcode_optional_dependencies = set(barcode_optional_pack.get("depends") or [])

    core_pins = {
        pin["module"]: pin for pin in pins if pin["pack"] == "core-operations"
    }
    expected_default_core = {
        "auth_session_timeout",
        "base_exception",
        "base_location",
        "base_tier_validation",
        "queue_job",
        "report_xlsx",
        "web_responsive",
    }
    default_core = {
        name
        for name, pin in core_pins.items()
        if pin["distribution_tier"] == "default"
    }
    optional_core = {
        name
        for name, pin in core_pins.items()
        if pin["distribution_tier"] == "optional"
    }
    if default_core != expected_default_core or optional_core != {"auditlog"}:
        raise ModulePolicyError(
            "unexpected core operations pack: "
            f"default={sorted(default_core)} optional={sorted(optional_core)}"
        )
    if any(
        pin["maturity"] in {"Alpha", "Beta"}
        for name, pin in core_pins.items()
        if name in default_core
    ):
        raise ModulePolicyError("prerelease OCA module entered the default core pack")

    sales_pins = {
        pin["module"]: pin
        for pin in pins
        if pin["pack"] == "sales-procurement-warehouse"
    }
    default_sales = {
        name
        for name, pin in sales_pins.items()
        if pin["distribution_tier"] == "default"
    }
    optional_sales = {
        name
        for name, pin in sales_pins.items()
        if pin["distribution_tier"] == "optional"
    }
    declared_held_sales = {
        name
        for name, pin in sales_pins.items()
        if pin["distribution_tier"] == "held"
    }
    if default_sales != {"purchase_security", "stock_warehouse_calendar"}:
        raise ModulePolicyError(f"unexpected default sales pack: {sorted(default_sales)}")

    native_bridges = set(policy.get("native_valuation_bridges") or [])
    if native_bridges != {"purchase_stock", "sale_stock", "stock_account"}:
        raise ModulePolicyError("native valuation bridge policy is incomplete")
    guarded_bridges = policy.get("guarded_native_bridges") or {}
    expected_guarded_bridges = {
        bridge: "a1_suite_stock_account_lockdown" for bridge in native_bridges
    }
    if guarded_bridges != expected_guarded_bridges:
        raise ModulePolicyError("native valuation bridge guard mapping is incomplete")
    held_reasons = policy.get("held_module_reasons") or {}
    if not isinstance(held_reasons, dict) or not all(
        isinstance(reason, str) and reason.strip() for reason in held_reasons.values()
    ):
        raise ModulePolicyError("every held OCA module requires an exact reason")
    held = dependency_closure_holds(
        root,
        optional_sales | declared_held_sales,
        native_bridges | declared_held_sales,
    )
    if not held.issubset(declared_held_sales):
        raise ModulePolicyError(
            "held dependency-closure drift: "
            f"derived-but-not-held={sorted(held - declared_held_sales)}"
        )
    declared_held = {
        pin["module"] for pin in pins if pin["distribution_tier"] == "held"
    }
    if declared_held != set(held_reasons):
        raise ModulePolicyError(
            "declared hold drift: "
            f"pin-only={sorted(declared_held - set(held_reasons))} "
            f"policy-only={sorted(set(held_reasons) - declared_held)}"
        )
    pin_hold_reasons = {
        pin["module"]: pin.get("hold_reason")
        for pin in pins
        if pin["module"] in declared_held
    }
    if pin_hold_reasons != held_reasons:
        raise ModulePolicyError("source-lock and module-policy hold reasons differ")
    safe_optional = optional_sales

    manufacturing_pins = {
        pin["module"]: pin
        for pin in pins
        if pin["pack"] == "manufacturing-quality"
    }
    default_manufacturing = {
        name
        for name, pin in manufacturing_pins.items()
        if pin["distribution_tier"] == "default"
    }
    optional_manufacturing = set(manufacturing_pins) - default_manufacturing
    expected_default_manufacturing = {
        "mrp_bom_tracking",
        "mrp_warehouse_calendar",
    }
    if default_manufacturing != expected_default_manufacturing:
        raise ModulePolicyError(
            "unexpected default manufacturing pack: "
            f"{sorted(default_manufacturing)}"
        )
    if optional_manufacturing != {"quality_control_oca"}:
        raise ModulePolicyError(
            "unexpected optional quality pack: "
            f"{sorted(optional_manufacturing)}"
        )

    project_service_pins = {
        pin["module"]: pin for pin in pins if pin["pack"] == "project-service"
    }
    default_project_service = {
        name
        for name, pin in project_service_pins.items()
        if pin["distribution_tier"] == "default"
    }
    optional_project_service = {
        name
        for name, pin in project_service_pins.items()
        if pin["distribution_tier"] == "optional"
    }
    held_project_service = {
        name
        for name, pin in project_service_pins.items()
        if pin["distribution_tier"] == "held"
    }
    expected_default_project_service = {
        "base_territory",
        "fieldservice",
        "helpdesk_mgmt",
    }
    expected_optional_project_service = {
        "fieldservice_calendar",
        "fieldservice_kanban_info",
        "helpdesk_product",
        "helpdesk_type",
        "project_key",
        "project_milestone_status",
        "project_pivot",
        "project_task_code",
        "project_task_description_template",
    }
    expected_held_project_service = {
        "fieldservice_portal",
        "fieldservice_recurring",
    }
    if default_project_service != expected_default_project_service:
        raise ModulePolicyError(
            "unexpected default project/service pack: "
            f"{sorted(default_project_service)}"
        )
    if optional_project_service != expected_optional_project_service:
        raise ModulePolicyError(
            "unexpected optional project/service pack: "
            f"{sorted(optional_project_service)}"
        )
    if held_project_service != expected_held_project_service:
        raise ModulePolicyError(
            "unexpected held project/service modules: "
            f"{sorted(held_project_service)}"
        )

    barcode_pins = {
        pin["module"]: pin for pin in pins if pin["pack"] == "barcode"
    }
    expected_optional_barcode = {
        "barcodes_generator_abstract",
        "barcodes_generator_product",
    }
    if set(barcode_pins) != expected_optional_barcode:
        raise ModulePolicyError(
            f"unexpected barcode pack: {sorted(barcode_pins)}"
        )
    if any(
        pin["distribution_tier"] != "optional" or pin["maturity"] != "Beta"
        for pin in barcode_pins.values()
    ):
        raise ModulePolicyError("barcode modules must remain explicit Beta options")

    documents_sign_pins = {
        pin["module"]: pin for pin in pins if pin["pack"] == "documents-sign"
    }
    if set(documents_sign_pins) != {"sign_oca"}:
        raise ModulePolicyError(
            f"unexpected documents/sign pack: {sorted(documents_sign_pins)}"
        )
    sign_pin = documents_sign_pins["sign_oca"]
    if sign_pin["distribution_tier"] != "held" or sign_pin["maturity"] != "Beta":
        raise ModulePolicyError("sign_oca must remain held and classified Beta")

    core_oca_dependencies = core_dependencies.intersection(core_pins)
    if core_oca_dependencies != default_core:
        raise ModulePolicyError(
            "core operations pack OCA dependency drift: "
            f"{sorted(core_oca_dependencies)}"
        )

    pinned_modules = set(sales_pins)
    default_oca_dependencies = default_dependencies.intersection(pinned_modules)
    optional_oca_dependencies = optional_dependencies.intersection(pinned_modules)
    if default_oca_dependencies != default_sales:
        raise ModulePolicyError(
            f"default pack OCA dependency drift: {sorted(default_oca_dependencies)}"
        )
    if optional_oca_dependencies != safe_optional:
        raise ModulePolicyError(
            f"optional pack OCA dependency drift: {sorted(optional_oca_dependencies)}"
        )
    manufacturing_oca_dependencies = manufacturing_dependencies.intersection(
        manufacturing_pins
    )
    quality_oca_dependencies = quality_optional_dependencies.intersection(
        manufacturing_pins
    )
    if manufacturing_oca_dependencies != default_manufacturing:
        raise ModulePolicyError(
            "manufacturing pack OCA dependency drift: "
            f"{sorted(manufacturing_oca_dependencies)}"
        )
    if quality_oca_dependencies != optional_manufacturing:
        raise ModulePolicyError(
            "optional quality pack OCA dependency drift: "
            f"{sorted(quality_oca_dependencies)}"
        )
    project_service_oca_dependencies = project_service_dependencies.intersection(
        project_service_pins
    )
    project_service_optional_oca_dependencies = (
        project_service_optional_dependencies.intersection(project_service_pins)
    )
    if project_service_oca_dependencies != default_project_service:
        raise ModulePolicyError(
            "project/service pack OCA dependency drift: "
            f"{sorted(project_service_oca_dependencies)}"
        )
    if project_service_optional_oca_dependencies != optional_project_service:
        raise ModulePolicyError(
            "optional project/service pack OCA dependency drift: "
            f"{sorted(project_service_optional_oca_dependencies)}"
        )
    barcode_optional_oca_dependencies = barcode_optional_dependencies.intersection(
        barcode_pins
    )
    if barcode_optional_oca_dependencies != expected_optional_barcode:
        raise ModulePolicyError(
            "optional barcode pack OCA dependency drift: "
            f"{sorted(barcode_optional_oca_dependencies)}"
        )
    if "a1_suite_accounting_lockdown" not in default_dependencies:
        raise ModulePolicyError("default operations pack lacks accounting lockdown")
    if "a1_suite_stock_account_lockdown" not in default_dependencies:
        raise ModulePolicyError("default operations pack lacks stock accounting lockdown")
    if "a1_suite_pack_sales_procurement_warehouse" not in optional_dependencies:
        raise ModulePolicyError("optional operations pack lacks the stable base profile")
    if "a1_suite_pack_sales_procurement_warehouse" not in manufacturing_dependencies:
        raise ModulePolicyError("manufacturing pack lacks the guarded operations profile")
    if "a1_suite_pack_manufacturing" not in quality_optional_dependencies:
        raise ModulePolicyError("optional quality pack lacks the manufacturing profile")
    if "a1_suite_pack_core_operations" not in project_service_dependencies:
        raise ModulePolicyError("project/service pack lacks the stable core profile")
    if (
        "a1_suite_pack_project_service"
        not in project_service_optional_dependencies
    ):
        raise ModulePolicyError(
            "optional project/service pack lacks the stable base profile"
        )
    if (
        "a1_suite_pack_sales_procurement_warehouse"
        not in barcode_optional_dependencies
    ):
        raise ModulePolicyError(
            "optional barcode pack lacks the guarded warehouse profile"
        )
    if not {"hr_timesheet", "project"}.issubset(project_service_dependencies):
        raise ModulePolicyError("project/service pack lacks Community operations")
    expected_community_manufacturing = {"maintenance", "mrp", "repair"}
    if not expected_community_manufacturing.issubset(manufacturing_dependencies):
        raise ModulePolicyError("manufacturing pack lacks Community operations")
    all_pack_dependencies = (
        core_dependencies
        | default_dependencies
        | optional_dependencies
        | manufacturing_dependencies
        | quality_optional_dependencies
        | project_service_dependencies
        | project_service_optional_dependencies
        | barcode_optional_dependencies
    )
    if native_bridges.intersection(all_pack_dependencies):
        raise ModulePolicyError("an A1 operations pack directly installs native valuation")
    if declared_held.intersection(all_pack_dependencies):
        raise ModulePolicyError("a held module entered an A1 pack")
    if "stock_account" not in policy_disabled:
        raise ModulePolicyError("stock_account must remain auto-install-disabled")
    if not native_bridges.issubset(policy_disabled):
        raise ModulePolicyError("every guarded native bridge must be auto-install-disabled")
    if not {"mrp_account", "quality_control_oca"}.issubset(policy_disabled):
        raise ModulePolicyError("manufacturing finance and optional quality guards are incomplete")
    if not expected_optional_barcode.issubset(policy_disabled):
        raise ModulePolicyError("optional barcode auto-install guards are incomplete")
    if "sign_oca" not in policy_disabled:
        raise ModulePolicyError("held Sign candidate must remain auto-install-disabled")
    stock_guard_dependencies = set(stock_guard.get("depends") or [])
    expected_stock_guard_dependencies = native_bridges | {
        "a1_suite_accounting_lockdown"
    }
    if stock_guard_dependencies != expected_stock_guard_dependencies:
        raise ModulePolicyError(
            "stock accounting lockdown dependency drift: "
            f"{sorted(stock_guard_dependencies)}"
        )
    allowed_accounting = policy.get("allowed_accounting_dependencies") or {}
    if allowed_accounting.get("stock_account") != "a1_suite_stock_account_lockdown":
        raise ModulePolicyError("stock_account lacks its required A1 companion")

    return [
        f"runtime guard synchronized ({len(actual_guard)} modules)",
        f"core operations pins classified ({len(default_core)} default, {len(optional_core)} optional)",
        f"sales/procurement/warehouse pins classified ({len(default_sales)} default, {len(safe_optional)} optional, {len(declared_held_sales)} held)",
        f"manufacturing/quality pins classified ({len(default_manufacturing)} default, {len(optional_manufacturing)} optional)",
        f"project/service pins classified ({len(default_project_service)} default, {len(optional_project_service)} optional, {len(held_project_service)} held)",
        f"barcode pins classified (0 default, {len(expected_optional_barcode)} optional)",
        "documents/sign pins classified (0 default, 0 optional, 1 held)",
        "known finance and valuation modules rejected",
        "native stock bridges admitted only through the certified A1 lockdown",
    ]


def main() -> int:
    try:
        messages = validate()
    except (ModulePolicyError, OSError, yaml.YAMLError) as exc:
        print(f"[oca-policy] FAIL {exc}")
        return 1
    for message in messages:
        print(f"[oca-policy] PASS {message}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
