"""Regressions for the generated current completion and gate surfaces."""

from __future__ import annotations

from pathlib import Path

from scripts.generate_current_completion_audit import OUTPUT_PATHS, load_state, render_outputs, update_outputs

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
        "terms": 31907,
        "translated": 31907,
    }
    assert state["coverage"]["review_pending"] == 0
    assert state["coverage"]["production_ready"] is True
    assert state["translation_h2_complete"] is True
    assert state["translation_h2"]["carryforward_covered_decisions"] == 4544
    assert state["translation_h2"]["carryforward_covered_occurrences"] == 6662
    assert state["translation_h2"]["total_approved_decisions"] == 9504
    assert state["translation_h2"]["total_approved_occurrences"] == 12036
    assert state["translation_h2"]["decision_count"] == 0
    assert state["translation_h2"]["occurrence_count"] == 0
    assert state["oca_tiers"] == {"default": 14, "held": 10, "optional": 21}
    tuple_exists = (ROOT / state["signed_tuple_path"]).is_file()
    assert state["signed_tuple_present"] is tuple_exists
    assert state["copilot"]["linux_certification"]["status"] == "pass_model_off_native_linux_matrix"
    assert state["copilot"]["linux_certification"]["production_enabled"] is False
    assert state["a1_agent_version"] == "0.1.1"
    assert state["whatsapp_version"] == "0.1.0"
    assert state["whatsapp"]["status"] == "development_candidate_provider_disabled"
    assert state["whatsapp"]["runtime"]["provider_enabled"] is False
    assert state["whatsapp"]["runtime"]["production_enabled"] is False
    assert state["whatsapp"]["linux_certification"]["status"] == "pass_model_off_native_linux_matrix"
    assert state["whatsapp"]["linux_certification"]["platforms"] == ["linux/amd64", "linux/arm64"]
    assert state["whatsapp"]["linux_certification"]["provider_enabled"] is False
    assert state["whatsapp"]["linux_certification"]["production_enabled"] is False
    assert state["whatsapp"]["activation_gates"]["generic_native_linux_matrix"] == "satisfied"
    assert state["whatsapp"]["activation_gates"]["all_currently_satisfied"] is False
    assert state["current_status"] == ("READY FOR PROMOTION REVIEW" if state["signed_tuple_valid"] else "HOLD")


def test_generated_completion_surfaces_are_in_sync():
    assert update_outputs(ROOT, check=True) == []


def test_generated_surfaces_keep_release_and_scope_claims_honest():
    state = load_state(ROOT)
    outputs = render_outputs(state)
    joined = "\n".join(outputs.values())

    assert set(outputs) == set(OUTPUT_PATHS)
    assert "Immutable v1.0.0 pilot baseline" in joined
    assert "expanded development graph" in joined.lower()
    assert "31,907/31,907" in joined
    assert "12,036" in joined
    assert "9,504" in joined
    assert "4,544" in joined
    assert "6,662" in joined
    assert "pending is zero" in joined
    assert "127 modules" not in joined
    assert "31,489" not in joined
    assert "11,619" not in joined
    assert "generic builder deferred" in joined.lower()
    assert "Popularity is discovery input, not admission evidence" in joined
    assert "No broad administrator account, silent fallback, or guessed nearest version" in joined
    assert "qualified electronic signature" in joined
    assert "no Enterprise source or imitation code" in joined
    assert "value-free model-off native `linux/amd64` and `linux/arm64` matrix pass" in joined
    assert "Meta Graph API `v25.0` is exact-pinned" in joined
    assert "customer-site Linux/egress certification" in joined
    assert "Generic value-free Linux amd64/arm64 passes" in joined
    assert "PROVIDER DISABLED / CUSTOMER ACTIVATION HOLD" in joined
    assert "customer-bound Ed25519 production receipt" in joined
    if state["signed_tuple_valid"]:
        assert "signed successor candidate is present and valid" in joined
        assert "needs its own clean promotion run and signed tuple" not in joined
    elif (ROOT / state["signed_tuple_path"]).is_file():
        assert "present and subject to the fail-closed tuple validator" in joined
        assert "signed successor candidate is present and valid" not in joined


def test_generated_surfaces_do_not_embed_customer_specific_pilot_details():
    joined = "\n".join(render_outputs(load_state(ROOT)).values())

    for forbidden in ("Armosphera", "OrganicFruits", "Spayka", "B8030260210"):
        assert forbidden not in joined
