"""Regressions for the generated current completion and gate surfaces."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path

from scripts import generate_current_completion_audit as completion_audit
from scripts.generate_current_completion_audit import (
    OUTPUT_PATHS,
    load_state,
    render_gates,
    render_outputs,
    update_outputs,
)

ROOT = Path(__file__).resolve().parents[1]


def test_current_completion_state_reconciles_exact_repository_evidence():
    state = load_state(ROOT)
    totals = state["coverage"]["totals"]

    assert totals == {
        "a1_modules": 20,
        "coverage_percent": 100.0,
        "missing": 0,
        "modules": 129,
        "oca_modules": 14,
        "odoo_modules": 95,
        "terms": 32105,
        "translated": 32105,
    }
    assert state["coverage"]["review_pending"] == 0
    assert state["coverage"]["production_ready"] is True
    assert state["translation_h2_complete"] is True
    assert state["translation_h2"]["carryforward_covered_decisions"] == 0
    assert state["translation_h2"]["carryforward_covered_occurrences"] == 0
    assert state["translation_h2"]["cycle_total_approved_decisions"] == 85
    assert state["translation_h2"]["cycle_total_approved_occurrences"] == 87
    assert state["translation_h2"]["total_approved_decisions"] == 11691
    assert state["translation_h2"]["total_approved_occurrences"] == 15523
    assert state["translation_h2"]["decision_count"] == 0
    assert state["translation_h2"]["occurrence_count"] == 0
    assert state["armenian_linguistic_qa"]["status"] == "PASS_ARMENIAN_LINGUISTIC_POLICY"
    assert state["armenian_linguistic_qa"]["modules"] == 134
    assert state["armenian_linguistic_qa"]["forms"] == 32_332
    assert state["armenian_linguistic_qa"]["severity_counts"] == {"advisory": 844}
    assert state["armenian_linguistic_delta"]["repair_count"] == 118
    assert state["oca_tiers"] == {"default": 14, "held": 10, "optional": 21}
    assert state["marketplace"]["summary"] == {
        "ranked_candidates_dispositioned": 20,
        "admitted": 2,
        "admitted_default": 2,
        "admitted_optional": 0,
        "held": 2,
        "rejected": 27,
        "reviewed": 29,
        "held_by_reason": {
            "beta_sensitive_capture_policy_not_certified": 1,
            "optional_armenian_translation_not_certified": 1,
        },
        "rejected_by_reason": {
            "arbitrary_database_query": 1,
            "broad_crud_and_model_exposure": 1,
            "destructive_admin_surface": 1,
            "duplicate_external_channel_surface": 1,
            "duplicate_privileged_backup_surface": 1,
            "enterprise_dependency": 6,
            "native_accounting": 6,
            "native_accounting_and_payroll": 2,
            "redistribution_prohibited": 2,
            "redundant_branding_control": 2,
            "redundant_security_control": 1,
            "uncertified_biometric_integration": 1,
            "unpinned_broad_model_analytics": 1,
            "unpinned_third_party_source": 1,
        },
    }
    tuple_exists = (ROOT / state["signed_tuple_path"]).is_file()
    assert state["signed_tuple_present"] is tuple_exists
    assert state["signed_tuple_valid"] is (tuple_exists and state["signed_tuple_error"] is None)
    assert state["signed_tuple_owner_review_complete"] is state["signed_tuple_valid"]
    attestation_exists = (ROOT / state["promotion_attestation_path"]).is_file()
    assert state["promotion_attestation_present"] is attestation_exists
    assert state["promotion_attestation_valid"] is (
        attestation_exists and state["promotion_attestation_error"] is None
    )
    assert state["copilot"]["linux_certification"]["status"] == "pass_model_off_native_linux_matrix"
    assert state["copilot"]["linux_certification"]["production_enabled"] is False
    assert state["a1_agent_version"] == "0.1.1"
    assert state["telegram_version"] == "0.3.0"
    assert state["telegram"]["status"] == "signed_activation_certifier_implemented_provider_disabled"
    assert state["telegram"]["runtime"]["default_mode"] == "disabled"
    assert state["telegram"]["runtime"]["production_receipt_present"] is False
    assert state["telegram"]["activation_certifier"]["signature_algorithm"] == "Ed25519"
    assert state["telegram"]["activation_certifier"]["signed_production_receipt_present"] is False
    assert len(state["telegram"]["activation_gates"]["common"]) == 9
    assert state["telegram"]["activation_gates"]["voice_when_enabled"] == [
        "model_voice_tuple",
        "voice_consent_review",
    ]
    assert state["telegram"]["activation_gates"]["all_currently_satisfied"] is False
    assert state["wav_adapter_version"] == "0.1.1"
    assert state["wav_evaluation"]["customer_audio_mechanically_blocked"] is True
    assert state["wav_evaluation"]["customer_production_enabled"] is False
    assert (
        state["bank"]["connector"]["status"]
        == "sandbox_data_plane_signed_projection_activation_and_explicit_launcher_implemented"
    )
    assert state["bank"]["connector"]["version"] == "0.5.0"
    assert state["bank"]["connector"]["request_method_allowlist"] == ["GET"]
    assert state["bank"]["connector"]["payment_or_write_operations_present"] is False
    assert state["bank"]["connector"]["normalized_projection_odoo_append_only"] is True
    assert state["bank"]["connector"]["normalized_projection_customer_enabled"] is False
    assert state["bank"]["connector"]["sandbox_network_runner"] is True
    assert state["bank"]["connector"]["explicit_network_approval_required"] is True
    assert state["bank"]["connector"]["runtime_credentials_file_only"] is True
    assert state["bank"]["connector"]["network_denied_without_customer_drop_in"] is True
    assert state["bank"]["connector"]["live_provider_certified"] is False
    assert state["bank"]["application_plane"]["odoo_online_projection_present"] is True
    assert state["bank"]["application_plane"]["odoo_online_projection_enabled"] is False
    assert state["bank"]["linux_certification"]["status"] == "pass_provider_off_native_linux_matrix"
    assert state["bank"]["linux_certification"]["platforms"] == ["linux/amd64", "linux/arm64"]
    assert state["bank"]["linux_certification"]["credential_material_loaded"] is False
    assert state["bank"]["linux_certification"]["production_enabled"] is False
    assert state["bank"]["provider_activation"]["signed_customer_tuple_tooling"] == "implemented"
    assert state["bank"]["provider_activation"]["external_gate_receipts_required"] == 10
    assert state["bank"]["provider_activation"]["production_receipt_present"] is False
    assert state["bank"]["provider_activation"]["production_enabled"] is False
    assert state["bank"]["activation_gates"]["all_currently_satisfied"] is False
    assert state["bank"]["activation_gates"]["sandbox_network_launcher_implementation"] == "satisfied"
    assert state["voice_development"]["voice_stt"]["status"] == "pass_dual_arch_native_linux_runtime_candidates"
    assert state["voice_development"]["architecture_matrix"]["runtime_candidate_platforms"] == [
        "linux/amd64",
        "linux/arm64",
    ]
    assert state["voice_development"]["architecture_matrix"]["pending_platforms"] == []
    assert state["voice_development"]["architecture_matrix"]["matrix_complete"] is True
    assert state["voice_development"]["architecture_matrix"]["production_certified"] is False
    assert state["voice_development"]["architecture_matrix"]["quality_certified"] is False
    assert state["voice_tts"]["schema_version"] == 2
    assert state["voice_tts"]["customer_production_enabled"] is False
    assert state["voice_tts"]["runtime_controls"]["allow_cross_language_fallback"] is False
    assert state["voice_tts_benchmark"]["corpus_id"] == "a1-eastern-armenian-business-tts-v1"
    assert len(state["voice_tts_benchmark"]["utterances"]) == 12
    assert state["voice_tts_development"]["linux_certification"]["platforms"] == [
        "linux/amd64",
        "linux/arm64",
    ]
    assert state["voice_tts_development"]["quality_certified"] is False
    assert state["voice_tts_development"]["production_enabled"] is False
    assert state["linux_release"]["certification"]["actual_backup_required"] is True
    assert state["linux_release"]["certification"]["containerized_runner_permitted"] is False
    assert state["linux_release"]["certification"]["validation_volumes_destroyed_required"] is True
    assert state["linux_release"]["certification"]["synthetic_candidate_dr_satisfies_site_gate"] is False
    assert state["linux_release"]["certification"]["minimal_input_production_workflow"] is True
    assert state["linux_release"]["certification"]["production_operator_required_inputs"] == ["backup_dir"]
    assert state["linux_release"]["certification"]["value_free_paths_derived_from_manifest_hash"] is True
    assert state["onprem_profile"]["status"] == "pass_digest_pinned_hardened_onprem_profile"
    assert state["onprem_profile"]["profile_version"] == "1.2"
    assert state["onprem_profile"]["database_host_port_published"] is False
    assert state["onprem_profile"]["odoo_loopback_only"] is True
    assert state["onprem_profile"]["host_egress_firewall_required"] is True
    assert state["onprem_profile"]["external_integrations_enabled"] is False
    assert state["onprem_profile"]["named_volume_backup_supported"] is True
    assert state["coa_h3_pre_review"]["status"] == "PRE_REVIEW_READY_H3_HOLD"
    assert state["coa_h3_pre_review"]["row_count"] == 961
    assert state["coa_h3_pre_review"]["unique_account_code_count"] == 961
    assert state["coa_h3_pre_review"]["source_correction_count"] == 19
    assert state["coa_h3_pre_review"]["pending_h3_decision_count"] == 961
    assert state["coa_h3_pre_review"]["review_tier_counts"] == {"P0": 21, "P1": 76, "P2": 661, "P3": 203}
    assert state["coa_h3_pre_review"]["accountant_workbook_ready"] is True
    assert state["coa_h3_pre_review"]["promotion_authorized"] is False
    assert state["coa_h3_pre_review"]["unsigned_workbook_is_h3_approval"] is False
    assert state["coa_h3_completion"]["status"] == "PASS_H3_COMPLETE"
    assert state["coa_h3_completion"]["approved_row_count"] == 961
    assert state["coa_h3_completion"]["pending_row_count"] == 0
    assert state["coa_h3_completion"]["native_odoo_accounting_authorized"] is False
    assert state["profile_admission_policy"]["policy_id"] == "A1-ARMSOFT-PROFILE-ADMISSION-2026-07-22"
    assert state["profile_admission_policy"]["rolling_recent_window_years"] == 2
    assert len(state["profile_admission_policy_sha256"]) == 64
    assert state["source_modes"]["profile_admission"]["production_enabled"] is False
    assert state["current_status"] == (
        "SIGNED CANDIDATE / PRODUCTION HOLD" if state["signed_tuple_valid"] else "HOLD"
    )
    if state["signed_tuple_valid"]:
        expected_holds = [
            "native Linux production-site backup/restore certification remains required",
            "customer-bound optional connector, provider, and channel certifications remain required",
        ]
        if not state["promotion_attestation_valid"]:
            expected_holds.insert(
                0,
                "the detached exact-candidate promotion attestation is stale"
                if state["promotion_attestation_present"]
                else "the detached exact-candidate promotion attestation is absent",
            )
        assert state["current_holds"] == expected_holds
    assert state["whatsapp_version"] == "0.3.0"
    assert state["whatsapp"]["status"] == "development_candidate_provider_disabled"
    assert state["whatsapp"]["runtime"]["provider_enabled"] is False
    assert state["whatsapp"]["runtime"]["production_enabled"] is False
    assert state["whatsapp"]["linux_certification"]["status"] == "pass_model_off_native_linux_matrix"
    assert state["whatsapp"]["linux_certification"]["platforms"] == ["linux/amd64", "linux/arm64"]
    assert state["whatsapp"]["linux_certification"]["provider_enabled"] is False
    assert state["whatsapp"]["linux_certification"]["production_enabled"] is False
    assert state["whatsapp"]["activation_gates"]["generic_native_linux_matrix"] == "satisfied"
    assert state["whatsapp"]["activation_gates"]["all_currently_satisfied"] is False


def test_generated_completion_surfaces_are_in_sync():
    assert update_outputs(ROOT, check=True) == []


def test_generated_surface_check_ignores_post_signing_source_commit(tmp_path, monkeypatch):
    signed_state = load_state(ROOT)
    signed_state.update(
        {
            "signed_tuple_present": True,
            "signed_tuple_valid": True,
            "signed_tuple_error": None,
            "signed_tuple_owner_review_complete": True,
            "signed_tuple_status": "successor_candidate",
            "signed_tuple_required_holds": [
                "native_linux_production_site_backup_restore_certification",
                "optional_customer_connector_provider_and_channel_certifications",
            ],
            "promotion_attestation_present": False,
            "promotion_attestation_valid": False,
            "promotion_attestation_error": None,
            "promotion_attestation": None,
            "current_status": "SIGNED CANDIDATE / PRODUCTION HOLD",
            "current_holds": [
                "the detached exact-candidate promotion attestation is absent",
                "native Linux production-site backup/restore certification remains required",
                "customer-bound optional connector, provider, and channel certifications remain required",
            ],
        }
    )
    for relative, content in render_outputs(signed_state).items():
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    # Simulate one extra committed source file beyond the signed manifest. The
    # live validators reject the exact-source tuple and its bound attestation,
    # but committed status surfaces must remain byte-stable for --check.
    stale_state = deepcopy(signed_state)
    stale_state.update(
        {
            "signed_tuple_valid": False,
            "signed_tuple_error": "source manifest does not match after docs/post-signing-change.md",
            "signed_tuple_owner_review_complete": False,
            "signed_tuple_status": None,
            "signed_tuple_required_holds": [],
            "promotion_attestation_valid": False,
            "promotion_attestation_error": "bound release tuple is stale",
            "current_status": "HOLD",
            "current_holds": ["the existing signed release tuple is stale for the current exact source graph"],
        }
    )
    monkeypatch.setattr(completion_audit, "load_state", lambda _root: stale_state)

    assert update_outputs(tmp_path, check=True) == []


def test_generated_surfaces_keep_release_and_scope_claims_honest():
    state = load_state(ROOT)
    outputs = render_outputs(state)
    joined = "\n".join(outputs.values())

    assert set(outputs) == set(OUTPUT_PATHS)
    assert "Immutable v1.0.0 pilot baseline" in joined
    assert "expanded development graph" in joined.lower()
    assert "one-input fail-closed certifier is ready" in joined
    assert "make a1-linux-production-certify A1_LINUX_BACKUP_DIR=" in joined
    assert "**Owner promotion review:** assessed through the signed tuple at read time" in joined
    assert "Owner approval never waives engineering" in joined
    assert "production activation remains fail-closed and independent" in joined
    assert "owner promotion review remains required" not in joined
    assert "32,105/32,105" in joined
    assert "15,523" in joined
    assert "11,691" in joined
    assert "85" in joined
    assert "87" in joined
    assert "pending is zero" in joined
    assert "PASS / H3 COMPLETE" in joined
    assert "961 reviewed rows" in joined
    assert "961 pending H3 decisions" not in joined
    assert "P0/P1/P2/P3 tiers of 21/76/661/203" in joined
    assert "review coverage retained" in joined.lower()
    assert "127 modules" not in joined
    assert "31,489" not in joined
    assert "11,619" not in joined
    assert "generic builder deferred" in joined.lower()
    assert "Popularity is discovery input, not admission evidence" in joined
    assert "EVIDENCE-BOUND DISCOVERY BASELINE" in joined
    assert "All 20 modules on the current ranked page" in joined
    assert "2 popular free OCA modules" in joined
    assert "2 are held and 27 are rejected" in joined
    assert "Odoo Apps marketplace admission | **PASS**" in joined
    assert "EXPLICIT SANDBOX RUNNER + SIGNED PROJECTION + ACTIVATION CERTIFIER / LIVE HOLD" in joined
    assert "no production receipt exists" in joined.lower()
    assert "reconciliation before cursor advance" in joined
    assert "No broad administrator account, silent fallback, or guessed nearest version" in joined
    assert "Armsoft exact product/version/build admission" in joined
    assert "CERTIFICATION CANDIDATE ONLY" in joined
    assert "older exact profiles require a customer-specific legacy exception" in joined
    assert "qualified electronic signature" in joined
    assert "no Enterprise source or imitation code" in joined
    assert "value-free model-off native `linux/amd64` and `linux/arm64` matrix pass" in joined
    assert "Local multilingual A1 operational agent" in joined
    assert "rejects amount-only or ambiguous document identities" in joined
    assert "WAV.am Armenian speech provider candidate" in joined
    assert "Customer audio is mechanically blocked" in joined
    assert "both `linux/amd64` and `linux/arm64` passed exact model-load candidate certification" in joined
    assert "`linux/amd64` remains pending" not in joined
    assert "production lock still has zero promoted architecture certifications" in joined
    assert "DUAL-ARCH LINUX RUNTIME CANDIDATE + 12-CASE NATIVE BENCHMARK" in joined
    assert "Cross-language and arbitrary installed-voice fallback are mechanically forbidden" in joined
    assert "real streaming first-audio latency" in joined
    assert "hardened digest-pinned on-prem profile" in joined
    assert "assessed at read time — run `python3 scripts/a1_release_tuple.py validate`" in joined
    assert "assessed at read time — run `python3 scripts/a1_promotion_attestation.py validate`" in joined
    assert "| Current signed release tuple | **VALID**" not in joined
    assert "| Current signed release tuple | **HOLD / STALE**" not in joined
    assert "PASS / EXACT CANDIDATE ATTESTED" not in joined
    assert "Meta Graph API `v25.0` is exact-pinned" in joined
    assert "customer-site Linux/egress certification" in joined
    assert "Generic value-free Linux amd64/arm64 passes" in joined
    assert "PROVIDER DISABLED / CUSTOMER ACTIVATION HOLD" in joined
    assert "customer-bound Ed25519 production receipt" in joined


def test_generated_surfaces_do_not_embed_customer_specific_pilot_details():
    joined = "\n".join(render_outputs(load_state(ROOT)).values())

    for forbidden in ("Armosphera", "OrganicFruits", "Spayka", "B8030260210"):
        assert forbidden not in joined


def test_gate_surface_defers_detached_promotion_attestation_to_read_time() -> None:
    state = load_state(ROOT)
    state["signed_tuple_valid"] = True
    state["promotion_attestation_present"] = True
    state["promotion_attestation_valid"] = True
    state["promotion_attestation"] = {
        "bundle_sha256": "b" * 64,
        "tuple_sha256": "a" * 64,
        "verification": {
            "default_install": {"module_count": 129, "post_tests": 13, "status": "PASS"},
            "default_upgrade": {"module_count": 0, "post_tests": 91, "status": "PASS"},
            "full_pytest_passed": 973,
            "governance": "PASS",
            "make_test": "PASS",
            "optional_install": {"module_count": 158, "post_tests": 15, "status": "PASS"},
            "optional_upgrade": {"module_count": 0, "post_tests": 106, "status": "PASS"},
            "pre_commit": "PASS",
            "restore": {"module_count": 129, "post_tests": 91, "status": "PASS"},
            "translation": {
                "entry_count": 32025,
                "graph_sha256": "c" * 64,
                "module_count": 129,
                "status": "PASS",
            },
        },
    }

    gates = render_gates(state)
    assert "Current clean install, clone-upgrade, bundle, and restore | **ASSESSED AT READ TIME**" in gates
    assert "python3 scripts/a1_promotion_attestation.py validate" in gates
    assert "PASS / EXACT CANDIDATE ATTESTED" not in gates
    assert "973 host tests" not in gates
    assert "aaaaaaaaaaaa" not in gates
    assert "bbbbbbbbbbbb" not in gates
