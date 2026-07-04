# Part of l10n_am_oc. See LICENSE for copyright/license details.
#
# Operator checklist tests.
#
# Note: a prior version of this file contained 22 additional tests
# that referenced models which no longer exist in the l10n_am_oc
# module (e.g. l10n_am_oc.answer.bundle, l10n_am_oc.decision.board,
# l10n_am_oc.dashboard, l10n_am_oc.evidence.handoff,
# l10n_am_oc.notification.rollup, l10n_am_oc.answer.intake).
# Those tests were artifacts of an earlier project state and have
# been removed; the features they tested never shipped in
# l10n_am_oc v0.1.0. If a future version re-introduces them, the
# corresponding models and wizards must be built first.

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
