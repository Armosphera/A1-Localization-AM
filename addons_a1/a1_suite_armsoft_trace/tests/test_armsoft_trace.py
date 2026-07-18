from unittest.mock import patch

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged

from ..services.gateway_client import GatewayAmbiguousDocument, GatewayUnavailable


class FakeGatewayClient:
    def __init__(self, *, unavailable=False, ambiguous=False):
        self.calls = []
        self.unavailable = unavailable
        self.ambiguous = ambiguous

    def call(self, action, payload, *, company_id, actor_id):
        self.calls.append((action, payload, company_id, actor_id))
        if self.unavailable:
            raise GatewayUnavailable("private socket details must not escape")
        if self.ambiguous and action == "trace_document":
            raise GatewayAmbiguousDocument("source identity required")
        if action == "sync_status":
            return {
                "schema_version": 1,
                "tool": "a1.armsoft.sync_status",
                "profile_id": "synthetic-profile",
                "latest_run": {"run_id": "sync-synthetic"},
                "latest_publication": {"run_id": "sync-synthetic"},
                "latest_issue_count": 0,
                "sync_request_counts": {},
            }
        if action == "source_mode_status":
            return {
                "schema_version": 1,
                "tool": "a1.armsoft.source_mode_status",
                "profile_id": "synthetic-profile",
                "configured_mode": "database_mirror",
                "configured_mode_has_publication": True,
                "latest_request": None,
                "request_available": True,
                "request_changes_configuration": False,
                "request_stores_credentials": False,
                "request_activates_connector": False,
                "modes": [
                    {
                        "mode": mode,
                        "configured": mode == "database_mirror",
                        "requestable": mode != "database_mirror",
                        "customer_certification_required": True,
                    }
                    for mode in ("file_import", "database_mirror", "online_api", "hybrid")
                ],
            }
        if action == "request_source_mode":
            return {
                "request_id": "mode-request-synthetic",
                "requested_mode": payload["mode"],
                "created": True,
                "activation_performed": False,
                "configuration_changed": False,
                "credential_stored": False,
                "automatic_switch": False,
            }
        if action == "supplier_balances":
            return {"records": []}
        if action == "sync_now":
            return {"request_id": "request-synthetic", "queued": True, "created": True}
        if action in {"trace_supplier", "trace_document"}:
            return {"records": [], "amount_only_link_used": False, "truncated": False}
        if action == "reconcile":
            return {"run_id": "sync-synthetic", "passed": True, "results": []}
        if action == "unmapped_records":
            return {"run_id": "sync-synthetic", "issues": [], "inventory": [], "truncated": False}
        raise AssertionError(action)


@tagged("post_install", "-at_install", "a1_install", "a1_suite_armsoft_trace")
class TestA1SuiteArmsoftTrace(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        base_user = cls.env.ref("base.group_user")
        owner_group = cls.env.ref("a1_suite_armsoft_trace.group_a1_armsoft_owner")
        cls.owner = cls.env["res.users"].create(
            {
                "name": "Synthetic Armsoft Owner",
                "login": "synthetic-armsoft-owner",
                "group_ids": [Command.set([base_user.id, owner_group.id])],
            }
        )
        cls.regular = cls.env["res.users"].create(
            {
                "name": "Synthetic Armsoft Regular User",
                "login": "synthetic-armsoft-regular",
                "group_ids": [Command.set([base_user.id])],
            }
        )

    def owner_model(self):
        return self.env["res.users"].with_user(self.owner)

    def test_owner_group_is_explicit_and_every_call_binds_actor_and_company(self):
        with self.assertRaises(AccessError):
            self.env["res.users"].with_user(self.regular).a1_armsoft_sync_status()
        admin_group = self.env.ref("a1_security_lockdown.group_a1_finance_admin")
        owner_group = self.env.ref("a1_suite_armsoft_trace.group_a1_armsoft_owner")
        self.assertNotIn(owner_group, admin_group.implied_ids)

        client = FakeGatewayClient()
        with patch(
            "odoo.addons.a1_suite_armsoft_trace.models.res_users.GatewayClient",
            return_value=client,
        ):
            status = self.owner_model().a1_armsoft_sync_status()
            mode_status = self.owner_model().a1_armsoft_source_mode_status()
            self.owner_model().a1_armsoft_supplier_balances(100)
            self.owner_model().a1_armsoft_trace_supplier(
                "partner:200", 100, "balance:5211:200:-:-:AMD"
            )
            self.owner_model().a1_armsoft_trace_document("SYN-001", 100)
            self.owner_model().a1_armsoft_trace_document(
                "00000000-0000-4000-8000-000000000501", 100
            )

        self.assertEqual(status["latest_publication"]["run_id"], "sync-synthetic")
        self.assertEqual(mode_status["configured_mode"], "database_mirror")
        self.assertTrue(client.calls)
        supplier_call = next(call for call in client.calls if call[0] == "trace_supplier")
        self.assertEqual(
            supplier_call[1]["balance_key"], "balance:5211:200:-:-:AMD"
        )
        source_isn_call = next(
            call
            for call in client.calls
            if call[0] == "trace_document" and "source_isn" in call[1]
        )
        self.assertEqual(
            source_isn_call[1]["source_isn"],
            "00000000-0000-4000-8000-000000000501",
        )
        self.assertTrue(all(call[2] == self.owner.company_id.id for call in client.calls))
        self.assertTrue(all(call[3] == self.owner.id for call in client.calls))

    def test_sync_requires_explicit_confirmation_and_uses_enqueue_only_gateway(self):
        client = FakeGatewayClient()
        with patch(
            "odoo.addons.a1_suite_armsoft_trace.models.res_users.GatewayClient",
            return_value=client,
        ):
            with self.assertRaises(UserError):
                self.owner_model().a1_armsoft_sync_now(False, "manual-1")
            result = self.owner_model().a1_armsoft_sync_now(True, "manual-1")
        self.assertTrue(result["queued"])
        self.assertEqual(client.calls[0][0], "sync_now")
        self.assertEqual(client.calls[0][1], {"confirm": True, "idempotency_key": "manual-1"})

    def test_source_mode_request_requires_owner_confirmation_and_never_activates(self):
        client = FakeGatewayClient()
        with patch(
            "odoo.addons.a1_suite_armsoft_trace.models.res_users.GatewayClient",
            return_value=client,
        ):
            with self.assertRaises(UserError):
                self.owner_model().a1_armsoft_request_source_mode(
                    "online_api", False, "mode-online-1"
                )
            with self.assertRaises(UserError):
                self.owner_model().a1_armsoft_request_source_mode(
                    "unsupported", True, "mode-unsupported-1"
                )
            result = self.owner_model().a1_armsoft_request_source_mode(
                "online_api", True, "mode-online-1"
            )
            with self.assertRaises(AccessError):
                self.env["res.users"].with_user(self.regular).a1_armsoft_source_mode_status()

        self.assertEqual(result["requested_mode"], "online_api")
        self.assertFalse(result["activation_performed"])
        self.assertFalse(result["configuration_changed"])
        self.assertEqual(client.calls[-1][0], "request_source_mode")
        self.assertEqual(
            client.calls[-1][1],
            {
                "confirm": True,
                "mode": "online_api",
                "idempotency_key": "mode-online-1",
            },
        )

    def test_gateway_failure_is_value_safe_and_status_remains_readable(self):
        client = FakeGatewayClient(unavailable=True)
        with patch(
            "odoo.addons.a1_suite_armsoft_trace.models.res_users.GatewayClient",
            return_value=client,
        ):
            status = self.owner_model().a1_armsoft_sync_status()
            mode_status = self.owner_model().a1_armsoft_source_mode_status()
            with self.assertRaisesRegex(UserError, "Armsoft source trace is unavailable") as raised:
                self.owner_model().a1_armsoft_trace_supplier("partner:200", 100)
        self.assertFalse(status["available"])
        self.assertFalse(mode_status["available"])
        self.assertFalse(mode_status["request_available"])
        self.assertEqual(len(mode_status["modes"]), 4)
        self.assertNotIn("socket", str(raised.exception).lower())

    def test_ambiguous_document_number_requires_exact_source_identity(self):
        client = FakeGatewayClient(ambiguous=True)
        with patch(
            "odoo.addons.a1_suite_armsoft_trace.models.res_users.GatewayClient",
            return_value=client,
        ), self.assertRaisesRegex(UserError, "fISN"):
            self.owner_model().a1_armsoft_trace_document("SYN-001", 100)

    def test_inputs_are_bounded_before_gateway_and_no_native_finance_row_is_created(self):
        client = FakeGatewayClient()
        account_before = None
        if "account.move" in self.env.registry.models:
            account_before = self.env["account.move"].sudo().search_count([])
        with patch(
            "odoo.addons.a1_suite_armsoft_trace.models.res_users.GatewayClient",
            return_value=client,
        ):
            with self.assertRaises(UserError):
                self.owner_model().a1_armsoft_trace_document("invalid document", 100)
            with self.assertRaises(UserError):
                self.owner_model().a1_armsoft_trace_supplier("x", 100)
            with self.assertRaises(UserError):
                self.owner_model().a1_armsoft_unmapped_records(1000)
        self.assertFalse(client.calls)
        if account_before is not None:
            self.assertEqual(self.env["account.move"].sudo().search_count([]), account_before)

    def test_backend_asset_bundle_compiles(self):
        bundle = self.env["ir.qweb"]._get_asset_bundle(
            "web.assets_backend", css=True, js=False
        )
        attachments = bundle.css()

        self.assertFalse(bundle.css_errors, "\n".join(bundle.css_errors))
        self.assertTrue(attachments)
        contents = b"".join(attachment.raw or b"" for attachment in attachments)
        self.assertNotIn(b"## CSS error message ##", contents)
