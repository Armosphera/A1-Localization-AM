"""Regressions for the generated current completion and gate surfaces."""

from __future__ import annotations

from pathlib import Path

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
        "terms": 32025,
        "translated": 32025,
    }
    assert state["coverage"]["review_pending"] == 0
    assert state["coverage"]["production_ready"] is True
    assert state["translation_h2_complete"] is True
    assert state["translation_h2"]["carryforward_covered_decisions"] == 230
    assert state["translation_h2"]["carryforward_covered_occurrences"] == 523
    assert state["translation_h2"]["cycle_total_approved_decisions"] == 1281
    assert state["translation_h2"]["cycle_total_approved_occurrences"] == 1700
    assert state["translation_h2"]["total_approved_decisions"] == 11606
    assert state["translation_h2"]["total_approved_occurrences"] == 15436
    assert state["translation_h2"]["decision_count"] == 0
    assert state["translation_h2"]["occurrence_count"] == 0
    assert state["oca_tiers"] == {"default": 14, "held": 10, "optional": 21}
    assert state["marketplace"]["summary"] == {
        "admitted": 4,
        "admitted_default": 2,
        "admitted_optional": 2,
        "rejected": 21,
        "rejected_by_reason": {
            "arbitrary_database_query": 1,
            "broad_crud_and_model_exposure": 1,
            "destructive_admin_surface": 1,
            "duplicate_privileged_backup_surface": 1,
            "enterprise_dependency": 6,
            "native_accounting": 5,
            "native_accounting_and_payroll": 2,
            "redistribution_prohibited": 1,
            "redundant_branding_control": 2,
            "redundant_security_control": 1,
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
    assert state["wav_adapter_version"] == "0.1.1"
    assert state["wav_evaluation"]["customer_audio_mechanically_blocked"] is True
    assert state["wav_evaluation"]["customer_production_enabled"] is False
    assert (
        state["bank"]["connector"]["status"]
        == "sandbox_data_plane_signed_projection_and_activation_contract_implemented"
    )
    assert state["bank"]["connector"]["request_method_allowlist"] == ["GET"]
    assert state["bank"]["connector"]["payment_or_write_operations_present"] is False
    assert state["bank"]["connector"]["normalized_projection_odoo_append_only"] is True
    assert state["bank"]["connector"]["normalized_projection_customer_enabled"] is False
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
    assert state["onprem_profile"]["profile_version"] == "1.1"
    assert state["onprem_profile"]["database_host_port_published"] is False
    assert state["onprem_profile"]["odoo_loopback_only"] is True
    assert state["onprem_profile"]["host_egress_firewall_required"] is True
    assert state["onprem_profile"]["external_integrations_enabled"] is False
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
    assert state["whatsapp_version"] == "0.2.0"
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


def test_generated_surfaces_keep_release_and_scope_claims_honest():
    state = load_state(ROOT)
    outputs = render_outputs(state)
    joined = "\n".join(outputs.values())

    assert set(outputs) == set(OUTPUT_PATHS)
    assert "Immutable v1.0.0 pilot baseline" in joined
    assert "expanded development graph" in joined.lower()
    assert "one-input fail-closed certifier is ready" in joined
    assert "make a1-linux-production-certify A1_LINUX_BACKUP_DIR=" in joined
    if state["signed_tuple_valid"]:
        assert "**Owner promotion review:** COMPLETE" in joined
        assert "owner approval does not waive engineering" in joined
        assert "production activation remains fail-closed until every signed non-owner hold passes" in joined
    else:
        assert "**Owner promotion review:** not proven by the current exact signed tuple" in joined
    assert "owner promotion review remains required" not in joined
    assert "32,025/32,025" in joined
    assert "15,436" in joined
    assert "11,606" in joined
    assert "1,281" in joined
    assert "1,700" in joined
    assert "230" in joined
    assert "523" in joined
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
    assert "CERTIFIED DISCOVERY BASELINE" in joined
    assert "4 popular free OCA modules" in joined
    assert "21 high-visibility candidates" in joined
    assert "Odoo Apps marketplace admission | **PASS**" in joined
    assert "SIGNED PROJECTION + ACTIVATION CERTIFIER + PROVIDER-OFF LINUX PASS / ACTIVATION HOLD" in joined
    assert "no production receipt exists" in joined.lower()
    assert "reconciliation before cursor advance" in joined
    assert "No broad administrator account, silent fallback, or guessed nearest version" in joined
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
    if state["signed_tuple_valid"]:
        assert "signed successor candidate" in joined
        assert "needs its own clean promotion run and signed tuple" not in joined
        if state["promotion_attestation_valid"]:
            assert "PASS / EXACT CANDIDATE ATTESTED" in joined
            assert "Production approval remains false" in joined
        else:
            assert "attestation remains a promotion-time gate" in joined
    elif state["signed_tuple_present"]:
        assert "HOLD / STALE" in joined
    assert "Meta Graph API `v25.0` is exact-pinned" in joined
    assert "customer-site Linux/egress certification" in joined
    assert "Generic value-free Linux amd64/arm64 passes" in joined
    assert "PROVIDER DISABLED / CUSTOMER ACTIVATION HOLD" in joined
    assert "customer-bound Ed25519 production receipt" in joined


def test_generated_surfaces_do_not_embed_customer_specific_pilot_details():
    joined = "\n".join(render_outputs(load_state(ROOT)).values())

    for forbidden in ("Armosphera", "OrganicFruits", "Spayka", "B8030260210"):
        assert forbidden not in joined


def test_gate_surface_reports_exact_detached_promotion_attestation() -> None:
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
    assert "PASS / EXACT CANDIDATE ATTESTED" in gates
    assert "973 host tests" in gates
    assert "13/15 default/optional install tests" in gates
    assert "91/106 upgrade tests" in gates
    assert "91 restore tests" in gates
    assert "Production approval remains false" in gates
