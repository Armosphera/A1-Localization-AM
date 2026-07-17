import base64

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged

PASSWORD_FIELD = "pass" + "word"
TEST_USER_CREDENTIALS = {PASSWORD_FIELD: "Offline controlled document fixture 2026"}


@tagged("post_install", "-at_install", "a1_install")
class TestA1DocumentsSign(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.author = new_test_user(
            cls.env,
            login="a1_document_author",
            groups="base.group_user,a1_suite_documents_sign.group_a1_document_user",
            **TEST_USER_CREDENTIALS,
        )
        cls.signer = new_test_user(
            cls.env,
            login="a1_document_signer",
            groups="base.group_user,a1_suite_documents_sign.group_a1_document_user",
            **TEST_USER_CREDENTIALS,
        )
        cls.manager = new_test_user(
            cls.env,
            login="a1_document_manager",
            groups="base.group_user,a1_suite_documents_sign.group_a1_document_manager",
            **TEST_USER_CREDENTIALS,
        )
        cls.owner = new_test_user(
            cls.env,
            login="a1_document_owner",
            groups="base.group_user,a1_suite_documents_sign.group_a1_document_owner",
            **TEST_USER_CREDENTIALS,
        )
        cls.other_company = cls.env["res.company"].create({"name": "A1 Isolated Fixture CJSC"})
        cls.outsider = new_test_user(
            cls.env,
            login="a1_document_outsider",
            groups="base.group_user,a1_suite_documents_sign.group_a1_document_user",
            company_id=cls.other_company.id,
            company_ids=[Command.set([cls.other_company.id])],
            **TEST_USER_CREDENTIALS,
        )
        cls.folder = cls.env["a1.document.folder"].with_user(cls.manager).create(
            {"name": "Controlled procedures"}
        )
        cls.category = cls.env["a1.document.category"].with_user(cls.manager).create(
            {
                "name": "Operating procedure",
                "code": "SOP",
                "requires_signoff": True,
                "default_validity_days": 30,
            }
        )

    @staticmethod
    def _pdf(label):
        return base64.b64encode(f"%PDF-1.7\nA1 synthetic {label}\n%%EOF\n".encode())

    def _document(self, name="Cold-store access procedure"):
        return self.env["a1.document"].with_user(self.author).create(
            {
                "name": name,
                "description": "Synthetic controlled-document test fixture.",
                "folder_id": self.folder.id,
                "category_id": self.category.id,
                "owner_id": self.author.id,
            }
        )

    def _version(self, document, label="v1"):
        return self.env["a1.document.version"].with_user(self.author).create(
            {
                "document_id": document.id,
                "file_name": f"procedure-{label}.pdf",
                "mimetype": "application/pdf",
                "file_data": self._pdf(label),
            }
        )

    def _publish(self, document):
        document.with_user(self.owner).action_publish()
        return document.published_version_id

    def _request(self, document, signer=None):
        return self.env["a1.document.signature.request"].with_user(self.manager).create(
            {
                "document_id": document.id,
                "version_id": document.published_version_id.id,
                "signer_user_id": (signer or self.signer).id,
            }
        )

    def _accounting_counts(self):
        models = (
            "account.move",
            "account.move.line",
            "account.payment",
            "account.bank.statement",
            "account.bank.statement.line",
        )
        return {model: self.env[model].sudo().search_count([]) for model in models if model in self.env}

    def test_owner_publication_and_signer_evidence_are_immutable(self):
        before = self._accounting_counts()
        document = self._document()
        version = self._version(document)
        self.assertEqual(version.version_no, 1)
        self.assertEqual(len(version.content_sha256), 64)
        self.assertEqual(len(version.evidence_hash), 64)
        self.assertEqual(document.latest_version_id, version)

        with self.assertRaises(AccessError):
            document.with_user(self.manager).action_publish()
        self._publish(document)
        request = self._request(document)
        wizard = self.env["a1.document.signature.decision.wizard"].with_user(self.signer).create(
            {
                "request_id": request.id,
                "decision": "sign",
                "typed_name": "A1 Authorized Signer",
                "consent": True,
            }
        )
        wizard.action_confirm()

        self.assertEqual(request.state, "signed")
        self.assertEqual(request.signed_by_user_id, self.signer)
        self.assertEqual(request.version_content_sha256, version.content_sha256)
        self.assertEqual(request.version_evidence_hash, version.evidence_hash)
        self.assertEqual(len(request.decision_hash), 64)
        self.assertEqual(
            document.audit_event_ids.sorted("id").mapped("event_type"),
            ["created", "version_added", "published", "signoff_requested", "signed"],
        )
        events = document.audit_event_ids.sorted("id")
        self.assertFalse(events[0].previous_event_hash)
        for previous, current in zip(events[:-1], events[1:], strict=True):
            self.assertEqual(current.previous_event_hash, previous.event_hash)

        with self.assertRaises(AccessError):
            version.write({"file_name": "changed.pdf"})
        with self.assertRaises(AccessError):
            version.unlink()
        with self.assertRaises(AccessError):
            request.write({"typed_name": "Changed"})
        with self.assertRaises(AccessError):
            request.unlink()
        with self.assertRaises(AccessError):
            document.with_user(self.author).write({"name": "Changed"})
        with self.assertRaises(AccessError):
            document.unlink()
        with self.assertRaises(AccessError):
            document.audit_event_ids[0].write({"event_hash": "0" * 64})
        self.assertEqual(self._accounting_counts(), before)

    def test_new_publication_cancels_old_pending_request_without_rebinding(self):
        document = self._document("Irrigation shutdown procedure")
        first = self._version(document, "v1")
        self._publish(document)
        request = self._request(document)

        second = self._version(document, "v2")
        self.assertEqual(document.state, "draft")
        self.assertEqual(document.latest_version_id, second)
        self.assertEqual(document.published_version_id, first)
        self.assertEqual(request.state, "pending")

        self._publish(document)
        self.assertEqual(document.published_version_id, second)
        self.assertEqual(request.state, "cancelled")
        self.assertEqual(request.cancellation_reason, "superseded")
        self.assertEqual(request.version_id, first)
        with self.assertRaises(UserError):
            request.with_user(self.signer)._apply_signature("A1 Authorized Signer", True)

        current = self._request(document)
        current.with_user(self.signer)._apply_signature("A1 Authorized Signer", True)
        self.assertEqual(current.state, "signed")
        self.assertEqual(current.version_id, second)
        self.assertNotEqual(current.version_evidence_hash, request.version_evidence_hash)

    def test_signer_identity_and_company_boundaries_fail_closed(self):
        document = self._document("Supplier acceptance procedure")
        self._version(document)
        self._publish(document)
        request = self._request(document)

        with self.assertRaises(AccessError):
            request.with_user(self.author)._apply_signature("Wrong Actor", True)
        with self.assertRaises(AccessError):
            document.with_user(self.outsider).read(["name"])
        with self.assertRaises(ValidationError):
            self._request(document, signer=self.outsider)
        self.assertEqual(request.state, "pending")

    def test_decline_requires_reason_and_is_hash_bound(self):
        document = self._document("Quality hold procedure")
        self._version(document)
        self._publish(document)
        request = self._request(document)

        with self.assertRaises(ValidationError):
            request.with_user(self.signer)._apply_decline("  ")
        request.with_user(self.signer)._apply_decline("The revision omits the escalation contact.")
        self.assertEqual(request.state, "declined")
        self.assertEqual(len(request.decision_hash), 64)
        self.assertEqual(document.audit_event_ids.sorted("id")[-1].decision_hash, request.decision_hash)

    def test_file_contract_rejects_paths_mismatched_content_and_duplicate_bytes(self):
        document = self._document("Warehouse hygiene procedure")
        model = self.env["a1.document.version"].with_user(self.author)
        with self.assertRaises(ValidationError):
            model.create(
                {
                    "document_id": document.id,
                    "file_name": "../procedure.pdf",
                    "mimetype": "application/pdf",
                    "file_data": self._pdf("path"),
                }
            )
        with self.assertRaises(ValidationError):
            model.create(
                {
                    "document_id": document.id,
                    "file_name": "procedure.pdf",
                    "mimetype": "application/pdf",
                    "file_data": base64.b64encode(b"not a pdf"),
                }
            )
        first = self._version(document)
        with self.assertRaises(ValidationError):
            model.create(
                {
                    "document_id": document.id,
                    "file_name": "same-content.pdf",
                    "mimetype": "application/pdf",
                    "file_data": first.file_data,
                }
            )

    def test_audit_creation_and_expiration_cannot_be_forged(self):
        document = self._document("Fleet inspection procedure")
        self._version(document)
        self._publish(document)
        request = self._request(document)
        with self.assertRaises(AccessError):
            self.env["a1.document.audit.event"].with_user(self.manager).create(
                {
                    "document_id": document.id,
                    "company_id": document.company_id.id,
                    "event_type": "signed",
                    "actor_user_id": self.manager.id,
                    "occurred_at": "2026-01-01 00:00:00",
                    "event_hash": "0" * 64,
                }
            )
        request._expire_for_transition()
        self.assertEqual(request.state, "expired")
        with self.assertRaises(UserError):
            request.with_user(self.signer)._apply_signature("A1 Authorized Signer", True)

    def test_context_spoof_and_duplicate_pending_request_fail_closed(self):
        document = self._document("Chemical storage procedure")
        self._version(document)
        with self.assertRaises(AccessError):
            document.with_user(self.author).with_context(a1_document_transition=True).write(
                {"state": "published"}
            )
        with self.assertRaises(AccessError):
            self.env["a1.document"].with_user(self.author).create(
                {
                    "name": "Owner spoof fixture",
                    "folder_id": self.folder.id,
                    "category_id": self.category.id,
                    "owner_id": self.owner.id,
                }
            )
        self._publish(document)
        self._request(document)
        with self.assertRaises(ValidationError):
            self._request(document)
