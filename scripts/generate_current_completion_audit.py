#!/usr/bin/env python3
"""Render the current A1 completion, parity, gate, and handoff surfaces."""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

import yaml


class CompletionAuditError(ValueError):
    """Raised when repository evidence is missing or internally inconsistent."""


OUTPUT_PATHS = (
    "docs/CURRENT_COMPLETION_AUDIT.md",
    "PARITY.md",
    "GATES.md",
    "docs/HANDOFF.md",
)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise CompletionAuditError(message)


def _read_json(root: Path, relative: str) -> dict[str, Any]:
    path = root / relative
    _require(path.is_file() and not path.is_symlink(), f"required JSON evidence is missing: {relative}")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CompletionAuditError(f"invalid JSON evidence: {relative}: {exc}") from exc
    _require(isinstance(value, dict), f"JSON evidence must be an object: {relative}")
    return value


def _read_yaml(root: Path, relative: str) -> dict[str, Any]:
    path = root / relative
    _require(path.is_file() and not path.is_symlink(), f"required YAML evidence is missing: {relative}")
    try:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise CompletionAuditError(f"invalid YAML evidence: {relative}: {exc}") from exc
    _require(isinstance(value, dict), f"YAML evidence must be a mapping: {relative}")
    return value


def _csv(values: list[str]) -> str:
    return ", ".join(f"`{value}`" for value in values)


def load_state(root: Path) -> dict[str, Any]:
    identity = _read_json(root, "data/governance/product_identity.json")
    matrix = _read_json(root, "data/governance/odoo_install_matrix_v0.8.json")
    coverage = _read_json(root, "i18n/coverage.json")
    completion_path = root / "data/review/translation_h2_completion.json"
    translation_h2_complete = completion_path.is_file() and not completion_path.is_symlink()
    translation_h2 = _read_json(
        root,
        "data/review/translation_h2_completion.json"
        if translation_h2_complete
        else "data/review/translation_h2_manifest.json",
    )
    decision = _read_json(root, "data/release/rc1_go_no_go_decision_record.json")
    runtime = _read_json(root, "data/release/rc1_runtime_evidence_intake_20260710_190852_a1_runtime_uat.json")
    distribution = _read_json(root, "data/governance/distribution_bundle_policy.json")
    source_modes = _read_json(root, "data/governance/armsoft_source_modes_v1.json")
    coa_candidate = _read_json(root, "data/processed/arlis_39n_coa_candidate_manifest.json")
    coa_validation = _read_json(root, "data/processed/arlis_39n_coa_candidate_validation.json")
    voice = _read_json(root, "packaging/voice_stt_linux/lock.json")
    pins = _read_yaml(root, "addons_oca/pins.yml")
    armsoft = _read_yaml(root, "release/armsoft_mirror_development.yml")
    copilot = _read_yaml(root, "release/copilot_gateway_development.yml")
    whatsapp = _read_yaml(root, "release/whatsapp_bridge_development.yml")
    whatsapp_contract_path = root / "data/governance/whatsapp_cloud_api_contract_v1.json"
    whatsapp_contract = _read_json(root, "data/governance/whatsapp_cloud_api_contract_v1.json")
    whatsapp_contract_sha256 = hashlib.sha256(whatsapp_contract_path.read_bytes()).hexdigest()
    whatsapp_linux_lock_path = root / "packaging/whatsapp_linux_cert/lock.json"
    whatsapp_linux_lock = _read_json(root, "packaging/whatsapp_linux_cert/lock.json")
    whatsapp_linux_lock_sha256 = hashlib.sha256(whatsapp_linux_lock_path.read_bytes()).hexdigest()
    a1_agent_version = (root / "services/a1_agent/VERSION").read_text(encoding="ascii").strip()
    _require(a1_agent_version == "0.1.1", "A1 operational-agent version is not the reviewed release candidate")
    whatsapp_version = (root / "services/a1_whatsapp_bridge/VERSION").read_text(encoding="ascii").strip()
    _require(whatsapp_version == "0.1.0", "WhatsApp bridge version is not the reviewed development candidate")

    version_path = root / "VERSION"
    _require(version_path.is_file(), "VERSION is missing")
    version = version_path.read_text(encoding="utf-8").strip()
    product = identity.get("public_attribution")
    _require(product == "A1 Suite, built on Odoo Community 19", "current public attribution is not canonical")
    _require(matrix.get("odoo_major_version") == "19.0", "install matrix is not for Odoo Community 19")
    baseline_version = decision.get("release")
    _require(isinstance(baseline_version, str) and baseline_version, "immutable baseline version is missing")
    _require(runtime.get("release") == baseline_version, "v1 decision and runtime intake do not match")
    _require(decision.get("decision") == "go", "immutable v1 baseline is not recorded as GO")
    _require(runtime.get("result") == "pass", "immutable v1 runtime intake did not pass")

    totals = coverage.get("totals")
    _require(isinstance(totals, dict), "translation totals are missing")
    required_total_keys = {
        "a1_modules",
        "coverage_percent",
        "missing",
        "modules",
        "oca_modules",
        "odoo_modules",
        "terms",
        "translated",
    }
    _require(required_total_keys <= totals.keys(), "translation totals are incomplete")
    _require(
        totals["modules"] == totals["a1_modules"] + totals["oca_modules"] + totals["odoo_modules"],
        "translation module counts do not reconcile",
    )
    _require(totals["terms"] == totals["translated"] + totals["missing"], "translation terms do not reconcile")
    _require(bool(coverage.get("structurally_complete")) == (totals["missing"] == 0), "structural status is inconsistent")
    _require(
        bool(coverage.get("production_ready")) == (coverage.get("review_pending") == 0 and totals["missing"] == 0),
        "translation production status is inconsistent",
    )
    if translation_h2_complete:
        _require(
            translation_h2.get("status") == "PASS_H2_COMPLETE"
            and translation_h2.get("release_effect") == "PASS"
            and translation_h2.get("human_review_required") is False
            and translation_h2.get("automated_qa_is_h2_approval") is False
            and translation_h2.get("catalog_review_state_applied") is True
            and translation_h2.get("production_translation_approved") is True
            and translation_h2.get("translation_content_changed")
            is (translation_h2.get("schema_version") == 2),
            "translation H2 completion evidence is invalid",
        )
        if translation_h2.get("schema_version") == 2:
            _require(
                translation_h2.get("mechanical_content_delta_applied") is True
                and translation_h2.get("mechanical_delta_count") == 20,
                "translation H2 mechanical delta evidence is invalid",
            )
        _require(
            translation_h2.get("graph_sha256") == coverage.get("graph_sha256")
            and translation_h2.get("exact_graph_review_pending_occurrences") == 0
            and coverage.get("review_pending") == 0
            and coverage.get("production_ready") is True,
            "translation H2 completion is not bound to the production-ready graph",
        )
        _require(
            translation_h2.get("total_approved_decisions")
            == translation_h2.get("carryforward_covered_decisions")
            + translation_h2.get("newly_approved_decisions")
            and translation_h2.get("total_approved_occurrences")
            == translation_h2.get("carryforward_covered_occurrences")
            + translation_h2.get("newly_approved_occurrences"),
            "translation H2 completion counts do not reconcile",
        )
        translation_h2 = {
            **translation_h2,
            "decision_count": 0,
            "occurrence_count": 0,
            "deduplication_savings": translation_h2["total_approved_occurrences"]
            - translation_h2["total_approved_decisions"],
        }
    else:
        _require(
            translation_h2.get("status") == "PENDING_HUMAN_H2"
            and translation_h2.get("release_effect") == "HOLD"
            and translation_h2.get("human_review_required") is True
            and translation_h2.get("automated_qa_is_h2_approval") is False,
            "translation H2 packet over-claims its gate state",
        )
        _require(translation_h2.get("graph_sha256") == coverage.get("graph_sha256"), "translation H2 graph identity drifted")
        _require(
            translation_h2.get("exact_graph_review_pending_occurrences") == coverage.get("review_pending")
            and translation_h2.get("occurrence_count", 0)
            + translation_h2.get("carryforward_covered_occurrences", 0)
            == coverage.get("review_pending"),
            "translation H2 uncovered and carried occurrences do not reconcile to coverage",
        )
        _require(
            isinstance(translation_h2.get("decision_count"), int)
            and 0 < translation_h2["decision_count"] <= translation_h2["occurrence_count"]
            and translation_h2.get("deduplication_savings")
            == translation_h2["occurrence_count"] - translation_h2["decision_count"],
            "translation H2 decision counts do not reconcile",
        )
    _require(
        isinstance(translation_h2.get("carryforward_covered_decisions"), int)
        and translation_h2["carryforward_covered_decisions"] > 0
        and isinstance(translation_h2.get("carryforward_manifest_sha256"), str)
        and len(translation_h2["carryforward_manifest_sha256"]) == 64,
        "translation H2 signed carry-forward evidence is incomplete",
    )

    install_order = matrix.get("install_order")
    optional_install_order = matrix.get("optional_install_order")
    _require(isinstance(install_order, list) and all(isinstance(item, str) for item in install_order), "invalid install order")
    _require(
        isinstance(optional_install_order, list) and all(isinstance(item, str) for item in optional_install_order),
        "invalid optional install order",
    )
    _require(len(install_order) == len(set(install_order)), "default A1 install order contains duplicates")
    _require(len(optional_install_order) == len(set(optional_install_order)), "optional A1 install order contains duplicates")
    _require(not set(install_order) & set(optional_install_order), "default and optional A1 modules overlap")
    _require(totals["a1_modules"] == len(install_order), "exact graph and default A1 module counts differ")

    certified_modules = pins.get("certified_modules")
    _require(isinstance(certified_modules, list) and certified_modules, "OCA certification lock is empty")
    tiers = Counter()
    maturities = Counter()
    packs = Counter()
    for record in certified_modules:
        _require(isinstance(record, dict), "OCA certification entry must be a mapping")
        tier = record.get("distribution_tier")
        _require(tier in {"default", "optional", "held"}, f"invalid OCA distribution tier: {tier}")
        _require(isinstance(record.get("commit"), str) and len(record["commit"]) == 40, "OCA commit must be exact")
        tiers[tier] += 1
        maturities[str(record.get("maturity"))] += 1
        packs[str(record.get("pack"))] += 1
    _require(tiers["default"] == totals["oca_modules"], "exact graph and default OCA module counts differ")

    modes = source_modes.get("modes")
    _require(isinstance(modes, dict), "Armsoft source mode registry is missing modes")
    _require(set(modes) == {"file_import", "database_mirror", "online_api", "hybrid"}, "Armsoft mode set is incomplete")
    _require(
        source_modes.get("global_invariants", {}).get("silent_failover") is False,
        "Armsoft source mode policy must forbid silent failover",
    )
    _require(
        source_modes.get("global_invariants", {}).get("native_odoo_accounting_writes") is False,
        "Armsoft source mode policy must forbid native accounting writes",
    )
    _require(
        coa_candidate.get("schema_version") == 2
        and coa_candidate.get("parser_version") == 2
        and coa_candidate.get("source_act_number") == "N 39-Ն"
        and coa_candidate.get("version_code") == "ARLIS-39N-2026"
        and coa_candidate.get("candidate_row_count") == 961
        and coa_candidate.get("unique_account_code_count") == 959
        and coa_candidate.get("review_item_count") == 11
        and coa_candidate.get("class_coverage") == [str(value) for value in range(1, 10)]
        and coa_candidate.get("promotion_status")
        == "blocked_pending_clean_finance_review_and_hash_bound_signature",
        "full ARLIS COA candidate evidence is incomplete or over-claims promotion",
    )
    _require(
        coa_validation.get("status") == "needs_fix"
        and coa_validation.get("row_count") == coa_candidate["candidate_row_count"]
        and coa_validation.get("unique_account_code_count") == coa_candidate["unique_account_code_count"]
        and coa_validation.get("source_document_sha256") == coa_candidate.get("input_sha256")
        and coa_validation.get("input_sha256") == coa_candidate.get("candidate_csv_sha256"),
        "ARLIS COA candidate validation is not bound to the exact blocked candidate",
    )
    _require(armsoft.get("release_boundary", {}).get("production_approved") is False, "Armsoft development lock changed unexpectedly")
    online_candidate = armsoft.get("connector", {}).get("online_api_candidate", {})
    _require(
        online_candidate.get("atomic_signed_inbox_present") is True
        and online_candidate.get("inbox_schema_version") == "1.0"
        and online_candidate.get("inbox_publication_atomic") is True
        and online_candidate.get("inbox_projection_created") is False
        and online_candidate.get("verified_raw_reconstruction") is True
        and online_candidate.get("source_neutral_staging_present") is True
        and online_candidate.get("staged_dataset_count") == 5
        and online_candidate.get("analytics_only_dataset_count") == 4
        and online_candidate.get("quarantined_dataset_count") == 4
        and online_candidate.get("online_target_table_inventory_count") == 17
        and online_candidate.get("cross_dataset_reference_controls") is True
        and online_candidate.get("financial_reconciliation_present") is False
        and online_candidate.get("acquisition_state_repository_present") is True
        and online_candidate.get("acquisition_cursor_advances_after_signed_inbox_only") is True
        and online_candidate.get("scheduler_present") is True
        and online_candidate.get("scheduler_runtime") == "a1_armsoft_mirror.enqueue_daily_online_from_env"
        and online_candidate.get("scheduler_enabled_by_default") is False
        and online_candidate.get("scheduler_activation_marker_required") is True
        and online_candidate.get("scheduler_acquisition_only") is True
        and online_candidate.get("scheduler_secret_free_enqueue") is True
        and online_candidate.get("scheduler_worker_secret_isolated") is True
        and online_candidate.get("production_cursor_repository_present") is False
        and online_candidate.get("cursor_repository_present") is False
        and online_candidate.get("publication_eligible") is False,
        "Armsoft online inbox boundary is incomplete or over-claimed",
    )
    copilot_linux = copilot.get("linux_certification", {})
    _require(
        copilot.get("release_boundary", {}).get("production_approved") is False
        and copilot_linux.get("status") == "pass_model_off_native_linux_matrix"
        and copilot_linux.get("platforms") == ["linux/amd64", "linux/arm64"]
        and copilot_linux.get("generic_value_free_evidence_present") is True
        and copilot_linux.get("provider_tuple_signed") is False
        and copilot_linux.get("production_enabled") is False
        and copilot.get("activation_gates", {}).get("all_currently_satisfied") is False,
        "Copilot Linux development evidence is incomplete or over-claimed",
    )
    whatsapp_runtime = whatsapp.get("runtime", {})
    whatsapp_boundary = whatsapp.get("release_boundary", {})
    whatsapp_activation = whatsapp.get("activation_gates", {})
    whatsapp_linux = whatsapp.get("linux_certification", {})
    whatsapp_engineering = whatsapp_contract.get("engineering_certification", {})
    _require(
        whatsapp.get("component") == "a1_whatsapp_bridge"
        and whatsapp.get("component_version") == whatsapp_version
        and whatsapp.get("status") == "development_candidate_provider_disabled"
        and whatsapp.get("contract", {}).get("sha256") == whatsapp_contract_sha256
        and whatsapp.get("contract", {}).get("graph_api_version") == "v25.0"
        and whatsapp_contract.get("component_version") == whatsapp_version
        and whatsapp_contract.get("default_posture", {}).get("provider_enabled") is False
        and whatsapp_runtime.get("public_tcp_listener") is False
        and whatsapp_runtime.get("webhook_transport") == "local_unix_socket"
        and whatsapp_runtime.get("model_required") is False
        and whatsapp_runtime.get("provider_enabled") is False
        and whatsapp_runtime.get("production_enabled") is False
        and whatsapp_activation.get("all_currently_satisfied") is False
        and whatsapp_activation.get("generic_native_linux_matrix") == "satisfied"
        and "customer_site_native_linux_runtime_certification"
        in whatsapp_activation.get("production_scope", [])
        and whatsapp_boundary.get("included_in_default_odoo_graph") is False
        and whatsapp_boundary.get("production_approved") is False
        and whatsapp_boundary.get("signed_activation_present") is False
        and whatsapp_engineering
        == {
            "generic_native_linux_matrix_required": True,
            "expected_platforms": ["linux/amd64", "linux/arm64"],
            "runtime_network_mode": "none",
            "synthetic_values_only": True,
            "model_operation_permitted": False,
            "provider_operation_permitted": False,
            "customer_site_certification_remains_separate": True,
            "generic_matrix_satisfies_customer_activation": False,
        }
        and whatsapp_linux.get("status") == "pass_model_off_native_linux_matrix"
        and whatsapp_linux.get("lock") == "packaging/whatsapp_linux_cert/lock.json"
        and whatsapp_linux.get("lock_sha256") == whatsapp_linux_lock_sha256
        and whatsapp_linux.get("runtime_tree_sha256") == whatsapp_linux_lock.get("runtime_tree_sha256")
        and isinstance(whatsapp_linux.get("matrix_receipt_sha256"), str)
        and len(whatsapp_linux["matrix_receipt_sha256"]) == 64
        and all(character in "0123456789abcdef" for character in whatsapp_linux["matrix_receipt_sha256"])
        and whatsapp_linux.get("platforms") == ["linux/amd64", "linux/arm64"]
        and whatsapp_linux.get("generic_value_free_evidence_present") is True
        and whatsapp_linux.get("build_network_used_for_pinned_inputs") is True
        and whatsapp_linux.get("runtime_network_operation_attempted") is False
        and whatsapp_linux.get("model_operation_attempted") is False
        and whatsapp_linux.get("provider_operation_attempted") is False
        and whatsapp_linux.get("credential_used") is False
        and whatsapp_linux.get("customer_data_used") is False
        and whatsapp_linux.get("private_data_emitted") is False
        and whatsapp_linux.get("provider_enabled") is False
        and whatsapp_linux.get("production_enabled") is False,
        "WhatsApp development evidence is incomplete or over-claimed",
    )

    provider_chain = voice.get("provider_chain")
    profiles = voice.get("model_profiles")
    _require(isinstance(provider_chain, list) and len(provider_chain) == 2, "voice provider chain must contain primary and fallback")
    _require(isinstance(profiles, list) and {item.get("role") for item in profiles} == {"primary", "fallback"}, "voice roles are incomplete")

    production_evidence = distribution.get("production_evidence")
    _require(isinstance(production_evidence, dict), "distribution production evidence policy is missing")
    tuple_relative = production_evidence.get("signed_release_tuple")
    _require(isinstance(tuple_relative, str) and tuple_relative, "signed release tuple path is missing")
    tuple_path = root / tuple_relative
    tuple_present = tuple_path.is_file() and not tuple_path.is_symlink()
    tuple_status = None
    tuple_valid = False
    if tuple_present:
        try:
            from scripts import a1_release_tuple
        except ModuleNotFoundError as exc:
            if exc.name != "scripts":
                raise
            import a1_release_tuple

        # A tuple that no longer matches the tree is a HOLD, not a crash.
        # Surfacing it as a hold keeps this generator usable on every branch
        # and working tree, while `make successor-tuple-validate` stays the
        # fail-closed promotion gate. Hard-failing here made the generated
        # surfaces unproducible whenever the tuple was stale, which blocked
        # routine work on a promotion-time condition.
        try:
            signed_tuple = a1_release_tuple.validate_tuple(root=root, tuple_path=tuple_path)
        except a1_release_tuple.A1ReleaseTupleError:
            tuple_status = None
        else:
            tuple_status = signed_tuple["body"]["status"]
            tuple_valid = True

    current_holds: list[str] = []
    if translation_h2.get("occurrence_count"):
        current_holds.append(
            f"{translation_h2['decision_count']:,} Armenian H2 reviewer decisions "
            f"covering {translation_h2['occurrence_count']:,} occurrences remain"
        )
    if not tuple_present:
        current_holds.append("the current signed release tuple is absent")
    elif not tuple_valid:
        current_holds.append(
            "the current signed release tuple does not match this exact source tree"
        )
    current_status = "HOLD" if current_holds else "READY FOR PROMOTION REVIEW"

    addon_manifests = sorted((root / "addons_a1").glob("*/__manifest__.py"))
    _require(addon_manifests, "no A1 addon manifests found")

    return {
        "a1_agent_version": a1_agent_version,
        "addon_manifest_count": len(addon_manifests),
        "armsoft": armsoft,
        "baseline_version": baseline_version,
        "coverage": coverage,
        "copilot": copilot,
        "coa_candidate": coa_candidate,
        "coa_validation": coa_validation,
        "current_holds": current_holds,
        "current_status": current_status,
        "decision": decision,
        "distribution": distribution,
        "identity": identity,
        "install_order": install_order,
        "matrix": matrix,
        "oca_maturities": dict(sorted(maturities.items())),
        "oca_packs": dict(sorted(packs.items())),
        "oca_tiers": dict(sorted(tiers.items())),
        "optional_install_order": optional_install_order,
        "pins": pins,
        "product": product,
        "runtime": runtime,
        "signed_tuple_path": tuple_relative,
        "signed_tuple_present": tuple_present,
        "signed_tuple_valid": tuple_valid,
        "signed_tuple_status": tuple_status,
        "source_modes": source_modes,
        "translation_h2": translation_h2,
        "translation_h2_complete": translation_h2_complete,
        "version": version,
        "voice": voice,
        "whatsapp": whatsapp,
        "whatsapp_contract": whatsapp_contract,
        "whatsapp_version": whatsapp_version,
    }


def _feature_rows(state: dict[str, Any]) -> list[tuple[str, str, str, str]]:
    modes = state["source_modes"]["modes"]
    if state["signed_tuple_present"] and state["signed_tuple_valid"]:
        platform_gate = (
            "The signed successor candidate is present and valid; clean-bundle install and clone-upgrade remain "
            "promotion-time gates."
        )
        distribution_gate = (
            "The v1.0.0 pilot artifact is immutable; the expanded current graph has a valid signed successor "
            "candidate, while a clean promotion run and exact-bundle runtime gates remain required."
        )
    else:
        platform_gate = "A clean install, clone-upgrade, and signed successor tuple are promotion-time gates."
        distribution_gate = (
            "The v1.0.0 pilot artifact is immutable; the expanded current graph needs its own clean promotion run "
            "and signed tuple."
        )
    if state["translation_h2_complete"]:
        h2_delivery = "PASS"
        h2_gate = (
            f"Exact owner-authorized H2 is complete: {state['translation_h2']['total_approved_decisions']:,} decisions / "
            f"{state['translation_h2']['total_approved_occurrences']:,} occurrences are applied; review pending is zero."
        )
    else:
        h2_delivery = "STRUCTURAL PASS"
        h2_gate = (
            f"H2 HOLD: signed exact-content carry-forward covers {state['translation_h2']['carryforward_covered_decisions']:,} decisions / "
            f"{state['translation_h2']['carryforward_covered_occurrences']:,} occurrences; {state['translation_h2']['decision_count']:,} human decisions / "
            f"{state['translation_h2']['occurrence_count']:,} occurrences remain in the loopback reviewer."
        )
    return [
        (
            "Odoo Community 19 platform and default A1/OCA graph",
            "IMPLEMENTED",
            platform_gate,
            "`data/governance/odoo_install_matrix_v0.8.json`, `addons_oca/pins.yml`",
        ),
        (
            "Armenian UI and PDF localization",
            h2_delivery,
            h2_gate,
            "`i18n/coverage.json`, `data/review/translation_h2_completion.json`, `data/review/translation_h2_carryforward_manifest.json`, `scripts/apply_translation_h2_receipt.py`",
        ),
        (
            "Armenian statutory COA reference and source mapping",
            "FULL EXTRACTION / H3 HOLD",
            f"The exact official candidate preserves {state['coa_candidate']['candidate_row_count']:,} rows / "
            f"{state['coa_candidate']['unique_account_code_count']:,} unique codes and "
            f"{state['coa_candidate']['review_item_count']} deterministic source-review items. The installed seed remains "
            "the nine reviewed classes until finance review and hash-bound promotion; this layer never becomes native Odoo accounting.",
            "`data/processed/arlis_39n_coa_candidate_manifest.json`, `scripts/promote_arlis_coa.py`, `addons_a1/a1_l10n_am_coa_reference`",
        ),
        (
            "External-finance import, immutable reporting ledger, and accounting lockdown",
            "IMPLEMENTED",
            "Customer-source reconciliation and approval remain mandatory; native accounting and valuation writes stay blocked.",
            "`addons_a1/a1_armsoft_import`, `addons_a1/a1_finance_reporting_readonly`, `addons_a1/a1_suite_accounting_lockdown`",
        ),
        (
            "Budgeting, rolling forecast, variance analysis, RBAC, and owner approval",
            "IMPLEMENTED",
            "Customer policy, dimensions, and activation UAT are deployment gates.",
            "`addons_a1/a1_suite_budgeting`, `docs/budgeting_cashflow_benchmark_and_contract.md`",
        ),
        (
            "Dynamic cash flow and familiar workbook intake",
            "IMPLEMENTED FOR FILE INTAKE",
            "Live Ameriabank read-only API is HOLD for bank agreement, exact API contract, sandbox tie-out, IP allowlist, and secret-store evidence.",
            "`addons_a1/a1_suite_dynamic_cashflow`, `docs/runbooks/ameriabank_readonly_onboarding.md`",
        ),
        (
            "Armsoft certified file import",
            "IMPLEMENTED",
            f"Mode status: `{modes['file_import']['availability']}`; every customer still needs an exact product/version profile and source reconciliation.",
            "`data/governance/armsoft_source_modes_v1.json`",
        ),
        (
            "Armsoft private read-only database mirror and drill-down trace",
            "OPTIONAL DEVELOPMENT CANDIDATE",
            f"Mode status: `{modes['database_mirror']['availability']}`; the value-free native `linux/amd64` and `linux/arm64` engineering matrix passes for the exact current connector tree. A dedicated least-privilege source principal, customer-bound native Linux and ODBC evidence, H2, reconciliation, and a signed connector tuple remain required.",
            "`release/armsoft_mirror_development.yml`, `docs/runbooks/armsoft_source_mirror_operations.md`",
        ),
        (
            "Armsoft online API and explicit hybrid control mode",
            "NON-PUBLISHING DEVELOPMENT CANDIDATES",
            f"API: `{modes['online_api']['availability']}` with an atomic signed raw-page inbox, receipt-only acquisition cursor, independent raw reconstruction, fail-closed source-neutral staging, and an owner-bound acquisition scheduler that is disabled until its activation marker is installed; hybrid: `{modes['hybrid']['availability']}`. Five datasets stage exact-identity candidates, four remain analytics-only, and four are quarantined for missing linkage keys. The enqueue service is network-isolated and secret-free; its worker is outbound-only and short-lived. Production cursor, mirror projection, reconciliation publication, and reporting activation remain disabled. No broad administrator account, silent fallback, or guessed nearest version is allowed.",
            "`docs/armsoft_connection_modes.md`, `data/governance/armsoft_source_modes_v1.json`",
        ),
        (
            "Sales, procurement, warehouse, manufacturing, quality, project, service, and barcode packs",
            "IMPLEMENTED / OPTIONAL BY PACK",
            "Only exact-pinned modules enter a profile; prerelease and held modules remain explicit customer fit-gap decisions.",
            "`addons_oca/pins.yml`, `docs/oca_parity_matrix.md`",
        ),
        (
            "Controlled documents and authenticated internal sign-off",
            "IMPLEMENTED BASELINE",
            "Not a qualified electronic signature or full collaborative DMS; external signers, OTP, certificates, and trust services remain held.",
            "`addons_a1/a1_suite_documents_sign`, `docs/a1_controlled_documents_sign.md`",
        ),
        (
            "Community AI copilot and Armenian accounting/tax legal RAG",
            "OPTIONAL IMPLEMENTATION",
            "The hardened local launcher and value-free model-off native `linux/amd64` and `linux/arm64` matrix pass. Production corpus, legal-answer evaluations, H2, reviewer approval, customer policy, and a signed provider tuple remain HOLD.",
            "`addons_a1/a1_suite_copilot`, `services/a1_copilot_gateway`, `release/copilot_gateway_development.yml`, `docs/legal_rag_governance.md`",
        ),
        (
            "Local multilingual A1 operational agent",
            "MODEL-OFF OPTIONAL IMPLEMENTATION",
            f"Version `{state['a1_agent_version']}` maps Armenian, English, Russian, and Arabic requests to exactly one typed Copilot capability. It rejects amount-only or ambiguous document identities, keeps Armsoft synchronization behind a separate owner-confirmed idempotent command, opens no listener, and inherits the Unix peer, company, user, role, and channel gates of the Copilot gateway.",
            "`services/a1_agent`, `docs/agents/A1_AGENT_POLICY.md`",
        ),
        (
            "Telegram copilot and multilingual voice channel",
            "IMPLEMENTED / CUSTOMER ACTIVATION HOLD",
            "The DM-only long-poll bridge binds every chat to an existing A1 actor, company, and role, calls the deterministic model-off agent, opens no listener, and keeps bot registration, token custody, sender allowlisting, privacy/retention review, sidecar models, and owner activation customer-specific.",
            "`services/a1_telegram_bridge`, `services/a1_dictation`, `services/a1_tts`, `services/a1_stt_guard`",
        ),
        (
            "WhatsApp Cloud API copilot channel",
            "IMPLEMENTED DEVELOPMENT CANDIDATE / PROVIDER DISABLED",
            f"Version `{state['whatsapp_version']}` verifies the raw HMAC before strict parsing, binds the exact WABA, phone, sender registry, A1 actor/company/role, preserves immutable evidence with bounded payload retention, runs the A1 Agent model-off in a separate worker, and never retries uncertain delivery. Meta Graph API `v25.0` is exact-pinned, and the value-free model-off native `linux/amd64` and `linux/arm64` matrix passes with a read-only, network-none, non-root runtime. No credential, customer registry, signed activation, public listener, provider call, or production enablement exists in the tracked tree; registration, customer-site Linux/egress certification, and production each remain customer-bound gates.",
            "`services/a1_whatsapp_bridge`, `release/whatsapp_bridge_development.yml`, `docs/runbooks/whatsapp_cloud_api_onboarding.md`",
        ),
        (
            "Armenian voice STT",
            "IMPLEMENTED RELEASE LOCK",
            f"Primary/fallback are pinned; production status is `{state['voice']['release_status']}`.",
            "`packaging/voice_stt_linux/lock.json`, `docs/armenian_voice_stt_selection.md`",
        ),
        (
            "Studio and general low-code tooling",
            "IMPLEMENTED GOVERNED BASELINE",
            "Owner-approved, hash-bound revisions create only multilingual scalar company-dependent fields on ten exact operational models. User code/XML, arbitrary automation, finance/identity models, type mutation, and context-forged activation fail closed; a generic builder remains deferred.",
            "`addons_a1/a1_suite_configuration`, `docs/a1_governed_configuration.md`",
        ),
        (
            "Free Odoo Apps marketplace additions",
            "DEFERRED TO MODULE CERTIFICATION",
            "Popularity is discovery input, not admission evidence. Every module needs source, license, Odoo 19 compatibility, security, upgrade, translation, and rollback certification.",
            "`docs/oca_parity_matrix.md`, `addons_oca/pins.yml`",
        ),
        (
            "Signed on-premise distribution and update channel",
            state["current_status"],
            distribution_gate,
            "`data/governance/distribution_bundle_policy.json`, `docs/production_cutover_runbook_v1.0.md`",
        ),
    ]


def render_completion_audit(state: dict[str, Any]) -> str:
    totals = state["coverage"]["totals"]
    tiers = state["oca_tiers"]
    archive_sha = state["runtime"]["inputs"]["zip_sha256"]
    hold_text = "; ".join(state["current_holds"]) or "owner promotion review remains required"
    h2 = state["translation_h2"]
    h2_rows = (
        [
            f"| Armenian H2 approved decisions / occurrences | {h2['total_approved_decisions']:,} / {h2['total_approved_occurrences']:,} |",
            f"| Armenian H2 signed carry-forward decisions / occurrences | {h2['carryforward_covered_decisions']:,} / {h2['carryforward_covered_occurrences']:,} |",
            "| Armenian H2 remaining reviewer decisions / occurrences | 0 / 0 |",
            f"| Armenian H2 repeated decisions saved | {h2['deduplication_savings']:,} |",
        ]
        if state["translation_h2_complete"]
        else [
            f"| Armenian H2 structural pending occurrences | {h2['exact_graph_review_pending_occurrences']:,} |",
            f"| Armenian H2 signed carry-forward decisions / occurrences | {h2['carryforward_covered_decisions']:,} / {h2['carryforward_covered_occurrences']:,} |",
            f"| Armenian H2 remaining reviewer decisions / occurrences | {h2['decision_count']:,} / {h2['occurrence_count']:,} |",
            f"| Armenian H2 repeated decisions saved | {h2['deduplication_savings']:,} |",
        ]
    )
    blockers: list[str] = []
    if not state["translation_h2_complete"]:
        blockers.append(
            f"Complete and bind the remaining {h2['decision_count']:,}-row H2 packet covering "
            f"{h2['occurrence_count']:,} uncovered installed-graph occurrences; preserve the exact "
            f"{h2['carryforward_covered_decisions']:,}-decision signed carry-forward binding."
        )
    if not (state["signed_tuple_present"] and state["signed_tuple_valid"]):
        blockers.append(
            f"Produce and validate `{state['signed_tuple_path']}` against the exact successor source manifest and runtime tuple."
        )
    blockers.extend(
        [
            "Build a clean successor source bundle and re-run the clean Odoo install, clone-upgrade, accounting/valuation invariants, security, secrets, and restore/rollback gates for that exact bundle.",
            f"Review all {state['coa_candidate']['candidate_row_count']:,} ARLIS COA rows, disposition the "
            f"{state['coa_candidate']['review_item_count']} source anomalies, and use the hash-bound promotion tool; do not turn the reference/mapping layer into native accounting.",
            "Certify optional Armsoft, banking, channel, copilot, and voice profiles separately per customer before activation.",
        ]
    )
    blocker_lines = [f"{index}. {item}" for index, item in enumerate(blockers, start=1)]
    lines = [
        "# A1 Suite Current Completion Audit",
        "",
        "> Generated by `python3 scripts/generate_current_completion_audit.py`. Do not hand-edit measured status.",
        "",
        "## Executive conclusion",
        "",
        f"- **Immutable v{state['baseline_version']} pilot baseline:** GO, with runtime intake PASS and archive SHA-256 `{archive_sha}`.",
        f"- **Current expanded development graph:** **{state['current_status']}** because {hold_text}.",
        "- The historical pilot GO does not approve later modules, translations, connectors, providers, or customer profiles.",
        "- Customer pilot evidence remains outside Git and is not transferable as another customer's certification.",
        "",
        "## Measured graph",
        "",
        "| Measure | Current evidence |",
        "|---|---:|",
        f"| Exact installed modules | {totals['modules']:,} |",
        f"| Current source version | `{state['version']}` |",
        f"| Default A1 modules | {totals['a1_modules']:,} |",
        f"| Default exact-pinned OCA modules | {totals['oca_modules']:,} |",
        f"| Odoo Community modules in graph | {totals['odoo_modules']:,} |",
        f"| Optional A1 profile modules | {len(state['optional_install_order']):,} |",
        f"| A1 addon manifests in repository | {state['addon_manifest_count']:,} |",
        f"| Exact-pinned OCA modules, all tiers | {sum(tiers.values()):,} |",
        f"| OCA default / optional / held | {tiers.get('default', 0):,} / {tiers.get('optional', 0):,} / {tiers.get('held', 0):,} |",
        f"| Armenian structural candidates | {totals['translated']:,} / {totals['terms']:,} ({totals['coverage_percent']:.1f}%) |",
        f"| Armenian missing candidates | {totals['missing']:,} |",
        *h2_rows,
        f"| Current signed release tuple | {'present, validation still required' if state['signed_tuple_present'] else 'ABSENT'} |",
        f"| Full ARLIS COA candidate / unique codes / review items | {state['coa_candidate']['candidate_row_count']:,} / {state['coa_candidate']['unique_account_code_count']:,} / {state['coa_candidate']['review_item_count']:,} |",
        f"| Exact translation graph SHA-256 | `{state['coverage']['graph_sha256']}` |",
        "",
        "## Requirement status",
        "",
        "Delivery state describes code and locked inputs. The production gate is independently authoritative.",
        "",
        "| Requirement | Delivery state | Production gate | Evidence |",
        "|---|---|---|---|",
    ]
    for requirement, delivery, gate, evidence in _feature_rows(state):
        lines.append(f"| {requirement} | **{delivery}** | {gate} | {evidence} |")
    lines.extend(
        [
            "",
            "## Exact current blockers",
            "",
            *blocker_lines,
            "",
            "## Evidence boundary",
            "",
            "This audit reads only versioned repository controls. It does not read customer payloads, credentials, ignored evidence stores, or external systems. A feature marked implemented is not automatically authorized for production use.",
        ]
    )
    return "\n".join(lines) + "\n"


def render_parity(state: dict[str, Any]) -> str:
    totals = state["coverage"]["totals"]
    tiers = state["oca_tiers"]
    return "\n".join(
        [
            "# A1 Suite Parity",
            "",
            "> Generated by `python3 scripts/generate_current_completion_audit.py`. The detailed decision matrix is `docs/oca_parity_matrix.md`.",
            "",
            "## Current profile",
            "",
            f"The exact graph contains {totals['modules']:,} modules: {totals['a1_modules']:,} A1, {totals['oca_modules']:,} default OCA, and {totals['odoo_modules']:,} Odoo Community modules. The OCA lock contains {sum(tiers.values()):,} certified entries across {tiers.get('default', 0):,} default, {tiers.get('optional', 0):,} optional, and {tiers.get('held', 0):,} held tiers.",
            "",
            "## Product decisions",
            "",
            "| Area | A1 decision |",
            "|---|---|",
            "| Native accounting | Intentionally excluded; official accounting remains in the approved external source. |",
            "| Operations | Community plus exact-pinned OCA and A1 guard modules. |",
            "| Budgeting and cash flow | A1 default modules over the reconciled external-finance ledger. |",
            "| Documents and sign-off | Controlled documents and authenticated internal acknowledgement, not qualified e-signature parity. |",
            "| AI copilot and legal RAG | Optional Community-native implementation; no Enterprise source or imitation code. |",
            "| Telegram channel | Implemented DM-only model-off bridge with local multilingual voice sidecars; activation remains customer-specific. |",
            "| WhatsApp channel | Signed-webhook/model-off candidate pinned to Meta Graph API v25.0 with a passing generic Linux amd64/arm64 matrix; provider disabled until customer registration, site/egress certification, and Ed25519 activation. |",
            "| Studio / low-code | Implemented governed scalar configuration baseline; generic builder deferred. |",
            "| Marketplace apps | No popularity-based auto-admission; each module must pass the normal certification gate. |",
            "| Armsoft connectivity | Selectable file, database, online API, or hybrid profile; online has verified source-neutral staging but remains pending exact journal/line linkage, mirror reconciliation, scheduling, and per-customer certification. |",
            "",
            f"The current expanded profile is **{state['current_status']}** for promotion. See `docs/CURRENT_COMPLETION_AUDIT.md` and `GATES.md`.",
        ]
    ) + "\n"


def render_gates(state: dict[str, Any]) -> str:
    h2 = state["translation_h2"]
    h2_gate = (
        f"| Armenian linguistic H2 | **PASS** | Exact owner-authorized review is applied: "
        f"{h2['total_approved_decisions']:,} decisions cover {h2['total_approved_occurrences']:,} occurrences; pending is zero. |"
        if state["translation_h2_complete"]
        else f"| Armenian linguistic H2 | **HOLD** | Exact packet generated: {h2['decision_count']:,} human decisions "
        f"cover {h2['occurrence_count']:,} uncovered occurrences after {h2['carryforward_covered_decisions']:,} exact signed decisions were carried forward; the owner-local resumable reviewer is ready, but unsigned automated QA is not approval. |"
    )
    return "\n".join(
        [
            "# A1 Suite Gates",
            "",
            "> Generated by `python3 scripts/generate_current_completion_audit.py`. Gate state is fail-closed.",
            "",
            "| Gate | State | Evidence or next action |",
            "|---|---|---|",
            f"| Immutable v{state['baseline_version']} pilot baseline | **PASS / GO** | Runtime intake PASS; historical artifact remains byte-bound and must not be rebuilt. |",
            "| Current product identity | **CONTROLLED** | Run `python3 scripts/validate_product_identity.py --root .` on every promotion candidate. |",
            f"| Exact Armenian structural graph | **PASS** | {state['coverage']['totals']['translated']:,}/{state['coverage']['totals']['terms']:,}; graph `{state['coverage']['graph_sha256']}`. |",
            h2_gate,
            f"| Current signed release tuple | **{'PRESENT, VALIDATE' if state['signed_tuple_present'] else 'HOLD'}** | `{state['signed_tuple_path']}` {'must pass release validation' if state['signed_tuple_present'] else 'is absent'}. |",
            "| Current clean install and clone-upgrade | **PROMOTION GATE** | Run against the exact candidate tuple after the worktree is clean. |",
            "| Accounting and valuation lockdown | **REQUIRED INVARIANT** | Zero unauthorized native accounting, payment, reconciliation, analytic, and valuation writes. |",
            f"| ARLIS COA review | **H3 HOLD / EXTRACTION COMPLETE** | {state['coa_candidate']['candidate_row_count']:,} official rows, "
            f"{state['coa_candidate']['unique_account_code_count']:,} unique codes, and {state['coa_candidate']['review_item_count']} deterministic source-review items are hash-bound; keep the nine-class seed until clean finance review and signed promotion. |",
            "| Armsoft database mirror | **OPTIONAL HOLD** | Exact customer profile, source rights, read-only principal proof, full reconciliation, Linux, H2, and signed connector tuple. |",
            "| Armsoft online API / hybrid | **ACTIVATION HOLD** | Signed raw reconstruction and fail-closed staging exist; certify exact journal/line linkage, customer entitlement, mirror reconciliation, scheduler/runtime, H5/rights, and signed activation. No silent fallback. |",
            "| Ameriabank live feed | **ONBOARDING HOLD** | Bank agreement, exact API/sandbox, IP allowlist, tie-out, and secret store. |",
            "| Telegram | **CUSTOMER ACTIVATION HOLD** | Bot registration, private token custody, sender registry, privacy/retention, sidecar certification, and owner approval per customer. |",
            "| WhatsApp | **PROVIDER DISABLED / CUSTOMER ACTIVATION HOLD** | Generic value-free Linux amd64/arm64 passes; exact WABA/phone registration, reviewed sender registry, privacy/retention, customer-site Linux/TLS/Unix-peer/egress proof, release tuple, secrets, and customer-bound Ed25519 production receipt remain required. |",
            "| Community Copilot / legal RAG | **OPTIONAL HOLD** | Model-off Linux amd64/arm64 launcher matrix passes; production corpus, evaluations, H2, customer policy, and signed provider tuple remain required. |",
            f"| Armenian voice STT | **HOLD** | `{state['voice']['release_status']}`. |",
            f"| Expanded successor release | **{state['current_status']}** | A new owner promotion decision may occur only after every applicable gate passes. |",
        ]
    ) + "\n"


def render_handoff(state: dict[str, Any]) -> str:
    totals = state["coverage"]["totals"]
    h2 = state["translation_h2"]
    h2_status = (
        f"- Exact translation graph: {totals['translated']:,}/{totals['terms']:,}, H2 complete; "
        f"{h2['total_approved_decisions']:,} decisions cover {h2['total_approved_occurrences']:,} occurrences and pending is zero."
        if state["translation_h2_complete"]
        else f"- Exact translation graph: {totals['translated']:,}/{totals['terms']:,} structurally complete; "
        f"signed H2 carry-forward covers {h2['carryforward_covered_decisions']:,} decisions / "
        f"{h2['carryforward_covered_occurrences']:,} occurrences, and the remaining packet has "
        f"{h2['decision_count']:,} decisions / {h2['occurrence_count']:,} occurrences."
    )
    h2_verification = (
        "python3 scripts/apply_translation_h2_receipt.py check"
        if state["translation_h2_complete"]
        else "python3 scripts/translation_h2_carryforward.py check\n"
        "python3 scripts/build_translation_h2_packet.py check\n"
        "python3 scripts/translation_h2_review_assistant.py check"
    )
    owner_holds = []
    if not state["translation_h2_complete"]:
        owner_holds.append(
            f"- H2 linguistic packet: {h2['decision_count']:,} human decisions covering "
            f"{h2['occurrence_count']:,} uncovered occurrences after exact signed carry-forward."
        )
    owner_holds.extend(
        [
            f"- Current signed release tuple: {'present and subject to the fail-closed tuple validator' if state['signed_tuple_present'] else 'absent'}.",
            f"- Full {state['coa_candidate']['candidate_row_count']:,}-row ARLIS COA finance review, including "
            f"{state['coa_candidate']['review_item_count']} exact source-anomaly dispositions and signed seed promotion.",
            "- Customer-bound native Linux/ODBC evidence and signed tuples for Armsoft mirror and voice STT; the generic value-free Armsoft matrix already passes both supported architectures.",
            "- Armsoft online API/hybrid journal-line projection, complete reconciliation, scheduler activation, and per-customer certification.",
            "- Ameriabank agreement and sandbox controls; Telegram bot/customer activation evidence.",
            "- WhatsApp Business registration, sender/privacy review, customer-site Linux and egress evidence, exact release tuple, private credentials, and customer-bound Ed25519 production activation; the generic model-off Linux matrix already passes both architectures.",
            "- Community copilot production corpus, legal-answer evaluation, customer policy, and signed provider tuple; the generic model-off Linux matrix already passes both architectures.",
        ]
    )
    return "\n".join(
        [
            "# A1 Suite Handoff",
            "",
            "## 0. Current session handoff",
            "",
            f"- Canonical product identity: **{state['product']}**.",
            f"- Immutable v{state['baseline_version']} pilot baseline: GO and unchanged.",
            f"- Expanded development graph: **{state['current_status']}**; it is not covered by the historical GO.",
            h2_status,
            f"- Default profile: {len(state['install_order'])} A1 modules and {state['oca_tiers'].get('default', 0)} OCA modules; optional and held items remain explicit.",
            f"- Official ARLIS COA extraction: {state['coa_candidate']['candidate_row_count']:,} source rows / "
            f"{state['coa_candidate']['unique_account_code_count']:,} unique codes / {state['coa_candidate']['review_item_count']} "
            "source-review items; the versioned addon migration binds existing installations to the exact source hash, while H3 promotion remains blocked.",
            "- Work with concurrent changes in place. Never reset, rewrite historical release evidence, read customer payloads for a status refresh, or push without owner instruction.",
            "",
            "## Authoritative status surfaces",
            "",
            "- `docs/CURRENT_COMPLETION_AUDIT.md`: requirement-by-requirement status and blockers.",
            "- `PARITY.md`: concise product parity decisions.",
            "- `GATES.md`: fail-closed promotion gates.",
            "- `docs/oca_parity_matrix.md`: detailed OCA and custom-module decisions.",
            "- `i18n/coverage.json`: exact installed-graph translation evidence.",
            "",
            "## Verification order",
            "",
            "```bash",
            "python3 scripts/generate_current_completion_audit.py --check",
            "python3 scripts/validate_product_identity.py --root .",
            "python3 scripts/exact_translation_graph.py validate --root . --allow-incomplete",
            h2_verification,
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=. python3 -m pytest -q tests/test_arlis_coa_full_candidate.py tests/test_coa_upgrade_migration.py tests/test_promote_arlis_coa.py",
            "python3 scripts/validate_copilot_linux.py",
            "python3 scripts/validate_whatsapp_bridge.py",
            "python3 scripts/validate_whatsapp_linux.py",
            "python3 scripts/sync_a1_hy_catalogs.py",
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=. python3 -m pytest -q tests/test_current_completion_audit.py tests/test_product_identity.py tests/test_validate_translations.py",
            "make test",
            "```",
            "",
            "Run disposable Odoo clean-install and clone-upgrade gates only when preparing an exact clean promotion candidate. Optional customer connectors and providers require their own signed activation evidence.",
            "",
            "## Remaining owner-visible holds",
            "",
            *owner_holds,
        ]
    ) + "\n"


def render_outputs(state: dict[str, Any]) -> dict[str, str]:
    return {
        "docs/CURRENT_COMPLETION_AUDIT.md": render_completion_audit(state),
        "PARITY.md": render_parity(state),
        "GATES.md": render_gates(state),
        "docs/HANDOFF.md": render_handoff(state),
    }


def update_outputs(root: Path, *, check: bool) -> list[str]:
    state = load_state(root)
    outputs = render_outputs(state)
    _require(set(outputs) == set(OUTPUT_PATHS), "generator output set changed unexpectedly")
    changed: list[str] = []
    for relative, content in outputs.items():
        path = root / relative
        current = path.read_text(encoding="utf-8") if path.is_file() else None
        if current == content:
            continue
        changed.append(relative)
        if not check:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
    if check and changed:
        raise CompletionAuditError("generated completion surfaces are stale: " + ", ".join(changed))
    return changed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--check", action="store_true", help="fail if generated outputs differ from repository files")
    arguments = parser.parse_args(argv)
    try:
        changed = update_outputs(arguments.root.resolve(), check=arguments.check)
    except CompletionAuditError as exc:
        parser.error(str(exc))
    if arguments.check:
        print("[A1] current completion audit: PASS (generated surfaces are current)")
    elif changed:
        print("[A1] updated current completion surfaces: " + ", ".join(changed))
    else:
        print("[A1] current completion surfaces already current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
