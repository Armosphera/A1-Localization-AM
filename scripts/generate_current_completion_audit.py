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

try:
    from scripts.validate_marketplace_admission import validate as validate_marketplace_admission
except ModuleNotFoundError:  # Direct python scripts/... execution.
    from validate_marketplace_admission import validate as validate_marketplace_admission


class CompletionAuditError(ValueError):
    """Raised when repository evidence is missing or internally inconsistent."""


OUTPUT_PATHS = (
    "docs/CURRENT_COMPLETION_AUDIT.md",
    "PARITY.md",
    "GATES.md",
    "docs/HANDOFF.md",
)

SIGNED_HOLD_DESCRIPTIONS = {
    "native_linux_production_site_backup_restore_certification": (
        "native Linux production-site backup/restore certification remains required"
    ),
    "optional_customer_connector_provider_and_channel_certifications": (
        "customer-bound optional connector, provider, and channel certifications remain required"
    ),
}
PROMOTION_ATTESTATION_PATH = "release/a1-suite-promotion-attestation.json"
RELEASE_TUPLE_READ_TIME = "assessed at read time — run `python3 scripts/a1_release_tuple.py validate`"
PROMOTION_ATTESTATION_READ_TIME = "assessed at read time — run `python3 scripts/a1_promotion_attestation.py validate`"
EXPANDED_RELEASE_READ_TIME = "READ-TIME ASSESSMENT / PRODUCTION GATED"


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


def _sha256_file(root: Path, relative: str) -> str:
    path = root / relative
    _require(path.is_file() and not path.is_symlink(), f"required hash-bound file is missing: {relative}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree_sha256(root: Path, relative: str) -> str:
    tree = root / relative
    _require(tree.is_dir() and not tree.is_symlink(), f"required source tree is missing: {relative}")
    entries: list[dict[str, Any]] = []
    for path in sorted(tree.rglob("*")):
        if "__pycache__" in path.parts or path.suffix in {".pyc", ".pyo"}:
            continue
        _require(not path.is_symlink(), f"source tree contains a symlink: {path.relative_to(root)}")
        if path.is_file():
            entries.append(
                {
                    "path": path.relative_to(tree).as_posix(),
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                    "size": path.stat().st_size,
                }
            )
    _require(entries, f"required source tree is empty: {relative}")
    payload = json.dumps(entries, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("ascii")).hexdigest()


def _is_sha256(value: Any) -> bool:
    return isinstance(value, str) and len(value) == 64 and set(value) <= set("0123456789abcdef")


def _csv(values: list[str]) -> str:
    return ", ".join(f"`{value}`" for value in values)


def load_state(root: Path) -> dict[str, Any]:
    identity = _read_json(root, "data/governance/product_identity.json")
    matrix = _read_json(root, "data/governance/odoo_install_matrix_v0.8.json")
    coverage = _read_json(root, "i18n/coverage.json")
    product_languages = _read_json(
        root,
        "data/evidence/product_languages/product_language_baseline_v1.json",
    )
    _require(
        product_languages.get("status") == "PASS_PRODUCT_LANGUAGE_BASELINE"
        and product_languages.get("holds") == []
        and product_languages.get("exact_graph", {}).get("graph_sha256") == coverage.get("graph_sha256")
        and product_languages.get("exact_graph", {}).get("terms") == coverage.get("totals", {}).get("terms")
        and product_languages.get("languages", {})
        .get("russian", {})
        .get("origins", {})
        .get("a1", {})
        .get("coverage_percent")
        == 100.0
        and [item.get("code") for item in product_languages.get("required_language_order", [])]
        == ["hy_AM", "en_US", "ru_RU"],
        "product-language baseline evidence is absent, stale, or incomplete",
    )
    completion_path = root / "data/review/translation_h2_completion.json"
    translation_h2_complete = completion_path.is_file() and not completion_path.is_symlink()
    translation_h2 = _read_json(
        root,
        "data/review/translation_h2_completion.json"
        if translation_h2_complete
        else "data/review/translation_h2_manifest.json",
    )
    armenian_linguistic_qa = _read_json(root, "data/evidence/armenian_linguistic_qa_v1.json")
    armenian_linguistic_delta = _read_json(root, "data/review/armenian_linguistic_repair_delta.json")
    decision = _read_json(root, "data/release/rc1_go_no_go_decision_record.json")
    runtime = _read_json(root, "data/release/rc1_runtime_evidence_intake_20260710_190852_a1_runtime_uat.json")
    distribution = _read_json(root, "data/governance/distribution_bundle_policy.json")
    source_modes = _read_json(root, "data/governance/armsoft_source_modes_v1.json")
    profile_admission_policy_path = root / "connectors/a1_armsoft_mirror/profile_admission_policy.json"
    profile_admission_policy = _read_json(
        root,
        "connectors/a1_armsoft_mirror/profile_admission_policy.json",
    )
    profile_admission_policy_sha256 = hashlib.sha256(profile_admission_policy_path.read_bytes()).hexdigest()
    profile_admission_digest = (
        (root / "connectors/a1_armsoft_mirror/profile_admission_policy.sha256")
        .read_text(encoding="ascii")
        .strip()
        .split("  ", 1)
    )
    marketplace = _read_json(root, "data/governance/odoo_apps_marketplace_admission_v2.json")
    coa_candidate = _read_json(root, "data/processed/arlis_39n_coa_candidate_manifest.json")
    coa_validation = _read_json(root, "data/processed/arlis_39n_coa_candidate_validation.json")
    coa_h3_pre_review = _read_json(root, "data/review/arlis_39n_coa_h3_pre_review_status.json")
    coa_h3_completion = _read_json(root, "data/review/arlis_39n_coa_h3_completion.json")
    voice = _read_json(root, "packaging/voice_stt_linux/lock.json")
    voice_benchmark = _read_json(root, "data/governance/armenian_voice_stt_benchmark_v1.json")
    voice_tts = _read_json(root, "packaging/voice_tts_linux/selection.json")
    voice_tts_benchmark = _read_json(root, "data/governance/armenian_voice_tts_benchmark_v1.json")
    voice_tts_development = _read_yaml(root, "release/voice_tts_development.yml")
    voice_receptionist = _read_json(root, "packaging/voice_receptionist_linux/selection.json")
    voice_receptionist_lock = _read_json(root, "packaging/voice_receptionist_linux/lock.json")
    wav_evaluation = _read_json(root, "data/governance/wav_am_evaluation_v1.json")
    a1_agent_version = (root / "services/a1_agent/VERSION").read_text(encoding="ascii").strip()
    telegram_version = (root / "services/a1_telegram_bridge/VERSION").read_text(encoding="ascii").strip()
    telegram = _read_yaml(root, "release/telegram_bridge_development.yml")
    wav_adapter_version = (root / "services/a1_voice_wav_am/VERSION").read_text(encoding="ascii").strip()
    _require(
        a1_agent_version == "0.1.1",
        "A1 operational-agent version is not the reviewed release candidate",
    )
    _require(
        telegram_version == "0.3.0",
        "Telegram bridge version is not the signed-activation development candidate",
    )
    for telegram_path in (
        "data/governance/telegram_bridge_contract_v1.json",
        "packaging/systemd/a1-suite-telegram-bridge.env.example",
        "packaging/systemd/a1-suite-telegram-bridge.service",
        "scripts/telegram_activation.py",
        "scripts/validate_telegram_bridge.py",
        "services/a1_telegram_bridge/a1_telegram_bridge/activation.py",
        "services/a1_telegram_bridge/a1_telegram_bridge/secure_state.py",
        "docs/runbooks/telegram_bridge_onboarding.md",
        "tests/test_telegram_activation.py",
        "tests/test_telegram_bridge_validator.py",
    ):
        candidate = root / telegram_path
        _require(
            candidate.is_file() and not candidate.is_symlink(),
            f"Telegram privacy boundary file is missing or linked: {telegram_path}",
        )
    telegram_contract = telegram.get("contract", {})
    telegram_runtime = telegram.get("runtime", {})
    telegram_certifier = telegram.get("activation_certifier", {})
    telegram_gates = telegram.get("activation_gates", {})
    telegram_boundary = telegram.get("release_boundary", {})
    _require(
        telegram.get("schema_version") == 1
        and telegram.get("component") == "a1_telegram_bridge"
        and telegram.get("component_version") == telegram_version
        and telegram.get("status") == "signed_activation_certifier_implemented_provider_disabled"
        and telegram_contract.get("path") == "data/governance/telegram_bridge_contract_v1.json"
        and telegram_contract.get("sha256") == _sha256_file(root, "data/governance/telegram_bridge_contract_v1.json")
        and telegram_runtime.get("default_mode") == "disabled"
        and telegram_runtime.get("production_provider_enabled") is False
        and telegram_runtime.get("production_receipt_present") is False
        and telegram_runtime.get("direct_boolean_approval_allowed") is False
        and telegram_certifier.get("signature_algorithm") == "Ed25519"
        and telegram_certifier.get("maximum_validity_days") == 31
        and telegram_certifier.get("exact_release_tuple") is True
        and telegram_certifier.get("signed_production_receipt_present") is False
        and telegram_gates.get("common")
        == [
            "bot_registration",
            "sender_allowlist_review",
            "privacy_retention_review",
            "native_linux_runtime",
            "egress_policy",
            "sidecar_certification",
            "secret_store",
            "rollback_test",
            "owner_activation",
        ]
        and telegram_gates.get("voice_when_enabled") == ["model_voice_tuple", "voice_consent_review"]
        and telegram_gates.get("all_currently_satisfied") is False
        and telegram_boundary.get("production_approved") is False
        and telegram_boundary.get("provider_enabled") is False
        and telegram_boundary.get("signed_activation_present") is False,
        "Telegram signed activation boundary is incomplete or over-claimed",
    )
    _require(
        wav_adapter_version == "0.1.1"
        and wav_evaluation.get("adapter_version") == wav_adapter_version
        and wav_evaluation.get("status") == "synthetic_evaluation_hold"
        and wav_evaluation.get("languages") == ["hy"]
        and wav_evaluation.get("customer_audio_mechanically_blocked") is True
        and wav_evaluation.get("customer_production_enabled") is False
        and wav_evaluation.get("production_eligible") is False
        and {
            "authenticated_official_api_schema_not_pinned",
            "commercial_output_rights_not_approved_for_a1_distribution",
            "customer_data_processing_and_retention_terms_not_approved",
            "native_eastern_armenian_business_corpus_benchmark_missing",
            "linux_latency_availability_and_failure_certification_missing",
            "signed_provider_customer_release_tuple_missing",
        }
        <= set(wav_evaluation.get("promotion_blockers", [])),
        "WAV.am evaluation boundary is incomplete or over-claimed",
    )
    voice_receptionist_sha = _sha256_file(root, "packaging/voice_receptionist_linux/selection.json")
    voice_receptionist_checksum_path = root / "packaging/voice_receptionist_linux/selection.sha256"
    _require(
        voice_receptionist_checksum_path.is_file()
        and not voice_receptionist_checksum_path.is_symlink()
        and voice_receptionist_checksum_path.read_text(encoding="ascii")
        == f"{voice_receptionist_sha}  selection.json\n",
        "multilingual voice receptionist selection checksum drifted",
    )
    pins = _read_yaml(root, "addons_oca/pins.yml")
    armsoft = _read_yaml(root, "release/armsoft_mirror_development.yml")
    copilot = _read_yaml(root, "release/copilot_gateway_development.yml")
    bank = _read_yaml(root, "release/ameriabank_readonly_development.yml")
    bank_linux_lock = _read_json(root, "packaging/bank_linux_cert/lock.json")
    linux_release = _read_yaml(root, "release/a1_suite_linux_development.yml")
    voice_development = _read_yaml(root, "release/voice_stt_development.yml")
    voice_receptionist_development = _read_yaml(root, "release/voice_receptionist_development.yml")
    marketplace_validation = validate_marketplace_admission(root)
    _require(len(marketplace_validation) == 2, "marketplace admission validation did not complete")

    bank_connector = bank.get("connector", {})
    bank_linux = bank.get("linux_certification", {})
    bank_application = bank.get("application_plane", {})
    bank_provider_activation = bank.get("provider_activation", {})
    bank_activation = bank.get("activation_gates", {})
    _require(
        bank.get("schema_version") == 1
        and bank.get("release_boundary")
        == {
            "base_tag": "v1.0.0",
            "included_in_base_images": False,
            "production_approved": False,
            "promotion_requires_separate_signed_tuple": True,
        },
        "Ameriabank development release boundary is invalid",
    )
    _require(
        bank_connector.get("name") == "a1_bank_readonly"
        and bank_connector.get("version") == "0.5.0"
        and bank_connector.get("status")
        == "sandbox_data_plane_signed_projection_activation_and_explicit_launcher_implemented"
        and bank_connector.get("normalized_projection_bundle") == "canonical_signed_zip"
        and bank_connector.get("normalized_projection_signature") == "Ed25519"
        and bank_connector.get("request_method_allowlist") == ["GET"]
        and all(
            bank_connector.get(field) is True
            for field in (
                "inherited_proxy_disabled",
                "redirects_disabled",
                "bounded_payloads",
                "bounded_pagination",
                "bounded_retries",
                "expired_lease_recovery",
                "stale_attempt_fencing",
                "bounded_rate",
                "persisted_cursor",
                "overlap_window",
                "idempotency",
                "corrected_content_appended",
                "raw_evidence_immutable",
                "raw_bundle_atomic",
                "normalized_versions_immutable",
                "normalized_projection_odoo_append_only",
                "reconciliation_before_cursor_advance",
                "cursor_advance_atomic_with_publication",
                "sandbox_network_runner",
                "explicit_network_approval_required",
                "runtime_credentials_file_only",
                "mtls_certificate_hash_bound",
                "network_denied_without_customer_drop_in",
            )
        )
        and all(
            bank_connector.get(field) is False
            for field in (
                "credential_values_persisted",
                "credential_values_logged",
                "payment_or_write_operations_present",
                "native_odoo_accounting_writes",
                "mcp_or_model_required",
                "normalized_projection_customer_enabled",
                "live_provider_certified",
            )
        ),
        "Ameriabank sandbox connector claims are incomplete or unsafe",
    )
    _require(
        bank_connector.get("connector_tree_sha256") == _tree_sha256(root, "connectors/a1_bank_readonly"),
        "Ameriabank connector tree hash drifted",
    )
    _require(
        bank_linux
        == {
            "status": "pass_provider_off_native_linux_matrix",
            "lock": "packaging/bank_linux_cert/lock.json",
            "lock_sha256": _sha256_file(root, "packaging/bank_linux_cert/lock.json"),
            "connector_tree_sha256": bank_linux_lock.get("connector_tree_sha256"),
            "matrix_receipt_sha256": bank_linux.get("matrix_receipt_sha256"),
            "platforms": ["linux/amd64", "linux/arm64"],
            "generic_provider_off_evidence_present": True,
            "credential_material_loaded": False,
            "network_operation_attempted": False,
            "provider_operation_attempted": False,
            "source_write_capability_present": False,
            "private_data_emitted": False,
            "provider_tuple_signed": False,
            "production_enabled": False,
        }
        and isinstance(bank_linux.get("matrix_receipt_sha256"), str)
        and len(bank_linux["matrix_receipt_sha256"]) == 64
        and all(character in "0123456789abcdef" for character in bank_linux["matrix_receipt_sha256"])
        and bank_linux_lock.get("expected_platforms") == ["linux/amd64", "linux/arm64"]
        and bank_linux_lock.get("production_enabled") is False
        and bank_linux_lock.get("provider_tuple_signed") is False,
        "Ameriabank provider-off Linux matrix is stale or over-claimed",
    )
    _require(
        bank_application
        == {
            "odoo_file_intake_present": True,
            "odoo_online_projection_present": True,
            "odoo_online_projection_enabled": False,
            "reason": "signed_append_only_projection_certified_offline_live_provider_activation_blocked",
        }
        and bank_provider_activation
        == {
            "signed_customer_tuple_tooling": "implemented",
            "exact_release_binding": "required",
            "exact_connector_and_linux_lock_binding": "required",
            "latest_reconciled_projection_binding": "required",
            "external_gate_receipts_required": 10,
            "provider_off_receipts_accepted_for_live_launcher": False,
            "credential_values_embedded": False,
            "production_receipt_present": False,
            "production_enabled": False,
        }
        and bank_activation.get("production_scheduler") == "disabled"
        and bank_activation.get("generic_provider_off_linux_matrix") == "satisfied"
        and bank_activation.get("sandbox_network_launcher_implementation") == "satisfied"
        and bank_activation.get("network_enabled_provider_launcher_linux_amd64") == "required"
        and bank_activation.get("network_enabled_provider_launcher_linux_arm64") == "required"
        and bank_activation.get("all_currently_satisfied") is False,
        "Ameriabank application or activation boundary is over-claimed",
    )
    whatsapp = _read_yaml(root, "release/whatsapp_bridge_development.yml")
    whatsapp_contract_path = root / "data/governance/whatsapp_cloud_api_contract_v1.json"
    whatsapp_contract = _read_json(root, "data/governance/whatsapp_cloud_api_contract_v1.json")
    whatsapp_contract_sha256 = hashlib.sha256(whatsapp_contract_path.read_bytes()).hexdigest()
    whatsapp_linux_lock_path = root / "packaging/whatsapp_linux_cert/lock.json"
    whatsapp_linux_lock = _read_json(root, "packaging/whatsapp_linux_cert/lock.json")
    whatsapp_linux_lock_sha256 = hashlib.sha256(whatsapp_linux_lock_path.read_bytes()).hexdigest()
    whatsapp_version = (root / "services/a1_whatsapp_bridge/VERSION").read_text(encoding="ascii").strip()
    _require(whatsapp_version == "0.3.0", "WhatsApp bridge version is not the reviewed development candidate")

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
    _require(
        bool(coverage.get("structurally_complete")) == (totals["missing"] == 0), "structural status is inconsistent"
    )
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
            and translation_h2.get("schema_version") in {1, 2, 3}
            and type(translation_h2.get("translation_content_changed")) is bool
            and (
                translation_h2.get("schema_version") == 3
                or translation_h2.get("translation_content_changed") is (translation_h2.get("schema_version") == 2)
            ),
            "translation H2 completion evidence is invalid",
        )
        if translation_h2.get("translation_content_changed"):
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
        cycle_decisions = translation_h2.get("carryforward_covered_decisions", 0) + translation_h2.get(
            "newly_approved_decisions", 0
        )
        cycle_occurrences = translation_h2.get("carryforward_covered_occurrences", 0) + translation_h2.get(
            "newly_approved_occurrences", 0
        )
        if translation_h2.get("schema_version") == 3:
            _require(
                translation_h2.get("cycle_total_approved_decisions") == cycle_decisions
                and translation_h2.get("cycle_total_approved_occurrences") == cycle_occurrences
                and translation_h2.get("total_approved_decisions", 0) >= cycle_decisions
                and translation_h2.get("total_approved_occurrences", 0) >= cycle_occurrences,
                "translation H2 successor counts do not reconcile",
            )
        else:
            _require(
                translation_h2.get("total_approved_decisions") == cycle_decisions
                and translation_h2.get("total_approved_occurrences") == cycle_occurrences,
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
        _require(
            translation_h2.get("graph_sha256") == coverage.get("graph_sha256"), "translation H2 graph identity drifted"
        )
        _require(
            translation_h2.get("exact_graph_review_pending_occurrences") == coverage.get("review_pending")
            and translation_h2.get("occurrence_count", 0) + translation_h2.get("carryforward_covered_occurrences", 0)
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
        and translation_h2["carryforward_covered_decisions"] >= 0
        and isinstance(translation_h2.get("carryforward_manifest_sha256"), str)
        and len(translation_h2["carryforward_manifest_sha256"]) == 64,
        "translation H2 signed carry-forward evidence is incomplete",
    )
    linguistic_severity_counts = armenian_linguistic_qa.get("severity_counts", {})
    _require(
        armenian_linguistic_qa.get("status") == "PASS_ARMENIAN_LINGUISTIC_POLICY"
        and armenian_linguistic_qa.get("release_effect") == "PASS"
        and armenian_linguistic_qa.get("graph_sha256") == coverage.get("graph_sha256")
        and armenian_linguistic_qa.get("modules") == totals["modules"] + 5
        and armenian_linguistic_qa.get("forms") >= totals["terms"]
        and linguistic_severity_counts.get("blocking", 0) == 0
        and isinstance(linguistic_severity_counts.get("advisory", 0), int)
        and armenian_linguistic_delta.get("status") == "PASS_ARMENIAN_LINGUISTIC_DELTA"
        and armenian_linguistic_delta.get("release_effect") == "PASS"
        and armenian_linguistic_delta.get("graph_sha256_after") == coverage.get("graph_sha256")
        and armenian_linguistic_delta.get("linguistic_qa_report_sha256")
        == _sha256_file(root, "data/evidence/armenian_linguistic_qa_v1.json")
        and translation_h2.get("linguistic_delta_manifest_sha256")
        == _sha256_file(root, "data/review/armenian_linguistic_repair_delta.json"),
        "Armenian linguistic QA evidence is absent, stale, or blocking",
    )

    install_order = matrix.get("install_order")
    optional_install_order = matrix.get("optional_install_order")
    _require(
        isinstance(install_order, list) and all(isinstance(item, str) for item in install_order),
        "invalid install order",
    )
    _require(
        isinstance(optional_install_order, list) and all(isinstance(item, str) for item in optional_install_order),
        "invalid optional install order",
    )
    _require(len(install_order) == len(set(install_order)), "default A1 install order contains duplicates")
    _require(
        len(optional_install_order) == len(set(optional_install_order)), "optional A1 install order contains duplicates"
    )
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
        source_modes.get("selection_policy", {}).get("exact_profile_admission_required_for_new_profiles") is True
        and source_modes.get("selection_policy", {}).get("selection_schema_version") == 2
        and source_modes.get("selection_policy", {}).get("admission_binding_required_for_signed_activation") is True
        and source_modes.get("selection_policy", {}).get("legacy_v1_signed_activation") is False
        and source_modes.get("global_invariants", {}).get("profile_admission_enables_production") is False,
        "Armsoft exact-profile admission can be bypassed or enable production",
    )
    governed_admission = source_modes.get("profile_admission", {})
    _require(
        profile_admission_digest == [profile_admission_policy_sha256, profile_admission_policy_path.name]
        and profile_admission_policy.get("policy_id") == governed_admission.get("policy_id")
        and profile_admission_policy.get("rolling_recent_window_years") == 2
        and governed_admission.get("rolling_recent_window_years") == 2
        and governed_admission.get("effect") == "candidate_for_customer_certification_only"
        and all(
            governed_admission.get(field) is False
            for field in ("production_enabled", "publication_enabled", "scheduling_enabled")
        )
        and all(
            profile_admission_policy.get("invariants", {}).get(field) is False
            for field in ("production_enabled", "publication_enabled", "scheduling_enabled", "source_writes")
        ),
        "Armsoft exact-profile admission policy is stale or over-claims activation",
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
        and coa_candidate.get("promotion_status") == "blocked_pending_clean_finance_review_and_hash_bound_signature",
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
    _require(
        coa_h3_pre_review.get("status") == "PRE_REVIEW_READY_H3_HOLD"
        and coa_h3_pre_review.get("release_effect") == "HOLD"
        and coa_h3_pre_review.get("source_document_sha256") == coa_candidate.get("input_sha256")
        and coa_h3_pre_review.get("candidate_manifest_sha256")
        == _sha256_file(root, "data/processed/arlis_39n_coa_candidate_manifest.json")
        and coa_h3_pre_review.get("candidate_csv_sha256") == coa_candidate.get("candidate_csv_sha256")
        and coa_h3_pre_review.get("packet_builder_sha256") == _sha256_file(root, "scripts/build_arlis_coa_h3_packet.py")
        and coa_h3_pre_review.get("review_workbook_tool_sha256")
        == _sha256_file(root, "scripts/arlis_coa_h3_review_workbook.py")
        and coa_h3_pre_review.get("promotion_validator_sha256") == _sha256_file(root, "scripts/promote_arlis_coa.py")
        and coa_h3_pre_review.get("signoff_template_sha256")
        == _sha256_file(root, "data/review/arlis_39n_coa_signoff_template.json")
        and coa_h3_pre_review.get("row_count") == coa_candidate.get("candidate_row_count") == 961
        and coa_h3_pre_review.get("unique_account_code_count") == 961
        and coa_h3_pre_review.get("source_review_item_count") == coa_candidate.get("review_item_count") == 11
        and coa_h3_pre_review.get("source_correction_count") == 19
        and coa_h3_pre_review.get("pending_h3_decision_count") == 961
        and coa_h3_pre_review.get("promotion_probe_error_counts") == {"not_approved": 961}
        and coa_h3_pre_review.get("review_tier_counts") == {"P0": 21, "P1": 76, "P2": 661, "P3": 203}
        and sum(coa_h3_pre_review["review_tier_counts"].values()) == coa_h3_pre_review.get("row_count")
        and coa_h3_pre_review.get("accountant_workbook_ready") is True
        and isinstance(coa_h3_pre_review.get("private_accountant_workbook_sha256"), str)
        and len(coa_h3_pre_review["private_accountant_workbook_sha256"]) == 64
        and isinstance(coa_h3_pre_review.get("private_accountant_workbook_manifest_sha256"), str)
        and len(coa_h3_pre_review["private_accountant_workbook_manifest_sha256"]) == 64
        and coa_h3_pre_review.get("signoff_schema_version") == 2
        and coa_h3_pre_review.get("promotion_authorized") is False
        and coa_h3_pre_review.get("native_odoo_accounting_authorized") is False
        and coa_h3_pre_review.get("ai_pre_review_is_h3_approval") is False
        and coa_h3_pre_review.get("unsigned_workbook_is_h3_approval") is False,
        "ARLIS COA H3 pre-review status is incomplete, stale, or over-claims approval",
    )
    _require(
        coa_h3_completion.get("schema_version") == 1
        and coa_h3_completion.get("status") == "PASS_H3_COMPLETE"
        and coa_h3_completion.get("release_effect") == "PASS_REFERENCE_SEED_PROMOTED"
        and coa_h3_completion.get("product") == product
        and coa_h3_completion.get("gate") == "ARLIS_39N_COA_H3"
        and coa_h3_completion.get("decision") == "APPROVE"
        and coa_h3_completion.get("approved_row_count") == 961
        and coa_h3_completion.get("pending_row_count") == 0
        and coa_h3_completion.get("rejected_row_count") == 0
        and coa_h3_completion.get("review_action_count") == 92
        and coa_h3_completion.get("source_correction_count") == coa_h3_pre_review.get("source_correction_count") == 19
        and coa_h3_completion.get("source_anomaly_count") == coa_candidate.get("review_item_count") == 11
        and coa_h3_completion.get("candidate_manifest_sha256")
        == _sha256_file(root, "data/processed/arlis_39n_coa_candidate_manifest.json")
        and coa_h3_completion.get("candidate_csv_sha256") == coa_candidate.get("candidate_csv_sha256")
        and coa_h3_completion.get("source_document_sha256") == coa_candidate.get("input_sha256")
        and coa_h3_completion.get("promoted_seed_sha256")
        == _sha256_file(root, "addons_a1/a1_l10n_am_coa_reference/data/a1.coa.account.csv")
        and all(
            _is_sha256(coa_h3_completion.get(field))
            for field in (
                "owner_authorization_sha256",
                "reviewed_csv_sha256",
                "reviewed_xlsx_sha256",
                "export_validator_receipt_sha256",
                "promotion_validator_receipt_sha256",
                "signature_sha256",
                "promotion_receipt_sha256",
            )
        )
        and coa_h3_completion.get("native_odoo_accounting_authorized") is False,
        "ARLIS COA H3 completion is incomplete, stale, or authorizes native accounting",
    )
    _require(
        armsoft.get("release_boundary", {}).get("production_approved") is False,
        "Armsoft development lock changed unexpectedly",
    )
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
        and online_candidate.get("online_target_table_inventory_count") == 18
        and online_candidate.get("cross_dataset_reference_controls") is True
        and online_candidate.get("application_staging_runtime") == "a1_armsoft_mirror.OnlineApplicationRepository"
        and online_candidate.get("application_staging_schema_version") == 1
        and online_candidate.get("application_staging_append_only") is True
        and online_candidate.get("application_staging_idempotent") is True
        and online_candidate.get("application_staging_complete_dataset_inventory") is True
        and online_candidate.get("application_staging_complete_target_inventory") is True
        and online_candidate.get("application_staging_queue_runtime")
        == "a1_armsoft_mirror.OnlineApplicationQueueRepository"
        and online_candidate.get("application_staging_queue_schema_version") == 1
        and online_candidate.get("application_staging_pipeline_runtime")
        == "a1_armsoft_mirror.OnlineApplicationPipelineRunner"
        and online_candidate.get("application_staging_scheduler_wired") is True
        and online_candidate.get("application_staging_exact_acquisition_request_binding") is True
        and online_candidate.get("application_staging_signed_inbox_reverification") is True
        and online_candidate.get("application_staging_idempotent_crash_recovery") is True
        and online_candidate.get("application_staging_worker_network_disabled") is True
        and online_candidate.get("application_staging_worker_secret_free") is True
        and online_candidate.get("application_staging_financial_reconciliation_eligible") is False
        and online_candidate.get("application_staging_publication_eligible") is False
        and online_candidate.get("financial_reconciliation_present") is False
        and online_candidate.get("exact_hybrid_route_count") == 3
        and online_candidate.get("profile_certifiable_hybrid_route_count") == 2
        and online_candidate.get("hybrid_route_authority_runtime") == "a1_armsoft_mirror.HybridRouteAuthority"
        and online_candidate.get("hybrid_route_authority_owner_only") is True
        and online_candidate.get("hybrid_route_authority_publication_eligible") is False
        and online_candidate.get("hybrid_trace_projection_runtime")
        == "a1_armsoft_mirror.build_hybrid_trace_projection"
        and online_candidate.get("hybrid_trace_repository_runtime")
        == "a1_armsoft_mirror.HybridTraceProjectionRepository"
        and online_candidate.get("hybrid_trace_publication_contract")
        == "connectors/a1_armsoft_mirror/hybrid_trace_publication_lock.json"
        and online_candidate.get("hybrid_trace_publication_runtime")
        == "a1_armsoft_mirror.HybridTracePublicationRepository"
        and online_candidate.get("hybrid_trace_publication_activation_runtime")
        == "a1_armsoft_mirror.load_hybrid_publication_activation"
        and online_candidate.get("hybrid_trace_signed_activation_supported") is True
        and online_candidate.get("hybrid_trace_customer_activation_receipt_present") is False
        and online_candidate.get("hybrid_trace_production_cursor_repository_present") is True
        and online_candidate.get("hybrid_trace_candidate_cursor_present") is True
        and online_candidate.get("hybrid_trace_production_cursor_present") is False
        and online_candidate.get("hybrid_trace_complete_document_dispositions_required") is True
        and online_candidate.get("hybrid_trace_customer_policy_required") is True
        and online_candidate.get("hybrid_trace_application_cycle_integrity_required") is True
        and online_candidate.get("hybrid_trace_latest_sql_publication_required") is True
        and online_candidate.get("hybrid_trace_sql_reconciliation_required") is True
        and online_candidate.get("hybrid_trace_financial_source") == "authoritative_sql_mirror"
        and online_candidate.get("hybrid_trace_online_projection") == "trace_only"
        and online_candidate.get("hybrid_trace_mcp_diagnostics_present") is True
        and online_candidate.get("hybrid_trace_production_publication_eligible") is False
        and online_candidate.get("acquisition_state_repository_present") is True
        and online_candidate.get("acquisition_cursor_advances_after_signed_inbox_only") is True
        and online_candidate.get("scheduler_present") is True
        and online_candidate.get("scheduler_runtime") == "a1_armsoft_mirror.enqueue_daily_online_pipeline_from_env"
        and online_candidate.get("scheduler_enabled_by_default") is False
        and online_candidate.get("scheduler_activation_marker_required") is True
        and online_candidate.get("scheduler_signed_activation_required") is True
        and online_candidate.get("scheduler_activation_runtime") == "a1_armsoft_mirror.online_activation"
        and online_candidate.get("scheduler_activation_receipt_scope")
        == "signed_inbox_acquisition_and_nonpublishing_application_staging"
        and online_candidate.get("scheduler_activation_binds_inbox_public_key") is True
        and online_candidate.get("scheduler_activation_verifies_immutable_inbox") is True
        and online_candidate.get("packaged_execstartpre_validation") is True
        and online_candidate.get("scheduler_acquisition_and_nonpublishing_staging_only") is True
        and online_candidate.get("scheduler_secret_free_enqueue") is True
        and online_candidate.get("scheduler_worker_secret_isolated") is True
        and online_candidate.get("production_cursor_repository_present") is True
        and online_candidate.get("candidate_trace_repository_present") is True
        and online_candidate.get("cursor_repository_present") is True
        and online_candidate.get("production_readiness_report_present") is True
        and online_candidate.get("production_activation_supported") is True
        and online_candidate.get("publication_eligible") is False,
        "Armsoft online inbox boundary is incomplete or over-claimed",
    )
    copilot_linux = copilot.get("linux_certification", {})
    copilot_corpus = copilot.get("corpus_contract", {})
    copilot_acquisition = copilot.get("acquisition_contract", {})
    copilot_semantic = copilot.get("semantic_retrieval", {})
    copilot_semantic_domain = copilot.get("semantic_domain_evaluation", {})
    copilot_semantic_linux = copilot.get("semantic_linux_certification", {})
    copilot_activation = copilot.get("activation_certifier", {})
    _require(
        copilot.get("release_boundary", {}).get("production_approved") is False
        and copilot_linux.get("status") == "pass_model_off_native_linux_matrix"
        and copilot_linux.get("platforms") == ["linux/amd64", "linux/arm64"]
        and copilot_linux.get("generic_value_free_evidence_present") is True
        and copilot_linux.get("provider_tuple_signed") is False
        and copilot_linux.get("production_enabled") is False
        and copilot_corpus.get("status") == "pass_synthetic_contract_only"
        and copilot_corpus.get("fixture_document_count") == 4
        and copilot_corpus.get("evaluation_case_count") == 5
        and copilot_corpus.get("evaluation_status") == "pass_synthetic_contract_evaluation"
        and copilot_corpus.get("production_approval_effect") == "none"
        and copilot_corpus.get("production_corpus_present") is False
        and copilot_acquisition.get("status") == "pass_protected_foundation_with_rights_evidence_hold"
        and copilot_acquisition.get("protected_content_sources") == ["arlis", "src-tax-customs"]
        and copilot_acquisition.get("metadata_only_sources") == ["datalex", "accountant-am"]
        and copilot_acquisition.get("transient_retry_attempts") == 3
        and copilot_acquisition.get("atomic_owner_only_storage") is True
        and copilot_acquisition.get("source_body_may_enter_git") is False
        and copilot_acquisition.get("metadata_only_body_persisted") is False
        and copilot_acquisition.get("source_specific_terms_complete") is True
        and copilot_acquisition.get("commercial_corpus_rights_cleared") is False
        and copilot_acquisition.get("robots_grant_reuse_rights") is False
        and copilot_acquisition.get("production_corpus_present") is False
        and copilot_acquisition.get("production_enabled") is False
        and copilot_acquisition.get("authorization_sha256")
        == _sha256_file(root, copilot_acquisition.get("authorization", ""))
        and copilot_acquisition.get("policy_sha256") == _sha256_file(root, copilot_acquisition.get("policy", ""))
        and copilot_acquisition.get("terms_registry_sha256")
        == _sha256_file(root, copilot_acquisition.get("terms_registry", ""))
        and copilot_acquisition.get("rights_capture_spec_sha256")
        == _sha256_file(root, copilot_acquisition.get("rights_capture_spec", ""))
        and copilot_acquisition.get("rights_evidence_sha256")
        == _sha256_file(root, copilot_acquisition.get("rights_evidence", ""))
        and copilot_semantic.get("status") == "implemented_exact_ate2_candidate_runtime_domain_development_pass"
        and copilot_semantic.get("minimum_cosine_score") == 0.6
        and copilot_semantic.get("query_normalizer") == "a1-eastern-armenian-latin-v2"
        and copilot_semantic.get("full_domain_development_evaluation_passed") is True
        and copilot_semantic.get("full_armenian_accounting_tax_production_evaluation_passed") is False
        and copilot_semantic.get("production_enabled") is False
        and copilot_semantic_domain.get("status") == "pass_full_domain_development_benchmark"
        and copilot_semantic_domain.get("summary") == "data/governance/ate2_domain_benchmark_result_v1.json"
        and copilot_semantic_domain.get("summary_sha256")
        == _sha256_file(root, "data/governance/ate2_domain_benchmark_result_v1.json")
        and copilot_semantic_domain.get("case_count") == 51
        and copilot_semantic_domain.get("query_normalizer") == "a1-eastern-armenian-latin-v2"
        and copilot_semantic_domain.get("runtime_minimum_cosine_score") == 0.6
        and copilot_semantic_domain.get("held_out_armenian_recall_at_5", 0) >= 0.8
        and copilot_semantic_domain.get("held_out_transliterated_recall_at_5", 0) >= 0.75
        and copilot_semantic_domain.get("held_out_negative_rejection_rate", 0) >= 0.8
        and copilot_semantic_domain.get("authority_refusal_rate") == 1.0
        and copilot_semantic_domain.get("case_level_details_committed") is False
        and copilot_semantic_domain.get("expert_benchmark_label_reviewed") is False
        and copilot_semantic_domain.get("full_domain_development_evaluation_passed") is True
        and copilot_semantic_domain.get("full_armenian_accounting_tax_production_evaluation_passed") is False
        and copilot_semantic_domain.get("production_approval_effect") == "none"
        and copilot_semantic_domain.get("production_enabled") is False
        and copilot_semantic_linux.get("status") == "pass_exact_model_arm64_native_amd64_emulated_candidate"
        and copilot_semantic_linux.get("lock") == "packaging/copilot_semantic_linux/lock.json"
        and copilot_semantic_linux.get("lock_sha256")
        == _sha256_file(root, "packaging/copilot_semantic_linux/lock.json")
        and copilot_semantic_linux.get("model_snapshot_materialized_outside_git") is True
        and copilot_semantic_linux.get("arm64_execution") == "native"
        and _is_sha256(copilot_semantic_linux.get("arm64_receipt_sha256"))
        and copilot_semantic_linux.get("amd64_execution") == "emulated"
        and _is_sha256(copilot_semantic_linux.get("amd64_receipt_sha256"))
        and copilot_semantic_linux.get("native_amd64_required_for_cross_architecture_promotion") is True
        and copilot_semantic_linux.get("full_domain_development_evaluation_passed") is True
        and copilot_semantic_linux.get("full_armenian_accounting_tax_production_evaluation_passed") is False
        and copilot_semantic_linux.get("production_approval_effect") == "none"
        and copilot_semantic_linux.get("production_enabled") is False
        and copilot_activation.get("schema_version") == 1
        and copilot_activation.get("status") == "implemented_fail_closed_no_production_receipt"
        and copilot_activation.get("script") == "scripts/copilot_activation.py"
        and copilot_activation.get("signature_algorithm") == "Ed25519"
        and copilot_activation.get("receipt_max_validity_days") == 31
        and copilot_activation.get("evidence_max_validity_days") == 366
        and copilot_activation.get("required_evidence_gates")
        == [
            "armenian_h2",
            "commercial_corpus_rights",
            "customer_policy",
            "expert_review",
            "legal_answer_evaluation",
            "native_linux_site",
            "owner_activation",
            "production_corpus_review",
            "provider_tuple",
        ]
        and copilot_activation.get("customer_identity_exact") is True
        and copilot_activation.get("release_tuple_exact") is True
        and copilot_activation.get("production_corpus_exact") is True
        and copilot_activation.get("provider_runtime_exact") is True
        and copilot_activation.get("direct_boolean_approval_allowed") is False
        and copilot_activation.get("signed_production_receipt_present") is False
        and copilot_activation.get("production_enabled") is False
        and copilot.get("activation_gates", {}).get("all_currently_satisfied") is False,
        "Copilot Linux development evidence is incomplete or over-claimed",
    )
    linux_certification = linux_release.get("certification", {})
    _require(
        linux_release.get("release_boundary", {}).get("production_approved") is False
        and linux_release.get("release_boundary", {}).get("production_site_receipt_committed") is False
        and linux_certification.get("status") == "implemented_fail_closed_native_linux_site_gate"
        and linux_certification.get("platforms") == ["linux/amd64", "linux/arm64"]
        and linux_certification.get("actual_backup_required") is True
        and linux_certification.get("containerized_runner_permitted") is False
        and linux_certification.get("validation_volumes_destroyed_required") is True
        and linux_certification.get("synthetic_candidate_dr_satisfies_site_gate") is False
        and linux_certification.get("minimal_input_production_workflow") is True
        and linux_certification.get("production_operator_required_inputs") == ["backup_dir"]
        and linux_certification.get("value_free_paths_derived_from_manifest_hash") is True
        and linux_certification.get("production_site_evidence_present") is False
        and linux_release.get("activation_gates", {}).get("full_arlis_coa_h3") == "complete"
        and linux_release.get("activation_gates", {}).get("full_arlis_coa_h3_completion_sha256")
        == _sha256_file(root, "data/review/arlis_39n_coa_h3_completion.json")
        and linux_release.get("activation_gates", {}).get("all_currently_satisfied") is False,
        "native Linux release certification evidence is incomplete or over-claimed",
    )
    try:
        from scripts.run_a1_linux_release_certification import load_lock as load_linux_release_lock
    except ModuleNotFoundError as exc:
        if exc.name != "scripts":
            raise
        from run_a1_linux_release_certification import load_lock as load_linux_release_lock

    _linux_lock, linux_lock_sha256 = load_linux_release_lock(root)
    _require(
        linux_certification.get("lock_sha256") == linux_lock_sha256,
        "native Linux release status is not bound to the exact certification lock",
    )
    try:
        from scripts.validate_onprem_deployment import validate as validate_onprem_deployment
    except ModuleNotFoundError as exc:
        if exc.name != "scripts":
            raise
        from validate_onprem_deployment import validate as validate_onprem_deployment

    onprem_result = validate_onprem_deployment(root)
    onprem_profile = linux_release.get("deployment_profile", {})
    _require(
        onprem_profile
        == {
            "status": "pass_digest_pinned_hardened_onprem_profile",
            "profile_version": onprem_result["profile"],
            "compose": "packaging/onprem/docker-compose.onprem.yml",
            "lock": "packaging/onprem/lock.json",
            "lock_sha256": onprem_result["lock_sha256"],
            "database_host_port_published": False,
            "odoo_loopback_only": True,
            "host_tls_proxy_required": True,
            "host_egress_firewall_required": True,
            "docker_secret_files_required": True,
            "docker_secret_reader_group_required": True,
            "container_roots_read_only": True,
            "external_integrations_enabled": False,
            "named_volume_backup_supported": True,
        },
        "hardened on-premise deployment profile is incomplete, stale, or over-claimed",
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
        and "customer_site_native_linux_runtime_certification" in whatsapp_activation.get("production_scope", [])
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
    _require(
        isinstance(provider_chain, list) and len(provider_chain) == 2,
        "voice provider chain must contain primary and fallback",
    )
    _require(
        isinstance(profiles, list) and {item.get("role") for item in profiles} == {"primary", "fallback"},
        "voice roles are incomplete",
    )
    _require(
        voice_benchmark.get("service") == "a1_voice_stt_benchmark"
        and voice_benchmark.get("armenian_locale") == "hy-AM-eastern"
        and voice_benchmark.get("business_corpus_gate", {}).get("status") == "required_not_versioned"
        and voice_benchmark.get("production_policy", {}).get("automatic_promotion_allowed") is False
        and voice_benchmark.get("production_policy", {}).get("public_read_speech_can_satisfy_business_gate") is False,
        "Armenian voice benchmark contract is incomplete or over-claimed",
    )
    _require(
        voice_tts.get("service") == "a1_voice_tts"
        and voice_tts.get("schema_version") == 2
        and voice_tts.get("customer_production_enabled") is False
        and voice_tts.get("production_defaults") == {"ar": None, "en": None, "hy": None, "ru": None}
        and voice_tts.get("quality_policy", {}).get("armenian_release_blocking") is True
        and voice_tts.get("quality_policy", {}).get("robotic_fallback_allowed") is False
        and voice_tts.get("runtime_controls", {}).get("allow_cross_language_fallback") is False
        and voice_tts.get("runtime_controls", {}).get("managed_provider_requires_synthetic_scope") is True
        and voice_tts.get("evaluation_priority", {}).get("managed")
        == ["azure-hy-am-neural-evaluation", "eleven-v3-armenian-evaluation"]
        and any(
            candidate.get("candidate_id") == "piper-gor-v3-evaluation"
            and candidate.get("runtime", {}).get("version") == "1.5.0"
            and candidate.get("production_eligible") is False
            for candidate in voice_tts.get("candidates", [])
        )
        and voice_tts_benchmark.get("corpus_id") == "a1-eastern-armenian-business-tts-v1"
        and voice_tts_benchmark.get("locale") == "hy-AM-eastern"
        and voice_tts_benchmark.get("latency_measurement") == "full_response_ms_not_streaming_first_audio"
        and len(voice_tts_benchmark.get("utterances", [])) == 12,
        "Armenian voice TTS selection is incomplete or over-claimed",
    )
    _require(
        voice_tts_development.get("status") == "pass_dual_arch_linux_runtime_candidate_quality_hold"
        and voice_tts_development.get("linux_certification", {}).get("status")
        == "pass_dual_arch_linux_runtime_candidate"
        and voice_tts_development.get("linux_certification", {}).get("platforms") == ["linux/amd64", "linux/arm64"]
        and voice_tts_development.get("linux_certification", {}).get("runtime_network") == "none"
        and voice_tts_development.get("linux_certification", {}).get("quality_certified") is False
        and voice_tts_development.get("linux_certification", {}).get("production_enabled") is False
        and voice_tts_development.get("listening_packet", {}).get("status") == "NATIVE_REVIEW_REQUIRED"
        and voice_tts_development.get("listening_packet", {}).get("item_count") == 12
        and voice_tts_development.get("activation_gates", {}).get("all_currently_satisfied") is False
        and voice_tts_development.get("quality_certified") is False
        and voice_tts_development.get("production_enabled") is False,
        "Armenian voice TTS Linux development evidence is incomplete or over-claimed",
    )
    _require(
        voice_receptionist.get("service") == "a1_voice_receptionist"
        and voice_receptionist.get("supported_languages") == ["hy", "ru", "en", "ar"]
        and voice_receptionist.get("customer_production_enabled") is False
        and voice_receptionist.get("production_default") is None
        and voice_receptionist.get("model_off_full_pipeline_required") is True
        and voice_receptionist.get("raw_audio_retained_by_default") is False
        and voice_receptionist.get("quality_policy", {}).get("armenian_release_blocking") is True
        and len(voice_receptionist.get("providers", [])) == 6
        and len(voice_receptionist.get("transports", [])) == 3
        and len(voice_receptionist.get("local_armenian_tts_candidates", [])) == 2
        and all(provider.get("production_eligible") is False for provider in voice_receptionist.get("providers", [])),
        "multilingual voice receptionist selection is incomplete or over-claimed",
    )
    voice_media_boundary = voice_receptionist_development.get("release_boundary", {})
    voice_media = voice_receptionist_development.get("media_plane", {})
    voice_media_linux = voice_receptionist_development.get("linux_certification", {})
    voice_media_security = voice_receptionist_development.get("security_boundary", {})
    voice_media_activation = voice_receptionist_development.get("activation_gates", {})
    _require(
        voice_receptionist_development.get("schema_version") == 1
        and voice_media_boundary
        == {
            "base_tag": "v1.0.0",
            "included_in_base_images": False,
            "production_approved": False,
            "promotion_requires_separate_signed_tuple": True,
        }
        and voice_media.get("name") == "a1_voice_receptionist"
        and voice_media.get("version") == voice_receptionist_lock.get("service_version") == "0.2.0"
        and voice_media.get("status") == "pass_model_off_voice_media_native_linux_matrix"
        and voice_media.get("authoritative_control_plane") == "a1_deterministic_receptionist"
        and voice_media.get("selected_framework") == "pipecat"
        and voice_media.get("selected_framework_version") == "1.5.0"
        and voice_media.get("selected_transport") == "livekit_self_hosted"
        and voice_media.get("selected_transport_version") == "1.13.1"
        and voice_media.get("evaluation_alternative") == "livekit_agents_1.6.6"
        and voice_media.get("selection") == "packaging/voice_receptionist_linux/selection.json"
        and voice_media.get("selection_sha256")
        == voice_receptionist_sha
        == voice_receptionist_lock.get("selection_sha256")
        and voice_media.get("requirements") == "packaging/voice_receptionist_linux/requirements.lock"
        and voice_media.get("requirements_sha256")
        == voice_receptionist_lock.get("requirements_sha256")
        == _sha256_file(root, "packaging/voice_receptionist_linux/requirements.lock"),
        "voice media development status is not bound to the exact selection and dependencies",
    )
    _require(
        voice_media_linux.get("status") == "pass_model_off_voice_media_native_linux_matrix"
        and voice_media_linux.get("lock") == "packaging/voice_receptionist_linux/lock.json"
        and voice_media_linux.get("lock_sha256") == _sha256_file(root, "packaging/voice_receptionist_linux/lock.json")
        and voice_media_linux.get("service_tree_sha256") == voice_receptionist_lock.get("service_tree_sha256")
        and _is_sha256(voice_media_linux.get("matrix_receipt_sha256"))
        and voice_media_linux.get("platforms") == voice_receptionist_lock.get("expected_platforms")
        and voice_media_linux.get("distinct_platform_images") is True
        and voice_media_linux.get("generic_value_free_evidence_present") is True
        and voice_media_linux.get("livekit_server_registry_metadata_verified") is True
        and voice_media_linux.get("build_registry_accessed") is True
        and all(
            voice_media_linux.get(field) is False
            for field in (
                "runtime_network_operation_attempted",
                "model_operation_attempted",
                "provider_operation_attempted",
                "private_data_emitted",
                "provider_tuple_signed",
                "production_enabled",
            )
        ),
        "voice media native-Linux matrix is incomplete or over-claimed",
    )
    _require(
        voice_media_security
        == {
            "runtime_network": "none",
            "nonroot_user": "10001:10001",
            "read_only_rootfs": True,
            "capabilities": "none",
            "ports": "none",
            "mounts": "none",
            "provider_credentials_present": False,
            "native_odoo_accounting_actions_blocked": True,
            "media_layer_has_direct_tool_authority": False,
        }
        and voice_media_activation
        == {
            "armenian_business_corpus_quality": "required",
            "certified_natural_armenian_tts": "required",
            "live_four_language_stt_tts_turn_and_tool_benchmark": "required",
            "customer_site_tls_turn_and_telephony": "required",
            "privacy_retention_and_ai_disclosure": "required",
            "provider_tuple_signature": "required",
            "signed_successor_release_tuple": "required",
            "customer_production_enabled": False,
            "all_currently_satisfied": False,
        },
        "voice media security or activation boundary is incomplete or over-claimed",
    )
    voice_release_boundary = voice_development.get("release_boundary", {})
    voice_development_status = voice_development.get("voice_stt", {})
    voice_matrix = voice_development.get("architecture_matrix", {})
    voice_receipts = voice_matrix.get("receipts", {})
    amd64_receipt = voice_receipts.get("linux/amd64", {}) if isinstance(voice_receipts, dict) else {}
    arm64_receipt = voice_receipts.get("linux/arm64", {}) if isinstance(voice_receipts, dict) else {}
    candidate_receipts = (amd64_receipt, arm64_receipt)
    receipt_fields = {
        "binary_sha256",
        "binary_size",
        "model_load_smokes",
        "private_receipt_committed",
        "production_gate_satisfied",
        "quality_gate_satisfied",
        "receipt_sha256",
        "status",
        "value_free",
    }
    voice_quality = voice_development.get("quality_boundary", {})
    voice_activation = voice_development.get("activation_gates", {})
    _require(
        voice_development.get("schema_version") == 1
        and voice_release_boundary
        == {
            "base_tag": "v1.0.0",
            "included_in_base_images": False,
            "production_approved": False,
            "promotion_requires_separate_signed_tuple": True,
        }
        and voice_development_status.get("name") == "a1_voice_stt"
        and voice_development_status.get("status") == "pass_dual_arch_native_linux_runtime_candidates"
        and voice_development_status.get("lock") == "packaging/voice_stt_linux/lock.json"
        and voice_development_status.get("lock_sha256") == _sha256_file(root, "packaging/voice_stt_linux/lock.json")
        and voice_development_status.get("certifier") == "scripts/voice_stt_linux.py"
        and voice_development_status.get("certifier_sha256") == _sha256_file(root, "scripts/voice_stt_linux.py")
        and voice_development_status.get("certifier_sha256") == voice["runtime_certification"]["certifier_sha256"],
        "Armenian voice development status is not bound to the exact lock and certifier",
    )
    _require(
        voice_matrix.get("supported_platforms") == voice.get("supported_platforms") == ["linux/amd64", "linux/arm64"]
        and voice_matrix.get("runtime_candidate_platforms") == ["linux/amd64", "linux/arm64"]
        and voice_matrix.get("pending_platforms") == []
        and voice_matrix.get("matrix_complete") is True
        and voice_matrix.get("production_certified") is False
        and voice_matrix.get("quality_certified") is False
        and voice_matrix.get("value_free_private_evidence_present") is True
        and set(voice_receipts) == {"linux/amd64", "linux/arm64"}
        and all(
            set(receipt) == receipt_fields
            and receipt.get("status") == "PASS_NATIVE_LINUX_RUNTIME_CANDIDATE"
            and _is_sha256(receipt.get("receipt_sha256"))
            and _is_sha256(receipt.get("binary_sha256"))
            and isinstance(receipt.get("binary_size"), int)
            and not isinstance(receipt.get("binary_size"), bool)
            and receipt.get("binary_size", 0) > 0
            and receipt.get("model_load_smokes") == len(voice.get("provider_chain", []))
            and receipt.get("value_free") is True
            and receipt.get("private_receipt_committed") is False
            and receipt.get("production_gate_satisfied") is False
            and receipt.get("quality_gate_satisfied") is False
            for receipt in candidate_receipts
        )
        and voice.get("architecture_certifications") == []
        and voice.get("customer_production_enabled") is False,
        "Armenian voice native-Linux candidate matrix is incomplete or over-claimed",
    )
    _require(
        voice_quality
        == {
            "armenian_release_blocking": True,
            "public_read_speech_gate_satisfied": False,
            "consented_business_corpus_status": "required_not_versioned",
            "automatic_promotion_allowed": False,
        }
        and voice_activation
        == {
            "native_linux_amd64_runtime": "development_candidate_pass",
            "native_linux_arm64_runtime": "development_candidate_pass",
            "armenian_business_corpus_quality": "required",
            "owner_deployment_approval": "required",
            "customer_production_enabled": False,
            "all_currently_satisfied": False,
        },
        "Armenian voice quality or activation boundary is incomplete or over-claimed",
    )

    production_evidence = distribution.get("production_evidence")
    _require(isinstance(production_evidence, dict), "distribution production evidence policy is missing")
    tuple_relative = production_evidence.get("signed_release_tuple")
    _require(isinstance(tuple_relative, str) and tuple_relative, "signed release tuple path is missing")
    tuple_path = root / tuple_relative
    tuple_present = tuple_path.is_file() and not tuple_path.is_symlink()
    tuple_valid = False
    tuple_error = None
    tuple_status = None
    tuple_required_holds: list[str] = []
    tuple_owner_review_complete = False
    if tuple_present:
        try:
            from scripts import a1_release_tuple
        except ModuleNotFoundError as exc:
            if exc.name != "scripts":
                raise
            import a1_release_tuple

        try:
            signed_tuple = a1_release_tuple.validate_tuple(root=root, tuple_path=tuple_path)
        except a1_release_tuple.A1ReleaseTupleError as exc:
            tuple_error = str(exc)
        else:
            tuple_valid = True
            tuple_status = signed_tuple["body"]["status"]
            tuple_required_holds = signed_tuple["body"]["required_holds"]
            tuple_owner_review_complete = signed_tuple["body"][
                "approval_scope"
            ] == "owner_authorized_local_successor_candidate" and _is_sha256(
                signed_tuple["body"]["owner_authorization_sha256"]
            )

    promotion_attestation_path = root / PROMOTION_ATTESTATION_PATH
    promotion_attestation_present = promotion_attestation_path.is_file() and not promotion_attestation_path.is_symlink()
    promotion_attestation_valid = False
    promotion_attestation_error = None
    promotion_attestation: dict[str, Any] | None = None
    if promotion_attestation_present:
        try:
            from scripts import a1_promotion_attestation
        except ModuleNotFoundError as exc:
            if exc.name != "scripts":
                raise
            import a1_promotion_attestation

        try:
            promotion_attestation = a1_promotion_attestation.validate_attestation(
                root=root,
                attestation_path=promotion_attestation_path,
            )
        except (
            a1_promotion_attestation.PromotionAttestationError,
            a1_promotion_attestation.a1_release_tuple.A1ReleaseTupleError,
        ) as exc:
            promotion_attestation_error = str(exc)
        else:
            promotion_attestation_valid = True

    current_holds: list[str] = []
    if translation_h2.get("occurrence_count"):
        current_holds.append(
            f"{translation_h2['decision_count']:,} Armenian H2 reviewer decisions "
            f"covering {translation_h2['occurrence_count']:,} occurrences remain"
        )
    if not tuple_present:
        current_holds.append("the current signed release tuple is absent")
    elif not tuple_valid:
        current_holds.append("the existing signed release tuple is stale for the current exact source graph")
    else:
        if not promotion_attestation_present:
            current_holds.append("the detached exact-candidate promotion attestation is absent")
        elif not promotion_attestation_valid:
            current_holds.append("the detached exact-candidate promotion attestation is stale")
        current_holds.extend(
            SIGNED_HOLD_DESCRIPTIONS.get(code, f"signed release hold `{code}` remains required")
            for code in tuple_required_holds
        )
    if not tuple_valid or not translation_h2_complete:
        current_status = "HOLD"
    elif tuple_required_holds:
        current_status = "SIGNED CANDIDATE / PRODUCTION HOLD"
    else:
        current_status = "READY FOR FINAL PROMOTION"

    addon_manifests = sorted((root / "addons_a1").glob("*/__manifest__.py"))
    _require(addon_manifests, "no A1 addon manifests found")

    return {
        "addon_manifest_count": len(addon_manifests),
        "armsoft": armsoft,
        "a1_agent_version": a1_agent_version,
        "telegram": telegram,
        "telegram_version": telegram_version,
        "bank": bank,
        "baseline_version": baseline_version,
        "coverage": coverage,
        "copilot": copilot,
        "coa_candidate": coa_candidate,
        "coa_h3_completion": coa_h3_completion,
        "coa_h3_pre_review": coa_h3_pre_review,
        "coa_validation": coa_validation,
        "current_holds": current_holds,
        "current_status": current_status,
        "decision": decision,
        "distribution": distribution,
        "identity": identity,
        "install_order": install_order,
        "linux_release": linux_release,
        "matrix": matrix,
        "marketplace": marketplace,
        "marketplace_validation": marketplace_validation,
        "oca_maturities": dict(sorted(maturities.items())),
        "oca_packs": dict(sorted(packs.items())),
        "oca_tiers": dict(sorted(tiers.items())),
        "optional_install_order": optional_install_order,
        "onprem_profile": onprem_profile,
        "pins": pins,
        "product": product,
        "product_languages": product_languages,
        "runtime": runtime,
        "signed_tuple_path": tuple_relative,
        "signed_tuple_present": tuple_present,
        "signed_tuple_valid": tuple_valid,
        "signed_tuple_error": tuple_error,
        "signed_tuple_owner_review_complete": tuple_owner_review_complete,
        "signed_tuple_status": tuple_status,
        "signed_tuple_required_holds": tuple_required_holds,
        "promotion_attestation_path": PROMOTION_ATTESTATION_PATH,
        "promotion_attestation_present": promotion_attestation_present,
        "promotion_attestation_valid": promotion_attestation_valid,
        "promotion_attestation_error": promotion_attestation_error,
        "promotion_attestation": promotion_attestation,
        "source_modes": source_modes,
        "profile_admission_policy": profile_admission_policy,
        "profile_admission_policy_sha256": profile_admission_policy_sha256,
        "armenian_linguistic_qa": armenian_linguistic_qa,
        "armenian_linguistic_delta": armenian_linguistic_delta,
        "translation_h2": translation_h2,
        "translation_h2_complete": translation_h2_complete,
        "version": version,
        "voice": voice,
        "voice_benchmark": voice_benchmark,
        "voice_development": voice_development,
        "voice_tts": voice_tts,
        "voice_tts_benchmark": voice_tts_benchmark,
        "voice_tts_development": voice_tts_development,
        "voice_receptionist": voice_receptionist,
        "voice_receptionist_development": voice_receptionist_development,
        "voice_receptionist_lock": voice_receptionist_lock,
        "wav_adapter_version": wav_adapter_version,
        "wav_evaluation": wav_evaluation,
        "whatsapp": whatsapp,
        "whatsapp_contract": whatsapp_contract,
        "whatsapp_version": whatsapp_version,
    }


def _feature_rows(state: dict[str, Any]) -> list[tuple[str, str, str, str]]:
    modes = state["source_modes"]["modes"]
    voice_successor_gate = (
        "Successor tuple state is assessed at read time; run `python3 scripts/a1_release_tuple.py validate`."
    )
    platform_gate = (
        "The hardened digest-pinned on-prem profile passes its fail-closed lock. Exact-candidate install, "
        "clone-upgrade, bundle, restore, tuple, and detached-attestation evidence remain promotion-time gates; "
        "assess the signed bindings with `python3 scripts/a1_release_tuple.py validate` and "
        "`python3 scripts/a1_promotion_attestation.py validate`."
    )
    distribution_gate = (
        "The v1.0.0 pilot artifact is immutable. Assess the expanded graph's signed tuple and detached clean-promotion "
        "attestation at read time with `python3 scripts/a1_release_tuple.py validate` and "
        "`python3 scripts/a1_promotion_attestation.py validate`; production remains independently gated."
    )
    if state["translation_h2_complete"]:
        h2_delivery = "PASS"
        h2_gate = (
            f"Exact owner-authorized H2 is complete: {state['translation_h2']['total_approved_decisions']:,} decisions / "
            f"{state['translation_h2']['total_approved_occurrences']:,} occurrences are applied; review pending is zero. "
            f"Deterministic linguistic QA has zero blockers across {state['armenian_linguistic_qa']['modules']:,} catalogs; "
            f"{state['armenian_linguistic_qa']['severity_counts'].get('advisory', 0):,} non-blocking advisories remain visible."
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
            "`data/governance/odoo_install_matrix_v0.8.json`, `addons_oca/pins.yml`, "
            "`release/a1_suite_linux_development.yml`, `release/a1-suite-promotion-attestation.json`, "
            "`packaging/onprem/lock.json`, "
            "`packaging/a1_linux_release_cert/lock.json`",
        ),
        (
            "Armenian UI and PDF localization",
            h2_delivery,
            h2_gate,
            "`i18n/coverage.json`, `data/review/translation_h2_completion.json`, "
            "`data/evidence/armenian_linguistic_qa_v1.json`, `data/review/armenian_linguistic_repair_delta.json`, "
            "`scripts/armenian_linguistic_qa.py`",
        ),
        (
            "Armenian, English, and Russian product-language baseline",
            "PASS",
            f"Armenian remains the exact H2-controlled default; English is the source/fallback; Russian is active "
            f"and selectable with 100% valid A1-owned coverage and "
            f"{state['product_languages']['languages']['russian']['coverage_percent']:.1f}% valid coverage across "
            "the exact Odoo/OCA/A1 graph. Every upstream fallback is measured and disclosed rather than presented "
            "as a Russian translation.",
            "`data/governance/product_language_baseline_v1.json`, `data/evidence/product_languages/product_language_baseline_v1.json`, `scripts/product_language_baseline.py`",
        ),
        (
            "Armenian statutory COA reference and source mapping",
            "PASS / H3 COMPLETE",
            f"All {state['coa_h3_completion']['approved_row_count']:,} exact rows, "
            f"{state['coa_h3_completion']['source_correction_count']} source-corroborated changes, and "
            f"{state['coa_h3_completion']['source_anomaly_count']} source anomalies are owner-authorized, hash-bound, validator-clean, "
            "and promoted into the reference seed. Review coverage retained P0/P1/P2/P3 tiers of "
            f"{state['coa_h3_pre_review']['review_tier_counts']['P0']}/"
            f"{state['coa_h3_pre_review']['review_tier_counts']['P1']}/"
            f"{state['coa_h3_pre_review']['review_tier_counts']['P2']}/"
            f"{state['coa_h3_pre_review']['review_tier_counts']['P3']}. "
            "Native Odoo accounting remains unauthorized.",
            "`data/review/arlis_39n_coa_h3_completion.json`, `scripts/promote_arlis_coa.py`, `addons_a1/a1_l10n_am_coa_reference`",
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
            "FILE AND SIGNED PROJECTION INTAKE IMPLEMENTED / LIVE API HOLD",
            "The contract-locked GET-only connector preserves signed raw pages, immutable normalized versions, an overlap cursor, idempotency, retries, and reconciliation before cursor advance. Its canonical signed normalized bundle enters an append-only Odoo cash-flow projection with deterministic quarantine and no native accounting writes. A provider-off native Linux amd64/arm64 matrix passes for the exact runtime tree. Version 0.5.0 adds an explicit sandbox-only OAuth/mTLS runner, value-free audit, systemd credentials, and a one-shot unit that denies non-local egress until an exact customer drop-in is reviewed. The signed customer/provider activation certifier binds the exact release, connector, ten external gates, and latest reconciled projection, but no production receipt exists. Live activation remains HOLD for the exact private bank contract, sandbox source-to-A1 tie-out, customer-native network-enabled amd64/arm64 receipts, IP allowlist, secret-store evidence, customer reconciliation, and signed provider tuple.",
            "`addons_a1/a1_suite_dynamic_cashflow`, `connectors/a1_bank_readonly`, `release/ameriabank_readonly_development.yml`, `docs/runbooks/ameriabank_readonly_onboarding.md`",
        ),
        (
            "Armsoft certified file import",
            "IMPLEMENTED",
            f"Mode status: `{modes['file_import']['availability']}`; every customer still needs an exact product/version/build profile and source reconciliation.",
            "`data/governance/armsoft_source_modes_v1.json`",
        ),
        (
            "Armsoft exact product/version/build admission",
            "IMPLEMENTED / CERTIFICATION CANDIDATE ONLY",
            f"Policy `{state['profile_admission_policy']['policy_id']}` is SHA-256 locked as `{state['profile_admission_policy_sha256']}`. Exact vendor-supported releases use a rolling {state['profile_admission_policy']['rolling_recent_window_years']}-calendar-year window; older exact profiles require a customer-specific legacy exception and remain file/SQL only. Source-selection schema v2 now binds the short-lived owner-only policy/request/receipt/source-identity evidence, and SQL plus online activation revalidate and sign that exact binding. Admission still cannot enable credentials, networking, synchronization, publication, source writes, or native Odoo accounting by itself; inferred and schema-v1 selections cannot activate.",
            "`connectors/a1_armsoft_mirror/profile_admission_policy.json`, `docs/runbooks/armsoft_profile_admission.md`",
        ),
        (
            "Armsoft private read-only database mirror and drill-down trace",
            "OPTIONAL DEVELOPMENT CANDIDATE",
            f"Mode status: `{modes['database_mirror']['availability']}`; the value-free native `linux/amd64` and `linux/arm64` engineering matrix passes for the exact current connector tree. Signed activation now requires the exact schema-v2 owner selection and admission pair. A dedicated least-privilege source principal, customer-bound native Linux and ODBC evidence, H2, reconciliation, and a signed connector tuple remain required. No broad administrator account, silent fallback, or guessed nearest version is permitted.",
            "`release/armsoft_mirror_development.yml`, `docs/runbooks/armsoft_source_mirror_operations.md`",
        ),
        (
            "Armsoft online API and explicit hybrid control mode",
            "SIGNED TRACE PUBLICATION CERTIFIER / CUSTOMER ACTIVATION HOLD",
            f"API: `{modes['online_api']['availability']}` with signed raw pages, receipt-only acquisition cursors, deterministic staging, and disabled-by-default scheduling; hybrid: `{modes['hybrid']['availability']}`. Connector 0.11.0 still requires the complete application cycle, latest reconciled SQL publication, full transaction multiset, explicit disposition for every observed document type, and exact document/item linkage. It now adds a short-lived Ed25519 customer activation plus an append-only trace publication and transactional monotonic cursor in the same owner-only candidate database. Backdated corrections can become the active trace without cursor regression. Published rows contain only exact trace keys and hashes; SQL remains the sole financial projection and no journal amount, balance, P&L, source write, or native Odoo accounting write is added. No customer activation receipt is shipped. Exact customer policy/route evidence, dual-source reconciliation, entitlement, customer-native Linux, H5/rights, recovery, release identity, and scoped owner activation therefore remain fail-closed before any production publication.",
            "`connectors/a1_armsoft_mirror/hybrid_trace_projection_lock.json`, `connectors/a1_armsoft_mirror/hybrid_trace_publication_lock.json`, `docs/armsoft_connection_modes.md`, `docs/runbooks/armsoft_source_mirror_operations.md`",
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
            "SIGNED ACTIVATION CERTIFIER IMPLEMENTED / EXACT ATE-2 CANDIDATE / OPTIONAL HOLD",
            "The gateway now rejects direct production booleans and systemd revalidates a short-lived Ed25519 receipt against the exact customer identities, signed release, production corpus, indexes, provider route, evaluation, and nine distinct evidence gates before startup. No production receipt is present. The model-off Linux amd64/arm64 matrix and frozen 51-case ATE-2 development benchmark pass; ATE-2 remains ranking-only. Commercial corpus rights, reviewed production corpus, native customer-site evidence, expert review, production evaluation, customer policy, provider tuple, and scoped owner activation remain HOLD.",
            "`addons_a1/a1_suite_copilot`, `services/a1_copilot_gateway`, `scripts/copilot_activation.py`, `release/copilot_gateway_development.yml`, `docs/runbooks/copilot_production_activation.md`",
        ),
        (
            "Local multilingual A1 operational agent",
            "MODEL-OFF OPTIONAL IMPLEMENTATION",
            f"Version `{state['a1_agent_version']}` maps Armenian, English, Russian, and Arabic requests to exactly one typed Copilot capability. It rejects amount-only or ambiguous document identities, keeps Armsoft synchronization behind a separate owner-confirmed idempotent command, opens no listener, and inherits the Unix peer, company, user, role, and channel gates of the Copilot gateway.",
            "`services/a1_agent`, `docs/agents/A1_AGENT_POLICY.md`",
        ),
        (
            "Telegram copilot and multilingual voice channel",
            "SIGNED ACTIVATION CERTIFIER IMPLEMENTED / PROVIDER DISABLED / CUSTOMER HOLD",
            f"Version `{state['telegram_version']}` is DM-only, outbound long-polling, and disabled by default. Its Ed25519 certifier binds the exact customer, bot, identity registry, transport contract, signed A1 release, features, retention, Unix gateway, and nine distinct current evidence gates, plus two voice gates when enabled. Systemd revalidates the release and receipt before startup; direct production booleans and development overrides are rejected. No production receipt, credential, customer registry, or provider activation is present. Owner authorization satisfies only the owner gate; bot registration, sender/privacy review, native Linux, egress, sidecars, secrets, rollback, and optional voice evidence remain required.",
            "`services/a1_telegram_bridge`, `scripts/telegram_activation.py`, `release/telegram_bridge_development.yml`, `packaging/systemd/a1-suite-telegram-bridge.service`, `docs/runbooks/telegram_bridge_onboarding.md`",
        ),
        (
            "WhatsApp Cloud API copilot channel",
            "IMPLEMENTED DEVELOPMENT CANDIDATE / PROVIDER DISABLED",
            f"Version `{state['whatsapp_version']}` verifies the raw HMAC before strict parsing, never persists the complete webhook body, and hashes unsupported and unregistered identities. Its 31-day Ed25519 receipts bind the exact customer registry, WABA, phone, retention, Nginx peer, signed A1 release, and canonical owner-only evidence packet; production additionally requires a semantically validated signed component archive and exact copilot socket. Systemd revalidates the provider-off boundary before startup. SQLite DELETE journaling, secure deletion, no-sidecar checks, and legacy VACUUM provide logical overwrite without claiming physical erasure. Meta Graph API `v25.0` is exact-pinned and the fresh value-free model-off native `linux/amd64` and `linux/arm64` matrix passes. No credential, customer registry, activation, public listener, provider call, or production enablement exists; owner approval cannot replace customer-site Linux/egress certification or the remaining provider, privacy, and engineering gates.",
            "`services/a1_whatsapp_bridge`, `release/whatsapp_bridge_development.yml`, `docs/runbooks/whatsapp_cloud_api_onboarding.md`",
        ),
        (
            "Armenian voice STT",
            "DUAL-ARCH NATIVE-LINUX RUNTIME CANDIDATES / QUALITY HOLD",
            f"Primary/fallback are pinned; both `linux/amd64` and `linux/arm64` passed exact model-load candidate certification. The production lock still has zero promoted architecture certifications and status `{state['voice']['release_status']}`. The exact FLEURS Armenian read-speech contract is comparison evidence only; the consented A1 business corpus is `{state['voice_benchmark']['business_corpus_gate']['status']}` and cannot be replaced by public speech.",
            "`release/voice_stt_development.yml`, `packaging/voice_stt_linux/lock.json`, `data/governance/armenian_voice_stt_benchmark_v1.json`, `docs/armenian_voice_stt_selection.md`",
        ),
        (
            "Armenian voice TTS",
            "DUAL-ARCH LINUX RUNTIME CANDIDATE + 12-CASE NATIVE BENCHMARK / QUALITY HOLD",
            "The exact Armenian-only Piper v3 route passes model-load synthesis on Linux amd64 and arm64 under network-none, read-only, non-root controls. The hash-only runtime, deterministic finance/date/code normalization, Azure Armenian and Eleven v3 synthetic comparison adapters, and a 12-case Eastern Armenian business listening packet are implemented. Cross-language and arbitrary installed-voice fallback are mechanically forbidden. The local voice remains unpromoted: training-data rights, completed native listening, finance pronunciation, real streaming first-audio latency, provider/customer controls, and a signed successor tuple remain mandatory.",
            "`release/voice_tts_development.yml`, `packaging/voice_tts_linux/runtime-lock.json`, `data/governance/armenian_voice_tts_benchmark_v1.json`, `services/a1_voice_tts`, `services/a1_tts`",
        ),
        (
            "WAV.am Armenian speech provider candidate",
            "SYNTHETIC EVALUATION HOLD",
            f"Adapter version `{state['wav_adapter_version']}` uses an owner-only no-follow token and a hash-pinned contract transcribed from authenticated official documentation. Customer audio is mechanically blocked even if environment approval flags are asserted. Exact API/service identity, commercial and data-processing rights, native Eastern Armenian business quality, live Linux latency/failure evidence, and a signed provider/customer tuple remain required.",
            "`services/a1_voice_wav_am`, `data/governance/wav_am_evaluation_v1.json`, `docs/research/WAV_AM_A1_EVALUATION_20260719.md`",
        ),
        (
            "Armenian-first voice assistant and receptionist",
            "MODEL-OFF MEDIA MATRIX PASS / PROVIDERS DISABLED",
            "The four-language deterministic control plane and exact Pipecat 1.5.0 plus self-hosted LiveKit 1.13.1 "
            "media candidate pass hardened model-off `linux/amd64` and `linux/arm64` certification. No model, "
            "provider, credentials, runtime network, mounts, ports, or direct tool authority were present. "
            f"{voice_successor_gate} Natural Eastern Armenian TTS and business quality, live four-language latency "
            "and interruption, customer TLS/TURN/telephony, privacy terms, and provider signature remain required.",
            "`services/a1_voice_receptionist`, `release/voice_receptionist_development.yml`, `packaging/voice_receptionist_linux/lock.json`, `docs/future/VOICE_RECEPTIONIST_ARCHITECTURE_V0_3.md`",
        ),
        (
            "Studio and general low-code tooling",
            "IMPLEMENTED GOVERNED BASELINE",
            "Owner-approved, hash-bound revisions create only multilingual scalar company-dependent fields on ten exact operational models. User code/XML, arbitrary automation, finance/identity models, type mutation, and context-forged activation fail closed; a generic builder remains deferred.",
            "`addons_a1/a1_suite_configuration`, `docs/a1_governed_configuration.md`",
        ),
        (
            "Free Odoo Apps marketplace additions",
            "EVIDENCE-BOUND DISCOVERY BASELINE",
            f"Popularity is discovery input, not admission evidence. All {state['marketplace']['summary']['ranked_candidates_dispositioned']} modules on the current ranked page have explicit decisions. "
            f"{state['marketplace']['summary']['admitted']} popular free OCA modules satisfy the complete pin, runtime-profile, Armenian-translation, SBOM, source, rollback, and lockdown evidence contract: "
            f"{state['marketplace']['summary']['admitted_default']} default and {state['marketplace']['summary']['admitted_optional']} optional. "
            f"{state['marketplace']['summary']['held']} are held and {state['marketplace']['summary']['rejected']} are rejected. Every refresh must pass the same complete gate set.",
            "`data/governance/odoo_apps_marketplace_admission_v2.json`, `data/governance/odoo_apps_marketplace_snapshot_20260723.json`, `docs/odoo_apps_marketplace_admission.md`, `addons_oca/pins.yml`",
        ),
        (
            "Signed on-premise distribution and update channel",
            EXPANDED_RELEASE_READ_TIME,
            distribution_gate,
            "`data/governance/distribution_bundle_policy.json`, `docs/production_cutover_runbook_v1.0.md`",
        ),
    ]


def render_completion_audit(state: dict[str, Any]) -> str:
    totals = state["coverage"]["totals"]
    tiers = state["oca_tiers"]
    archive_sha = state["runtime"]["inputs"]["zip_sha256"]
    h2 = state["translation_h2"]
    h2_rows = (
        [
            f"| Armenian H2 approved decisions / occurrences | {h2['total_approved_decisions']:,} / {h2['total_approved_occurrences']:,} |",
            *(
                [
                    f"| Armenian H2 current successor cycle decisions / occurrences | {h2['cycle_total_approved_decisions']:,} / {h2['cycle_total_approved_occurrences']:,} |"
                ]
                if h2.get("schema_version") == 3
                else []
            ),
            f"| Armenian H2 signed carry-forward decisions / occurrences | {h2['carryforward_covered_decisions']:,} / {h2['carryforward_covered_occurrences']:,} |",
            "| Armenian H2 remaining reviewer decisions / occurrences | 0 / 0 |",
            f"| Armenian H2 repeated decisions saved | {h2['deduplication_savings']:,} |",
            f"| Armenian linguistic QA blockers / advisories | "
            f"{state['armenian_linguistic_qa']['severity_counts'].get('blocking', 0):,} / "
            f"{state['armenian_linguistic_qa']['severity_counts'].get('advisory', 0):,} |",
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
    blockers.extend(
        [
            "Assess the signed successor tuple at read time with `python3 scripts/a1_release_tuple.py validate`.",
            "Assess the detached exact-candidate engineering evidence at read time with "
            "`python3 scripts/a1_promotion_attestation.py validate`.",
            "The one-input fail-closed certifier is ready. Run "
            "`make a1-linux-production-certify A1_LINUX_BACKUP_DIR=/secure/path/to/actual-backup` on the deployed "
            "native Linux target and bind the owner-only receipt hash into H4.",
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
        "- **Current expanded development graph:** promotion state is assessed at read time; run "
        "`python3 scripts/a1_release_tuple.py validate` and `python3 scripts/a1_promotion_attestation.py validate`. "
        "Production remains independently gated.",
        "- **Owner promotion review:** assessed through the signed tuple at read time; run "
        "`python3 scripts/a1_release_tuple.py validate`. Owner approval never waives engineering, security, privacy, "
        "licensing, provider, customer, or site evidence.",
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
        f"| Marketplace-admitted free apps, default / optional | {state['marketplace']['summary']['admitted']:,}, {state['marketplace']['summary']['admitted_default']:,} / {state['marketplace']['summary']['admitted_optional']:,} |",
        f"| Marketplace candidates explicitly held | {state['marketplace']['summary']['held']:,} |",
        f"| Marketplace candidates explicitly rejected | {state['marketplace']['summary']['rejected']:,} |",
        f"| Armenian structural candidates | {totals['translated']:,} / {totals['terms']:,} ({totals['coverage_percent']:.1f}%) |",
        f"| Armenian missing candidates | {totals['missing']:,} |",
        f"| Russian valid exact-graph translations / source terms | "
        f"{state['product_languages']['languages']['russian']['valid']:,} / "
        f"{state['product_languages']['languages']['russian']['terms']:,} "
        f"({state['product_languages']['languages']['russian']['coverage_percent']:.1f}%) |",
        f"| Russian A1-owned valid coverage | "
        f"{state['product_languages']['languages']['russian']['origins']['a1']['valid']:,} / "
        f"{state['product_languages']['languages']['russian']['origins']['a1']['terms']:,} (100.0%) |",
        *h2_rows,
        f"| Current signed release tuple | {RELEASE_TUPLE_READ_TIME} |",
        f"| Detached promotion attestation | {PROMOTION_ATTESTATION_READ_TIME} |",
        f"| Full ARLIS COA candidate / unique codes / review items | {state['coa_candidate']['candidate_row_count']:,} / {state['coa_candidate']['unique_account_code_count']:,} / {state['coa_candidate']['review_item_count']:,} |",
        f"| ARLIS H3 promoted rows / pending decisions | {state['coa_h3_completion']['approved_row_count']:,} / {state['coa_h3_completion']['pending_row_count']:,} |",
        f"| ARLIS H3 workbook P0 / P1 / P2 / P3 | {state['coa_h3_pre_review']['review_tier_counts']['P0']:,} / {state['coa_h3_pre_review']['review_tier_counts']['P1']:,} / {state['coa_h3_pre_review']['review_tier_counts']['P2']:,} / {state['coa_h3_pre_review']['review_tier_counts']['P3']:,} |",
        f"| Exact translation graph SHA-256 | `{state['coverage']['graph_sha256']}` |",
        f"| Armenian voice native-Linux runtime candidates | {len(state['voice_development']['architecture_matrix']['runtime_candidate_platforms'])} / {len(state['voice_development']['architecture_matrix']['supported_platforms'])} |",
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
    return (
        "\n".join(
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
                "| Voice assistant and receptionist | Optional Armenian-first four-language control plane; all media and model providers remain certification-gated. |",
                "| Telegram channel | Disabled-by-default DM-only outbound bridge with keyed local audit/prefs and a fail-closed Ed25519 certifier bound to the exact customer, bot, release, runtime, and evidence; no production receipt or provider activation is present. |",
                "| WhatsApp channel | Signed-webhook/model-off candidate pinned to Meta Graph API v25.0 with a passing generic Linux amd64/arm64 matrix; provider disabled until customer registration, site/egress certification, and Ed25519 activation. |",
                "| Studio / low-code | Implemented governed scalar configuration baseline; generic builder deferred. |",
                f"| Marketplace apps | Evidence-bound discovery baseline: all {state['marketplace']['summary']['ranked_candidates_dispositioned']} current first-page modules are dispositioned; {state['marketplace']['summary']['admitted']} satisfy every admission gate ({state['marketplace']['summary']['admitted_default']} default, {state['marketplace']['summary']['admitted_optional']} optional), {state['marketplace']['summary']['held']} are held, and {state['marketplace']['summary']['rejected']} are rejected. Popularity never auto-admits code. |",
                "| Armsoft connectivity | Selectable file, database, online API, or hybrid profile; online has signed acquisition scheduling plus a durable exact-request handoff to a network-disabled, secret-free, append-only application stager. Hybrid additionally has a complete-document-type, latest-SQL-reconciled, append-only trace candidate with bounded owner diagnostics. Full customer-wide reconciliation, signed production activation, production projection/cursor, and per-customer certification remain pending. |",
                "| Bank cash-flow connectivity | Signed append-only projection, fail-closed customer/provider activation certifier, provider-off Linux amd64/arm64 packaging, and an explicit deny-by-default sandbox runner pass; no production receipt exists and every live bank/customer tuple remains private-contract, sandbox, customer-native launcher, secret-store, reconciliation, and activation gated. |",
                "",
                "The current expanded profile's promotion state is assessed at read time — run "
                "`python3 scripts/a1_release_tuple.py validate` and "
                "`python3 scripts/a1_promotion_attestation.py validate`. See `docs/CURRENT_COMPLETION_AUDIT.md` and `GATES.md`.",
            ]
        )
        + "\n"
    )


def render_gates(state: dict[str, Any]) -> str:
    h2 = state["translation_h2"]
    h2_gate = (
        f"| Armenian linguistic H2 | **PASS** | Exact owner-authorized review is applied: "
        f"{h2['total_approved_decisions']:,} decisions cover {h2['total_approved_occurrences']:,} occurrences; pending is zero. |"
        if state["translation_h2_complete"]
        else f"| Armenian linguistic H2 | **HOLD** | Exact packet generated: {h2['decision_count']:,} human decisions "
        f"cover {h2['occurrence_count']:,} uncovered occurrences after {h2['carryforward_covered_decisions']:,} exact signed decisions were carried forward; the owner-local resumable reviewer is ready, but unsigned automated QA is not approval. |"
    )
    voice_gate = (
        "Exact Pipecat 1.5.0 plus self-hosted LiveKit 1.13.1 model-off `linux/amd64` and `linux/arm64` "
        "certification passes. Successor tuple state is assessed at read time; run "
        "`python3 scripts/a1_release_tuple.py validate`. One Armenian-quality route, privacy/disclosure, telephony, "
        "four-language latency, and provider certification remain required before activation."
    )
    promotion_gate = (
        "| Current clean install, clone-upgrade, bundle, and restore | **ASSESSED AT READ TIME** | "
        f"{PROMOTION_ATTESTATION_READ_TIME}. Production approval remains independent. |"
    )
    return (
        "\n".join(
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
                f"| Armenian / English / Russian baseline | **PASS** | Required order is Armenian, English, Russian; "
                f"A1-owned Russian coverage is 100%, exact-graph Russian coverage is "
                f"{state['product_languages']['languages']['russian']['coverage_percent']:.1f}%, and upstream fallbacks "
                "remain explicit. |",
                f"| Current signed release tuple | **ASSESSED AT READ TIME** | {RELEASE_TUPLE_READ_TIME}. |",
                promotion_gate,
                "| Accounting and valuation lockdown | **REQUIRED INVARIANT** | Zero unauthorized native accounting, payment, reconciliation, analytic, and valuation writes. |",
                f"| ARLIS COA review | **PASS / H3 COMPLETE** | {state['coa_h3_completion']['approved_row_count']:,} reviewed rows / "
                f"{state['coa_h3_completion']['source_correction_count']} source-corroborated changes / "
                f"{state['coa_h3_completion']['source_anomaly_count']} anomaly dispositions are hash-bound and promoted; native Odoo accounting remains unauthorized. |",
                "| Armsoft database mirror | **OPTIONAL HOLD** | Exact customer profile, source rights, read-only principal proof, full reconciliation, Linux, H2, and signed connector tuple. |",
                "| Armsoft online API / hybrid | **SIGNED TRACE PUBLICATION CERTIFIER / CUSTOMER ACTIVATION HOLD** | Connector 0.11.0 adds a short-lived Ed25519 customer activation, append-only trace publication, and transactional monotonic trace cursor over the complete reconciled candidate. Backdated corrections cannot regress the cursor. SQL remains the sole financial projection; published trace rows carry keys and hashes only. No customer receipt exists, so customer policy/route evidence, full dual-source reconciliation, entitlement, customer-native Linux, H5/rights, recovery, exact release identity, and scoped activation remain required before publication. No silent fallback, amount-only link, guessed document type, source write, or native Odoo accounting write. |",
                "| Ameriabank live feed | **EXPLICIT SANDBOX RUNNER + SIGNED PROJECTION + ACTIVATION CERTIFIER / LIVE HOLD** | Generic GET-only acquisition, signed raw evidence, immutable normalized versions, cursor safety, reconciliation, append-only Odoo cash-flow projection, a fail-closed signed customer/provider certifier, provider-off Linux amd64/arm64 packaging, and a deny-by-default OAuth/mTLS sandbox runner pass. No production receipt exists; exact private bank agreement/API/sandbox tie-out, customer-native network-enabled amd64/arm64 receipts, IP allowlist, customer tie-out, secret store, and provider tuple remain required. |",
                "| Telegram | **SIGNED ACTIVATION CERTIFIER / PROVIDER DISABLED / CUSTOMER HOLD** | Version 0.3.0 is disabled by default and requires a short-lived Ed25519 receipt bound to the exact customer, bot, registry, contract, signed release, features, retention, Unix gateway, and nine distinct evidence gates plus two when voice is enabled. Systemd revalidates everything before startup. No receipt, credential, registry, or provider activation exists; owner authorization closes only the owner gate. |",
                "| WhatsApp | **EXACT ACTIVATION CERTIFIER / PROVIDER DISABLED / CUSTOMER ACTIVATION HOLD** | Version 0.3.0 uses 31-day Ed25519 receipts, exact signed A1 release binding, canonical owner-only gate receipts, and a systemd preflight. Production additionally requires a semantically validated signed component archive and exact copilot socket. Generic value-free Linux amd64/arm64 passes; no customer-bound Ed25519 production receipt, credential, registry, provider call, or production enablement exists, and owner authorization closes only the owner gate. |",
                "| Community Copilot / legal RAG | **SIGNED ACTIVATION CERTIFIER IMPLEMENTED / EXACT ATE-2 CANDIDATE / PRODUCTION HOLD** | Direct production booleans are rejected. A systemd preflight now requires a short-lived Ed25519 receipt bound to the customer identities, exact signed release, reviewed production corpus and indexes, provider route, production evaluation, and nine distinct evidence gates. No production receipt is present. The model-off Linux amd64/arm64 matrix and 51-case ATE-2 development benchmark pass; ATE-2 remains ranking-only. Commercial rights, reviewed production sources, native customer-site evidence, expert review, production evaluation, customer policy, provider tuple, and scoped owner activation remain required. |",
                f"| Armenian voice STT | **QUALITY HOLD** | Exact model-load candidates PASS on `linux/amd64` and `linux/arm64`. The production lock still promotes zero architectures. `{state['voice']['release_status']}`; public FLEURS comparison cannot satisfy the missing consented business corpus or business-language quality gate. |",
                "| Armenian voice TTS | **DUAL-ARCH LINUX RUNTIME CANDIDATE / QUALITY HOLD** | The exact Armenian-only Piper v3 runtime passes model-load synthesis on Linux amd64 and arm64 under hardened controls; managed synthetic comparators and a 12-case native-listening packet are implemented. Training-data/commercial rights, completed native listening, finance pronunciation, real streaming first-audio latency, provider/customer activation, and a signed successor tuple remain required. |",
                f"| Voice assistant / receptionist | **OPTIONAL HOLD** | {voice_gate} |",
                f"| Odoo Apps marketplace admission | **PASS** | Hash-bound top-{state['marketplace']['summary']['ranked_candidates_dispositioned']} snapshot coverage is complete. The offline registry admits {state['marketplace']['summary']['admitted']} apps only with full pin/runtime/translation/SBOM/source/rollback/lockdown evidence, holds {state['marketplace']['summary']['held']}, and rejects {state['marketplace']['summary']['rejected']}; no popularity-based auto-admission. |",
                f"| Expanded successor release | **{EXPANDED_RELEASE_READ_TIME}** | "
                "Run `python3 scripts/a1_release_tuple.py validate` and "
                "`python3 scripts/a1_promotion_attestation.py validate`; production activation remains fail-closed and independent. |",
            ]
        )
        + "\n"
    )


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
    release_holds = []
    if not state["translation_h2_complete"]:
        release_holds.append(
            f"- H2 linguistic packet: {h2['decision_count']:,} human decisions covering "
            f"{h2['occurrence_count']:,} uncovered occurrences after exact signed carry-forward."
        )
    release_holds.extend(
        [
            f"- Current signed release tuple: {RELEASE_TUPLE_READ_TIME}.",
            f"- Detached exact-candidate promotion attestation: {PROMOTION_ATTESTATION_READ_TIME}.",
            "- Customer-bound native Linux/ODBC evidence and a signed tuple for the Armsoft mirror; the generic value-free Armsoft matrix already passes both supported architectures.",
            "- Voice STT consented Armenian business-language quality certification and a signed deployment tuple; both supported Linux architectures currently pass only the non-promoting model-load candidate gate.",
            "- Natural Eastern Armenian TTS now has an exact no-fallback runtime candidate that passes model-load synthesis on Linux amd64 and arm64 plus a 12-case business listening packet, but no production default; training-data/commercial rights, completed native listening, finance-number pronunciation, real streaming first-audio latency, provider/customer activation, and a signed successor tuple remain mandatory.",
            "- Armsoft online API/hybrid customer policy and route evidence, complete dual-source reconciliation, signed production activation, production cursor, scheduler activation, and per-customer certification.",
            "- Ameriabank agreement/sandbox, customer-native execution of the packaged deny-by-default network runner on amd64/arm64, secret-store, customer reconciliation, and provider-tuple controls; the generic provider-off Linux matrix and explicit sandbox runner implementation already pass.",
            "- Telegram exact bot registration, sender/privacy review, customer-native Linux, bounded egress, sidecar and secret-store certification, rollback, and optional model/voice evidence; the signed certifier and systemd preflight are implemented, but no customer receipt or provider activation exists.",
            "- WhatsApp Business registration, sender/privacy review, customer-site Linux and egress evidence, exact component release tuple, private credentials, and customer-bound Ed25519 production activation; the generic model-off Linux matrix already passes both architectures.",
            "- Community copilot commercial corpus rights, reviewed production corpus, native customer-site evidence, expert review, a >=100-case production evaluation, exact customer policy, provider tuple, and scoped owner activation. The fail-closed Ed25519 certifier and systemd preflight are implemented but no production receipt exists; the exact ATE-2 snapshot, candidate Linux runs, retrieval-only implementation, 51-case development benchmark, protected acquisition contract, immutable corpus contract, and generic model-off Linux matrix already pass.",
        ]
    )
    return (
        "\n".join(
            [
                "# A1 Suite Handoff",
                "",
                "## 0. Current session handoff",
                "",
                f"- Canonical product identity: **{state['product']}**.",
                f"- Immutable v{state['baseline_version']} pilot baseline: GO and unchanged.",
                "- Expanded development graph: promotion state is assessed at read time; it is not covered by the "
                "historical GO. Run `python3 scripts/a1_release_tuple.py validate` and "
                "`python3 scripts/a1_promotion_attestation.py validate`.",
                "- Owner promotion review: assessed through the signed tuple at read time; all non-owner production gates "
                "remain independent.",
                "- Detached promotion attestation: assessed at read time; production approval remains independent.",
                "- Native Linux production-site certification: the one-input fail-closed certifier is ready; run "
                "`make a1-linux-production-certify A1_LINUX_BACKUP_DIR=/secure/path/to/actual-backup` on the deployed "
                "native Linux target. The actual-site receipt remains mandatory.",
                h2_status,
                f"- Default profile: {len(state['install_order'])} A1 modules and {state['oca_tiers'].get('default', 0)} OCA modules; the marketplace registry fully admits {state['marketplace']['summary']['admitted']} popular free apps, holds {state['marketplace']['summary']['held']}, rejects {state['marketplace']['summary']['rejected']}, and dispositions all {state['marketplace']['summary']['ranked_candidates_dispositioned']} modules in the current ranked snapshot.",
                f"- Official ARLIS COA: H3 complete; {state['coa_h3_completion']['approved_row_count']:,} exact rows, "
                f"{state['coa_h3_completion']['source_correction_count']} source-corroborated changes, and "
                f"{state['coa_h3_completion']['source_anomaly_count']} anomaly dispositions are hash-bound in the promoted reference seed; native Odoo accounting remains unauthorized.",
                "- Work with concurrent changes in place. Never reset, rewrite historical release evidence, read customer payloads for a status refresh, or push without owner instruction.",
                "",
                "## Authoritative status surfaces",
                "",
                "- `docs/CURRENT_COMPLETION_AUDIT.md`: requirement-by-requirement status and blockers.",
                "- `PARITY.md`: concise product parity decisions.",
                "- `GATES.md`: fail-closed promotion gates.",
                "- `docs/oca_parity_matrix.md`: detailed OCA and custom-module decisions.",
                "- `docs/odoo_apps_marketplace_admission.md`: popular free-app discovery and fail-closed admission decisions.",
                "- `i18n/coverage.json`: exact installed-graph translation evidence.",
                "- `data/evidence/product_languages/product_language_baseline_v1.json`: exact Armenian/English/Russian baseline evidence.",
                "",
                "## Verification order",
                "",
                "```bash",
                "python3 scripts/generate_current_completion_audit.py --check",
                "python3 scripts/validate_product_identity.py --root .",
                "python3 scripts/validate_marketplace_admission.py",
                "python3 scripts/exact_translation_graph.py validate --root . --allow-incomplete",
                "python3 scripts/product_language_baseline.py validate",
                h2_verification,
                "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=. python3 -m pytest -q tests/test_arlis_coa_full_candidate.py tests/test_arlis_coa_h3_packet.py tests/test_arlis_coa_h3_review_workbook.py tests/test_coa_upgrade_migration.py tests/test_promote_arlis_coa.py",
                "python3 scripts/validate_copilot_linux.py",
                "python3 scripts/validate_bank_linux.py",
                "make a1-linux-release-validate",
                "python3 scripts/validate_whatsapp_bridge.py",
                "python3 scripts/validate_whatsapp_linux.py",
                "python3 scripts/sync_a1_hy_catalogs.py",
                "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=. python3 -m pytest -q tests/test_current_completion_audit.py tests/test_product_identity.py tests/test_validate_translations.py",
                "make test",
                "```",
                "",
                "Run disposable Odoo clean-install and clone-upgrade gates only when preparing an exact clean promotion candidate. Optional customer connectors and providers require their own signed activation evidence.",
                "",
                "## Remaining release holds",
                "",
                *release_holds,
            ]
        )
        + "\n"
    )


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
