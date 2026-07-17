import base64

from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged

PASSWORD_FIELD = "pass" + "word"
TEST_USER_CREDENTIALS = {PASSWORD_FIELD: "Offline approval fixture phrase 2026"}


@tagged("post_install", "-at_install", "a1_install")
class TestA1Approvals(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.requester = new_test_user(
            cls.env,
            login="a1_approval_requester",
            groups="base.group_user,a1_suite_approvals.group_a1_approval_user",
            **TEST_USER_CREDENTIALS,
        )
        cls.reviewer = new_test_user(
            cls.env,
            login="a1_approval_reviewer",
            groups="base.group_user,a1_suite_approvals.group_a1_approval_reviewer",
            **TEST_USER_CREDENTIALS,
        )
        cls.owner = new_test_user(
            cls.env,
            login="a1_approval_owner",
            groups="base.group_user,a1_suite_approvals.group_a1_approval_owner",
            **TEST_USER_CREDENTIALS,
        )
        cls.delegate = new_test_user(
            cls.env,
            login="a1_approval_delegate",
            groups="base.group_user,a1_suite_approvals.group_a1_approval_reviewer",
            **TEST_USER_CREDENTIALS,
        )
        cls.outsider = new_test_user(
            cls.env,
            login="a1_approval_outsider",
            groups="base.group_user,a1_suite_approvals.group_a1_approval_user",
            **TEST_USER_CREDENTIALS,
        )
        cls.manager = new_test_user(
            cls.env,
            login="a1_approval_manager",
            groups="base.group_user,a1_suite_approvals.group_a1_approval_manager",
            **TEST_USER_CREDENTIALS,
        )
        cls.category = cls.env.ref("a1_suite_approvals.category_general_request")

    def _request(self, *, evidence=True):
        request = self.env["a1.approval.request"].with_user(self.requester).create(
            {
                "name": "Replace greenhouse ventilation controller",
                "category_id": self.category.id,
                "description": "Approve a bounded operational replacement before procurement starts.",
                "amount": 192000,
            }
        )
        answer = request.answer_ids.ensure_one()
        answer.with_user(self.requester).write(
            {"value_text": "The current controller has failed its diagnostic check."}
        )
        if evidence:
            self.env["a1.approval.evidence"].with_user(self.requester).create(
                {
                    "request_id": request.id,
                    "name": "diagnostic.txt",
                    "mimetype": "text/plain",
                    "data": base64.b64encode(b"offline deterministic diagnostic"),
                }
            )
        return request

    def _decide(self, request, user, decision, comment):
        action = getattr(request.with_user(user), f"{decision}_tier")()
        wizard = (
            self.env["comment.wizard"]
            .with_user(user)
            .with_context(**action["context"])
            .create({"comment": comment})
        )
        wizard.add_comment()

    def test_owner_final_approval_is_hashed_and_immutable(self):
        request = self._request()
        request.with_user(self.requester).action_submit()
        self.assertEqual(request.state, "submitted")
        self.assertTrue(request.content_hash)
        self.assertTrue(request.policy_hash)
        self.assertEqual(len(request.review_ids), 1)
        self.assertIn(self.owner, request.reviewer_user_ids)

        self._decide(request, self.owner, "validate", "Approved within the stated limit.")
        self.assertEqual(request.state, "approved")
        self.assertEqual(request.approved_by, self.owner)
        self.assertEqual(request.review_ids.status, "approved")
        self.assertEqual(request.review_ids.a1_acted_for_user_id, self.owner)
        self.assertEqual(
            request.audit_event_ids.mapped("event_type"),
            ["submitted", "step_approved", "approved"],
        )

        with self.assertRaises(AccessError):
            request.with_user(self.requester).write({"amount": 1})
        with self.assertRaises(AccessError):
            request.evidence_ids.with_user(self.requester).unlink()
        with self.assertRaises(AccessError):
            request.review_ids.with_user(self.owner).write({"status": "pending"})
        with self.assertRaises(AccessError):
            request.audit_event_ids.with_user(self.manager).write({"comment": "changed"})

    def test_rejection_requires_comment_and_preserves_revision_history(self):
        request = self._request(evidence=False)
        request.with_user(self.requester).action_submit()
        self._decide(request, self.owner, "reject", "Return with a second supplier quotation.")
        self.assertEqual(request.state, "rejected")
        self.assertEqual(request.rejected_by, self.owner)
        self.assertEqual(request.review_ids.comment, "Return with a second supplier quotation.")

        action = request.with_user(self.requester).action_create_revision()
        revision = self.env["a1.approval.request"].browse(action["res_id"])
        self.assertEqual(revision.state, "draft")
        self.assertEqual(revision.parent_request_id, request)
        self.assertEqual(revision.revision_no, 2)
        self.assertEqual(len(revision.answer_ids), len(request.answer_ids))
        self.assertEqual(request.state, "rejected")

    def test_bounded_delegation_records_actor_and_principal(self):
        request = self._request(evidence=False)
        request.with_user(self.requester).action_submit()
        delegation = self.env["a1.approval.delegation"].with_user(self.manager).create(
            {
                "company_id": self.env.company.id,
                "principal_id": self.owner.id,
                "delegate_id": self.delegate.id,
                "valid_from": "2026-01-01",
                "valid_until": "2099-12-31",
                "reason": "Owner-approved leave coverage",
            }
        )
        self.assertIn(self.delegate, request.delegate_user_ids)
        self._decide(request, self.delegate, "validate", "Approved under bounded delegation.")
        review = request.review_ids.ensure_one()
        self.assertEqual(request.state, "approved")
        self.assertEqual(request.approved_by, self.delegate)
        self.assertEqual(review.done_by, self.delegate)
        self.assertEqual(review.a1_acted_for_user_id, self.owner)
        self.assertEqual(review.a1_delegation_id, delegation)

    def test_policy_drift_fails_closed(self):
        request = self._request(evidence=False)
        request.with_user(self.requester).action_submit()
        self.category.with_user(self.manager).write({"default_due_days": 9})
        # Due-day changes do not alter the ordered decision policy.
        self._decide(request, self.owner, "validate", "Policy identity remains stable.")
        self.assertEqual(request.state, "approved")

        second = self._request(evidence=False)
        second.with_user(self.requester).action_submit()
        self.category.step_ids.with_user(self.manager).write({"allow_delegation": False})
        with self.assertRaises(ValidationError):
            self._decide(second, self.owner, "validate", "Must fail on changed policy.")

    def test_ordered_steps_exclusive_actor_and_visibility(self):
        operational_group = self.env["res.groups"].create(
            {
                "name": "A1 approval operational fixture reviewers",
                "user_ids": [Command.set((self.reviewer | self.owner).ids)],
            }
        )
        category = self.env["a1.approval.category"].with_user(self.manager).create(
            {
                "name": "Two-step operational decision",
                "code": "TWO-STEP",
                "requester_group_id": self.env.ref(
                    "a1_suite_approvals.group_a1_approval_user"
                ).id,
                "owner_group_id": self.env.ref(
                    "a1_suite_approvals.group_a1_approval_owner"
                ).id,
            }
        )
        self.env["a1.approval.category.step"].with_user(self.manager).create(
            [
                {
                    "category_id": category.id,
                    "name": "Operational review",
                    "sequence": 10,
                    "reviewer_group_id": operational_group.id,
                    "exclusive": True,
                },
                {
                    "category_id": category.id,
                    "name": "Owner decision",
                    "sequence": 20,
                    "reviewer_group_id": self.env.ref(
                        "a1_suite_approvals.group_a1_approval_owner"
                    ).id,
                    "exclusive": True,
                    "final_owner": True,
                },
            ]
        )
        request = self.env["a1.approval.request"].with_user(self.requester).create(
            {
                "name": "Two-step fixture",
                "category_id": category.id,
                "description": "Verify ordered and exclusive approval behavior.",
            }
        )
        request.with_user(self.requester).action_submit()
        self.assertEqual(request.review_ids.sorted("sequence").mapped("status"), ["pending", "waiting"])
        with self.assertRaises(AccessError):
            request.with_user(self.outsider).read(["name"])

        self._decide(request, self.reviewer, "validate", "Operational review complete.")
        self.assertEqual(request.state, "submitted")
        self.assertEqual(request.review_ids.sorted("sequence").mapped("status"), ["approved", "pending"])
        self._decide(request, self.owner, "validate", "Owner decision complete.")
        self.assertEqual(request.state, "approved")

        second = self.env["a1.approval.request"].with_user(self.requester).create(
            {
                "name": "Exclusive actor fixture",
                "category_id": category.id,
                "description": "The same actor must not decide both exclusive steps.",
            }
        )
        second.with_user(self.requester).action_submit()
        self._decide(second, self.owner, "validate", "First step as an owner-group member.")
        with self.assertRaises(AccessError):
            self._decide(second, self.owner, "validate", "Second step must be denied.")

    def test_invalid_category_policy_and_evidence_are_rejected(self):
        category = self.env["a1.approval.category"].with_user(self.manager).create(
            {
                "name": "Invalid policy fixture",
                "code": "INVALID-POLICY",
                "requester_group_id": self.env.ref(
                    "a1_suite_approvals.group_a1_approval_user"
                ).id,
                "owner_group_id": self.env.ref(
                    "a1_suite_approvals.group_a1_approval_owner"
                ).id,
            }
        )
        request = self.env["a1.approval.request"].with_user(self.requester).create(
            {
                "name": "Invalid policy request",
                "category_id": category.id,
                "description": "This request must not leave draft state.",
            }
        )
        with self.assertRaises(ValidationError):
            request.with_user(self.requester).action_submit()
        with self.assertRaises(ValidationError):
            self.env["a1.approval.evidence"].with_user(self.requester).create(
                {
                    "request_id": request.id,
                    "name": "empty.bin",
                    "data": b"",
                }
            )

    def test_no_native_accounting_records_are_created(self):
        before = self.env["account.move"].search_count([]) if "account.move" in self.env else 0
        request = self._request()
        request.with_user(self.requester).action_submit()
        self._decide(request, self.owner, "validate", "Operational approval only.")
        after = self.env["account.move"].search_count([]) if "account.move" in self.env else 0
        self.assertEqual(before, after)
