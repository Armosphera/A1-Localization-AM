from __future__ import annotations

import ast
import copy
from pathlib import Path

import pytest
import yaml

from scripts import validate_oca_module_policy as module_policy


ROOT = Path(__file__).resolve().parents[1]


def test_current_oca_module_policy_is_synchronized():
    messages = module_policy.validate(ROOT)

    assert any("core operations pins classified (7 default, 1 optional)" in message for message in messages)
    assert any("2 default, 8 optional, 7 held" in message for message in messages)
    assert any("2 default, 1 optional" in message for message in messages)
    assert any("3 default, 9 optional, 2 held" in message for message in messages)
    assert any("barcode pins classified (0 default, 2 optional)" in message for message in messages)
    assert any(
        "documents/sign pins classified (0 default, 0 optional, 1 held)" in message
        for message in messages
    )
    assert any("bridges admitted only" in message for message in messages)


def test_guard_parser_reads_the_frozen_module_set():
    modules = module_policy.frozen_guard_modules()

    assert "stock_account" in modules
    assert "purchase_request" in modules
    assert "sale_order_type" in modules
    assert "mrp_account" in modules
    assert "quality_control_oca" in modules
    assert "base_revision" in modules
    assert "fieldservice_portal" in modules
    assert "fieldservice_recurring" in modules
    assert "barcodes_generator_abstract" in modules
    assert "barcodes_generator_product" in modules
    assert "sign_oca" in modules


def test_policy_rejects_a_known_finance_module_in_the_pin_inventory(
    tmp_path, monkeypatch
):
    root = tmp_path
    (root / "release").mkdir()
    (root / "addons_oca").mkdir()
    policy = yaml.safe_load(module_policy.POLICY.read_text(encoding="utf-8"))
    (root / "release" / "module_policy.yml").write_text(
        yaml.safe_dump(policy), encoding="utf-8"
    )

    pins = copy.deepcopy(module_policy.load_pins())
    forbidden = copy.deepcopy(pins[0])
    forbidden["module"] = "purchase_auto_bill_on_receipt"
    pins.append(forbidden)
    monkeypatch.setattr(module_policy, "load_pins", lambda _path: pins)
    monkeypatch.setattr(
        module_policy,
        "frozen_guard_modules",
        lambda _path: frozenset(policy["disable_auto_install"])
        | {
            pin["module"]
            for pin in pins
            if pin["distribution_tier"] in {"optional", "held"}
        },
    )

    with pytest.raises(module_policy.ModulePolicyError, match="finance/valuation"):
        module_policy.validate(root)


def test_operations_packs_do_not_install_native_valuation_bridges():
    core_manifest = ast.literal_eval(module_policy.CORE_PACK.read_text(encoding="utf-8"))
    default_manifest = ast.literal_eval(module_policy.DEFAULT_PACK.read_text(encoding="utf-8"))
    optional_manifest = ast.literal_eval(module_policy.OPTIONAL_PACK.read_text(encoding="utf-8"))
    manufacturing_manifest = ast.literal_eval(
        module_policy.MANUFACTURING_PACK.read_text(encoding="utf-8")
    )
    quality_manifest = ast.literal_eval(
        module_policy.QUALITY_OPTIONAL_PACK.read_text(encoding="utf-8")
    )
    project_service_manifest = ast.literal_eval(
        module_policy.PROJECT_SERVICE_PACK.read_text(encoding="utf-8")
    )
    project_service_optional_manifest = ast.literal_eval(
        module_policy.PROJECT_SERVICE_OPTIONAL_PACK.read_text(encoding="utf-8")
    )
    barcode_optional_manifest = ast.literal_eval(
        module_policy.BARCODE_OPTIONAL_PACK.read_text(encoding="utf-8")
    )
    dependencies = (
        set(core_manifest["depends"])
        | set(default_manifest["depends"])
        | set(optional_manifest["depends"])
        | set(manufacturing_manifest["depends"])
        | set(quality_manifest["depends"])
        | set(project_service_manifest["depends"])
        | set(project_service_optional_manifest["depends"])
        | set(barcode_optional_manifest["depends"])
    )

    assert not dependencies.intersection({"purchase_stock", "sale_stock", "stock_account"})
    assert "auth_session_timeout" in core_manifest["depends"]
    assert "a1_suite_accounting_lockdown" in default_manifest["depends"]
    assert "a1_suite_stock_account_lockdown" in default_manifest["depends"]
    assert "mrp" in manufacturing_manifest["depends"]
    assert "mrp_account" not in manufacturing_manifest["depends"]
    assert "quality_control_oca" in quality_manifest["depends"]
    assert "fieldservice" in project_service_manifest["depends"]
    assert "helpdesk_mgmt" in project_service_manifest["depends"]
    assert "fieldservice_portal" not in project_service_optional_manifest["depends"]
    assert "fieldservice_recurring" not in project_service_optional_manifest["depends"]
    assert "barcodes_generator_product" in barcode_optional_manifest["depends"]
    assert (
        "a1_suite_pack_sales_procurement_warehouse"
        in barcode_optional_manifest["depends"]
    )
    held = set(module_policy.load_yaml(module_policy.POLICY)["held_module_reasons"])
    assert not dependencies.intersection(held)


def test_stock_bridge_is_admitted_only_through_the_lockdown():
    manifest = ast.literal_eval(module_policy.STOCK_GUARD.read_text(encoding="utf-8"))

    assert set(manifest["depends"]) == {
        "a1_suite_accounting_lockdown",
        "purchase_stock",
        "sale_stock",
        "stock_account",
    }


def test_native_valuation_dependency_closure_matches_documented_holds():
    policy = module_policy.load_yaml(module_policy.POLICY)
    pins = {
        pin["module"]
        for pin in module_policy.load_pins()
        if pin["pack"] == "sales-procurement-warehouse"
        and pin["distribution_tier"] in {"optional", "held"}
    }

    held = module_policy.dependency_closure_holds(
        ROOT,
        pins,
        set(policy["native_valuation_bridges"])
        | set(policy["held_module_reasons"]),
    )

    assert held.issubset(set(policy["held_module_reasons"]))
    assert "base_revision" in policy["held_module_reasons"]
    assert "sale_order_revision" in held
