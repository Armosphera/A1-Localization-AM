SHELL := /usr/bin/env bash
PYTHON ?= python3
ROOT := $(CURDIR)
VOICE_STT_CERT_THREADS ?= 4
VOICE_STT_CERT_TIMEOUT_SECONDS ?= 300
A1_ONPREM_PROJECT ?= a1-suite-onprem

.PHONY: help test smoke pytest secrets product-identity control e2e policy customer-readiness completion-audit completion-audit-check successor-tuple-validate promotion-attestation-validate release-report codex-plan package distribution-bundle distribution-validate distribution-preflight clean coa-h3-review-check coa-h3-review translation-graph translation-graph-status translation-linguistic-check translation-h2-check translation-h2-build translation-h2-review-check translation-h2-review translation-model-verify translation-runtime-certify translation-runtime-evidence-validate translation-report-exact oca-fetch oca-check oca-validate marketplace-snapshot-capture marketplace-admission-validate oca-test-docker oca-optional-test-docker oca-sign-review-docker odoo-source-fetch odoo-source-check odoo-source-validate odoo-static odoo-install-plan odoo-install-docker odoo-optional-docker odoo-upgrade-docker odoo-optional-upgrade-docker odoo-restore-rollback-docker a1-onprem-compose-backup a1-linux-release-lock a1-linux-release-validate a1-linux-site-certify a1-linux-site-receipt-validate a1-linux-production-certify a1-linux-production-receipt-validate odoo-runtime-dry-run odoo-runtime-uat runtime-evidence-sample rc1-report rc1-validate rc1-checksums armsoft-mirror-test armsoft-mirror-validate armsoft-source-modes-validate armsoft-online-api-validate armsoft-journal-export armsoft-principal-validate armsoft-h2-validate armsoft-linux-validate armsoft-linux-certify bank-api-onboarding-test bank-provider-activation-validate bank-linux-validate bank-linux-certify voice-stt-validate voice-stt-test voice-stt-runtime-certify voice-stt-runtime-receipt-validate voice-stt-benchmark-validate voice-stt-benchmark-test voice-tts-validate voice-tts-test voice-tts-linux-certify voice-receptionist-validate voice-receptionist-test voice-receptionist-linux-validate voice-receptionist-linux-certify copilot-source-validate copilot-domain-contract-validate copilot-semantic-validate copilot-semantic-linux-validate copilot-semantic-linux-certify copilot-semantic-linux-evidence-validate copilot-activation-test copilot-test copilot-linux-lock copilot-linux-validate telegram-activation-test telegram-bridge-validate whatsapp-linux-validate whatsapp-linux-certify whatsapp-component-inspect whatsapp-component-test whatsapp-component-candidate whatsapp-component-release whatsapp-component-validate whatsapp-component-release-validate whatsapp-component-restore whatsapp-component-install-test whatsapp-component-initialize whatsapp-component-status whatsapp-component-install whatsapp-component-install-candidate whatsapp-component-rollback whatsapp-component-rollback-candidate

help:
	@echo "A1 Suite, built on Odoo Community 19 developer commands"
	@echo "  make test          Run offline smoke tests and governance checks"
	@echo "  make pytest        Run Python unit tests"
	@echo "  make e2e           Run offline mock Legacy -> Odoo JSON-2 staging E2E"
	@echo "  make secrets       Scan for obvious committed secrets"
	@echo "  make product-identity Validate approved public attribution and historical exceptions"
	@echo "  make control       Validate governance/control pack"
	@echo "  make policy        Validate MCP/Odoo tool policy"
	@echo "  make customer-readiness Run all bounded engineering readiness checks"
	@echo "  make completion-audit Regenerate current completion, parity, gate, and handoff surfaces"
	@echo "  make completion-audit-check Verify generated completion surfaces are current"
	@echo "  make successor-tuple-validate Verify the local signed successor-candidate tuple"
	@echo "  make promotion-attestation-validate Verify the detached exact-candidate engineering attestation"
	@echo "  make coa-h3-review-check Validate the loopback-only accountable COA reviewer"
	@echo "  make coa-h3-review Start the owner-local Armenian COA H3 reviewer"
	@echo "  make codex-plan    Generate Codex task plan"
	@echo "  make release-report Generate release gate report"
	@echo "  make package       Build the legacy developer ZIP (not a production release)"
	@echo "  make distribution-bundle Build a marked source bundle (set A1_DISTRIBUTION_OUTPUT)"
	@echo "  make distribution-validate Validate a source bundle (set A1_DISTRIBUTION_OUTPUT)"
	@echo "  make distribution-preflight Run production source/identity gates without building"
	@echo "  make odoo-source-fetch Fetch the exact locked Odoo corresponding-source archive"
	@echo "  make odoo-source-check Verify the local Odoo source archive cache"
	@echo "  make odoo-source-validate Validate the complete image-to-source provenance chain"
	@echo "  make translation-graph Export and strictly validate the exact installed Armenian graph"
	@echo "  make translation-graph-status Validate existing exact-graph artifacts without Docker"
	@echo "  make translation-linguistic-check Validate deterministic Armenian linguistic QA evidence"
	@echo "  make translation-h2-check Reproduce the exact human-review packet metadata"
	@echo "  make translation-h2-build Write the owner-local Armenian H2 review workbook"
	@echo "  make translation-h2-review-check Validate the loopback-only reviewer contract"
	@echo "  make translation-h2-review Start the resumable local Armenian H2 reviewer"
	@echo "  make translation-model-verify Verify the pinned local Armenian draft model digest"
	@echo "  make translation-runtime-certify Import and round-trip the graph (set A1_TRANSLATION_DATABASE)"
	@echo "  make translation-runtime-evidence-validate Validate tracked exact-graph runtime evidence"
	@echo "  make translation-report-exact Render exact installed-graph Armenian QA evidence"
	@echo "  make oca-fetch     Materialize exact pinned OCA sources"
	@echo "  make oca-check     Verify materialized OCA source hashes"
	@echo "  make oca-validate  Validate OCA lock policy without network access"
	@echo "  make marketplace-snapshot-capture Capture official ranked apps (set MARKETPLACE_SNAPSHOT_OUTPUT)"
	@echo "  make marketplace-admission-validate Validate Odoo Apps discovery decisions against exact OCA pins"
	@echo "  make oca-test-docker Run selected upstream OCA tests in a disposable database"
	@echo "  make oca-optional-test-docker Test the safe prerelease OCA profile"
	@echo "  make oca-sign-review-docker Test held Sign source without admitting it"
	@echo "  make odoo-static   Run offline Odoo addon install-readiness lint"
	@echo "  make odoo-install-plan Generate Odoo install plan"
	@echo "  make odoo-install-docker Run optional disposable Odoo 19 install test"
	@echo "  make odoo-optional-docker Install the explicit safe prerelease operations profile"
	@echo "  make odoo-optional-upgrade-docker Clone and upgrade the optional operations profile"
	@echo "  make odoo-upgrade-docker Run disposable install, database clone, and upgrade tests"
	@echo "  make odoo-restore-rollback-docker Destroy and restore the exact bundle from backup evidence"
	@echo "  make a1-onprem-compose-backup Quiesce and back up the hardened native-Linux Compose site"
	@echo "  make a1-linux-release-validate Validate the native-Linux site certification lock"
	@echo "  make a1-linux-site-certify Restore an actual backup on its native Linux target"
	@echo "  make a1-linux-site-receipt-validate Revalidate a production-site receipt"
	@echo "  make a1-linux-production-certify One-input actual production-site restore certification"
	@echo "  make a1-linux-production-receipt-validate Revalidate the derived production receipt"
	@echo "  make odoo-runtime-dry-run Generate runtime UAT dry-run plan"
	@echo "  make odoo-runtime-uat Run optional disposable Odoo runtime UAT"
	@echo "  make runtime-evidence-sample Validate sample runtime UAT evidence"
	@echo "  make rc1-report    Generate unsigned v1.0 RC1 candidate report"
	@echo "  make rc1-validate  Validate v1.0 RC1 control package"
	@echo "  make rc1-checksums Build v1.0 RC1 checksum manifest"
	@echo "  make armsoft-mirror-test Run focused immutable-mirror/MCP regression tests"
	@echo "  make armsoft-mirror-validate Validate the Armsoft mirror contract and deployment boundary"
	@echo "  make armsoft-source-modes-validate Validate selectable Armsoft source-mode policy"
	@echo "  make armsoft-online-api-validate Validate non-publishing Accountant 9 API candidate"
	@echo "  make armsoft-journal-export Export a reconciled mirror to private A1 staging CSVs"
	@echo "  make armsoft-principal-validate Validate deterministic least-privilege SQL grants"
	@echo "  make armsoft-h2-validate Validate the exact bilingual Armsoft trace review packet"
	@echo "  make armsoft-linux-validate Validate the pinned value-free Linux certification harness"
	@echo "  make armsoft-linux-certify Build amd64/arm64 evidence (set ARMSOFT_LINUX_EVIDENCE)"
	@echo "  make bank-api-onboarding-test Validate the credential-free bank API onboarding boundary"
	@echo "  make bank-provider-activation-validate Revalidate a signed customer/provider bank tuple"
	@echo "  make bank-linux-validate Validate the provider-off bank Linux certification harness"
	@echo "  make bank-linux-certify Build amd64/arm64 bank evidence (set BANK_LINUX_EVIDENCE)"
	@echo "  make voice-stt-validate Validate the Armenian-primary/fallback release lock"
	@echo "  make voice-stt-test Run the focused local voice routing and security tests"
	@echo "  make voice-stt-runtime-certify Run exact native-Linux model-load certification"
	@echo "  make voice-stt-runtime-receipt-validate Revalidate an owner-only runtime receipt"
	@echo "  make voice-stt-benchmark-validate Validate the fail-closed Armenian benchmark contract"
	@echo "  make voice-stt-benchmark-test Run deterministic Armenian scoring and provenance tests"
	@echo "  make voice-tts-validate Validate the Armenian TTS quality and rights gate"
	@echo "  make voice-tts-test Run the focused Armenian TTS selection tests"
	@echo "  make voice-receptionist-validate Validate the fail-closed four-language receptionist selection"
	@echo "  make voice-receptionist-test Run model-off session, action, handoff, and security tests"
	@echo "  make voice-receptionist-linux-validate Validate the exact model-off media launcher and locks"
	@echo "  make voice-receptionist-linux-certify Build amd64/arm64 media evidence (set VOICE_RECEPTIONIST_LINUX_EVIDENCE)"
	@echo "  make copilot-source-validate Validate protected legal-source acquisition and corpus snapshots"
	@echo "  make copilot-domain-contract-validate Validate protected full-domain corpus and benchmark contracts"
	@echo "  make copilot-semantic-validate Validate the exact ATE-2 retrieval-only candidate"
	@echo "  make copilot-semantic-linux-validate Validate exact ATE-2 CPU locks and Linux harness"
	@echo "  make copilot-semantic-linux-certify Run one exact-model platform (set ATE2_MODEL_DIR, ATE2_LINUX_EVIDENCE, ATE2_LINUX_PLATFORM)"
	@echo "  make copilot-semantic-linux-evidence-validate Revalidate a native receipt (set ATE2_LINUX_EVIDENCE, ATE2_LINUX_PLATFORM)"
	@echo "  make copilot-activation-test Validate signed customer/corpus/provider production activation"
	@echo "  make copilot-test  Run the model-off copilot routing and security tests"
	@echo "  make copilot-linux-lock Check the reproducible model-off Linux lock"
	@echo "  make telegram-activation-test Validate signed Telegram activation and adversarial gates"
	@echo "  make telegram-bridge-validate Validate the provider-disabled Telegram release boundary"
	@echo "  make whatsapp-linux-validate Validate the pinned model-off WhatsApp Linux matrix"
	@echo "  make whatsapp-linux-certify Build amd64/arm64 evidence (set WHATSAPP_LINUX_EVIDENCE)"
	@echo "  make whatsapp-component-inspect Validate the independently updatable component source state"
	@echo "  make whatsapp-component-test Run deterministic bundle, tamper, signature, and restore tests"
	@echo "  make whatsapp-component-candidate Build an unsigned candidate (set WHATSAPP_COMPONENT_BUNDLE)"
	@echo "  make whatsapp-component-release Build only with an exact signed component tuple"
	@echo "  make whatsapp-component-validate Validate a component bundle"
	@echo "  make whatsapp-component-release-validate Require a signed component release"
	@echo "  make whatsapp-component-restore Restore a validated bundle (set WHATSAPP_COMPONENT_RESTORE)"
	@echo "  make whatsapp-component-install-test Test atomic install, recovery, and rollback"
	@echo "  make whatsapp-component-initialize Initialize an owner-controlled versioned install root"
	@echo "  make whatsapp-component-status Validate and report bounded component install state"
	@echo "  make whatsapp-component-install Atomically install a signed component release"
	@echo "  make whatsapp-component-install-candidate Install an unsigned candidate outside the production root"
	@echo "  make whatsapp-component-rollback Atomically roll back to a signed installed release"
	@echo "  make whatsapp-component-rollback-candidate Roll back to an unsigned development candidate"

smoke:
	PYTHON="$(PYTHON)" bash scripts/test.sh

test: smoke policy e2e

pytest:
	PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=. $(PYTHON) -m pytest -q

secrets:
	$(PYTHON) scripts/check_no_secrets.py .

product-identity:
	$(PYTHON) scripts/validate_product_identity.py --root .

control:
	$(PYTHON) scripts/validate_control_pack.py .

policy:
	$(PYTHON) scripts/validate_tool_policy.py data/governance/tool_policy_v0.7.json

customer-readiness:
	$(PYTHON) scripts/customer_readiness.py --engineering-only

e2e:
	$(PYTHON) scripts/e2e_mock_legacy_to_odoo_staging.py --out /tmp/a1_v07_e2e_report.json
	@cat /tmp/a1_v07_e2e_report.json

codex-plan:
	$(PYTHON) scripts/generate_codex_task_plan.py --output docs/codex_task_plan_generated.md

release-report:
	$(PYTHON) scripts/render_release_gate_report.py --output docs/release_gate_report_generated.md

completion-audit:
	$(PYTHON) scripts/generate_current_completion_audit.py

completion-audit-check:
	$(PYTHON) scripts/generate_current_completion_audit.py --check

successor-tuple-validate:
	$(PYTHON) scripts/a1_release_tuple.py validate

promotion-attestation-validate:
	$(PYTHON) scripts/a1_promotion_attestation.py validate --root .

package:
	$(PYTHON) scripts/build_release_manifest.py --root . --output RELEASE_MANIFEST.json
	$(PYTHON) scripts/build_release_zip.py

distribution-bundle:
	@test -n "$(A1_DISTRIBUTION_OUTPUT)" || { echo "Set A1_DISTRIBUTION_OUTPUT to an output ZIP outside the source tree" >&2; exit 2; }
	$(PYTHON) scripts/build_distribution_bundle.py --root . --output "$(A1_DISTRIBUTION_OUTPUT)" $(A1_DISTRIBUTION_FLAGS)

distribution-validate:
	@test -n "$(A1_DISTRIBUTION_OUTPUT)" || { echo "Set A1_DISTRIBUTION_OUTPUT to the bundle ZIP" >&2; exit 2; }
	$(PYTHON) scripts/validate_distribution_bundle.py "$(A1_DISTRIBUTION_OUTPUT)" $(A1_DISTRIBUTION_VALIDATE_FLAGS)

distribution-preflight:
	$(PYTHON) scripts/validate_product_identity.py --root .
	$(PYTHON) scripts/validate_onprem_deployment.py validate
	$(PYTHON) scripts/validate_odoo_source_lock.py --root .
	$(PYTHON) scripts/validate_source_pins.py --root . --production

odoo-source-fetch:
	$(PYTHON) scripts/fetch_odoo_source.py --root .

odoo-source-check:
	$(PYTHON) scripts/fetch_odoo_source.py --root . --check

odoo-source-validate:
	$(PYTHON) scripts/validate_odoo_source_lock.py --root .

clean:
	rm -rf .pytest_cache **/__pycache__ /tmp/a1_v07_e2e_report.json

doctor:
	@$(PYTHON) --version
	@$(PYTHON) scripts/validate_v07_workbench.py .

no-secrets: secrets

contract-test:
	$(PYTHON) scripts/run_json2_contract_tests.py --contract data/governance/odoo_json2_contract.json --mock

sprint-board:
	$(PYTHON) scripts/generate_implementation_sprint_board.py --output docs/implementation_sprint_board_generated_v0.7.md

translation-report:
	$(PYTHON) scripts/generate_translation_coverage_report.py --root addons_a1 --output docs/translation_coverage_report_generated_v0.7.md

translation-graph:
	bash scripts/update_translations.sh

translation-graph-status:
	$(PYTHON) scripts/exact_translation_graph.py validate --root .

translation-linguistic-check:
	$(PYTHON) scripts/armenian_linguistic_qa.py check

translation-h2-check:
	$(PYTHON) scripts/translation_h2_carryforward.py check
	$(PYTHON) scripts/build_translation_h2_packet.py check

translation-h2-carryforward-evidence:
	@test -n "$(A1_H2_CARRYFORWARD_EVIDENCE)" || { echo "Set A1_H2_CARRYFORWARD_EVIDENCE to the owner-only evidence directory" >&2; exit 2; }
	$(PYTHON) scripts/translation_h2_carryforward.py check --evidence-root "$(A1_H2_CARRYFORWARD_EVIDENCE)"

translation-h2-build: translation-h2-check
	$(PYTHON) scripts/build_translation_h2_packet.py build

translation-h2-review-check:
	$(PYTHON) scripts/translation_h2_review_assistant.py check

translation-h2-review: translation-h2-review-check
	$(PYTHON) scripts/translation_h2_review_assistant.py serve

translation-model-verify:
	$(PYTHON) scripts/translate_graph_ollama.py verify-model

translation-runtime-certify:
	@test -n "$(A1_TRANSLATION_DATABASE)" || { echo "Set A1_TRANSLATION_DATABASE to the disposable target database" >&2; exit 2; }
	bash scripts/certify_translation_runtime.sh "$(A1_TRANSLATION_DATABASE)"

translation-runtime-evidence-validate:
	$(PYTHON) scripts/translation_runtime_evidence.py validate --root .

translation-report-exact:
	$(PYTHON) scripts/generate_translation_coverage_report.py --exact-graph --root . --output docs/translation_coverage_exact_graph_generated.md

coa-h3-review-check:
	$(PYTHON) scripts/arlis_coa_h3_review_assistant.py check

coa-h3-review: coa-h3-review-check
	$(PYTHON) scripts/arlis_coa_h3_review_assistant.py serve --open


oca-fetch:
	$(PYTHON) scripts/fetch_oca.py

oca-check:
	$(PYTHON) scripts/fetch_oca.py --check

oca-validate:
	$(PYTHON) scripts/fetch_oca.py --validate-only

marketplace-snapshot-capture:
	test -n "$(MARKETPLACE_SNAPSHOT_OUTPUT)"
	$(PYTHON) scripts/capture_marketplace_snapshot.py --output "$(MARKETPLACE_SNAPSHOT_OUTPUT)"

marketplace-admission-validate:
	$(PYTHON) scripts/validate_marketplace_admission.py

oca-test-docker: oca-check
	$(PYTHON) scripts/run_odoo_install_harness.py --mode docker-oca

oca-optional-test-docker: oca-check
	$(PYTHON) scripts/run_odoo_install_harness.py --mode docker-oca-optional

oca-sign-review-docker: oca-check
	$(PYTHON) scripts/run_odoo_install_harness.py --mode docker-oca-sign-review


odoo-static:
	$(PYTHON) scripts/static_odoo_addon_lint.py --root .

odoo-install-plan:
	$(PYTHON) scripts/generate_odoo_install_plan.py --output docs/odoo_install_plan_generated_v0.8.md

odoo-install-docker:
	$(PYTHON) scripts/run_odoo_install_harness.py --mode docker

odoo-optional-docker:
	$(PYTHON) scripts/run_odoo_install_harness.py --mode docker-optional

odoo-upgrade-docker:
	$(PYTHON) scripts/run_odoo_install_harness.py --mode docker-upgrade

odoo-optional-upgrade-docker:
	$(PYTHON) scripts/run_odoo_install_harness.py --mode docker-optional-upgrade

odoo-restore-rollback-docker:
	@test -n "$(A1_RESTORE_RELEASE_ARTIFACT)" || { echo "Set A1_RESTORE_RELEASE_ARTIFACT" >&2; exit 2; }
	@test -n "$(A1_RESTORE_BACKUP_OUTPUT)" || { echo "Set A1_RESTORE_BACKUP_OUTPUT" >&2; exit 2; }
	@test -n "$(A1_RESTORE_EVIDENCE_OUTPUT)" || { echo "Set A1_RESTORE_EVIDENCE_OUTPUT" >&2; exit 2; }
	$(PYTHON) scripts/run_odoo_install_harness.py --mode docker-restore-rollback \
		--release-artifact "$(A1_RESTORE_RELEASE_ARTIFACT)" \
		--backup-output "$(A1_RESTORE_BACKUP_OUTPUT)" \
		--evidence-output "$(A1_RESTORE_EVIDENCE_OUTPUT)"

a1-onprem-compose-backup:
	@test -n "$(A1_ONPREM_ENV_FILE)" || { echo "Set A1_ONPREM_ENV_FILE" >&2; exit 2; }
	@test -n "$(A1_BACKUP_DIR)" || { echo "Set A1_BACKUP_DIR" >&2; exit 2; }
	@test -n "$(A1_RELEASE_ARTIFACT)" || { echo "Set A1_RELEASE_ARTIFACT" >&2; exit 2; }
	@test -n "$(A1_CONFIGURATION_SNAPSHOT)" || { echo "Set A1_CONFIGURATION_SNAPSHOT" >&2; exit 2; }
	@test -n "$(A1_SITE)" || { echo "Set A1_SITE" >&2; exit 2; }
	@test -n "$(A1_OPERATOR)" || { echo "Set A1_OPERATOR" >&2; exit 2; }
	@test "$(A1_BACKUP_STORAGE_ENCRYPTED)" = "true" || { echo "Set A1_BACKUP_STORAGE_ENCRYPTED=true only after verifying encrypted-at-rest storage" >&2; exit 2; }
	$(PYTHON) scripts/backup_onprem_compose.py \
		--env-file "$(A1_ONPREM_ENV_FILE)" \
		--project "$(A1_ONPREM_PROJECT)" \
		--output-root "$(A1_BACKUP_DIR)" \
		--release-artifact "$(A1_RELEASE_ARTIFACT)" \
		--configuration-snapshot "$(A1_CONFIGURATION_SNAPSHOT)" \
		--site "$(A1_SITE)" \
		--operator "$(A1_OPERATOR)" \
		--acknowledge-native-linux \
		--acknowledge-encrypted-storage

a1-linux-release-lock:
	$(PYTHON) scripts/run_a1_linux_release_certification.py build-lock

a1-linux-release-validate:
	$(PYTHON) scripts/run_a1_linux_release_certification.py validate-lock

a1-linux-site-certify:
	@test -n "$(A1_LINUX_BACKUP_DIR)" || { echo "Set A1_LINUX_BACKUP_DIR" >&2; exit 2; }
	@test -n "$(A1_LINUX_RESTORE_EVIDENCE)" || { echo "Set A1_LINUX_RESTORE_EVIDENCE" >&2; exit 2; }
	@test -n "$(A1_LINUX_SITE_RECEIPT)" || { echo "Set A1_LINUX_SITE_RECEIPT" >&2; exit 2; }
	@test -n "$(A1_LINUX_TARGET_DATABASE)" || { echo "Set A1_LINUX_TARGET_DATABASE" >&2; exit 2; }
	@test -n "$(A1_LINUX_SITE_CLASS)" || { echo "Set A1_LINUX_SITE_CLASS=uat or production" >&2; exit 2; }
	$(PYTHON) scripts/run_a1_linux_release_certification.py certify \
		--backup-dir "$(A1_LINUX_BACKUP_DIR)" \
		--restore-evidence "$(A1_LINUX_RESTORE_EVIDENCE)" \
		--receipt "$(A1_LINUX_SITE_RECEIPT)" \
		--target-database "$(A1_LINUX_TARGET_DATABASE)" \
		--site-class "$(A1_LINUX_SITE_CLASS)" \
		--acknowledge-native-linux \
		--acknowledge-isolated-target \
		--acknowledge-integrations-disabled

a1-linux-site-receipt-validate:
	@test -n "$(A1_LINUX_BACKUP_DIR)" || { echo "Set A1_LINUX_BACKUP_DIR" >&2; exit 2; }
	@test -n "$(A1_LINUX_RESTORE_EVIDENCE)" || { echo "Set A1_LINUX_RESTORE_EVIDENCE" >&2; exit 2; }
	@test -n "$(A1_LINUX_SITE_RECEIPT)" || { echo "Set A1_LINUX_SITE_RECEIPT" >&2; exit 2; }
	$(PYTHON) scripts/run_a1_linux_release_certification.py validate-receipt \
		--backup-dir "$(A1_LINUX_BACKUP_DIR)" \
		--restore-evidence "$(A1_LINUX_RESTORE_EVIDENCE)" \
		--receipt "$(A1_LINUX_SITE_RECEIPT)" \
		--require-production

a1-linux-production-certify:
	@test -n "$(A1_LINUX_BACKUP_DIR)" || { echo "Set A1_LINUX_BACKUP_DIR to the actual quiesced production backup" >&2; exit 2; }
	$(PYTHON) scripts/run_a1_linux_release_certification.py certify-production \
		--backup-dir "$(A1_LINUX_BACKUP_DIR)" \
		--acknowledge-native-linux \
		--acknowledge-isolated-target \
		--acknowledge-integrations-disabled

a1-linux-production-receipt-validate:
	@test -n "$(A1_LINUX_BACKUP_DIR)" || { echo "Set A1_LINUX_BACKUP_DIR to the certified production backup" >&2; exit 2; }
	$(PYTHON) scripts/run_a1_linux_release_certification.py validate-production-receipt \
		--backup-dir "$(A1_LINUX_BACKUP_DIR)"


odoo-runtime-dry-run:
	$(PYTHON) scripts/run_odoo_runtime_uat.py --mode dry-run --evidence-dir /tmp/a1_runtime_uat_dry_run

odoo-runtime-uat:
	$(PYTHON) scripts/run_odoo_runtime_uat.py --mode docker --evidence-dir data/evidence/runtime/$$(date +%Y%m%d_%H%M%S)

runtime-evidence-sample:
	$(PYTHON) scripts/parse_odoo_runtime_logs.py data/evidence/sample_v0.9/docker-compose.full.log --json-out /tmp/a1_runtime_log_parse_sample.json
	$(PYTHON) scripts/validate_runtime_evidence.py data/evidence/sample_v0.9/runtime_evidence_manifest.json


rc1-report:
	$(PYTHON) scripts/generate_rc1_gate_report.py --output docs/release_gate_report_rc1_candidate.md

rc1-validate:
	$(PYTHON) scripts/validate_rc1_release_package.py .

rc1-checksums:
	$(PYTHON) scripts/build_rc1_checksum_manifest.py --root . --output data/release/rc1_checksum_manifest.json

armsoft-mirror-test:
	PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 $(PYTHON) -m pytest -q \
		tests/test_armsoft_profile_admission.py \
		tests/test_armsoft_source_modes.py \
		tests/test_armsoft_online_api.py \
		tests/test_armsoft_online_inbox.py \
		tests/test_armsoft_online_staging.py \
		tests/test_armsoft_online_application.py \
		tests/test_armsoft_online_document_detail.py \
		tests/test_armsoft_online_sync.py \
		tests/test_armsoft_online_scheduler.py \
		tests/test_armsoft_online_activation.py \
		tests/test_armsoft_online_hybrid_reconciliation.py \
		tests/test_armsoft_hybrid_trace_publication.py \
		tests/test_armsoft_journal_export.py \
		tests/test_armsoft_mirror.py \
		tests/test_armsoft_activation.py \
		tests/test_armsoft_source.py \
		tests/test_armsoft_mcp.py \
		tests/test_armsoft_sql_principal.py \
		tests/test_armsoft_mirror_validator.py \
		tests/test_armsoft_trace_h2_packet.py \
		tests/test_armsoft_release_evidence.py \
		tests/test_armsoft_linux_certification.py

armsoft-mirror-validate: armsoft-source-modes-validate armsoft-online-api-validate
	$(PYTHON) scripts/validate_armsoft_mirror.py

armsoft-source-modes-validate:
	$(PYTHON) scripts/validate_armsoft_source_modes.py

armsoft-online-api-validate:
	$(PYTHON) scripts/validate_armsoft_online_api.py

armsoft-journal-export:
	@test -n "$(ARMSOFT_MIRROR_DB)" || { echo "Set ARMSOFT_MIRROR_DB to the owner-only mirror database" >&2; exit 2; }
	@test -n "$(ARMSOFT_PROFILE_ID)" || { echo "Set ARMSOFT_PROFILE_ID to the exact mirror profile" >&2; exit 2; }
	@test -n "$(ARMSOFT_JOURNAL_OUTPUT)" || { echo "Set ARMSOFT_JOURNAL_OUTPUT to a new private directory" >&2; exit 2; }
	@test -n "$(ARMSOFT_COMPANY_CURRENCY)" || { echo "Set ARMSOFT_COMPANY_CURRENCY to the ISO 4217 company currency" >&2; exit 2; }
	PYTHONPATH=connectors/a1_armsoft_mirror:. $(PYTHON) scripts/export_armsoft_canonical_journal.py \
		--database "$(ARMSOFT_MIRROR_DB)" \
		--profile-id "$(ARMSOFT_PROFILE_ID)" \
		--output-dir "$(ARMSOFT_JOURNAL_OUTPUT)" \
		--company-currency "$(ARMSOFT_COMPANY_CURRENCY)" \
		--acknowledge-private-output

armsoft-principal-validate:
	$(PYTHON) scripts/armsoft_sql_principal.py check

armsoft-h2-validate:
	$(PYTHON) scripts/build_armsoft_trace_h2_packet.py check

armsoft-linux-validate:
	PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=connectors/a1_armsoft_mirror:. $(PYTHON) -m pytest -q \
		tests/test_armsoft_linux_certification.py

armsoft-linux-certify:
	@test -n "$(ARMSOFT_LINUX_EVIDENCE)" || { echo "Set ARMSOFT_LINUX_EVIDENCE to a new file in an owner-only directory" >&2; exit 2; }
	PYTHONPATH=connectors/a1_armsoft_mirror $(PYTHON) scripts/run_armsoft_linux_certification.py \
		--output "$(ARMSOFT_LINUX_EVIDENCE)"

bank-api-onboarding-test:
	PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=.:connectors/a1_bank_readonly \
		$(PYTHON) -m pytest -q tests/test_bank_api_onboarding.py tests/test_cashflow_bank_xml.py

bank-provider-activation-validate:
	@test -n "$(BANK_ACTIVATION_DIR)" || { echo "Set BANK_ACTIVATION_DIR to the owner-only evidence directory" >&2; exit 2; }
	@test -n "$(BANK_STATE)" || { echo "Set BANK_STATE to the exact reconciled bank mirror database" >&2; exit 2; }
	PYTHONPATH=.:connectors/a1_bank_readonly $(PYTHON) scripts/bank_provider_activation.py validate \
		--cert-dir "$(BANK_ACTIVATION_DIR)" --state "$(BANK_STATE)"

bank-linux-validate:
	PYTHONPATH=.:connectors/a1_bank_readonly $(PYTHON) scripts/validate_bank_linux.py
	PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=.:connectors/a1_bank_readonly \
		$(PYTHON) -m pytest -q tests/test_bank_linux_certification.py

bank-linux-certify:
	@test -n "$(BANK_LINUX_EVIDENCE)" || { echo "Set BANK_LINUX_EVIDENCE to a new file in an owner-only directory" >&2; exit 2; }
	PYTHONPATH=connectors/a1_bank_readonly $(PYTHON) scripts/run_bank_linux_certification.py \
		--output "$(BANK_LINUX_EVIDENCE)"

voice-stt-validate:
	PYTHONPATH=services/a1_voice_stt $(PYTHON) scripts/voice_stt_linux.py validate

voice-stt-test:
	PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=.:services/a1_voice_stt \
		$(PYTHON) -m pytest -q tests/test_voice_stt_linux.py

voice-stt-runtime-certify:
	@test -n "$(VOICE_STT_BINARY)" || { echo "Set VOICE_STT_BINARY to the exact native whisper-cli" >&2; exit 2; }
	@test -n "$(VOICE_STT_PRIMARY_MODEL)" || { echo "Set VOICE_STT_PRIMARY_MODEL to the exact Armenian model" >&2; exit 2; }
	@test -n "$(VOICE_STT_FALLBACK_MODEL)" || { echo "Set VOICE_STT_FALLBACK_MODEL to the exact multilingual fallback" >&2; exit 2; }
	@test -n "$(VOICE_STT_SMOKE_AUDIO)" || { echo "Set VOICE_STT_SMOKE_AUDIO to the exact approved FLEURS WAV" >&2; exit 2; }
	@test -n "$(VOICE_STT_RUNTIME_RECEIPT)" || { echo "Set VOICE_STT_RUNTIME_RECEIPT to a new file in an owner-only directory" >&2; exit 2; }
	PYTHONPATH=services/a1_voice_stt $(PYTHON) scripts/voice_stt_linux.py certify-runtime \
		--binary "$(VOICE_STT_BINARY)" \
		--primary-model "$(VOICE_STT_PRIMARY_MODEL)" \
		--fallback-model "$(VOICE_STT_FALLBACK_MODEL)" \
		--smoke-audio "$(VOICE_STT_SMOKE_AUDIO)" \
		--threads "$(VOICE_STT_CERT_THREADS)" \
		--timeout-seconds "$(VOICE_STT_CERT_TIMEOUT_SECONDS)" \
		--output "$(VOICE_STT_RUNTIME_RECEIPT)"

voice-stt-runtime-receipt-validate:
	@test -n "$(VOICE_STT_RUNTIME_RECEIPT)" || { echo "Set VOICE_STT_RUNTIME_RECEIPT to the owner-only receipt" >&2; exit 2; }
	PYTHONPATH=services/a1_voice_stt $(PYTHON) scripts/voice_stt_linux.py validate-runtime-receipt \
		--receipt "$(VOICE_STT_RUNTIME_RECEIPT)"

voice-stt-benchmark-validate:
	PYTHONPATH=services/a1_voice_stt $(PYTHON) scripts/voice_stt_benchmark.py validate

voice-stt-benchmark-test:
	PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=.:services/a1_voice_stt \
		$(PYTHON) -m pytest -q tests/test_voice_stt_benchmark.py

voice-tts-validate:
	PYTHONPATH=services/a1_voice_tts $(PYTHON) scripts/validate_voice_tts_selection.py
	PYTHONPATH=services/a1_voice_tts $(PYTHON) scripts/validate_voice_tts_runtime.py
	PYTHONPATH=services/a1_voice_tts $(PYTHON) scripts/run_voice_tts_linux_certification.py validate

voice-tts-test:
	PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=.:services/a1_voice_tts \
		$(PYTHON) -m pytest -q tests/test_voice_tts_selection.py tests/test_voice_tts_runtime.py \
			tests/test_voice_tts_runtime_validator.py tests/test_voice_tts_linux_certification.py \
			tests/test_a1_tts_server.py

voice-tts-linux-certify:
	@test -n "$(VOICE_TTS_MODEL_DIR)" || { echo "Set VOICE_TTS_MODEL_DIR to the exact model directory" >&2; exit 2; }
	@test -n "$(VOICE_TTS_RUNTIME_RECEIPT)" || { echo "Set VOICE_TTS_RUNTIME_RECEIPT to a new private receipt path" >&2; exit 2; }
	PYTHONPATH=services/a1_voice_tts $(PYTHON) scripts/run_voice_tts_linux_certification.py certify \
		--model-dir "$(VOICE_TTS_MODEL_DIR)" --output "$(VOICE_TTS_RUNTIME_RECEIPT)"

voice-receptionist-validate:
	PYTHONPATH=services/a1_voice_receptionist $(PYTHON) scripts/validate_voice_receptionist_selection.py

voice-receptionist-test:
	PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=.:services/a1_voice_receptionist \
		$(PYTHON) -m pytest -q tests/test_voice_receptionist.py

voice-receptionist-linux-validate:
	PYTHONPATH=services/a1_voice_receptionist $(PYTHON) scripts/validate_voice_receptionist_selection.py
	PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=.:services/a1_voice_receptionist \
		$(PYTHON) -m pytest -q tests/test_voice_receptionist.py tests/test_voice_receptionist_linux.py

voice-receptionist-linux-certify:
	@test -n "$(VOICE_RECEPTIONIST_LINUX_EVIDENCE)" || { echo "Set VOICE_RECEPTIONIST_LINUX_EVIDENCE to a new file in an owner-only directory" >&2; exit 2; }
	PYTHONPATH=services/a1_voice_receptionist $(PYTHON) scripts/run_voice_receptionist_linux_certification.py \
		--output "$(VOICE_RECEPTIONIST_LINUX_EVIDENCE)"

copilot-source-validate:
	$(PYTHON) scripts/legal_source_intake_policy.py --self-check
	$(PYTHON) scripts/validate_legal_source_acquisition.py
	PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=. \
		$(PYTHON) -m pytest -q tests/test_legal_source_intake_policy.py \
		tests/test_acquire_legal_source.py tests/test_acquire_legal_source_metadata.py \
		tests/test_capture_legal_source_rights.py \
		tests/test_extract_arlis_act.py tests/test_legal_corpus_snapshot.py \
		tests/test_validate_legal_source_acquisition.py

copilot-domain-contract-validate:
	PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=. \
		$(PYTHON) -m pytest -q tests/test_extract_arlis_profiled_act.py \
		tests/test_build_legal_rag_domain_corpus.py \
		tests/test_evaluate_ate2_domain_benchmark.py \
		tests/test_validate_ate2_semantic_retrieval.py

copilot-semantic-validate:
	$(PYTHON) scripts/validate_ate2_semantic_retrieval.py
	PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=.:services/a1_copilot_gateway \
		$(PYTHON) -m pytest -q tests/test_ate2_semantic_retrieval.py \
		tests/test_validate_ate2_semantic_retrieval.py

copilot-semantic-linux-validate: copilot-semantic-validate
	$(PYTHON) scripts/build_ate2_linux_certification_lock.py --check
	PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=.:services/a1_copilot_gateway \
		$(PYTHON) -m pytest -q tests/test_ate2_semantic_retrieval.py tests/test_ate2_linux_certification.py \
		tests/test_validate_ate2_linux_evidence.py tests/test_validate_ate2_semantic_retrieval.py

copilot-semantic-linux-certify:
	@test -n "$(ATE2_MODEL_DIR)" || { echo "Set ATE2_MODEL_DIR to the exact materialized snapshot" >&2; exit 2; }
	@test -n "$(ATE2_LINUX_EVIDENCE)" || { echo "Set ATE2_LINUX_EVIDENCE to a new file in an owner-only directory" >&2; exit 2; }
	@test -n "$(ATE2_LINUX_PLATFORM)" || { echo "Set ATE2_LINUX_PLATFORM to linux/amd64 or linux/arm64" >&2; exit 2; }
	PYTHONPATH=. $(PYTHON) scripts/run_ate2_linux_certification.py \
		--model-dir "$(ATE2_MODEL_DIR)" --platform "$(ATE2_LINUX_PLATFORM)" --evidence "$(ATE2_LINUX_EVIDENCE)"

copilot-semantic-linux-evidence-validate:
	@test -n "$(ATE2_LINUX_EVIDENCE)" || { echo "Set ATE2_LINUX_EVIDENCE to an exact owner-controlled receipt" >&2; exit 2; }
	@test -n "$(ATE2_LINUX_PLATFORM)" || { echo "Set ATE2_LINUX_PLATFORM to linux/amd64 or linux/arm64" >&2; exit 2; }
	PYTHONPATH=. $(PYTHON) scripts/validate_ate2_linux_evidence.py "$(ATE2_LINUX_EVIDENCE)" \
		--require-native-platform "$(ATE2_LINUX_PLATFORM)"

copilot-activation-test:
	PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=.:services/a1_copilot_gateway \
		$(PYTHON) -m pytest -q tests/test_copilot_activation.py

copilot-test: copilot-source-validate copilot-domain-contract-validate copilot-semantic-linux-validate copilot-activation-test
	PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=.:services/a1_copilot_gateway \
		$(PYTHON) -m pytest -q tests/test_legal_rag_engine.py tests/test_ate2_semantic_retrieval.py tests/test_ate2_linux_certification.py tests/test_validate_ate2_linux_evidence.py tests/test_copilot_gateway.py

copilot-linux-lock:
	PYTHONPATH=.:services/a1_copilot_gateway $(PYTHON) scripts/build_copilot_linux_certification_lock.py --check

copilot-linux-validate: copilot-linux-lock
	PYTHONPATH=.:services/a1_copilot_gateway $(PYTHON) scripts/validate_copilot_linux.py
	PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=.:services/a1_copilot_gateway \
		$(PYTHON) -m pytest -q tests/test_legal_rag_engine.py tests/test_ate2_semantic_retrieval.py tests/test_ate2_linux_certification.py tests/test_validate_ate2_linux_evidence.py tests/test_copilot_gateway.py tests/test_copilot_activation.py tests/test_copilot_linux_certification.py

copilot-linux-certify:
	@test -n "$(COPILOT_LINUX_EVIDENCE)" || { echo "Set COPILOT_LINUX_EVIDENCE to a new file in an owner-only directory" >&2; exit 2; }
	PYTHONPATH=services/a1_copilot_gateway $(PYTHON) scripts/run_copilot_linux_certification.py \
		--output "$(COPILOT_LINUX_EVIDENCE)"

telegram-activation-test:
	PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=.:services/a1_agent:services/a1_telegram_bridge \
		$(PYTHON) -m pytest -q tests/test_telegram_activation.py

telegram-bridge-validate:
	PYTHONPATH=.:services/a1_agent:services/a1_telegram_bridge $(PYTHON) scripts/validate_telegram_bridge.py
	PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=.:services/a1_agent:services/a1_telegram_bridge \
		$(PYTHON) -m pytest -q tests/test_telegram_activation.py tests/test_telegram_bridge.py tests/test_telegram_bridge_validator.py

whatsapp-linux-validate:
	PYTHONPATH=.:services/a1_agent:services/a1_whatsapp_bridge $(PYTHON) scripts/validate_whatsapp_linux.py
	PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=.:services/a1_agent:services/a1_whatsapp_bridge \
		$(PYTHON) -m pytest -q tests/test_whatsapp_activation.py tests/test_whatsapp_bridge.py tests/test_whatsapp_linux_certification.py

whatsapp-linux-certify:
	@test -n "$(WHATSAPP_LINUX_EVIDENCE)" || { echo "Set WHATSAPP_LINUX_EVIDENCE to a new file in an owner-only directory" >&2; exit 2; }
	PYTHONPATH=services/a1_agent:services/a1_whatsapp_bridge $(PYTHON) scripts/run_whatsapp_linux_certification.py \
		--output "$(WHATSAPP_LINUX_EVIDENCE)"

whatsapp-component-inspect:
	$(PYTHON) scripts/component_release.py inspect

whatsapp-component-test:
	PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=.:services/a1_agent:services/a1_whatsapp_bridge \
		$(PYTHON) -m pytest -q tests/test_component_release.py tests/test_component_install.py tests/test_whatsapp_activation.py

whatsapp-component-candidate:
	@test -n "$(WHATSAPP_COMPONENT_BUNDLE)" || { echo "Set WHATSAPP_COMPONENT_BUNDLE to a new ZIP path outside the repository" >&2; exit 2; }
	$(PYTHON) scripts/component_release.py build --candidate --output "$(WHATSAPP_COMPONENT_BUNDLE)"

whatsapp-component-release:
	@test -n "$(WHATSAPP_COMPONENT_BUNDLE)" || { echo "Set WHATSAPP_COMPONENT_BUNDLE to a new ZIP path outside the repository" >&2; exit 2; }
	$(PYTHON) scripts/component_release.py build --output "$(WHATSAPP_COMPONENT_BUNDLE)"

whatsapp-component-validate:
	@test -n "$(WHATSAPP_COMPONENT_BUNDLE)" || { echo "Set WHATSAPP_COMPONENT_BUNDLE to the component ZIP" >&2; exit 2; }
	$(PYTHON) scripts/component_release.py validate "$(WHATSAPP_COMPONENT_BUNDLE)"

whatsapp-component-release-validate:
	@test -n "$(WHATSAPP_COMPONENT_BUNDLE)" || { echo "Set WHATSAPP_COMPONENT_BUNDLE to the component ZIP" >&2; exit 2; }
	$(PYTHON) scripts/component_release.py validate --require-signed-release "$(WHATSAPP_COMPONENT_BUNDLE)"

whatsapp-component-restore:
	@test -n "$(WHATSAPP_COMPONENT_BUNDLE)" || { echo "Set WHATSAPP_COMPONENT_BUNDLE to the component ZIP" >&2; exit 2; }
	@test -n "$(WHATSAPP_COMPONENT_RESTORE)" || { echo "Set WHATSAPP_COMPONENT_RESTORE to a new destination directory" >&2; exit 2; }
	$(PYTHON) scripts/component_release.py restore "$(WHATSAPP_COMPONENT_BUNDLE)" --destination "$(WHATSAPP_COMPONENT_RESTORE)"

whatsapp-component-install-test:
	PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=.:services/a1_agent:services/a1_whatsapp_bridge \
		$(PYTHON) -m pytest -q tests/test_component_install.py

whatsapp-component-initialize:
	@test -n "$(WHATSAPP_COMPONENT_INSTALL_ROOT)" || { echo "Set WHATSAPP_COMPONENT_INSTALL_ROOT to the owner-controlled component root" >&2; exit 2; }
	$(PYTHON) scripts/component_install.py --install-root "$(WHATSAPP_COMPONENT_INSTALL_ROOT)" initialize

whatsapp-component-status:
	@test -n "$(WHATSAPP_COMPONENT_INSTALL_ROOT)" || { echo "Set WHATSAPP_COMPONENT_INSTALL_ROOT to the component root" >&2; exit 2; }
	$(PYTHON) scripts/component_install.py --install-root "$(WHATSAPP_COMPONENT_INSTALL_ROOT)" status

whatsapp-component-install:
	@test -n "$(WHATSAPP_COMPONENT_INSTALL_ROOT)" || { echo "Set WHATSAPP_COMPONENT_INSTALL_ROOT to the component root" >&2; exit 2; }
	@test -n "$(WHATSAPP_COMPONENT_BUNDLE)" || { echo "Set WHATSAPP_COMPONENT_BUNDLE to the signed component ZIP" >&2; exit 2; }
	$(PYTHON) scripts/component_install.py --install-root "$(WHATSAPP_COMPONENT_INSTALL_ROOT)" install \
		"$(WHATSAPP_COMPONENT_BUNDLE)" --acknowledge-provider-disabled

whatsapp-component-install-candidate:
	@test -n "$(WHATSAPP_COMPONENT_INSTALL_ROOT)" || { echo "Set WHATSAPP_COMPONENT_INSTALL_ROOT to a non-production component root" >&2; exit 2; }
	@test -n "$(WHATSAPP_COMPONENT_BUNDLE)" || { echo "Set WHATSAPP_COMPONENT_BUNDLE to the unsigned candidate ZIP" >&2; exit 2; }
	$(PYTHON) scripts/component_install.py --install-root "$(WHATSAPP_COMPONENT_INSTALL_ROOT)" install \
		"$(WHATSAPP_COMPONENT_BUNDLE)" --allow-unsigned-candidate --acknowledge-provider-disabled

whatsapp-component-rollback:
	@test -n "$(WHATSAPP_COMPONENT_INSTALL_ROOT)" || { echo "Set WHATSAPP_COMPONENT_INSTALL_ROOT to the component root" >&2; exit 2; }
	$(PYTHON) scripts/component_install.py --install-root "$(WHATSAPP_COMPONENT_INSTALL_ROOT)" rollback \
		$(if $(WHATSAPP_COMPONENT_RELEASE_ID),--to "$(WHATSAPP_COMPONENT_RELEASE_ID)") --acknowledge-provider-disabled

whatsapp-component-rollback-candidate:
	@test -n "$(WHATSAPP_COMPONENT_INSTALL_ROOT)" || { echo "Set WHATSAPP_COMPONENT_INSTALL_ROOT to a non-production component root" >&2; exit 2; }
	$(PYTHON) scripts/component_install.py --install-root "$(WHATSAPP_COMPONENT_INSTALL_ROOT)" rollback \
		$(if $(WHATSAPP_COMPONENT_RELEASE_ID),--to "$(WHATSAPP_COMPONENT_RELEASE_ID)") \
		--allow-unsigned-candidate --acknowledge-provider-disabled
