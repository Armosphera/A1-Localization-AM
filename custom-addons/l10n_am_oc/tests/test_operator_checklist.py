# Part of l10n_am_oc. See LICENSE for copyright/license details.
#
# Operator checklist tests.
#
# The checklist module also exposes read-only rollups such as the owner
# decision board. Keep tests focused on invariants that must remain true even
# while production evidence is still intentionally separate from review-ready
# recommended answers.

import json

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_oc")
class TestOperatorChecklist(TransactionCase):
    """Smoke tests for the operator checklist."""

    def test_create_and_lifecycle(self):
        item = self.env["l10n_am_oc.item"].create({
            "name": "Get CPA signoff on Armenian chart",
            "category": "chart",
            "target_module": "l10n_am",
            "priority": "2",
        })
        self.assertEqual(item.state, "open")
        self.assertEqual(item.owner, self.env.user)

        item.action_start()
        self.assertEqual(item.state, "in_progress")

        item.action_block()
        self.assertEqual(item.state, "blocked")

        item.action_start()
        self.assertEqual(item.state, "in_progress")

        item.action_done()
        self.assertEqual(item.state, "done")
        self.assertTrue(item.closed_at)

        item.action_reopen()
        self.assertEqual(item.state, "open")
        self.assertFalse(item.closed_at)

    def test_state_machine_blocks_invalid_transitions(self):
        item = self.env["l10n_am_oc.item"].create({
            "name": "Get SRC e-invoice spec validation",
            "category": "e_invoice",
            "target_module": "l10n_am_einvoice",
        })
        # Already 'done' — action_start and action_block should not
        # transition back to in_progress / blocked from done.
        item.action_done()
        self.assertEqual(item.state, "done")
        item.action_start()
        self.assertEqual(item.state, "done")
        item.action_block()
        self.assertEqual(item.state, "done")

    def test_default_owner_is_current_user(self):
        item = self.env["l10n_am_oc.item"].create({
            "name": "Test default owner",
        })
        self.assertEqual(item.owner, self.env.user)

    def test_search_by_state(self):
        open_item = self.env["l10n_am_oc.item"].create({
            "name": "Open item",
        })
        done_item = self.env["l10n_am_oc.item"].create({
            "name": "Done item",
        })
        done_item.action_done()

        # Open filter
        open_items = self.env["l10n_am_oc.item"].search([
            ("name", "=", "Open item"),
        ])
        self.assertEqual(open_items.state, "open")

        # Done filter
        done_items = self.env["l10n_am_oc.item"].search([
            ("name", "=", "Done item"),
        ])
        self.assertEqual(done_items.state, "done")

    def test_decision_board_exposes_hayhashvapah_mcp_gate(self):
        board = self.env["l10n_am_oc.decision.board"].search([])
        self.assertEqual(len(board), 7)
        self.assertEqual(sum(board.mapped("answer_key_count")), 73)
        self.assertEqual(len(board.filtered("evidence_ready")), 7)
        self.assertEqual(len(board.filtered("recommended_answer_ready")), 7)

        decision = board.filtered(
            lambda row: row.decision_key == "hayhashvapah_mcp_connector_contract"
        )
        self.assertEqual(len(decision), 1)
        self.assertEqual(decision.sequence, 55)
        self.assertEqual(decision.answer_key_count, 13)
        self.assertEqual(decision.blocked_gate_count, 5)
        self.assertEqual(decision.status, "ready_for_review")
        self.assertTrue(decision.evidence_ready)
        self.assertFalse(decision.production_evidence_ready)
        self.assertTrue(decision.recommended_answer_ready)
        self.assertEqual(decision.recommended_answer_status, "ready_for_review")
        self.assertEqual(decision.recommended_answer_source_kind, "operator_supplied")
        self.assertEqual(decision.recommended_answer_key_count, 13)
        self.assertEqual(decision.recommended_answered_key_count, 13)
        self.assertFalse(decision.recommended_answer_production_ready)
        self.assertIn(
            "odoo-armenia-hayhashvapah-mcp-recommended-answer-validation-latest.json",
            decision.recommended_answer_validation_path,
        )
        self.assertIn("exact_mcp_repo_url", decision.answer_key_text)
        self.assertIn("taxservice_sandbox_credentials", decision.answer_key_text)
        self.assertIn("disabled/dry-run profiles:", decision.evidence_summary)
        self.assertIn("fiscal source repo rows: 1", decision.evidence_summary)
        self.assertIn("exact repo rows: 0", decision.evidence_summary)
        self.assertIn("tool contracts: 6", decision.evidence_summary)
        self.assertIn("disabled/schema-backed/unsafe: 6/6/0", decision.evidence_summary)
        self.assertIn("answer preview models: 1", decision.evidence_summary)
        self.assertIn("answer previews:", decision.evidence_summary)
        self.assertIn("preview rejected/unsafe/stored-body:", decision.evidence_summary)
        self.assertIn("next: fill_hayhashvapah_mcp_answer_packet", decision.evidence_summary)
        self.assertFalse(decision.stores_answer_body)
        self.assertFalse(decision.creates_odoo_record)
        self.assertFalse(decision.external_service_call_allowed)
        self.assertFalse(decision.production_action_allowed)

    def test_recommended_answer_evidence_is_no_body_and_review_only(self):
        evidence = self.env["l10n_am_oc.recommended.answer.evidence"].search([])
        self.assertEqual(len(evidence), 7)
        self.assertEqual(sum(evidence.mapped("answer_key_count")), 73)
        self.assertEqual(sum(evidence.mapped("answered_key_count")), 73)
        self.assertTrue(all(row.review_ready for row in evidence))
        self.assertTrue(all(row.validation_status == "ready_for_review" for row in evidence))
        self.assertTrue(all(row.source_kind == "operator_supplied" for row in evidence))
        self.assertFalse(any(evidence.mapped("production_ready")))
        self.assertFalse(any(evidence.mapped("stores_answer_body")))
        self.assertFalse(any(evidence.mapped("creates_odoo_record")))
        self.assertFalse(any(evidence.mapped("clears_owner_gate")))
        self.assertFalse(any(evidence.mapped("accounting_mutation_allowed")))
        self.assertFalse(any(evidence.mapped("external_service_call_allowed")))
        self.assertFalse(any(evidence.mapped("production_action_allowed")))

    def test_goal_recommended_answers_are_read_only_review_evidence(self):
        answers = self.env["l10n_am_oc.goal.recommended.answer"].search([])
        self.assertEqual(len(answers), 12)
        self.assertEqual(sum(answers.mapped("evidence_gate_count")), 57)
        self.assertEqual(sum(answers.mapped("evidence_pass_count")), 57)
        self.assertEqual(sum(answers.mapped("evidence_missing_count")), 0)
        self.assertTrue(all(row.recommended_answer_filled for row in answers))
        self.assertTrue(all(row.safe_evidence_statuses for row in answers))
        self.assertFalse(any(answers.mapped("production_ready")))

        by_key = {answer.key: answer for answer in answers}
        self.assertEqual(
            by_key["ai_copilot_path"].answer_status,
            "development_answer_accepted_activation_blocked",
        )
        self.assertIn("ATE-2", by_key["ai_copilot_path"].recommended_answer)
        self.assertIn("arlis.am", by_key["rag_source_policy"].recommended_answer)
        self.assertIn("taxservice.am", by_key["hayhashvapah_taxservice_connector"].question)
        self.assertEqual(
            by_key["armosphera_first_dataset"].residual_gate,
            "external_finance_reporting_readiness_gate",
        )
        self.assertEqual(
            by_key["production_go_no_go"].answer_status,
            "not_complete_production_blocked",
        )
        self.assertEqual(by_key["production_go_no_go"].production_blocker_count, 9)

        self.assertFalse(any(answers.mapped("stores_private_evidence")))
        self.assertFalse(any(answers.mapped("stores_private_receipt_values")))
        self.assertFalse(any(answers.mapped("stores_source_rows")))
        self.assertFalse(any(answers.mapped("stores_amounts")))
        self.assertFalse(any(answers.mapped("stores_credentials")))
        self.assertFalse(any(answers.mapped("stores_certificates")))
        self.assertFalse(any(answers.mapped("stores_private_keys")))
        self.assertFalse(any(answers.mapped("creates_odoo_record")))
        self.assertFalse(any(answers.mapped("clears_owner_gate")))
        self.assertFalse(any(answers.mapped("approves_chart")))
        self.assertFalse(any(answers.mapped("approves_tax_mapping")))
        self.assertFalse(any(answers.mapped("imports_files")))
        self.assertFalse(any(answers.mapped("posts_journals")))
        self.assertFalse(any(answers.mapped("files_tax_returns")))
        self.assertFalse(any(answers.mapped("signs_or_submits_einvoices")))
        self.assertFalse(any(answers.mapped("calls_taxservice")))
        self.assertFalse(any(answers.mapped("calls_external_services")))
        self.assertFalse(any(answers.mapped("crawls_sources")))
        self.assertFalse(any(answers.mapped("indexes_sources")))
        self.assertFalse(any(answers.mapped("calls_ai_models")))

    def test_github_product_research_backlog_is_review_only(self):
        rows = self.env["l10n_am_oc.github.product.research.backlog"].search([])
        self.assertEqual(len(rows), 13)
        self.assertEqual(len(rows.filtered(lambda row: row.priority == "high")), 9)
        self.assertEqual(len(rows.filtered(lambda row: row.priority == "medium")), 4)
        self.assertEqual(sum(rows.mapped("target_module_count")), 26)
        self.assertTrue(all(row.safe_evidence_statuses for row in rows))
        self.assertTrue(all(row.metadata_only for row in rows))
        self.assertTrue(all(row.review_only for row in rows))
        self.assertFalse(any(rows.mapped("production_ready")))

        expected_keys = {
            "chart_validator_parity",
            "hhvh_phone_region_identity_validators",
            "vat_return_reconciliation_parity",
            "einvoice_schema_and_line_consistency",
            "hayhashvapah_mcp_exact_contract_pin",
            "payroll_future_module_boundary",
            "ai_provider_policy_alignment",
            "external_finance_opening_balance_and_statement_cases",
            "connector_config_vault_safety_alignment",
            "erp_hy_product_surface_backlog",
            "frappe_app_separation_to_odoo_addons",
            "uae_and_ru_sibling_comparative_patterns",
            "cross_repo_sync_and_artifact_sweeps",
        }
        self.assertEqual(set(rows.mapped("key")), expected_keys)

        by_key = {row.key: row for row in rows}
        self.assertIn("A1-Validator", by_key["chart_validator_parity"].evidence_source_text)
        self.assertIn("taxservice.am", by_key["einvoice_schema_and_line_consistency"].recommendation)
        self.assertIn("Armosphera/A1-SMB-HH-HY-MAX", by_key["hayhashvapah_mcp_exact_contract_pin"].recommendation)
        self.assertEqual(
            by_key["hayhashvapah_mcp_exact_contract_pin"].goal_answer_key,
            "hayhashvapah_taxservice_connector",
        )
        self.assertTrue(by_key["hayhashvapah_mcp_exact_contract_pin"].blocked_by_contract_review)
        self.assertTrue(by_key["chart_validator_parity"].blocked_by_regulated_review)
        self.assertTrue(by_key["vat_return_reconciliation_parity"].blocked_by_regulated_review)
        self.assertTrue(by_key["payroll_future_module_boundary"].future_module_candidate)
        self.assertTrue(by_key["erp_hy_product_surface_backlog"].comparison_only)
        self.assertTrue(by_key["uae_and_ru_sibling_comparative_patterns"].comparison_only)
        self.assertEqual(
            by_key["frappe_app_separation_to_odoo_addons"].goal_answer_key,
            "separate_updateable_localization",
        )
        self.assertIn(
            "l10n_am_external_finance",
            by_key["external_finance_opening_balance_and_statement_cases"].target_module_text,
        )

        self.assertFalse(any(rows.mapped("stores_private_source")))
        self.assertFalse(any(rows.mapped("stores_private_evidence")))
        self.assertFalse(any(rows.mapped("stores_source_rows")))
        self.assertFalse(any(rows.mapped("stores_amounts")))
        self.assertFalse(any(rows.mapped("stores_credentials")))
        self.assertFalse(any(rows.mapped("stores_certificates")))
        self.assertFalse(any(rows.mapped("stores_private_keys")))
        self.assertFalse(any(rows.mapped("copies_external_code")))
        self.assertFalse(any(rows.mapped("imports_external_code")))
        self.assertFalse(any(rows.mapped("creates_runtime_records")))
        self.assertFalse(any(rows.mapped("mutates_odoo_records")))
        self.assertFalse(any(rows.mapped("clears_owner_gate")))
        self.assertFalse(any(rows.mapped("approves_chart")))
        self.assertFalse(any(rows.mapped("approves_tax_mapping")))
        self.assertFalse(any(rows.mapped("imports_files")))
        self.assertFalse(any(rows.mapped("posts_journals")))
        self.assertFalse(any(rows.mapped("files_tax_returns")))
        self.assertFalse(any(rows.mapped("signs_or_submits_einvoices")))
        self.assertFalse(any(rows.mapped("connects_to_mcp")))
        self.assertFalse(any(rows.mapped("connects_to_taxservice")))
        self.assertFalse(any(rows.mapped("calls_external_services")))
        self.assertFalse(any(rows.mapped("crawls_sources")))
        self.assertFalse(any(rows.mapped("indexes_sources")))
        self.assertFalse(any(rows.mapped("calls_ai_models")))

        action = by_key["hayhashvapah_mcp_exact_contract_pin"].action_open_goal_recommended_answer()
        self.assertEqual(action["res_model"], "l10n_am_oc.goal.recommended.answer")
        self.assertEqual(
            action["res_id"],
            self.env["l10n_am_oc.goal.recommended.answer"].search([
                ("key", "=", "hayhashvapah_taxservice_connector"),
            ], limit=1).id,
        )
        statement_action = (
            by_key["external_finance_opening_balance_and_statement_cases"].action_open_opening_statement_cases()
        )
        self.assertEqual(statement_action["res_model"], "l10n_am.external.opening.statement.case")
        statement_cases = self.env["l10n_am.external.opening.statement.case"].search(statement_action["domain"])
        self.assertEqual(len(statement_cases), 8)
        self.assertFalse(any(statement_cases.mapped("production_ready")))
        self.assertFalse(any(statement_cases.mapped("imports_files")))
        self.assertFalse(any(statement_cases.mapped("posts_journals")))

        adapter_action = (
            by_key["external_finance_opening_balance_and_statement_cases"].action_open_external_adapter_contracts()
        )
        self.assertEqual(adapter_action["res_model"], "l10n_am.external.adapter.contract")
        adapter_contracts = self.env["l10n_am.external.adapter.contract"].search(adapter_action["domain"])
        self.assertGreaterEqual(len(adapter_contracts), 4)
        self.assertFalse(any(adapter_contracts.mapped("network_fetch_attempted")))
        self.assertFalse(any(adapter_contracts.mapped("stores_credentials")))
        self.assertFalse(any(adapter_contracts.mapped("posts_journals")))

        identity_action = by_key["hhvh_phone_region_identity_validators"].action_open_identity_validation_rules()
        self.assertEqual(identity_action["res_model"], "l10n_am.identity.validation.rule")
        identity_rules = self.env["l10n_am.identity.validation.rule"].search(identity_action["domain"])
        self.assertEqual(len(identity_rules), 5)
        self.assertTrue(all(identity_rules.mapped("metadata_only")))
        self.assertTrue(all(identity_rules.mapped("review_only")))
        self.assertFalse(any(identity_rules.mapped("production_ready")))

        contract_action = by_key["hayhashvapah_mcp_exact_contract_pin"].action_open_hayhashvapah_contract_evidence()
        self.assertEqual(contract_action["res_model"], "l10n_am.einvoice.mcp.profile")
        mcp_profiles = self.env["l10n_am.einvoice.mcp.profile"].search(contract_action["domain"])
        self.assertGreaterEqual(len(mcp_profiles), 1)
        self.assertFalse(any(mcp_profiles.filtered(lambda profile: profile.mode not in ("disabled", "dry_run"))))

    def test_recommended_answer_review_queue_routes_answers_without_clearing_gates(self):
        queue = self.env["l10n_am_oc.recommended.answer.review.queue"].search([])
        self.assertEqual(len(queue), 12)
        self.assertEqual(sum(queue.mapped("evidence_gate_count")), 57)
        self.assertEqual(sum(queue.mapped("evidence_pass_count")), 57)
        self.assertEqual(sum(queue.mapped("evidence_missing_count")), 0)
        self.assertTrue(all(row.recommended_answer_filled for row in queue))
        self.assertTrue(all(row.safe_evidence_statuses for row in queue))
        self.assertTrue(all(row.recommended_review_ready for row in queue))
        self.assertFalse(any(queue.mapped("production_ready")))
        self.assertFalse(any(queue.mapped("can_clear_gate_from_queue")))

        by_key = {row.key: row for row in queue}
        self.assertEqual(
            by_key["armenian_numbered_chart"].review_status,
            "waiting_regulated_approval",
        )
        self.assertTrue(by_key["armenian_numbered_chart"].requires_regulated_approval)
        self.assertEqual(
            by_key["armenian_numbered_chart"].private_receipt_status_id.bundle_id,
            "accountant_chart_approval_bundle",
        )
        self.assertFalse(by_key["armenian_numbered_chart"].receipt_ready)

        self.assertEqual(
            by_key["hayhashvapah_taxservice_connector"].review_status,
            "waiting_contract_security_review",
        )
        self.assertTrue(by_key["hayhashvapah_taxservice_connector"].requires_contract_review)
        self.assertEqual(
            by_key["hayhashvapah_taxservice_connector"].decision_key,
            "hayhashvapah_mcp_connector_contract",
        )
        self.assertEqual(
            by_key["hayhashvapah_taxservice_connector"].private_receipt_status_id.bundle_id,
            "cpa_src_tax_and_e_invoice_approval_bundle",
        )
        self.assertIn("HayHashvapah", by_key["hayhashvapah_taxservice_connector"].next_action)

        self.assertEqual(
            by_key["armosphera_first_dataset"].review_status,
            "waiting_private_tb_gl_evidence",
        )
        self.assertTrue(by_key["armosphera_first_dataset"].requires_private_tb_gl_evidence)
        self.assertEqual(
            by_key["armosphera_first_dataset"].private_receipt_status_id.bundle_id,
            "armosphera_current_tb_gl_bundle",
        )
        self.assertEqual(
            by_key["armosphera_first_dataset"].remaining_blocker_id.gate_name,
            "external_finance_reporting_readiness_gate",
        )
        self.assertEqual(
            by_key["armosphera_first_dataset"].required_private_evidence_count,
            8,
        )
        self.assertEqual(
            by_key["armosphera_first_dataset"].missing_public_receipt_field_value_count,
            22,
        )
        self.assertTrue(by_key["armosphera_first_dataset"].selected_current_dataset_bridge_ready)
        self.assertFalse(by_key["armosphera_first_dataset"].unsafe_selected_current_dataset_bridge)
        self.assertEqual(
            by_key["armosphera_first_dataset"].selected_source_profile_id.name,
            "Armosphera LLC TB/GL export (source software pending)",
        )
        self.assertEqual(
            by_key["armosphera_first_dataset"].selected_private_export_receipt_id.dataset_owner,
            "Armosphera LLC",
        )
        self.assertEqual(
            by_key["armosphera_first_dataset"].selected_canonical_export_request_id.dataset_owner,
            "Armosphera LLC",
        )
        self.assertEqual(
            by_key["armosphera_first_dataset"].current_dataset_receipt_status,
            "waiting_for_private_exports",
        )
        self.assertEqual(
            by_key["armosphera_first_dataset"].current_dataset_next_action_code,
            "export_canonical_pair",
        )
        self.assertEqual(by_key["armosphera_first_dataset"].current_dataset_required_file_count, 2)
        self.assertEqual(by_key["armosphera_first_dataset"].current_dataset_supplied_file_count, 0)
        self.assertEqual(by_key["armosphera_first_dataset"].current_dataset_missing_file_count, 2)
        self.assertEqual(by_key["armosphera_first_dataset"].current_dataset_request_line_count, 2)
        self.assertEqual(by_key["armosphera_first_dataset"].current_dataset_trial_balance_line_count, 1)
        self.assertEqual(by_key["armosphera_first_dataset"].current_dataset_general_ledger_line_count, 1)
        self.assertEqual(by_key["armosphera_first_dataset"].current_dataset_pending_file_line_count, 2)
        self.assertEqual(by_key["armosphera_first_dataset"].current_dataset_unsafe_line_count, 0)
        self.assertEqual(
            by_key["armosphera_first_dataset"].current_dataset_private_evidence_location,
            "private/armosphera-llc-tb-gl/",
        )
        self.assertFalse(by_key["armosphera_first_dataset"].current_dataset_ready_for_guarded_import_review)
        self.assertFalse(by_key["armosphera_first_dataset"].current_dataset_can_clear_freshness_gate)
        self.assertFalse(by_key["armosphera_first_dataset"].current_dataset_can_post_journals)
        self.assertIn(
            "Stores no",
            by_key["armosphera_first_dataset"].current_dataset_safety_message,
        )
        self.assertIn(
            "post journals",
            by_key["armosphera_first_dataset"].current_dataset_safety_message,
        )
        self.assertFalse(by_key["external_finance_substitute_accounting"].selected_source_profile_id)

        self.assertEqual(
            by_key["production_go_no_go"].review_status,
            "not_complete_production_blocked",
        )
        self.assertEqual(by_key["production_go_no_go"].production_blocker_count, 9)
        self.assertIn("nine", by_key["production_go_no_go"].next_action)

        self.assertFalse(any(queue.mapped("stores_answer_body")))
        self.assertFalse(any(queue.mapped("stores_private_evidence")))
        self.assertFalse(any(queue.mapped("stores_private_receipt_values")))
        self.assertFalse(any(queue.mapped("stores_source_rows")))
        self.assertFalse(any(queue.mapped("stores_amounts")))
        self.assertFalse(any(queue.mapped("stores_credentials")))
        self.assertFalse(any(queue.mapped("stores_certificates")))
        self.assertFalse(any(queue.mapped("stores_private_keys")))
        self.assertFalse(any(queue.mapped("creates_odoo_record")))
        self.assertFalse(any(queue.mapped("clears_owner_gate")))
        self.assertFalse(any(queue.mapped("approves_chart")))
        self.assertFalse(any(queue.mapped("approves_tax_mapping")))
        self.assertFalse(any(queue.mapped("imports_files")))
        self.assertFalse(any(queue.mapped("publishes_reports")))
        self.assertFalse(any(queue.mapped("posts_journals")))
        self.assertFalse(any(queue.mapped("files_tax_returns")))
        self.assertFalse(any(queue.mapped("signs_or_submits_einvoices")))
        self.assertFalse(any(queue.mapped("calls_taxservice")))
        self.assertFalse(any(queue.mapped("calls_external_services")))
        self.assertFalse(any(queue.mapped("crawls_sources")))
        self.assertFalse(any(queue.mapped("indexes_sources")))
        self.assertFalse(any(queue.mapped("calls_ai_models")))
        self.assertFalse(any(queue.mapped("unsafe_selected_current_dataset_bridge")))
        self.assertFalse(any(queue.mapped("current_dataset_can_clear_freshness_gate")))
        self.assertFalse(any(queue.mapped("current_dataset_can_post_journals")))

        source_action = by_key["armosphera_first_dataset"].action_open_selected_source_profile()
        self.assertEqual(source_action["res_model"], "l10n_am.external.source.profile")
        self.assertEqual(
            source_action["res_id"],
            by_key["armosphera_first_dataset"].selected_source_profile_id.id,
        )
        request_action = by_key["armosphera_first_dataset"].action_open_selected_canonical_export_request()
        self.assertEqual(request_action["res_model"], "l10n_am.external.canonical.export.request")
        self.assertEqual(
            request_action["res_id"],
            by_key["armosphera_first_dataset"].selected_canonical_export_request_id.id,
        )
        receipt_action = by_key["armosphera_first_dataset"].action_open_selected_private_export_receipt()
        self.assertEqual(receipt_action["res_model"], "l10n_am.external.private.export.receipt")
        self.assertEqual(
            receipt_action["res_id"],
            by_key["armosphera_first_dataset"].selected_private_export_receipt_id.id,
        )
        chart_runbook_action = by_key["armenian_numbered_chart"].action_open_private_review_runbook()
        self.assertEqual(chart_runbook_action["res_model"], "l10n_am_oc.private.review.runbook")
        self.assertEqual(
            chart_runbook_action["domain"],
            [("bundle_id", "=", "accountant_chart_approval_bundle")],
        )
        chart_evidence_action = by_key["armenian_numbered_chart"].action_open_evidence_placement()
        self.assertEqual(chart_evidence_action["res_model"], "l10n_am_oc.private.evidence.placement")
        self.assertEqual(
            chart_evidence_action["domain"],
            [("bundle_id", "=", "accountant_chart_approval_bundle")],
        )
        chart_cutover_action = by_key["armenian_numbered_chart"].action_open_cutover_phase()
        self.assertEqual(chart_cutover_action["res_model"], "l10n_am_oc.production.cutover.rehearsal.queue")
        self.assertEqual(
            chart_cutover_action["domain"],
            [("bundle_id", "=", "accountant_chart_approval_bundle")],
        )
        external_runbook_action = by_key["armosphera_first_dataset"].action_open_private_review_runbook()
        self.assertEqual(
            external_runbook_action["domain"],
            [("bundle_id", "=", "armosphera_current_tb_gl_bundle")],
        )
        external_evidence_action = by_key["armosphera_first_dataset"].action_open_evidence_placement()
        self.assertEqual(
            external_evidence_action["domain"],
            [("bundle_id", "=", "armosphera_current_tb_gl_bundle")],
        )
        external_cutover_action = by_key["armosphera_first_dataset"].action_open_cutover_phase()
        self.assertEqual(
            external_cutover_action["domain"],
            [("bundle_id", "=", "armosphera_current_tb_gl_bundle")],
        )
        go_no_go_cutover_action = by_key["production_go_no_go"].action_open_cutover_phase()
        self.assertEqual(
            go_no_go_cutover_action["domain"],
            [("phase_key", "=", "final_completion_audit")],
        )

    def test_objective_completion_gap_is_read_only_requirement_matrix(self):
        rows = self.env["l10n_am_oc.objective.completion.gap"].search([])
        self.assertEqual(len(rows), 11)
        self.assertEqual(sum(rows.mapped("proof_gate_count")), 76)
        self.assertEqual(sum(rows.mapped("proof_gate_pass_count")), 76)
        self.assertEqual(sum(rows.mapped("production_blocker_gate_count")), 18)
        self.assertEqual(sum(rows.mapped("active_production_blocker_count")), 18)
        self.assertTrue(all(row.safe_evidence_statuses for row in rows))
        self.assertTrue(all(row.development_complete for row in rows))
        self.assertFalse(any(rows.mapped("production_ready")))

        complete_rows = rows.filtered(lambda row: row.completion_status == "complete_for_development")
        blocked_rows = rows.filtered(lambda row: row.completion_status == "development_ready_production_blocked")
        incomplete_rows = rows.filtered(lambda row: row.completion_status == "incomplete")
        self.assertEqual(len(complete_rows), 7)
        self.assertEqual(len(blocked_rows), 4)
        self.assertEqual(len(incomplete_rows), 0)
        self.assertFalse(any(complete_rows.mapped("production_blocked")))
        self.assertTrue(all(row.production_blocked for row in blocked_rows))

        by_key = {row.key: row for row in rows}
        self.assertEqual(
            by_key["armenian_numbered_chart_replacement"].active_production_blocker_count,
            1,
        )
        self.assertIn(
            "chart_accountant_approval_gate=blocked",
            by_key["armenian_numbered_chart_replacement"].production_blocker_gate_text,
        )
        self.assertEqual(
            by_key["external_tb_gl_source_of_record"].active_production_blocker_count,
            7,
        )
        self.assertIn(
            "external_finance_reporting_readiness_gate=blocked",
            by_key["external_tb_gl_source_of_record"].production_blocker_gate_text,
        )
        self.assertEqual(
            by_key["completion_handoff_and_blocker_evidence"].active_production_blocker_count,
            9,
        )
        self.assertIn(
            "objective completion remains blocked",
            by_key["completion_handoff_and_blocker_evidence"].completion_standard,
        )

        chart_goal_action = by_key["armenian_numbered_chart_replacement"].action_open_goal_answers()
        self.assertEqual(chart_goal_action["res_model"], "l10n_am_oc.goal.recommended.answer")
        self.assertEqual(chart_goal_action["domain"], [("key", "in", ["armenian_numbered_chart"])])
        chart_answers = self.env["l10n_am_oc.goal.recommended.answer"].search(chart_goal_action["domain"])
        self.assertEqual(len(chart_answers), 1)
        self.assertFalse(any(chart_answers.mapped("production_ready")))

        chart_blocker_action = by_key["armenian_numbered_chart_replacement"].action_open_remaining_blockers()
        self.assertEqual(chart_blocker_action["res_model"], "l10n_am_oc.remaining.blocker.resolution")
        chart_blockers = self.env["l10n_am_oc.remaining.blocker.resolution"].search(chart_blocker_action["domain"])
        self.assertEqual(len(chart_blockers), 1)
        self.assertEqual(chart_blockers.category, "accountant_chart_approval")
        self.assertFalse(any(chart_blockers.mapped("can_clear_without_private_or_regulated_approval")))

        external_blocker_action = by_key["external_tb_gl_source_of_record"].action_open_remaining_blockers()
        external_blockers = self.env["l10n_am_oc.remaining.blocker.resolution"].search(
            external_blocker_action["domain"]
        )
        self.assertEqual(len(external_blockers), 7)
        self.assertTrue(all(blocker.category == "private_external_tb_gl_data" for blocker in external_blockers))
        self.assertFalse(any(external_blockers.mapped("production_ready")))

        external_runbook_action = by_key["external_tb_gl_source_of_record"].action_open_private_review_runbook()
        self.assertEqual(external_runbook_action["res_model"], "l10n_am_oc.private.review.runbook")
        self.assertEqual(
            external_runbook_action["domain"],
            [("bundle_id", "in", ["armosphera_current_tb_gl_bundle"])],
        )
        external_runbooks = self.env["l10n_am_oc.private.review.runbook"].search(
            external_runbook_action["domain"]
        )
        self.assertEqual(len(external_runbooks), 1)
        self.assertFalse(any(external_runbooks.mapped("clears_owner_gates")))
        self.assertFalse(any(external_runbooks.mapped("imports_files")))

        completion_placement_action = by_key[
            "completion_handoff_and_blocker_evidence"
        ].action_open_private_evidence_placement()
        completion_placements = self.env["l10n_am_oc.private.evidence.placement"].search(
            completion_placement_action["domain"]
        )
        self.assertEqual(len(completion_placements), 15)
        self.assertFalse(any(completion_placements.mapped("clears_owner_gates")))
        self.assertFalse(any(completion_placements.mapped("stores_private_evidence")))

        completion_cutover_action = by_key["completion_handoff_and_blocker_evidence"].action_open_cutover_phase()
        self.assertEqual(completion_cutover_action["res_model"], "l10n_am_oc.production.cutover.rehearsal.queue")
        self.assertEqual(completion_cutover_action["domain"], [("phase_key", "=", "final_completion_audit")])
        completion_cutover = self.env["l10n_am_oc.production.cutover.rehearsal.queue"].search(
            completion_cutover_action["domain"]
        )
        self.assertEqual(len(completion_cutover), 1)
        self.assertFalse(any(completion_cutover.mapped("can_clear_gates")))

        product_research_action = by_key[
            "reference_localization_and_product_research"
        ].action_open_github_product_research()
        self.assertEqual(product_research_action["res_model"], "l10n_am_oc.github.product.research.backlog")
        self.assertEqual(len(product_research_action["domain"][0][2]), 4)
        product_rows = self.env["l10n_am_oc.github.product.research.backlog"].search(
            product_research_action["domain"]
        )
        self.assertEqual(len(product_rows), 4)
        self.assertFalse(any(product_rows.mapped("production_ready")))

        self.assertFalse(any(rows.mapped("stores_private_evidence")))
        self.assertFalse(any(rows.mapped("stores_private_receipt_values")))
        self.assertFalse(any(rows.mapped("stores_source_rows")))
        self.assertFalse(any(rows.mapped("stores_amounts")))
        self.assertFalse(any(rows.mapped("stores_credentials")))
        self.assertFalse(any(rows.mapped("stores_certificates")))
        self.assertFalse(any(rows.mapped("stores_private_keys")))
        self.assertFalse(any(rows.mapped("creates_odoo_record")))
        self.assertFalse(any(rows.mapped("clears_owner_gate")))
        self.assertFalse(any(rows.mapped("approves_chart")))
        self.assertFalse(any(rows.mapped("approves_tax_mapping")))
        self.assertFalse(any(rows.mapped("imports_files")))
        self.assertFalse(any(rows.mapped("publishes_reports")))
        self.assertFalse(any(rows.mapped("posts_journals")))
        self.assertFalse(any(rows.mapped("files_tax_returns")))
        self.assertFalse(any(rows.mapped("signs_or_submits_einvoices")))
        self.assertFalse(any(rows.mapped("calls_taxservice")))
        self.assertFalse(any(rows.mapped("calls_external_services")))
        self.assertFalse(any(rows.mapped("crawls_sources")))
        self.assertFalse(any(rows.mapped("indexes_sources")))
        self.assertFalse(any(rows.mapped("calls_ai_models")))

    def test_remaining_blocker_resolution_is_read_only_operator_handoff(self):
        rows = self.env["l10n_am_oc.remaining.blocker.resolution"].search([])
        self.assertEqual(len(rows), 9)
        self.assertEqual(sum(rows.mapped("required_private_evidence_count")), 66)
        self.assertEqual(sum(rows.mapped("public_artifact_count")), 54)
        self.assertEqual(sum(rows.mapped("odoo_action_count")), 44)
        self.assertEqual(sum(rows.mapped("forbidden_action_count")), 45)
        self.assertEqual(len(rows.filtered(lambda row: row.current_status == "blocked")), 9)
        self.assertEqual(len(rows.filtered(lambda row: row.regulated_approval_required)), 2)
        self.assertEqual(len(rows.filtered(lambda row: row.private_data_required)), 7)
        self.assertTrue(all(row.ready_for_operator_handoff for row in rows))
        self.assertFalse(any(rows.mapped("can_be_answered_by_sam_delegated_recommendation")))
        self.assertFalse(any(rows.mapped("can_clear_without_private_or_regulated_approval")))
        self.assertFalse(any(rows.mapped("production_ready")))

        expected_gates = {
            "chart_accountant_approval_gate",
            "tax_report_cpa_approval_gate",
            "external_finance_freshness_gate",
            "external_finance_reporting_readiness_gate",
            "external_finance_statement_consumer_gate",
            "external_finance_balance_sheet_presentation_gate",
            "external_finance_analysis_metric_gate",
            "external_finance_ratio_gate",
            "external_finance_trend_gate",
        }
        self.assertEqual(set(rows.mapped("gate_name")), expected_gates)
        self.assertEqual(
            len(rows.filtered(lambda row: row.category == "private_external_tb_gl_data")),
            7,
        )

        by_gate = {row.gate_name: row for row in rows}
        external_rows = rows.filtered(lambda row: row.category == "private_external_tb_gl_data")
        regulated_rows = rows.filtered(lambda row: row.category != "private_external_tb_gl_data")
        self.assertTrue(all(row.external_consumer_proof_required for row in external_rows))
        self.assertFalse(any(row.external_consumer_proof_required for row in regulated_rows))
        self.assertEqual(sum(external_rows.mapped("external_consumer_proof_row_count")), 10)
        self.assertEqual(sum(external_rows.mapped("external_consumer_proof_expected_row_count")), 30)
        self.assertEqual(sum(external_rows.mapped("external_consumer_proof_current_row_count")), 0)
        self.assertEqual(sum(external_rows.mapped("external_consumer_proof_missing_row_count")), 30)
        self.assertEqual(sum(external_rows.mapped("external_consumer_proof_available_count")), 0)
        self.assertEqual(sum(regulated_rows.mapped("external_consumer_proof_row_count")), 0)
        self.assertTrue(all(rows.mapped("external_consumer_proof_safe")))
        self.assertEqual(
            by_gate["external_finance_reporting_readiness_gate"].external_consumer_proof_row_count,
            3,
        )
        self.assertIn(
            "statement_summary_rows",
            by_gate["external_finance_reporting_readiness_gate"].external_consumer_proof_status_text,
        )
        proof_action = by_gate[
            "external_finance_reporting_readiness_gate"
        ].action_open_external_consumer_proofs()
        self.assertEqual(proof_action["res_model"], "l10n_am.external.reporting.consumer.proof.line")
        self.assertEqual(
            proof_action["domain"],
            [("gate_name", "=", "external_finance_reporting_readiness_gate")],
        )
        self.assertEqual(proof_action["context"], {"search_default_group_status": 1})
        chart_review_action = by_gate[
            "chart_accountant_approval_gate"
        ].action_open_required_review_surface()
        tax_review_action = by_gate[
            "tax_report_cpa_approval_gate"
        ].action_open_required_review_surface()
        external_review_action = by_gate[
            "external_finance_reporting_readiness_gate"
        ].action_open_required_review_surface()
        self.assertEqual(chart_review_action["res_model"], "l10n_am.chart.approval.packet")
        self.assertEqual(tax_review_action["res_model"], "l10n_am.tax.report.mapping")
        self.assertEqual(tax_review_action["domain"], [("review_status", "=", "needs_cpa_review")])
        self.assertEqual(
            external_review_action["res_model"],
            "l10n_am.external.reporting.current.data.action.line",
        )
        self.assertEqual(
            external_review_action["domain"],
            [("private_evidence_bundle_id", "=", "armosphera_current_tb_gl_bundle")],
        )
        chart_evidence_action = by_gate[
            "chart_accountant_approval_gate"
        ].action_open_private_evidence_placement()
        tax_evidence_action = by_gate[
            "tax_report_cpa_approval_gate"
        ].action_open_private_evidence_placement()
        external_evidence_action = by_gate[
            "external_finance_reporting_readiness_gate"
        ].action_open_private_evidence_placement()
        self.assertEqual(chart_evidence_action["res_model"], "l10n_am_oc.private.evidence.placement")
        self.assertEqual(
            chart_evidence_action["domain"],
            [("bundle_id", "=", "accountant_chart_approval_bundle")],
        )
        self.assertEqual(
            tax_evidence_action["domain"],
            [("bundle_id", "=", "cpa_src_tax_and_e_invoice_approval_bundle")],
        )
        self.assertEqual(
            external_evidence_action["domain"],
            [("bundle_id", "=", "armosphera_current_tb_gl_bundle")],
        )
        taxservice_action = by_gate["tax_report_cpa_approval_gate"].action_open_taxservice_contract_reviews()
        self.assertEqual(
            taxservice_action["res_model"],
            "l10n_am.einvoice.api.adapter.contract.review",
        )
        self.assertIn(
            "signed accountant review reference",
            by_gate["chart_accountant_approval_gate"].required_private_evidence_text,
        )
        self.assertIn(
            "TaxService/HayHashvapah adapter or MCP contract review",
            by_gate["tax_report_cpa_approval_gate"].required_private_evidence_text,
        )
        self.assertIn(
            "current reviewed reporting summary rows",
            by_gate["external_finance_reporting_readiness_gate"].required_private_evidence_text,
        )
        self.assertIn(
            "financial trend rows across reviewed external source periods",
            by_gate["external_finance_trend_gate"].required_private_evidence_text,
        )
        self.assertIn(
            "paired TB/GL import-for-review wizard",
            by_gate["external_finance_freshness_gate"].odoo_actions_or_views_text,
        )
        self.assertEqual(
            by_gate["external_finance_ratio_gate"].verification_gate_to_clear,
            "external_finance_ratio_gate",
        )

        self.assertFalse(any(rows.mapped("stores_private_evidence")))
        self.assertFalse(any(rows.mapped("stores_private_receipt_values")))
        self.assertFalse(any(rows.mapped("stores_source_rows")))
        self.assertFalse(any(rows.mapped("stores_amounts")))
        self.assertFalse(any(rows.mapped("stores_credentials")))
        self.assertFalse(any(rows.mapped("stores_certificates")))
        self.assertFalse(any(rows.mapped("stores_private_keys")))
        self.assertFalse(any(rows.mapped("creates_odoo_record")))
        self.assertFalse(any(rows.mapped("clears_owner_gate")))
        self.assertFalse(any(rows.mapped("approves_chart")))
        self.assertFalse(any(rows.mapped("approves_tax_mapping")))
        self.assertFalse(any(rows.mapped("imports_files")))
        self.assertFalse(any(rows.mapped("publishes_reports")))
        self.assertFalse(any(rows.mapped("posts_journals")))
        self.assertFalse(any(rows.mapped("files_tax_returns")))
        self.assertFalse(any(rows.mapped("signs_or_submits_einvoices")))
        self.assertFalse(any(rows.mapped("calls_taxservice")))
        self.assertFalse(any(rows.mapped("calls_external_services")))
        self.assertFalse(any(rows.mapped("crawls_sources")))
        self.assertFalse(any(rows.mapped("indexes_sources")))
        self.assertFalse(any(rows.mapped("calls_ai_models")))

    def test_private_review_receipt_status_is_aggregate_only(self):
        receipts = self.env["l10n_am_oc.private.review.receipt.status"].search([])
        self.assertEqual(len(receipts), 3)
        self.assertEqual(sum(receipts.mapped("blocked_gate_count")), 9)
        self.assertEqual(sum(receipts.mapped("allowed_public_receipt_field_count")), 63)
        self.assertEqual(sum(receipts.mapped("provided_public_receipt_field_count")), 63)
        self.assertEqual(sum(receipts.mapped("filled_public_receipt_field_count")), 0)
        self.assertEqual(sum(receipts.mapped("missing_public_receipt_field_value_count")), 63)
        self.assertEqual(sum(receipts.mapped("unknown_public_receipt_field_count")), 0)
        self.assertEqual(sum(receipts.mapped("unsafe_key_count")), 0)
        self.assertFalse(any(receipts.mapped("receipt_ready")))
        self.assertFalse(any(receipts.mapped("can_clear_gate_from_receipt")))

        by_bundle = {receipt.bundle_id: receipt for receipt in receipts}
        self.assertEqual(
            by_bundle["accountant_chart_approval_bundle"].private_evidence_location_template,
            "private/accountant-chart-approval/",
        )
        self.assertEqual(
            by_bundle["cpa_src_tax_and_e_invoice_approval_bundle"].allowed_public_receipt_field_count,
            21,
        )
        self.assertIn(
            "external_finance_reporting_readiness_gate",
            by_bundle["armosphera_current_tb_gl_bundle"].blocked_gate_text,
        )
        self.assertEqual(set(receipts.mapped("validation_route_status")), {"import_pending"})
        self.assertTrue(all(receipts.mapped("public_validation_artifact_path")))
        self.assertTrue(all(receipts.mapped("public_validation_markdown_path")))
        self.assertTrue(all(receipts.mapped("public_validation_command_template")))
        self.assertIn(
            "odoo-armenia-armosphera-private-preflight-receipt-validation-latest.json",
            by_bundle["armosphera_current_tb_gl_bundle"].public_validation_artifact_path,
        )
        self.assertIn(
            "odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.json",
            by_bundle["armosphera_current_tb_gl_bundle"].public_validation_command_template,
        )
        chart_blocker_action = by_bundle[
            "accountant_chart_approval_bundle"
        ].action_open_remaining_blockers()
        external_blocker_action = by_bundle[
            "armosphera_current_tb_gl_bundle"
        ].action_open_remaining_blockers()
        self.assertEqual(chart_blocker_action["res_model"], "l10n_am_oc.remaining.blocker.resolution")
        self.assertEqual(
            chart_blocker_action["domain"],
            [("gate_name", "in", ["chart_accountant_approval_gate"])],
        )
        self.assertEqual(len(external_blocker_action["domain"][0][2]), 7)
        self.assertIn("external_finance_analysis_metric_gate", external_blocker_action["domain"][0][2])
        self.assertEqual(chart_blocker_action["context"], {"search_default_blocked": 1})
        receipt_runbook_action = by_bundle[
            "armosphera_current_tb_gl_bundle"
        ].action_open_private_review_runbook()
        self.assertEqual(receipt_runbook_action["res_model"], "l10n_am_oc.private.review.runbook")
        self.assertEqual(
            receipt_runbook_action["domain"],
            [("bundle_id", "=", "armosphera_current_tb_gl_bundle")],
        )
        receipt_evidence_action = by_bundle[
            "armosphera_current_tb_gl_bundle"
        ].action_open_evidence_placement()
        self.assertEqual(receipt_evidence_action["res_model"], "l10n_am_oc.private.evidence.placement")
        self.assertEqual(
            receipt_evidence_action["domain"],
            [("bundle_id", "=", "armosphera_current_tb_gl_bundle")],
        )
        receipt_cutover_action = by_bundle[
            "armosphera_current_tb_gl_bundle"
        ].action_open_cutover_phase()
        self.assertEqual(receipt_cutover_action["res_model"], "l10n_am_oc.production.cutover.rehearsal.queue")
        self.assertEqual(
            receipt_cutover_action["domain"],
            [("bundle_id", "=", "armosphera_current_tb_gl_bundle")],
        )
        self.assertFalse(any(receipts.mapped("stores_private_file_paths")))
        self.assertFalse(any(receipts.mapped("stores_private_file_names")))
        self.assertFalse(any(receipts.mapped("stores_private_hashes")))
        self.assertFalse(any(receipts.mapped("stores_source_rows")))
        self.assertFalse(any(receipts.mapped("stores_amounts_or_totals")))
        self.assertFalse(any(receipts.mapped("stores_credentials")))
        self.assertFalse(any(receipts.mapped("stores_certificates")))
        self.assertFalse(any(receipts.mapped("stores_private_keys")))
        self.assertFalse(any(receipts.mapped("imports_files")))
        self.assertFalse(any(receipts.mapped("clears_owner_gates")))
        self.assertFalse(any(receipts.mapped("approves_chart")))
        self.assertFalse(any(receipts.mapped("approves_tax_mapping")))
        self.assertFalse(any(receipts.mapped("publishes_reports")))
        self.assertFalse(any(receipts.mapped("posts_journals")))
        self.assertFalse(any(receipts.mapped("calls_taxservice")))
        self.assertFalse(any(receipts.mapped("calls_external_services")))
        self.assertFalse(any(receipts.mapped("calls_ai_models")))

    def test_private_evidence_placement_queue_is_slot_level_and_safe(self):
        placements = self.env["l10n_am_oc.private.evidence.placement"].search([])
        self.assertEqual(len(placements), 15)
        self.assertEqual(len(set(placements.mapped("bundle_id"))), 3)
        self.assertEqual(len(placements.filtered(lambda row: row.directory_ready)), 15)
        self.assertEqual(len(placements.filtered(lambda row: row.safe_private_directory_template)), 15)
        self.assertEqual(
            len(placements.filtered(lambda row: row.placement_status == "waiting_for_private_evidence")),
            15,
        )
        self.assertEqual(len(placements.filtered("evidence_item_missing")), 15)
        self.assertEqual(len(placements.filtered("approval_phrase_matches_required")), 0)
        self.assertEqual(len(placements.filtered("ready_for_private_review")), 0)
        self.assertEqual(len(placements.filtered("can_clear_gate_from_placement")), 0)
        self.assertEqual(len(placements.filtered("regulated_approval_required")), 10)
        self.assertEqual(len(placements.filtered("private_data_required")), 5)
        self.assertEqual(
            len(placements.filtered(
                lambda row: row.public_live_count_gate_name == "armosphera_private_drop_zone_live_count_gate"
            )),
            5,
        )

        by_key = {row.evidence_key: row for row in placements}
        self.assertEqual(
            by_key["approved_chart_source_file_or_signed_accountant_review_reference"].private_evidence_location_template,
            "private/accountant-chart-approval/",
        )
        self.assertIn(
            "TaxService/HayHashvapah adapter or MCP contract review",
            by_key["taxservice_hayhashvapah_adapter_or_mcp_contract_review"].evidence_label,
        )
        self.assertIn(
            "Daily TB/GL Pair Readiness",
            by_key["current_closed_period_canonical_trial_balance_csv"].odoo_surfaces_text,
        )
        self.assertIn(
            "publish financial statements from stale or missing source data",
            by_key["current_closed_period_canonical_general_ledger_csv"].forbidden_until_validated_text,
        )
        self.assertEqual(
            by_key["current_closed_period_canonical_trial_balance_csv"].public_live_count_artifact_path,
            "docs/odoo-armenia-sync-check-latest.json",
        )
        self.assertEqual(
            by_key["current_closed_period_canonical_trial_balance_csv"].public_live_count_status_expected,
            "live_counts_match_generated_preflight_counts",
        )
        self.assertIn(
            "odoo_armenia_sync_check.py",
            by_key["current_closed_period_canonical_trial_balance_csv"].public_live_count_refresh_command,
        )
        self.assertIn(
            "no private filenames",
            by_key["current_closed_period_canonical_trial_balance_csv"].public_live_count_safety_text,
        )
        self.assertEqual(
            by_key["guarded_import_review_batches_and_reviewer_approval_to_publish_source_of_record_"].blocked_gate_count,
            7,
        )
        chart_blocker_action = by_key[
            "approved_chart_source_file_or_signed_accountant_review_reference"
        ].action_open_remaining_blockers()
        tax_blocker_action = by_key[
            "taxservice_hayhashvapah_adapter_or_mcp_contract_review"
        ].action_open_remaining_blockers()
        external_blocker_action = by_key[
            "current_closed_period_canonical_trial_balance_csv"
        ].action_open_remaining_blockers()
        self.assertEqual(chart_blocker_action["res_model"], "l10n_am_oc.remaining.blocker.resolution")
        self.assertEqual(
            chart_blocker_action["domain"],
            [("gate_name", "in", ["chart_accountant_approval_gate"])],
        )
        self.assertEqual(
            tax_blocker_action["domain"],
            [("gate_name", "in", ["tax_report_cpa_approval_gate"])],
        )
        self.assertEqual(len(external_blocker_action["domain"][0][2]), 7)
        self.assertIn("external_finance_ratio_gate", external_blocker_action["domain"][0][2])
        self.assertEqual(chart_blocker_action["context"], {"search_default_blocked": 1})
        external_runbook_action = by_key[
            "current_closed_period_canonical_trial_balance_csv"
        ].action_open_private_review_runbook()
        self.assertEqual(external_runbook_action["res_model"], "l10n_am_oc.private.review.runbook")
        self.assertEqual(
            external_runbook_action["domain"],
            [("bundle_id", "=", "armosphera_current_tb_gl_bundle")],
        )
        receipt_action = by_key[
            "current_closed_period_canonical_trial_balance_csv"
        ].action_open_receipt_status()
        self.assertEqual(receipt_action["res_model"], "l10n_am_oc.private.review.receipt.status")

        self.assertFalse(any(placements.mapped("stores_private_evidence")))
        self.assertFalse(any(placements.mapped("stores_private_receipt_values")))
        self.assertFalse(any(placements.mapped("stores_private_file_paths")))
        self.assertFalse(any(placements.mapped("stores_private_file_names")))
        self.assertFalse(any(placements.mapped("stores_private_hashes")))
        self.assertFalse(any(placements.mapped("stores_source_rows")))
        self.assertFalse(any(placements.mapped("stores_amounts_or_totals")))
        self.assertFalse(any(placements.mapped("stores_credentials")))
        self.assertFalse(any(placements.mapped("stores_certificates")))
        self.assertFalse(any(placements.mapped("stores_private_keys")))
        self.assertFalse(any(placements.mapped("imports_files")))
        self.assertFalse(any(placements.mapped("clears_owner_gates")))
        self.assertFalse(any(placements.mapped("approves_chart")))
        self.assertFalse(any(placements.mapped("approves_tax_mapping")))
        self.assertFalse(any(placements.mapped("files_tax_returns")))
        self.assertFalse(any(placements.mapped("signs_or_submits_einvoices")))
        self.assertFalse(any(placements.mapped("publishes_reports")))
        self.assertFalse(any(placements.mapped("posts_journals")))
        self.assertFalse(any(placements.mapped("calls_taxservice")))
        self.assertFalse(any(placements.mapped("calls_external_services")))
        self.assertFalse(any(placements.mapped("calls_ai_models")))
        self.assertFalse(any(placements.mapped("production_ready")))

    def test_private_review_runbook_is_bundle_level_and_safe(self):
        runbooks = self.env["l10n_am_oc.private.review.runbook"].search([])
        self.assertEqual(len(runbooks), 3)
        self.assertEqual(len(set(runbooks.mapped("bundle_id"))), 3)
        self.assertEqual(
            len(runbooks.filtered(lambda row: row.runbook_status == "waiting_for_evidence")),
            3,
        )
        self.assertEqual(sum(runbooks.mapped("blocked_gate_count")), 9)
        self.assertEqual(sum(runbooks.mapped("evidence_slot_count")), 15)
        self.assertEqual(sum(runbooks.mapped("complete_evidence_slot_count")), 0)
        self.assertEqual(sum(runbooks.mapped("missing_evidence_slot_count")), 15)
        self.assertEqual(sum(runbooks.mapped("private_directory_command_count")), 3)
        self.assertEqual(sum(runbooks.mapped("public_refresh_command_count")), 9)
        self.assertEqual(sum(runbooks.mapped("command_template_count")), 12)
        self.assertEqual(sum(runbooks.mapped("odoo_surface_count")), 15)
        self.assertEqual(sum(runbooks.mapped("expected_public_output_count")), 18)
        self.assertEqual(len(runbooks.filtered("regulated_approval_required")), 2)
        self.assertEqual(len(runbooks.filtered("private_data_required")), 1)
        self.assertEqual(len(runbooks.filtered("ready_for_private_review")), 0)
        self.assertEqual(len(runbooks.filtered("can_clear_gate_from_runbook")), 0)

        by_bundle = {row.bundle_id: row for row in runbooks}
        self.assertIn(
            "odoo_chart_replacement_review_package.py",
            by_bundle["accountant_chart_approval_bundle"].public_refresh_commands_text,
        )
        self.assertIn(
            "HayHashvapah MCP Tool Contracts",
            by_bundle["cpa_src_tax_and_e_invoice_approval_bundle"].odoo_surfaces_text,
        )
        self.assertIn(
            "--auto-detect-private-pair",
            by_bundle["armosphera_current_tb_gl_bundle"].public_refresh_commands_text,
        )
        self.assertIn(
            "odoo_armosphera_private_export_preflight.py",
            by_bundle["armosphera_current_tb_gl_bundle"].public_refresh_commands_text,
        )
        self.assertIn(
            "odoo_armosphera_private_preflight_receipt_bridge.py",
            by_bundle["armosphera_current_tb_gl_bundle"].public_refresh_commands_text,
        )
        self.assertIn(
            "odoo_private_review_receipt_validate.py",
            by_bundle["armosphera_current_tb_gl_bundle"].public_refresh_commands_text,
        )
        self.assertIn(
            "odoo-armenia-armosphera-private-preflight-receipt-validation-latest.json",
            by_bundle["armosphera_current_tb_gl_bundle"].expected_public_outputs_text,
        )
        self.assertIn(
            "external_finance_trend_gate",
            by_bundle["armosphera_current_tb_gl_bundle"].blocked_gate_text,
        )
        self.assertEqual(
            by_bundle["armosphera_current_tb_gl_bundle"].private_evidence_location_template,
            "private/armosphera-llc-tb-gl/",
        )
        chart_blocker_action = by_bundle[
            "accountant_chart_approval_bundle"
        ].action_open_remaining_blockers()
        external_blocker_action = by_bundle[
            "armosphera_current_tb_gl_bundle"
        ].action_open_remaining_blockers()
        self.assertEqual(chart_blocker_action["res_model"], "l10n_am_oc.remaining.blocker.resolution")
        self.assertEqual(
            chart_blocker_action["domain"],
            [("gate_name", "in", ["chart_accountant_approval_gate"])],
        )
        self.assertEqual(len(external_blocker_action["domain"][0][2]), 7)
        self.assertIn("external_finance_trend_gate", external_blocker_action["domain"][0][2])
        self.assertEqual(chart_blocker_action["context"], {"search_default_blocked": 1})
        runbook_evidence_action = by_bundle[
            "armosphera_current_tb_gl_bundle"
        ].action_open_evidence_placement()
        self.assertEqual(runbook_evidence_action["res_model"], "l10n_am_oc.private.evidence.placement")
        self.assertEqual(
            runbook_evidence_action["domain"],
            [("bundle_id", "=", "armosphera_current_tb_gl_bundle")],
        )
        runbook_cutover_action = by_bundle[
            "armosphera_current_tb_gl_bundle"
        ].action_open_cutover_phase()
        self.assertEqual(runbook_cutover_action["res_model"], "l10n_am_oc.production.cutover.rehearsal.queue")
        self.assertEqual(
            runbook_cutover_action["domain"],
            [("bundle_id", "=", "armosphera_current_tb_gl_bundle")],
        )
        runbook_receipt_action = by_bundle[
            "armosphera_current_tb_gl_bundle"
        ].action_open_receipt_status()
        self.assertEqual(runbook_receipt_action["res_model"], "l10n_am_oc.private.review.receipt.status")

        self.assertFalse(any(runbooks.mapped("stores_private_evidence")))
        self.assertFalse(any(runbooks.mapped("stores_private_receipt_values")))
        self.assertFalse(any(runbooks.mapped("stores_private_file_paths")))
        self.assertFalse(any(runbooks.mapped("stores_private_file_names")))
        self.assertFalse(any(runbooks.mapped("stores_private_hashes")))
        self.assertFalse(any(runbooks.mapped("stores_source_rows")))
        self.assertFalse(any(runbooks.mapped("stores_amounts_or_totals")))
        self.assertFalse(any(runbooks.mapped("stores_credentials")))
        self.assertFalse(any(runbooks.mapped("stores_certificates")))
        self.assertFalse(any(runbooks.mapped("stores_private_keys")))
        self.assertFalse(any(runbooks.mapped("imports_files")))
        self.assertFalse(any(runbooks.mapped("creates_odoo_records")))
        self.assertFalse(any(runbooks.mapped("clears_owner_gates")))
        self.assertFalse(any(runbooks.mapped("approves_chart")))
        self.assertFalse(any(runbooks.mapped("approves_tax_mapping")))
        self.assertFalse(any(runbooks.mapped("files_tax_returns")))
        self.assertFalse(any(runbooks.mapped("signs_or_submits_einvoices")))
        self.assertFalse(any(runbooks.mapped("publishes_reports")))
        self.assertFalse(any(runbooks.mapped("posts_journals")))
        self.assertFalse(any(runbooks.mapped("calls_taxservice")))
        self.assertFalse(any(runbooks.mapped("calls_external_services")))
        self.assertFalse(any(runbooks.mapped("calls_ai_models")))
        self.assertFalse(any(runbooks.mapped("production_ready")))

    def test_production_cutover_rehearsal_queue_is_phase_level_and_safe(self):
        rows = self.env["l10n_am_oc.production.cutover.rehearsal.queue"].search([])
        self.assertEqual(len(rows), 6)
        self.assertEqual(sum(rows.mapped("command_template_count")), 25)
        self.assertEqual(sum(rows.mapped("safe_now_command_count")), 14)
        self.assertEqual(sum(rows.mapped("post_approval_action_count")), 11)
        self.assertEqual(sum(rows.mapped("negative_control_count")), 10)
        self.assertEqual(sum(rows.mapped("public_refresh_command_count")), 14)
        self.assertEqual(len(rows.filtered("can_execute_now")), 1)
        self.assertEqual(len(rows.filtered("requires_regulated_approval")), 3)
        self.assertEqual(len(rows.filtered("requires_private_tb_gl_evidence")), 2)
        self.assertFalse(any(rows.mapped("can_clear_gates")))
        self.assertFalse(any(rows.mapped("production_ready")))

        by_key = {row.phase_key: row for row in rows}
        self.assertEqual(
            by_key["public_evidence_freeze"].rehearsal_status,
            "safe_now_public_refresh",
        )
        self.assertEqual(
            by_key["accountant_chart_activation_review"].blocker_gate_name,
            "chart_accountant_approval_gate",
        )
        self.assertTrue(by_key["accountant_chart_activation_review"].private_review_runbook_id)
        self.assertTrue(by_key["accountant_chart_activation_review"].remaining_blocker_id)
        self.assertEqual(
            by_key["cpa_src_tax_einvoice_review"].blocker_gate_name,
            "tax_report_cpa_approval_gate",
        )
        self.assertIn(
            "HayHashvapah",
            by_key["cpa_src_tax_einvoice_review"].post_approval_actions_text,
        )
        self.assertEqual(
            by_key["private_armosphera_tb_gl_preflight"].bundle_id,
            "armosphera_current_tb_gl_bundle",
        )
        self.assertIn(
            "Armosphera LLC TB and GL",
            by_key["private_armosphera_tb_gl_preflight"].post_approval_actions_text,
        )
        self.assertIn(
            "Do not crawl, index, or call AI models",
            by_key["community_rag_policy_review"].negative_controls_text,
        )
        self.assertEqual(
            by_key["final_completion_audit"].remaining_blocker_count,
            9,
        )
        self.assertEqual(
            by_key["final_completion_audit"].missing_evidence_slot_count,
            15,
        )
        self.assertEqual(
            by_key["final_completion_audit"].production_status,
            "development_ready_blocked_by_owner_gates",
        )

        public_command_action = by_key[
            "public_evidence_freeze"
        ].action_open_public_evidence_freeze_commands()
        self.assertEqual(
            public_command_action["res_model"],
            "l10n_am_oc.public.evidence.freeze.command",
        )
        self.assertEqual(
            public_command_action["domain"],
            [("phase_key", "=", "public_evidence_freeze")],
        )
        public_commands = self.env["l10n_am_oc.public.evidence.freeze.command"].search(
            public_command_action["domain"]
        )
        self.assertEqual(len(public_commands), 14)
        self.assertFalse(any(public_commands.mapped("runs_commands")))
        self.assertFalse(any(public_commands.mapped("can_clear_gates")))

        private_action = by_key[
            "private_armosphera_tb_gl_preflight"
        ].action_open_post_approval_actions()
        self.assertEqual(
            private_action["res_model"],
            "l10n_am_oc.post.approval.cutover.action",
        )
        self.assertEqual(
            private_action["domain"],
            [("phase_key", "=", "private_armosphera_tb_gl_preflight")],
        )
        private_actions = self.env["l10n_am_oc.post.approval.cutover.action"].search(
            private_action["domain"]
        )
        self.assertEqual(len(private_actions), 4)
        self.assertIn("guarded_pair_import_review", private_actions.mapped("action_key"))
        self.assertFalse(any(private_actions.mapped("can_execute_now")))
        self.assertFalse(any(private_actions.mapped("can_clear_gates")))
        self.assertFalse(any(private_actions.mapped("production_ready")))

        self.assertFalse(any(rows.mapped("stores_private_evidence")))
        self.assertFalse(any(rows.mapped("stores_private_receipt_values")))
        self.assertFalse(any(rows.mapped("stores_source_rows")))
        self.assertFalse(any(rows.mapped("stores_amounts")))
        self.assertFalse(any(rows.mapped("stores_credentials")))
        self.assertFalse(any(rows.mapped("stores_certificates")))
        self.assertFalse(any(rows.mapped("stores_private_keys")))
        self.assertFalse(any(rows.mapped("runs_commands")))
        self.assertFalse(any(rows.mapped("inspects_private_directories")))
        self.assertFalse(any(rows.mapped("creates_odoo_records")))
        self.assertFalse(any(rows.mapped("clears_owner_gates")))
        self.assertFalse(any(rows.mapped("approves_chart")))
        self.assertFalse(any(rows.mapped("approves_tax_mapping")))
        self.assertFalse(any(rows.mapped("imports_files")))
        self.assertFalse(any(rows.mapped("publishes_reports")))
        self.assertFalse(any(rows.mapped("posts_journals")))
        self.assertFalse(any(rows.mapped("files_tax_returns")))
        self.assertFalse(any(rows.mapped("signs_or_submits_einvoices")))
        self.assertFalse(any(rows.mapped("calls_taxservice")))
        self.assertFalse(any(rows.mapped("calls_external_services")))
        self.assertFalse(any(rows.mapped("crawls_sources")))
        self.assertFalse(any(rows.mapped("indexes_sources")))
        self.assertFalse(any(rows.mapped("calls_ai_models")))

    def test_public_evidence_freeze_commands_are_read_only_safe_now_templates(self):
        rows = self.env["l10n_am_oc.public.evidence.freeze.command"].search([])
        self.assertEqual(len(rows), 14)
        self.assertEqual(len(rows.filtered(lambda row: row.phase_key == "public_evidence_freeze")), 14)
        self.assertEqual(len(rows.filtered(lambda row: row.command_kind == "safe_command")), 14)
        self.assertEqual(len(rows.filtered("can_execute_now")), 14)
        self.assertEqual(len(rows.filtered("phase_id")), 14)
        self.assertEqual(
            len(rows.filtered(lambda row: (row.expected_json_path or "").endswith(".json"))),
            14,
        )
        self.assertEqual(
            len(rows.filtered(lambda row: (row.expected_markdown_path or "").endswith(".md"))),
            14,
        )

        by_key = {row.command_key: row for row in rows}
        self.assertEqual(
            by_key["refresh_sync_check"].expected_json_path,
            "docs/odoo-armenia-sync-check-latest.json",
        )
        self.assertIn(
            "odoo_goal_readiness_audit_packet.py",
            by_key["refresh_goal_readiness_audit"].command_text,
        )
        self.assertEqual(
            by_key["refresh_production_cutover_rehearsal"].expected_markdown_path,
            "docs/odoo-armenia-production-cutover-rehearsal-latest.md",
        )

        action = by_key["refresh_sync_check"].action_open_cutover_phase()
        self.assertEqual(action["res_model"], "l10n_am_oc.production.cutover.rehearsal.queue")
        self.assertEqual(action["res_id"], by_key["refresh_sync_check"].phase_id.id)

        self.assertFalse(any(rows.mapped("requires_private_or_regulated_evidence")))
        self.assertFalse(any(rows.mapped("requires_private_evidence")))
        self.assertFalse(any(rows.mapped("requires_regulated_approval")))
        self.assertFalse(any(rows.mapped("can_clear_gates")))
        self.assertFalse(any(rows.mapped("production_ready")))
        self.assertFalse(any(rows.mapped("stores_private_evidence")))
        self.assertFalse(any(rows.mapped("stores_private_receipt_values")))
        self.assertFalse(any(rows.mapped("stores_source_rows")))
        self.assertFalse(any(rows.mapped("stores_amounts")))
        self.assertFalse(any(rows.mapped("stores_credentials")))
        self.assertFalse(any(rows.mapped("stores_certificates")))
        self.assertFalse(any(rows.mapped("stores_private_keys")))
        self.assertFalse(any(rows.mapped("runs_commands")))
        self.assertFalse(any(rows.mapped("inspects_private_directories")))
        self.assertFalse(any(rows.mapped("creates_odoo_records")))
        self.assertFalse(any(rows.mapped("clears_owner_gates")))
        self.assertFalse(any(rows.mapped("approves_chart")))
        self.assertFalse(any(rows.mapped("approves_tax_mapping")))
        self.assertFalse(any(rows.mapped("imports_files")))
        self.assertFalse(any(rows.mapped("publishes_reports")))
        self.assertFalse(any(rows.mapped("posts_journals")))
        self.assertFalse(any(rows.mapped("files_tax_returns")))
        self.assertFalse(any(rows.mapped("signs_or_submits_einvoices")))
        self.assertFalse(any(rows.mapped("calls_taxservice")))
        self.assertFalse(any(rows.mapped("calls_external_services")))
        self.assertFalse(any(rows.mapped("crawls_sources")))
        self.assertFalse(any(rows.mapped("indexes_sources")))
        self.assertFalse(any(rows.mapped("calls_ai_models")))

    def test_post_approval_cutover_actions_are_blocked_review_templates(self):
        rows = self.env["l10n_am_oc.post.approval.cutover.action"].search([])
        self.assertEqual(len(rows), 11)
        self.assertEqual(len(rows.filtered("phase_id")), 11)
        self.assertEqual(len(rows.filtered("requires_private_or_regulated_evidence")), 11)
        self.assertEqual(len(rows.filtered("requires_private_evidence")), 6)
        self.assertEqual(len(rows.filtered("requires_regulated_approval")), 6)
        self.assertEqual(len(rows.filtered("requires_final_audit")), 3)
        self.assertEqual(len(rows.filtered(lambda row: row.action_status == "blocked_until_evidence")), 11)
        self.assertFalse(any(rows.mapped("can_execute_now")))
        self.assertFalse(any(rows.mapped("can_clear_gates")))
        self.assertFalse(any(rows.mapped("production_ready")))

        by_key = {row.action_key: row for row in rows}
        self.assertEqual(
            by_key["chart_source_import_review"].phase_key,
            "accountant_chart_activation_review",
        )
        self.assertTrue(by_key["chart_source_import_review"].remaining_blocker_id)
        self.assertTrue(by_key["chart_source_import_review"].private_review_runbook_id)
        self.assertIn(
            "HayHashvapah MCP or HTTP/API adapter contract",
            by_key["taxservice_hayhashvapah_sandbox_review"].action_text,
        )
        self.assertEqual(
            by_key["armosphera_private_preflight_after_exports"].action_kind,
            "private_command_template",
        )
        self.assertIn(
            "private drop zone",
            by_key["armosphera_private_preflight_after_exports"].action_text,
        )
        self.assertIn(
            "source terms",
            by_key["rag_ai_policy_activation_review"].action_text,
        )
        self.assertEqual(
            by_key["final_sync_after_private_review"].action_kind,
            "safe_command_after_evidence",
        )

        phase_action = by_key["chart_source_import_review"].action_open_cutover_phase()
        self.assertEqual(phase_action["res_model"], "l10n_am_oc.production.cutover.rehearsal.queue")
        self.assertEqual(phase_action["res_id"], by_key["chart_source_import_review"].phase_id.id)
        blocker_action = by_key["chart_source_import_review"].action_open_remaining_blocker()
        self.assertEqual(blocker_action["res_model"], "l10n_am_oc.remaining.blocker.resolution")
        self.assertEqual(blocker_action["res_id"], by_key["chart_source_import_review"].remaining_blocker_id.id)
        runbook_action = by_key["chart_source_import_review"].action_open_private_review_runbook()
        self.assertEqual(runbook_action["res_model"], "l10n_am_oc.private.review.runbook")
        self.assertEqual(runbook_action["res_id"], by_key["chart_source_import_review"].private_review_runbook_id.id)

        self.assertFalse(any(rows.mapped("stores_private_evidence")))
        self.assertFalse(any(rows.mapped("stores_private_receipt_values")))
        self.assertFalse(any(rows.mapped("stores_source_rows")))
        self.assertFalse(any(rows.mapped("stores_amounts")))
        self.assertFalse(any(rows.mapped("stores_credentials")))
        self.assertFalse(any(rows.mapped("stores_certificates")))
        self.assertFalse(any(rows.mapped("stores_private_keys")))
        self.assertFalse(any(rows.mapped("runs_commands")))
        self.assertFalse(any(rows.mapped("inspects_private_directories")))
        self.assertFalse(any(rows.mapped("creates_odoo_records")))
        self.assertFalse(any(rows.mapped("clears_owner_gates")))
        self.assertFalse(any(rows.mapped("approves_chart")))
        self.assertFalse(any(rows.mapped("approves_tax_mapping")))
        self.assertFalse(any(rows.mapped("imports_files")))
        self.assertFalse(any(rows.mapped("publishes_reports")))
        self.assertFalse(any(rows.mapped("posts_journals")))
        self.assertFalse(any(rows.mapped("files_tax_returns")))
        self.assertFalse(any(rows.mapped("signs_or_submits_einvoices")))
        self.assertFalse(any(rows.mapped("calls_taxservice")))
        self.assertFalse(any(rows.mapped("calls_external_services")))
        self.assertFalse(any(rows.mapped("crawls_sources")))
        self.assertFalse(any(rows.mapped("indexes_sources")))
        self.assertFalse(any(rows.mapped("calls_ai_models")))

    def test_private_review_receipt_validation_intake_is_metadata_only(self):
        payload = self._private_review_receipt_validation_payload()
        wizard = self.env["l10n_am_oc.private.review.receipt.intake.wizard"].create({
            "source_kind": "synthetic_proof",
            "validation_payload": json.dumps(payload, ensure_ascii=False),
        })
        action = wizard.action_create_preview()
        intake = self.env["l10n_am_oc.private.review.receipt.intake"].browse(action["res_id"])

        self.assertEqual(intake.validation_status, "ready_for_public_sync_review")
        self.assertEqual(intake.source_kind, "synthetic_proof")
        self.assertEqual(intake.matched_receipt_count, 3)
        self.assertEqual(intake.blocked_gate_count, 9)
        self.assertEqual(intake.expected_public_receipt_field_count, 63)
        self.assertEqual(intake.filled_public_receipt_field_count, 63)
        self.assertEqual(intake.missing_public_receipt_field_value_count, 0)
        self.assertEqual(intake.unsafe_key_count, 0)
        self.assertEqual(intake.receipt_ready_count, 3)
        self.assertEqual(intake.can_clear_gate_from_validation_count, 0)
        self.assertEqual(len(intake.line_ids), 3)
        self.assertFalse(intake.payload_stored)
        self.assertFalse(intake.receipt_value_body_stored)
        self.assertFalse(intake.stores_private_file_paths)
        self.assertFalse(intake.stores_private_file_names)
        self.assertFalse(intake.stores_private_hashes)
        self.assertFalse(intake.stores_source_rows)
        self.assertFalse(intake.stores_amounts_or_totals)
        self.assertFalse(intake.stores_credentials)
        self.assertFalse(intake.stores_certificates)
        self.assertFalse(intake.stores_private_keys)
        self.assertFalse(intake.imports_files)
        self.assertFalse(intake.clears_owner_gates)
        self.assertFalse(intake.approves_chart)
        self.assertFalse(intake.approves_tax_mapping)
        self.assertFalse(intake.publishes_reports)
        self.assertFalse(intake.posts_journals)
        self.assertFalse(intake.calls_taxservice)
        self.assertFalse(intake.calls_external_services)
        self.assertFalse(intake.calls_ai_models)

        self.env.flush_all()
        receipts = self.env["l10n_am_oc.private.review.receipt.status"].search([])
        self.assertEqual(sum(receipts.mapped("filled_public_receipt_field_count")), 63)
        self.assertEqual(sum(receipts.mapped("missing_public_receipt_field_value_count")), 0)
        self.assertEqual(sum(receipts.mapped("unsafe_key_count")), 0)
        self.assertEqual(len(receipts.filtered("receipt_ready")), 3)
        self.assertFalse(any(receipts.mapped("can_clear_gate_from_receipt")))
        self.assertEqual(set(receipts.mapped("latest_intake_source_kind")), {"synthetic_proof"})
        self.assertEqual(set(receipts.mapped("validation_route_status")), {"imported_metadata_ready"})

    def test_private_review_receipt_public_generated_partial_bridge_is_not_ready(self):
        payload = self._private_review_receipt_partial_bridge_validation_payload()
        wizard = self.env["l10n_am_oc.private.review.receipt.intake.wizard"].create({
            "source_kind": "public_generated",
            "validation_payload": json.dumps(payload, ensure_ascii=False),
        })
        action = wizard.action_create_preview()
        intake = self.env["l10n_am_oc.private.review.receipt.intake"].browse(action["res_id"])

        self.assertEqual(intake.validation_status, "missing_receipt_values")
        self.assertEqual(intake.source_kind, "public_generated")
        self.assertEqual(intake.matched_receipt_count, 3)
        self.assertEqual(intake.blocked_gate_count, 9)
        self.assertEqual(intake.expected_public_receipt_field_count, 63)
        self.assertEqual(intake.provided_public_receipt_field_count, 63)
        self.assertEqual(intake.filled_public_receipt_field_count, 9)
        self.assertEqual(intake.missing_public_receipt_field_value_count, 54)
        self.assertEqual(intake.unknown_public_receipt_field_count, 0)
        self.assertEqual(intake.unsafe_key_count, 0)
        self.assertEqual(intake.receipt_ready_count, 0)
        self.assertEqual(intake.can_clear_gate_from_validation_count, 0)
        self.assertFalse(intake.production_ready)
        self.assertFalse(intake.payload_stored)
        self.assertFalse(intake.receipt_value_body_stored)
        self.assertFalse(intake.stores_private_file_paths)
        self.assertFalse(intake.stores_private_hashes)
        self.assertFalse(intake.stores_source_rows)
        self.assertFalse(intake.stores_amounts_or_totals)
        self.assertFalse(intake.imports_files)
        self.assertFalse(intake.clears_owner_gates)
        self.assertFalse(intake.posts_journals)
        self.assertFalse(intake.calls_taxservice)
        self.assertFalse(intake.calls_external_services)
        self.assertFalse(intake.calls_ai_models)

        by_bundle = {line.bundle_id: line for line in intake.line_ids}
        self.assertEqual(
            by_bundle["accountant_chart_approval_bundle"].receipt_status,
            "missing_receipt_values",
        )
        self.assertEqual(by_bundle["accountant_chart_approval_bundle"].filled_public_receipt_field_count, 0)
        self.assertEqual(by_bundle["cpa_src_tax_and_e_invoice_approval_bundle"].filled_public_receipt_field_count, 0)
        self.assertEqual(
            by_bundle["armosphera_current_tb_gl_bundle"].receipt_status,
            "receipt_values_present_but_not_ready",
        )
        self.assertEqual(by_bundle["armosphera_current_tb_gl_bundle"].filled_public_receipt_field_count, 9)
        self.assertEqual(
            by_bundle["armosphera_current_tb_gl_bundle"].missing_public_receipt_field_value_count,
            13,
        )
        self.assertFalse(any(intake.line_ids.mapped("receipt_ready")))

        self.env.flush_all()
        receipts = self.env["l10n_am_oc.private.review.receipt.status"].search([])
        self.assertEqual(sum(receipts.mapped("filled_public_receipt_field_count")), 9)
        self.assertEqual(sum(receipts.mapped("missing_public_receipt_field_value_count")), 54)
        self.assertEqual(sum(receipts.mapped("unsafe_key_count")), 0)
        self.assertFalse(any(receipts.mapped("receipt_ready")))
        self.assertFalse(any(receipts.mapped("can_clear_gate_from_receipt")))
        self.assertEqual(set(receipts.mapped("latest_intake_source_kind")), {"public_generated"})
        self.assertEqual(set(receipts.mapped("validation_route_status")), {"imported_metadata_ready"})

    def test_private_review_receipt_public_artifact_loader_prefills_wizard(self):
        receipt = self.env["l10n_am_oc.private.review.receipt.status"].search([
            ("bundle_id", "=", "armosphera_current_tb_gl_bundle"),
        ], limit=1)
        action = receipt.action_open_public_generated_intake_wizard()
        context = action["context"]
        payload = json.loads(context["default_validation_payload"])

        self.assertEqual(action["res_model"], "l10n_am_oc.private.review.receipt.intake.wizard")
        self.assertEqual(context["default_source_kind"], "public_generated")
        self.assertEqual(payload["schema"], "odoo_armenia_private_review_receipt_validation.v1")
        self.assertEqual(payload["validation_status"], "missing_receipt_values")
        self.assertEqual(payload["summary"]["filled_public_receipt_field_count"], 9)
        self.assertEqual(payload["summary"]["missing_public_receipt_field_value_count"], 54)
        self.assertEqual(payload["summary"]["receipt_ready_count"], 0)

        wizard = self.env["l10n_am_oc.private.review.receipt.intake.wizard"].create({
            "source_kind": context["default_source_kind"],
            "validation_payload": context["default_validation_payload"],
        })
        intake = self.env["l10n_am_oc.private.review.receipt.intake"].browse(
            wizard.action_create_preview()["res_id"]
        )
        self.assertEqual(intake.source_kind, "public_generated")
        self.assertEqual(intake.validation_status, "missing_receipt_values")
        self.assertEqual(intake.filled_public_receipt_field_count, 9)
        self.assertEqual(intake.missing_public_receipt_field_value_count, 54)
        self.assertEqual(intake.receipt_ready_count, 0)
        self.assertFalse(intake.receipt_value_body_stored)
        self.assertFalse(intake.clears_owner_gates)
        self.assertFalse(intake.posts_journals)
        self.assertFalse(intake.calls_external_services)

    def test_public_validation_artifact_queue_lists_safe_load_routes(self):
        queue = self.env["l10n_am_oc.public.validation.artifact.queue"].search([])

        self.assertEqual(len(queue), 3)
        self.assertEqual(sum(queue.mapped("blocked_gate_count")), 9)
        self.assertEqual(sum(queue.mapped("allowed_public_receipt_field_count")), 63)
        self.assertEqual(set(queue.mapped("artifact_route_status")), {"loadable_public_artifact"})
        self.assertEqual(set(queue.mapped("validation_route_status")), {"import_pending"})
        self.assertEqual(sum(queue.mapped("unsafe_key_count")), 0)
        self.assertFalse(any(queue.mapped("receipt_ready")))
        self.assertFalse(any(queue.mapped("can_clear_gate_from_receipt")))
        self.assertFalse(any(queue.mapped("stores_private_file_paths")))
        self.assertFalse(any(queue.mapped("stores_private_file_names")))
        self.assertFalse(any(queue.mapped("stores_private_hashes")))
        self.assertFalse(any(queue.mapped("stores_source_rows")))
        self.assertFalse(any(queue.mapped("stores_amounts_or_totals")))
        self.assertFalse(any(queue.mapped("imports_files")))
        self.assertFalse(any(queue.mapped("clears_owner_gates")))
        self.assertFalse(any(queue.mapped("posts_journals")))
        self.assertFalse(any(queue.mapped("calls_taxservice")))
        self.assertFalse(any(queue.mapped("calls_external_services")))
        self.assertFalse(any(queue.mapped("calls_ai_models")))

        armosphera = queue.filtered(
            lambda row: row.bundle_id == "armosphera_current_tb_gl_bundle"
        )
        self.assertEqual(len(armosphera), 1)
        self.assertEqual(
            armosphera.public_validation_artifact_path,
            "docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.json",
        )
        self.assertIn(
            "odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.json",
            armosphera.public_validation_command_template,
        )

        load_action = armosphera.action_load_public_validation()
        context = load_action["context"]
        payload = json.loads(context["default_validation_payload"])
        self.assertEqual(load_action["res_model"], "l10n_am_oc.private.review.receipt.intake.wizard")
        self.assertEqual(context["default_source_kind"], "public_generated")
        self.assertEqual(payload["validation_status"], "missing_receipt_values")
        self.assertEqual(payload["summary"]["filled_public_receipt_field_count"], 9)
        self.assertEqual(payload["summary"]["missing_public_receipt_field_value_count"], 54)
        self.assertEqual(payload["summary"]["receipt_ready_count"], 0)

        status_action = armosphera.action_open_receipt_status()
        self.assertEqual(status_action["res_model"], "l10n_am_oc.private.review.receipt.status")
        self.assertEqual(status_action["res_id"], armosphera.id)

        external_action = armosphera.action_load_external_finance_validation()
        external_context = external_action["context"]
        external_wizard = self.env["l10n_am.external.public.receipt.validation.import.wizard"].create({
            "receipt_id": external_context["default_receipt_id"],
            "validation_json_file": external_context["default_validation_json_file"],
            "validation_json_file_name": external_context["default_validation_json_file_name"],
        })
        external_payload = external_wizard._load_packet()
        self.assertEqual(
            external_action["res_model"],
            "l10n_am.external.public.receipt.validation.import.wizard",
        )
        self.assertEqual(
            external_context["default_receipt_id"],
            self.env.ref(
                "l10n_am_external_finance.external_private_export_receipt_armosphera_pending"
            ).id,
        )
        self.assertEqual(
            external_context["default_validation_json_file_name"],
            "odoo-armenia-armosphera-private-preflight-receipt-validation-latest.json",
        )
        self.assertEqual(external_payload["schema"], "odoo_armenia_private_review_receipt_validation.v1")
        self.assertEqual(external_payload["summary"]["filled_public_receipt_field_count"], 9)

    @staticmethod
    def _private_review_receipt_validation_payload():
        receipts = [
            (
                "accountant_chart_approval_bundle",
                "Accountant chart approval bundle",
                "odoo_armenia_private_review_receipt.accountant_chart_approval_bundle.v1",
                1,
                20,
            ),
            (
                "cpa_src_tax_and_e_invoice_approval_bundle",
                "CPA/SRC tax and e-invoice approval bundle",
                "odoo_armenia_private_review_receipt.cpa_src_tax_and_e_invoice_approval_bundle.v1",
                1,
                21,
            ),
            (
                "armosphera_current_tb_gl_bundle",
                "Armosphera current TB/GL bundle",
                "odoo_armenia_private_review_receipt.armosphera_current_tb_gl_bundle.v1",
                7,
                22,
            ),
        ]
        return {
            "schema": "odoo_armenia_private_review_receipt_validation.v1",
            "validated_at": "2026-07-05T00:00:00+00:00",
            "payload_hash": "synthetic-test-hash",
            "source_template_schema": "odoo_armenia_private_review_receipt_template.v1",
            "source_contract_schema": "odoo_armenia_private_review_receipt_contract.v1",
            "source_contract_status": "ready_for_private_receipt_authoring",
            "source_placement_status": "ready_for_private_evidence_collection",
            "validation_status": "ready_for_public_sync_review",
            "summary": {
                "receipt_count": 3,
                "matched_receipt_count": 3,
                "unknown_receipt_count": 0,
                "blocked_gate_count": 9,
                "expected_public_receipt_field_count": 63,
                "provided_public_receipt_field_count": 63,
                "filled_public_receipt_field_count": 63,
                "missing_public_receipt_field_value_count": 0,
                "unknown_public_receipt_field_count": 0,
                "unsafe_key_count": 0,
                "receipt_ready_count": 3,
                "can_clear_gate_from_validation_count": 0,
                "production_ready": False,
            },
            "unknown_receipt_ids": [],
            "unknown_public_receipt_field_keys": [],
            "unsafe_key_paths": [],
            "receipts": [
                {
                    "bundle_id": bundle_id,
                    "bundle_name": bundle_name,
                    "public_receipt_schema_id": schema,
                    "blocked_gate_count": gate_count,
                    "expected_public_receipt_field_count": field_count,
                    "provided_public_receipt_field_count": field_count,
                    "filled_public_receipt_field_count": field_count,
                    "missing_public_receipt_field_value_count": 0,
                    "unknown_public_receipt_field_count": 0,
                    "missing_public_receipt_field_keys": [],
                    "receipt_status": "ready_for_public_sync",
                    "receipt_ready": True,
                    "can_clear_gate_from_validation": False,
                }
                for bundle_id, bundle_name, schema, gate_count, field_count in receipts
            ],
            "safety": {
                "does_not_echo_receipt_values": True,
                "creates_odoo_records": False,
                "clears_owner_gates": False,
            },
        }

    @staticmethod
    def _private_review_receipt_partial_bridge_validation_payload():
        receipts = [
            {
                "bundle_id": "accountant_chart_approval_bundle",
                "bundle_name": "Accountant chart approval bundle",
                "public_receipt_schema_id": (
                    "odoo_armenia_private_review_receipt.accountant_chart_approval_bundle.v1"
                ),
                "blocked_gate_count": 1,
                "expected_public_receipt_field_count": 20,
                "provided_public_receipt_field_count": 20,
                "filled_public_receipt_field_count": 0,
                "missing_public_receipt_field_value_count": 20,
                "unknown_public_receipt_field_count": 0,
                "missing_public_receipt_field_keys": [
                    "accountant_name",
                    "approval_date",
                ],
                "receipt_status": "missing_receipt_values",
                "receipt_ready": False,
                "can_clear_gate_from_validation": False,
            },
            {
                "bundle_id": "cpa_src_tax_and_e_invoice_approval_bundle",
                "bundle_name": "CPA/SRC tax and e-invoice approval bundle",
                "public_receipt_schema_id": (
                    "odoo_armenia_private_review_receipt.cpa_src_tax_and_e_invoice_approval_bundle.v1"
                ),
                "blocked_gate_count": 1,
                "expected_public_receipt_field_count": 21,
                "provided_public_receipt_field_count": 21,
                "filled_public_receipt_field_count": 0,
                "missing_public_receipt_field_value_count": 21,
                "unknown_public_receipt_field_count": 0,
                "missing_public_receipt_field_keys": [
                    "cpa_name",
                    "src_tax_mapping_review_date",
                ],
                "receipt_status": "missing_receipt_values",
                "receipt_ready": False,
                "can_clear_gate_from_validation": False,
            },
            {
                "bundle_id": "armosphera_current_tb_gl_bundle",
                "bundle_name": "Armosphera current TB/GL bundle",
                "public_receipt_schema_id": (
                    "odoo_armenia_private_review_receipt.armosphera_current_tb_gl_bundle.v1"
                ),
                "blocked_gate_count": 7,
                "expected_public_receipt_field_count": 22,
                "provided_public_receipt_field_count": 22,
                "filled_public_receipt_field_count": 9,
                "missing_public_receipt_field_value_count": 13,
                "unknown_public_receipt_field_count": 0,
                "missing_public_receipt_field_keys": [
                    "accountant_reviewed_trial_balance",
                    "accountant_reviewed_general_ledger",
                ],
                "receipt_status": "receipt_values_present_but_not_ready",
                "receipt_ready": False,
                "can_clear_gate_from_validation": False,
            },
        ]
        return {
            "schema": "odoo_armenia_private_review_receipt_validation.v1",
            "validated_at": "2026-07-05T00:00:00+00:00",
            "payload_hash": "synthetic-public-generated-bridge-hash",
            "source_template_schema": "odoo_armenia_private_review_receipt_template.v1",
            "source_contract_schema": "odoo_armenia_private_review_receipt_contract.v1",
            "source_contract_status": "ready_for_private_receipt_authoring",
            "source_placement_status": "private_preflight_bridge_ready",
            "validation_status": "missing_receipt_values",
            "summary": {
                "receipt_count": 3,
                "matched_receipt_count": 3,
                "unknown_receipt_count": 0,
                "blocked_gate_count": 9,
                "expected_public_receipt_field_count": 63,
                "provided_public_receipt_field_count": 63,
                "filled_public_receipt_field_count": 9,
                "missing_public_receipt_field_value_count": 54,
                "unknown_public_receipt_field_count": 0,
                "unsafe_key_count": 0,
                "receipt_ready_count": 0,
                "can_clear_gate_from_validation_count": 0,
                "production_ready": False,
            },
            "unknown_receipt_ids": [],
            "unknown_public_receipt_field_keys": [],
            "unsafe_key_paths": [],
            "receipts": receipts,
            "safety": {
                "does_not_echo_receipt_values": True,
                "creates_odoo_records": False,
                "clears_owner_gates": False,
            },
        }
