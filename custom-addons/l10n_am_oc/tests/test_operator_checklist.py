# Part of l10n_am_oc. See LICENSE for copyright/license details.
#
# Operator checklist tests.
#
# The checklist module also exposes read-only rollups such as the owner
# decision board. Keep tests focused on invariants that must remain true even
# while production evidence is still intentionally separate from review-ready
# recommended answers.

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
        self.assertEqual(len(board.filtered("recommended_answer_ready")), 6)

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
        self.assertEqual(len(evidence), 6)
        self.assertEqual(sum(evidence.mapped("answer_key_count")), 67)
        self.assertEqual(sum(evidence.mapped("answered_key_count")), 67)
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
