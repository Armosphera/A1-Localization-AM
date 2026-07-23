#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${ROOT_DIR}"

PYTHON_BIN="${PYTHON:-python3}"
PYTHON_EXECUTABLE="$(command "${PYTHON_BIN}" -c 'import sys; print(sys.executable)' 2>/dev/null || true)"
if [[ -z "${PYTHON_EXECUTABLE}" ]]; then
  echo "Configured Python interpreter did not execute: ${PYTHON_BIN}" >&2
  exit 1
fi
python3() {
  command "${PYTHON_BIN}" "$@"
}

export PYTHONPATH="${ROOT_DIR}:${ROOT_DIR}/libs/a1_finance_import:${ROOT_DIR}/connectors/a1_bank_readonly:${ROOT_DIR}/services/a1_voice_stt:${ROOT_DIR}/services/a1_voice_tts:${ROOT_DIR}/services/a1_voice_receptionist:${ROOT_DIR}/services/a1_copilot_gateway:${ROOT_DIR}/services/a1_agent:${ROOT_DIR}/services/a1_voice_wav_am:${ROOT_DIR}/services/a1_telegram_bridge:${ROOT_DIR}/services/a1_whatsapp_bridge:${PYTHONPATH:-}"
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1

echo "[A1] Running v1.0 RC1 release-candidate, v0.9 runtime/UAT, v0.8 install-harness, v0.7 workbench, v0.6 governance/MCP-security, v0.5 staging validation tests"
python3 -m py_compile \
  scripts/extract_arlis_coa.py \
  scripts/review_arlis_coa.py \
  scripts/arlis_coa_h3_review_workbook.py \
  scripts/arlis_coa_h3_review_assistant.py \
  scripts/validate_armsoft_journal.py \
  scripts/validate_armsoft_file.py \
  scripts/project_journal_to_ledger.py \
  scripts/project_journal_file_to_ledger.py \
  scripts/validate_translations.py \
  scripts/exact_translation_graph.py \
  scripts/armenian_linguistic_qa.py \
  scripts/apply_armenian_linguistic_repairs.py \
  scripts/translation_h2_carryforward.py \
  scripts/build_translation_h2_packet.py \
  scripts/translation_h2_review_assistant.py \
  scripts/apply_translation_h2_receipt.py \
  scripts/apply_translation_placeholder_repairs.py \
  scripts/a1_release_tuple.py \
  scripts/translate_graph_ollama.py \
  scripts/product_language_baseline.py \
  scripts/translate_a1_russian.py \
  scripts/mirror_translation_overlays.py \
  scripts/install_translation_overlays.py \
  scripts/verify_odoo_code_translations.py \
  scripts/validate_translation_roundtrip.py \
  scripts/sync_a1_hy_catalogs.py \
  scripts/generate_translation_coverage_report.py \
  scripts/check_no_secrets.py \
  scripts/run_v07_offline_checks.py \
  scripts/run_mock_odoo_json2_server.py \
  scripts/e2e_mock_legacy_to_odoo_staging.py \
  scripts/validate_tool_policy.py \
  scripts/generate_codex_sprint_prompts.py \
  scripts/validate_control_pack.py \
  scripts/validate_env_profile.py \
  scripts/validate_governance_gates.py \
  scripts/validate_uat_scenarios.py \
  scripts/validate_v07_workbench.py \
  scripts/validate_sbom.py \
  scripts/validate_ci_workflows.py \
  scripts/fetch_oca.py \
  scripts/audit_oca_sign_candidate.py \
  scripts/validate_oca_module_policy.py \
  scripts/validate_marketplace_admission.py \
  scripts/validate_source_pins.py \
  scripts/validate_odoo_source_lock.py \
  scripts/fetch_odoo_source.py \
  scripts/release_files.py \
  scripts/build_release_manifest.py \
  scripts/build_release_zip.py \
  scripts/build_distribution_bundle.py \
  scripts/component_install.py \
  scripts/component_release.py \
  scripts/validate_distribution_bundle.py \
  scripts/validate_license_policy.py \
  scripts/validate_release_evidence.py \
  scripts/validate_product_identity.py \
  scripts/generate_current_completion_audit.py \
  scripts/generate_cyclonedx_sbom.py \
  scripts/generate_release_evidence.py \
  scripts/static_odoo_addon_lint.py \
  scripts/generate_odoo_install_plan.py \
  scripts/run_odoo_install_harness.py \
  scripts/run_a1_linux_release_certification.py \
  scripts/validate_onprem_deployment.py \
  scripts/run_odoo_runtime_uat.py \
  scripts/parse_odoo_runtime_logs.py \
  scripts/write_runtime_evidence_manifest.py \
  scripts/validate_runtime_evidence.py \
  scripts/generate_rc1_gate_report.py \
  scripts/validate_rc1_release_package.py \
  scripts/build_rc1_checksum_manifest.py \
  scripts/backup_restore.py \
  scripts/validate_armsoft_source_modes.py \
  scripts/validate_armsoft_mirror.py \
  scripts/export_armsoft_canonical_journal.py \
  scripts/build_armsoft_trace_h2_packet.py \
  scripts/armsoft_gate_evidence.py \
  scripts/armsoft_release_tuple.py \
  scripts/armsoft_sql_principal.py \
  scripts/run_armsoft_linux_certification.py \
  scripts/run_copilot_linux_certification.py \
  scripts/build_copilot_linux_certification_lock.py \
  scripts/copilot_activation.py \
  scripts/ate2_linux_runtime_probe.py \
  scripts/build_ate2_linux_certification_lock.py \
  scripts/fetch_ate2_model_snapshot.py \
  scripts/lock_ate2_semantic_dependencies.py \
  scripts/run_ate2_linux_certification.py \
  scripts/validate_ate2_linux_evidence.py \
  scripts/run_voice_receptionist_linux_certification.py \
  scripts/lock_voice_receptionist_dependencies.py \
  scripts/validate_copilot_linux.py \
  scripts/validate_ate2_semantic_retrieval.py \
  scripts/build_legal_semantic_index.py \
  scripts/extract_arlis_profiled_act.py \
  scripts/build_legal_rag_domain_corpus.py \
  scripts/evaluate_ate2_domain_benchmark.py \
  scripts/telegram_activation.py \
  scripts/validate_telegram_bridge.py \
  scripts/validate_whatsapp_bridge.py \
  scripts/validate_whatsapp_linux.py \
  scripts/run_whatsapp_linux_certification.py \
  scripts/whatsapp_activation.py \
  scripts/voice_stt_linux.py \
  scripts/voice_stt_benchmark.py \
  scripts/voice_tts_benchmark.py \
  scripts/validate_voice_tts_selection.py \
  scripts/validate_voice_tts_runtime.py \
  scripts/run_voice_tts_linux_certification.py \
  scripts/validate_voice_receptionist_selection.py \
  scripts/release_time.py \
  scripts/operator/capture_backup_drill.py \
  scripts/operator/capture_restore_drill.py \
  scripts/operator/fill_runtime_evidence_intake.py \
  scripts/operator/render_reviewer_decisions.py \
  scripts/operator/set_go_no_go_decision.py \
  scripts/operator/validate_signoff_form.py \
  clients/odoo_json2/odoo_json2_client.py \
  rag/engine/legal_rag_engine.py \
  rag/engine/ate2_semantic_retrieval.py \
  libs/a1_finance_import/a1_finance_import/*.py \
  libs/a1_legacy_discovery/a1_legacy_discovery/*.py \
  connectors/a1_bank_readonly/a1_bank_readonly/*.py \
  services/a1_voice_stt/a1_voice_stt/*.py \
  services/a1_voice_tts/a1_voice_tts/*.py \
  services/a1_tts/server.py \
  services/a1_voice_receptionist/a1_voice_receptionist/*.py \
  services/a1_copilot_gateway/a1_copilot_gateway/*.py \
  services/a1_agent/a1_agent/*.py \
  services/a1_voice_wav_am/a1_voice_wav_am/*.py \
  services/a1_telegram_bridge/a1_telegram_bridge/*.py \
  services/a1_whatsapp_bridge/a1_whatsapp_bridge/*.py >/dev/null
echo "[A1] Python syntax OK"

python3 scripts/validate_product_identity.py --root . >/tmp/a1_product_identity.log
echo "[A1] Approved product identity and historical exceptions OK"

python3 scripts/validate_onprem_deployment.py validate >/tmp/a1_onprem_deployment.log
echo "[A1] Hardened digest-pinned on-premise deployment profile OK"

python3 scripts/generate_current_completion_audit.py --check >/tmp/a1_current_completion_audit.log
echo "[A1] Current completion, parity, gate, and handoff surfaces are synchronized"

python3 scripts/voice_stt_linux.py validate >/tmp/a1_voice_stt_validate.log
echo "[A1] Exact Armenian-primary and Whisper large-v3 fallback lock OK"

python3 scripts/voice_stt_benchmark.py validate >/tmp/a1_voice_stt_benchmark_validate.log
echo "[A1] Fail-closed Armenian voice benchmark contract OK"

python3 scripts/validate_voice_tts_selection.py >/tmp/a1_voice_tts_validate.log
echo "[A1] Armenian-release-blocking TTS quality and commercial-rights selection OK"

python3 scripts/validate_voice_tts_runtime.py >/tmp/a1_voice_tts_runtime_validate.log
echo "[A1] Exact Armenian TTS runtime, benchmark, dependency, and no-fallback packaging OK"

python3 scripts/run_voice_tts_linux_certification.py validate >/tmp/a1_voice_tts_linux_validate.log
echo "[A1] Exact Armenian TTS dual-architecture development lock OK"

python3 scripts/validate_voice_receptionist_selection.py >/tmp/a1_voice_receptionist_validate.log
echo "[A1] Four-language voice receptionist provider and transport selection OK"

python3 scripts/build_copilot_linux_certification_lock.py --check >/tmp/a1_copilot_linux_lock.log
python3 scripts/validate_copilot_linux.py >/tmp/a1_copilot_linux_validate.log
echo "[A1] Copilot model-off native-Linux launcher and matrix lock OK"

python3 scripts/validate_ate2_semantic_retrieval.py >/tmp/a1_ate2_semantic_validate.log
echo "[A1] Exact ATE-2 retrieval-only semantic candidate OK"

python3 scripts/validate_telegram_bridge.py >/tmp/a1_telegram_bridge_validate.log
echo "[A1] Telegram provider-disabled local privacy and state boundary OK"

python3 scripts/validate_whatsapp_bridge.py >/tmp/a1_whatsapp_bridge_validate.log
echo "[A1] WhatsApp signed-webhook, model-off worker, and provider-disabled release boundary OK"

python3 scripts/validate_whatsapp_linux.py >/tmp/a1_whatsapp_linux_validate.log
echo "[A1] WhatsApp model-off native-Linux amd64/arm64 matrix lock OK"

python3 scripts/component_release.py inspect >/tmp/a1_whatsapp_component_release.log
echo "[A1] WhatsApp deterministic component source, license, restore, and activation boundary OK"

python3 -m a1_finance_import.cli \
  --input tests/fixtures/armsoft_balanced_journal.csv \
  --format csv \
  --mapping tests/fixtures/armsoft_accounts_mapping.csv \
  --accounting-date 2026-07-01 \
  --period 2026-07 \
  --out /tmp/a1_import_valid.json >/tmp/a1_import_valid.log

python3 -m a1_finance_import.cli \
  --input tests/fixtures/armsoft_balanced_journal.xml \
  --format xml \
  --mapping tests/fixtures/armsoft_accounts_mapping.csv \
  --accounting-date 2026-07-01 \
  --period 2026-07 \
  --out /tmp/a1_import_valid_xml.json >/tmp/a1_import_valid_xml.log

if python3 -m a1_finance_import.cli \
  --input tests/fixtures/armsoft_unbalanced_journal.csv \
  --mapping tests/fixtures/armsoft_accounts_mapping.csv \
  --accounting-date 2026-07-01 \
  --period 2026-07 \
  --out /tmp/a1_import_invalid.json >/tmp/a1_import_invalid.log; then
  echo "Expected unbalanced journal to fail" >&2
  exit 1
fi
echo "[A1] Multi-format finance import validator OK"

python3 scripts/project_journal_file_to_ledger.py \
  --input tests/fixtures/armsoft_balanced_journal.xml \
  --output /tmp/a1_ledger_from_xml.csv \
  --accounting-date 2026-07-01 \
  --period 2026-07 >/tmp/a1_project_xml.log
if [[ "$(($(wc -l < /tmp/a1_ledger_from_xml.csv)-1))" -ne 2 ]]; then
  echo "Expected two ledger-side rows from one paired source row" >&2
  exit 1
fi
echo "[A1] Ledger projection OK"

python3 scripts/run_legacy_discovery_probe.py \
  --fixture-html tests/fixtures/legacy_html/main_aspx_record_fixture.html \
  --fragment '#5781982' \
  --out /tmp/a1_legacy_discovery.json >/tmp/a1_legacy_discovery.log
python3 scripts/generate_legacy_field_map.py \
  --discovery /tmp/a1_legacy_discovery.json \
  --out /tmp/a1_legacy_field_map.csv >/tmp/a1_legacy_field_map.log
python3 scripts/validate_legacy_field_map.py /tmp/a1_legacy_field_map.csv >/tmp/a1_legacy_field_map_validate.log
python3 scripts/build_odoo_staging_payload.py \
  --records-json tests/fixtures/legacy_records/partner_records.json \
  --field-map tests/fixtures/legacy_mapping/field_map_partner_approved.csv \
  --entity partner \
  --out /tmp/a1_partner_staging_payload.json >/tmp/a1_staging_payload.log
python3 scripts/validate_odoo_staging_payload.py /tmp/a1_partner_staging_payload.json --entity partner >/tmp/a1_staging_payload_validate.log
echo "[A1] Legacy discovery and non-accounting staging payload checks OK"

python3 rag/engine/legal_rag_engine.py validate-corpus \
  --manifest rag/fixtures/legal_corpus_v1/manifest.json \
  --policy data/governance/legal_rag_source_policy_v1.json >/tmp/a1_legal_corpus_validate.log
python3 rag/engine/legal_rag_engine.py index \
  --manifest rag/fixtures/legal_corpus_v1/manifest.json \
  --policy data/governance/legal_rag_source_policy_v1.json \
  --db /tmp/a1_legal.sqlite >/tmp/a1_legal_index.log
python3 rag/engine/legal_rag_engine.py answer \
  --db /tmp/a1_legal.sqlite \
  --question "օրինակելի հաշվային պլան" \
  --risk-level high >/tmp/a1_legal_answer.json
python3 rag/engine/legal_rag_engine.py evaluate \
  --db /tmp/a1_legal.sqlite \
  --cases rag/evaluations/legal_retrieval_contract_v1.json \
  --output /tmp/a1_legal_evaluation.json >/tmp/a1_legal_evaluation.log
python3 - <<'PYCODE'
import json
from pathlib import Path
payload = json.loads(Path('/tmp/a1_legal_answer.json').read_text(encoding='utf-8'))
assert payload['citations'], 'legal answer must include citations'
assert payload['corpus_sha256'] == '45796a81ddc86f53e80734e7f5b043c99c136dfbc4d6060e78d9677e3ed231ab'
evaluation = json.loads(Path('/tmp/a1_legal_evaluation.json').read_text(encoding='utf-8'))
assert evaluation['status'] == 'PASS_SYNTHETIC_CONTRACT_EVALUATION'
assert evaluation['production_approval_effect'] == 'none'
print('[A1] Legal RAG immutable corpus, citation, authority and refusal contract OK')
PYCODE

# v0.7 developer workbench offline
python3 scripts/run_v07_offline_checks.py >/tmp/a1_v07_offline.log 2>&1 || { echo "v0.7 offline checks failed; see /tmp/a1_v07_offline.log" >&2; tail -40 /tmp/a1_v07_offline.log >&2; exit 1; }
echo "[A1] v0.7 developer workbench offline checks OK"

python3 scripts/generate_codex_sprint_prompts.py --out-dir /tmp/a1_v07_codex_prompts >/tmp/a1_v07_codex_prompts.log 2>&1
if [[ "$(find /tmp/a1_v07_codex_prompts -type f -name '*.md' | wc -l)" -lt 4 ]]; then
  echo "Expected generated v0.7 Codex sprint prompts" >&2
  exit 1
fi
echo "[A1] Codex sprint prompt generator OK"

python3 scripts/validate_tool_policy.py data/governance/tool_policy_v0.7.json >/tmp/a1_tool_policy.log 2>&1 || { echo "tool policy validator failed" >&2; tail -40 /tmp/a1_tool_policy.log >&2; exit 1; }
echo "[A1] MCP/Odoo tool policy validator OK"

# v0.6 governance validators
python3 scripts/validate_v07_workbench.py . >/tmp/a1_workbench.log 2>&1 || { echo "v0.7 workbench validator failed" >&2; tail -40 /tmp/a1_workbench.log >&2; exit 1; }
echo "[A1] v0.7 developer workbench validator OK"

python3 scripts/sync_a1_hy_catalogs.py >/tmp/a1_hy_catalog_sync.log 2>&1 || { echo "A1 Armenian catalog sync failed" >&2; tail -40 /tmp/a1_hy_catalog_sync.log >&2; exit 1; }
python3 scripts/validate_translations.py addons_a1 --strict-empty >/tmp/a1_hy_translation_qa.log 2>&1 || { echo "A1 Armenian translation QA failed" >&2; tail -40 /tmp/a1_hy_translation_qa.log >&2; exit 1; }
python3 scripts/armenian_linguistic_qa.py check >/tmp/a1_hy_linguistic_qa.log 2>&1 || { echo "A1 Armenian linguistic QA failed" >&2; tail -40 /tmp/a1_hy_linguistic_qa.log >&2; exit 1; }
python3 scripts/translation_h2_carryforward.py check >/tmp/a1_translation_h2_carryforward.log 2>&1 || { echo "Armenian translation H2 carry-forward drifted" >&2; tail -40 /tmp/a1_translation_h2_carryforward.log >&2; exit 1; }
python3 scripts/build_translation_h2_packet.py check >/tmp/a1_translation_h2_packet.log 2>&1 || { echo "Armenian translation H2 packet drifted" >&2; tail -40 /tmp/a1_translation_h2_packet.log >&2; exit 1; }
python3 scripts/translation_h2_review_assistant.py check >/tmp/a1_translation_h2_reviewer.log 2>&1 || { echo "Armenian translation H2 reviewer contract failed" >&2; tail -40 /tmp/a1_translation_h2_reviewer.log >&2; exit 1; }
echo "[A1] Armenian module catalogs synchronized, placeholder-safe, and exact H2 evidence validated"

python3 scripts/validate_control_pack.py . >/tmp/a1_control_pack.log 2>&1 || { echo "control pack validator failed" >&2; tail -40 /tmp/a1_control_pack.log >&2; exit 1; }
echo "[A1] v0.6 control pack validator OK"

python3 scripts/validate_sbom.py bom/cyclonedx-sbom.generated.json >/tmp/a1_sbom.log 2>&1 || { echo "SBOM validator failed" >&2; tail -40 /tmp/a1_sbom.log >&2; exit 1; }
echo "[A1] CycloneDX SBOM validator OK"

python3 scripts/validate_release_evidence.py docs/release_evidence_generated.md >/tmp/a1_release_evidence.log 2>&1 || { echo "release evidence validator failed" >&2; tail -40 /tmp/a1_release_evidence.log >&2; exit 1; }
echo "[A1] Release evidence validator OK"

python3 scripts/validate_ci_workflows.py .github/workflows/ci.yml >/tmp/a1_ci_workflows.log 2>&1 || { echo "CI workflow validator failed" >&2; tail -40 /tmp/a1_ci_workflows.log >&2; exit 1; }
echo "[A1] CI workflow validator OK"

python3 scripts/validate_source_pins.py --production >/tmp/a1_source_pins.log 2>&1 || { echo "production source pins validator failed" >&2; tail -40 /tmp/a1_source_pins.log >&2; exit 1; }
python3 scripts/validate_odoo_source_lock.py --root . >/tmp/a1_odoo_source_lock.log 2>&1 || { echo "Odoo corresponding-source lock failed" >&2; tail -40 /tmp/a1_odoo_source_lock.log >&2; exit 1; }
python3 scripts/fetch_oca.py --validate-only >/tmp/a1_oca_lock.log 2>&1 || { echo "OCA exact source lock failed" >&2; tail -40 /tmp/a1_oca_lock.log >&2; exit 1; }
python3 scripts/validate_oca_module_policy.py >/tmp/a1_oca_module_policy.log 2>&1 || { echo "OCA module policy failed" >&2; tail -40 /tmp/a1_oca_module_policy.log >&2; exit 1; }
python3 scripts/validate_marketplace_admission.py >/tmp/a1_marketplace_admission.log 2>&1 || { echo "Odoo Apps marketplace admission validation failed" >&2; tail -40 /tmp/a1_marketplace_admission.log >&2; exit 1; }
python3 scripts/audit_oca_sign_candidate.py >/tmp/a1_oca_sign_audit.log 2>&1 || { echo "OCA Sign candidate audit failed" >&2; tail -40 /tmp/a1_oca_sign_audit.log >&2; exit 1; }
echo "[A1] Source pins and marketplace admission validators OK"

python3 scripts/validate_license_policy.py >/tmp/a1_license.log 2>&1 || { echo "license policy validator failed" >&2; tail -40 /tmp/a1_license.log >&2; exit 1; }
echo "[A1] License policy validator OK"

python3 scripts/validate_env_profile.py packaging/profiles/.env.production.example >/tmp/a1_env_profile.log 2>&1 || { echo "env profile validator failed" >&2; tail -40 /tmp/a1_env_profile.log >&2; exit 1; }
echo "[A1] Environment profile validator OK"

# v0.8 Odoo install test harness (static mode — no Docker needed)
python3 scripts/static_odoo_addon_lint.py --root . >/tmp/a1_v08_lint.log 2>&1 || { echo "v0.8 static addon lint failed" >&2; tail -40 /tmp/a1_v08_lint.log >&2; exit 1; }
echo "[A1] v0.8 Odoo static addon lint OK"

python3 scripts/validate_armsoft_source_modes.py >/tmp/a1_armsoft_source_modes_validate.log 2>&1 || { echo "Armsoft source-mode policy validation failed" >&2; tail -40 /tmp/a1_armsoft_source_modes_validate.log >&2; exit 1; }
python3 scripts/validate_armsoft_online_api.py >/tmp/a1_armsoft_online_api_validate.log 2>&1 || { echo "Armsoft online API contract validation failed" >&2; tail -40 /tmp/a1_armsoft_online_api_validate.log >&2; exit 1; }
python3 scripts/validate_armsoft_mirror.py >/tmp/a1_armsoft_mirror_validate.log 2>&1 || { echo "Armsoft mirror contract validation failed" >&2; tail -40 /tmp/a1_armsoft_mirror_validate.log >&2; exit 1; }
python3 scripts/build_armsoft_trace_h2_packet.py check >/tmp/a1_armsoft_h2_validate.log 2>&1 || { echo "Armsoft trace H2 packet validation failed" >&2; tail -40 /tmp/a1_armsoft_h2_validate.log >&2; exit 1; }
python3 scripts/armsoft_sql_principal.py check >/tmp/a1_armsoft_principal_validate.log 2>&1 || { echo "Armsoft least-privilege principal validation failed" >&2; tail -40 /tmp/a1_armsoft_principal_validate.log >&2; exit 1; }
echo "[A1] Armsoft selectable source modes, immutable mirror, bilingual H2 packet, and least-privilege SQL boundary OK"

python3 scripts/generate_odoo_install_plan.py --output /tmp/a1_v08_install_plan.md >/tmp/a1_v08_install_plan.log 2>&1
echo "[A1] v0.8 Odoo install plan generator OK"

# v0.9 Odoo runtime UAT dry-run + sample evidence
python3 scripts/run_odoo_runtime_uat.py --mode dry-run --evidence-dir /tmp/a1_v09_runtime_dry_run >/tmp/a1_v09_runtime_dry_run.log 2>&1
python3 scripts/parse_odoo_runtime_logs.py data/evidence/sample_v0.9/docker-compose.full.log --json-out /tmp/a1_v09_runtime_log_parse.json >/tmp/a1_v09_runtime_parse.log 2>&1 || { echo "v0.9 runtime log parse failed" >&2; tail -40 /tmp/a1_v09_runtime_parse.log >&2; exit 1; }
python3 scripts/validate_runtime_evidence.py data/evidence/sample_v0.9/runtime_evidence_manifest.json >/tmp/a1_v09_runtime_evidence.log 2>&1 || { echo "v0.9 runtime evidence validator failed" >&2; tail -40 /tmp/a1_v09_runtime_evidence.log >&2; exit 1; }
echo "[A1] v0.9 Odoo runtime UAT dry-run + sample evidence OK"

# v1.0 RC1 release gates
python3 scripts/generate_rc1_gate_report.py --output /tmp/a1_v10_rc1_gate_report.md >/tmp/a1_v10_rc1_gate.log 2>&1 || { echo "RC1 gate report generator failed" >&2; tail -40 /tmp/a1_v10_rc1_gate.log >&2; exit 1; }
echo "[A1] v1.0 RC1 gate report generator OK"

python3 scripts/validate_rc1_release_package.py . >/tmp/a1_v10_rc1_validate.log 2>&1 || { echo "RC1 release package validator failed" >&2; tail -40 /tmp/a1_v10_rc1_validate.log >&2; exit 1; }
echo "[A1] v1.0 RC1 release package validator OK"

if command -v pytest >/dev/null 2>&1; then
  pytest -q \
    tests/test_extract_arlis_coa.py \
    tests/test_coa_review.py \
    tests/test_promote_arlis_coa.py \
    tests/test_arlis_coa_full_candidate.py \
    tests/test_arlis_coa_h3_packet.py \
    tests/test_arlis_coa_h3_review_workbook.py \
    tests/test_arlis_coa_h3_review_assistant.py \
    tests/test_coa_upgrade_migration.py \
    tests/test_finance_import_validator.py \
    tests/test_finance_import_multiformat.py \
    tests/test_legal_rag_engine.py \
    tests/test_ate2_semantic_retrieval.py \
    tests/test_ate2_linux_certification.py \
    tests/test_validate_ate2_linux_evidence.py \
    tests/test_extract_arlis_profiled_act.py \
    tests/test_build_legal_rag_domain_corpus.py \
    tests/test_evaluate_ate2_domain_benchmark.py \
    tests/test_validate_ate2_semantic_retrieval.py \
    tests/test_odoo_json2_client.py \
    tests/test_telegram_activation.py \
    tests/test_telegram_bridge.py \
    tests/test_telegram_bridge_validator.py \
    tests/test_dictation_remote_stt.py \
    tests/test_validate_armsoft_journal.py \
    tests/test_validate_translations.py \
    tests/test_exact_translation_graph.py \
    tests/test_armenian_linguistic_qa.py \
    tests/test_translate_graph_ollama.py \
    tests/test_translate_a1_russian.py \
    tests/test_translation_layer.py \
    tests/test_install_translation_overlays.py \
    tests/test_translation_roundtrip.py \
    tests/test_verify_odoo_code_translations.py \
    tests/test_product_identity.py \
    tests/test_product_languages.py \
    tests/test_dev_database_routing.py \
    tests/test_current_completion_audit.py \
    tests/test_password_policy_supply_chain.py \
    tests/test_check_no_secrets.py \
    tests/test_legacy_discovery_probe.py \
    tests/test_legacy_field_mapping_and_staging.py \
    tests/test_mcp_security.py \
    tests/test_v06_backup_manifest.py \
    tests/test_v06_env_and_governance.py \
    tests/test_v07_tool_policy_and_e2e.py \
    tests/test_v07_workbench.py \
    tests/test_v07_supply_chain.py \
    tests/test_fetch_oca.py \
    tests/test_oca_module_policy.py \
    tests/test_marketplace_admission.py \
    tests/test_marketplace_snapshot_capture.py \
    tests/test_oca_sign_candidate_audit.py \
    tests/test_governed_configuration.py \
    tests/test_v08_odoo_install_harness.py \
    tests/test_v09_odoo_runtime_uat.py \
    tests/test_v10_release_candidate_pack.py \
    tests/test_release_package_reproducibility.py \
    tests/test_a1_linux_release_certification.py \
    tests/test_customer_readiness.py \
    tests/test_dev_stack_packaging.py \
    tests/test_distribution_bundle.py \
    tests/test_rc1_operator_helpers.py \
    tests/test_armsoft_source_modes.py \
    tests/test_armsoft_profile_admission.py \
    tests/test_armsoft_online_api.py \
    tests/test_armsoft_online_inbox.py \
    tests/test_armsoft_online_staging.py \
    tests/test_armsoft_online_application.py \
    tests/test_armsoft_online_application_pipeline.py \
    tests/test_armsoft_online_document_detail.py \
    tests/test_armsoft_online_sync.py \
    tests/test_armsoft_online_scheduler.py \
    tests/test_armsoft_online_activation.py \
    tests/test_armsoft_journal_export.py \
    tests/test_armsoft_mirror.py \
    tests/test_armsoft_activation.py \
    tests/test_armsoft_source.py \
    tests/test_armsoft_mcp.py \
    tests/test_copilot_activation.py \
    tests/test_copilot_gateway.py \
    tests/test_bridge_stack_health.py \
    tests/test_a1_agent.py \
    tests/test_wav_am_adapter.py \
    tests/test_copilot_linux_certification.py \
    tests/test_a1_agent.py \
    tests/test_armsoft_sql_principal.py \
    tests/test_armsoft_mirror_validator.py \
    tests/test_armsoft_trace_h2_packet.py \
    tests/test_armsoft_release_evidence.py \
    tests/test_armsoft_linux_certification.py \
    tests/test_bank_api_onboarding.py \
    tests/test_bank_api_sync.py \
    tests/test_bank_provider_activation.py \
    tests/test_cashflow_bank_xml.py \
    tests/test_cashflow_template_parser.py \
    tests/test_voice_stt_linux.py \
    tests/test_voice_stt_benchmark.py \
    tests/test_voice_tts_selection.py \
    tests/test_voice_tts_runtime.py \
    tests/test_voice_tts_runtime_validator.py \
    tests/test_voice_tts_linux_certification.py \
    tests/test_a1_tts_server.py \
    tests/test_voice_receptionist.py \
    tests/test_voice_receptionist_linux.py \
    tests/test_component_install.py \
    tests/test_component_release.py \
    tests/test_whatsapp_activation.py \
    tests/test_whatsapp_bridge.py \
    tests/test_whatsapp_bridge_validator.py \
    tests/test_whatsapp_linux_certification.py \
    tests/test_accounting_lockdown_offline.py \
    tests/test_acquire_legal_source.py \
    tests/test_acquire_legal_source_metadata.py \
    tests/test_armsoft_connection_mode_onboarding.py \
    tests/test_armsoft_online_hybrid_reconciliation.py \
    tests/test_armsoft_hybrid_trace_publication.py \
    tests/test_assemble_default_addons.py \
    tests/test_backup_restore.py \
    tests/test_onprem_compose_backup.py \
    tests/test_bank_linux_certification.py \
    tests/test_capture_legal_source_rights.py \
    tests/test_ci_test_list_complete.py \
    tests/test_dev_stack_runtime_config.py \
    tests/test_extract_arlis_act.py \
    tests/test_import_translation_overlays.py \
    tests/test_legal_corpus_snapshot.py \
    tests/test_legal_source_intake_policy.py \
    tests/test_odoo_source_lock.py \
    tests/test_onprem_deployment.py \
    tests/test_onprem_runtime_mounts.py \
    tests/test_repair_chrome_menu_translations.py \
    tests/test_translation_h2_carryforward.py \
    tests/test_translation_h2_packet.py \
    tests/test_translation_h2_review_assistant.py \
    tests/test_translation_report.py \
    tests/test_translation_runtime_evidence.py \
    tests/test_translation_runtime_pinning.py \
    tests/test_validate_legal_source_acquisition.py \
    tests/test_verify_menu_overlay_coverage.py
elif python3 -m pytest --version >/dev/null 2>&1; then
  python3 -m pytest -q \
    tests/test_extract_arlis_coa.py \
    tests/test_coa_review.py \
    tests/test_promote_arlis_coa.py \
    tests/test_arlis_coa_full_candidate.py \
    tests/test_arlis_coa_h3_packet.py \
    tests/test_arlis_coa_h3_review_workbook.py \
    tests/test_arlis_coa_h3_review_assistant.py \
    tests/test_coa_upgrade_migration.py \
    tests/test_finance_import_validator.py \
    tests/test_finance_import_multiformat.py \
    tests/test_legal_rag_engine.py \
    tests/test_ate2_semantic_retrieval.py \
    tests/test_ate2_linux_certification.py \
    tests/test_validate_ate2_linux_evidence.py \
    tests/test_extract_arlis_profiled_act.py \
    tests/test_build_legal_rag_domain_corpus.py \
    tests/test_evaluate_ate2_domain_benchmark.py \
    tests/test_validate_ate2_semantic_retrieval.py \
    tests/test_odoo_json2_client.py \
    tests/test_telegram_activation.py \
    tests/test_telegram_bridge.py \
    tests/test_telegram_bridge_validator.py \
    tests/test_dictation_remote_stt.py \
    tests/test_validate_armsoft_journal.py \
    tests/test_validate_translations.py \
    tests/test_exact_translation_graph.py \
    tests/test_armenian_linguistic_qa.py \
    tests/test_translate_graph_ollama.py \
    tests/test_translate_a1_russian.py \
    tests/test_translation_layer.py \
    tests/test_install_translation_overlays.py \
    tests/test_translation_roundtrip.py \
    tests/test_verify_odoo_code_translations.py \
    tests/test_product_identity.py \
    tests/test_product_languages.py \
    tests/test_dev_database_routing.py \
    tests/test_current_completion_audit.py \
    tests/test_password_policy_supply_chain.py \
    tests/test_check_no_secrets.py \
    tests/test_legacy_discovery_probe.py \
    tests/test_legacy_field_mapping_and_staging.py \
    tests/test_mcp_security.py \
    tests/test_v06_backup_manifest.py \
    tests/test_v06_env_and_governance.py \
    tests/test_v07_tool_policy_and_e2e.py \
    tests/test_v07_workbench.py \
    tests/test_v07_supply_chain.py \
    tests/test_fetch_oca.py \
    tests/test_oca_module_policy.py \
    tests/test_marketplace_admission.py \
    tests/test_marketplace_snapshot_capture.py \
    tests/test_oca_sign_candidate_audit.py \
    tests/test_governed_configuration.py \
    tests/test_v08_odoo_install_harness.py \
    tests/test_v09_odoo_runtime_uat.py \
    tests/test_v10_release_candidate_pack.py \
    tests/test_release_package_reproducibility.py \
    tests/test_a1_linux_release_certification.py \
    tests/test_customer_readiness.py \
    tests/test_dev_stack_packaging.py \
    tests/test_distribution_bundle.py \
    tests/test_rc1_operator_helpers.py \
    tests/test_armsoft_source_modes.py \
    tests/test_armsoft_profile_admission.py \
    tests/test_armsoft_online_api.py \
    tests/test_armsoft_online_inbox.py \
    tests/test_armsoft_online_staging.py \
    tests/test_armsoft_online_application.py \
    tests/test_armsoft_online_application_pipeline.py \
    tests/test_armsoft_online_document_detail.py \
    tests/test_armsoft_online_sync.py \
    tests/test_armsoft_online_scheduler.py \
    tests/test_armsoft_online_activation.py \
    tests/test_armsoft_journal_export.py \
    tests/test_armsoft_mirror.py \
    tests/test_armsoft_activation.py \
    tests/test_armsoft_source.py \
    tests/test_armsoft_mcp.py \
    tests/test_copilot_activation.py \
    tests/test_copilot_gateway.py \
    tests/test_bridge_stack_health.py \
    tests/test_a1_agent.py \
    tests/test_wav_am_adapter.py \
    tests/test_copilot_linux_certification.py \
    tests/test_a1_agent.py \
    tests/test_armsoft_sql_principal.py \
    tests/test_armsoft_mirror_validator.py \
    tests/test_armsoft_trace_h2_packet.py \
    tests/test_armsoft_release_evidence.py \
    tests/test_armsoft_linux_certification.py \
    tests/test_bank_api_onboarding.py \
    tests/test_bank_api_sync.py \
    tests/test_bank_provider_activation.py \
    tests/test_cashflow_bank_xml.py \
    tests/test_cashflow_template_parser.py \
    tests/test_voice_stt_linux.py \
    tests/test_voice_stt_benchmark.py \
    tests/test_voice_tts_selection.py \
    tests/test_voice_tts_runtime.py \
    tests/test_voice_tts_runtime_validator.py \
    tests/test_voice_tts_linux_certification.py \
    tests/test_a1_tts_server.py \
    tests/test_voice_receptionist.py \
    tests/test_voice_receptionist_linux.py \
    tests/test_component_install.py \
    tests/test_component_release.py \
    tests/test_whatsapp_activation.py \
    tests/test_whatsapp_bridge.py \
    tests/test_whatsapp_bridge_validator.py \
    tests/test_whatsapp_linux_certification.py \
    tests/test_accounting_lockdown_offline.py \
    tests/test_acquire_legal_source.py \
    tests/test_acquire_legal_source_metadata.py \
    tests/test_armsoft_connection_mode_onboarding.py \
    tests/test_armsoft_online_hybrid_reconciliation.py \
    tests/test_armsoft_hybrid_trace_publication.py \
    tests/test_assemble_default_addons.py \
    tests/test_backup_restore.py \
    tests/test_onprem_compose_backup.py \
    tests/test_bank_linux_certification.py \
    tests/test_capture_legal_source_rights.py \
    tests/test_ci_test_list_complete.py \
    tests/test_dev_stack_runtime_config.py \
    tests/test_extract_arlis_act.py \
    tests/test_import_translation_overlays.py \
    tests/test_legal_corpus_snapshot.py \
    tests/test_legal_source_intake_policy.py \
    tests/test_odoo_source_lock.py \
    tests/test_onprem_deployment.py \
    tests/test_onprem_runtime_mounts.py \
    tests/test_repair_chrome_menu_translations.py \
    tests/test_translation_h2_carryforward.py \
    tests/test_translation_h2_packet.py \
    tests/test_translation_h2_review_assistant.py \
    tests/test_translation_report.py \
    tests/test_translation_runtime_evidence.py \
    tests/test_translation_runtime_pinning.py \
    tests/test_validate_legal_source_acquisition.py \
    tests/test_verify_menu_overlay_coverage.py
else
  echo "pytest is a required validation dependency; refusing to report a partial test pass" >&2
  exit 1
fi

python3 scripts/check_no_secrets.py .

echo "[A1] MCP TypeScript tests require npm install inside each MCP package. Dependency install is skipped in offline skeleton mode."
echo "[A1] v1.0 RC1 release-candidate + v0.9 runtime/UAT + v0.8 install-harness + v0.7 workbench + v0.6 governance/MCP-security + v0.5 staging validation tests OK"
