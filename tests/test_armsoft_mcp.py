"""Owner-only control-plane tests for the Armsoft mirror MCP core."""

from __future__ import annotations

import json
import os
import re
import socket
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
MIRROR_ROOT = ROOT / "connectors" / "a1_armsoft_mirror"
SERVICE_ROOT = ROOT / "services" / "a1_armsoft_mcp"
sys.path.insert(0, str(MIRROR_ROOT))
sys.path.insert(0, str(SERVICE_ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from a1_armsoft_mcp import ArmsoftMirrorService, RequestDenied, RuntimePolicy  # noqa: E402
from a1_armsoft_mcp.gateway import GatewayDispatcher, _peer_uid  # noqa: E402
from a1_armsoft_mcp.labels import DisplayLabelCatalog  # noqa: E402
from a1_armsoft_mirror import MirrorContract, MirrorRepository, SyncEngine  # noqa: E402
from a1_armsoft_mirror.errors import AuthorizationError, ContractError  # noqa: E402
from test_armsoft_mirror import PURCHASE_ISN, make_bundle  # noqa: E402


class TestArmsoftMcp(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="a1-armsoft-mcp-")
        root = Path(self.temp.name)
        os.chmod(root, 0o700)
        self.repository = MirrorRepository(root / "mirror.sqlite3")
        self.contract = MirrorContract.load()
        self.result = SyncEngine(self.repository, self.contract).sync(make_bundle(self.contract))
        self.policy = RuntimePolicy(
            actor="owner-001",
            role="armsoft_owner",
            profile_id="synthetic-profile",
            allowed_profiles=frozenset({"synthetic-profile"}),
            mirror_database=root / "mirror.sqlite3",
            odoo_company_id=7,
            odoo_owner_user_ids=frozenset({23}),
            odoo_peer_uid=501,
        )
        self.service = ArmsoftMirrorService(policy=self.policy, repository=self.repository)

    def tearDown(self):
        self.temp.cleanup()

    def test_mcp_server_exposes_bounded_supplier_query_and_trace_tools(self):
        server_source = (SERVICE_ROOT / "a1_armsoft_mcp" / "server.py").read_text(encoding="utf-8")
        observed = set(re.findall(r'@server\.tool\(name="([^"]+)"', server_source))

        self.assertEqual(
            observed,
            {
                "a1.armsoft.reconcile",
                "a1.armsoft.supplier_balances",
                "a1.armsoft.sync_now",
                "a1.armsoft.sync_status",
                "a1.armsoft.trace_document",
                "a1.armsoft.trace_supplier",
                "a1.armsoft.unmapped_records",
            },
        )
        self.assertIn("return active.supplier_balances(", server_source)
        self.assertIn("return active.trace_supplier(", server_source)

    def test_owner_can_query_status_trace_reconciliation_and_unmapped(self):
        status = self.service.sync_status()
        trace = self.service.trace_document(source_isn=PURCHASE_ISN, limit=100)
        payable = self.repository.supplier_balances("synthetic-profile")[0]
        supplier_trace = self.service.trace_supplier(
            partner_key="partner:200",
            balance_key=payable["entity_key"],
            limit=100,
        )
        reconciliation = self.service.reconcile(run_id=self.result.run_id)
        unmapped = self.service.unmapped_records(limit=100)

        self.assertEqual(status["tool"], "a1.armsoft.sync_status")
        self.assertEqual(status["latest_publication"]["run_id"], self.result.run_id)
        self.assertEqual(status["cursor_count"], 18)
        self.assertTrue(status["latest_reconciliation"]["passed"])
        self.assertTrue(all("cursor_token" not in cursor for cursor in status["cursors"]))
        self.assertFalse(trace["amount_only_link_used"])
        self.assertEqual(supplier_trace["balance_key"], payable["entity_key"])
        self.assertTrue(reconciliation["passed"])
        self.assertEqual(unmapped["run_id"], self.result.run_id)
        self.assertIsNone(status["online_application_staging"])
        self.assertIsNone(status["online_application_queue"])
        self.assertIsNone(status["hybrid_trace_projection"])
        self.assertIsNone(status["hybrid_trace_publication"])
        self.assertIsNone(unmapped["online_application_staging"])
        self.assertIsNone(unmapped["hybrid_trace_projection"])
        self.assertNotIn("raw_values", str(trace))

    def test_owner_status_and_unmapped_can_include_online_application_staging(self):
        online_application = mock.Mock()
        online_queue = mock.Mock()
        hybrid_trace = mock.Mock()
        hybrid_publication = mock.Mock()
        online_application.latest_cycle.return_value = {
            "cycle_id": "online-stage-synthetic",
            "state": "quarantined",
            "publication_eligible": False,
        }
        online_application.unmapped_records.return_value = {
            "cycle_id": "online-stage-synthetic",
            "state": "quarantined",
            "records": [{"kind": "dataset", "dataset": "transactions"}],
            "publication_eligible": False,
        }
        online_queue.status.return_value = {
            "profile_id": "synthetic-profile",
            "request_counts": {"waiting": 1},
            "latest_request": {"request_id": "online-app-request-synthetic", "state": "waiting"},
            "production_cursor_present": False,
            "publication_eligible": False,
        }
        hybrid_trace.status.return_value = {
            "profile_id": "synthetic-profile",
            "candidate_count": 1,
            "latest_candidate": {"candidate_id": "hybrid-trace-synthetic"},
            "candidate_trace_cursor": "2026-07-21",
            "production_cursor_present": False,
        }
        hybrid_trace.unmapped_records.return_value = {
            "candidate_id": "hybrid-trace-synthetic",
            "records": [{"document_type": "99", "disposition": "sql-journal-only"}],
            "total": 1,
            "truncated": False,
            "production_publication_eligible": False,
        }
        hybrid_publication.status.return_value = {
            "profile_id": "synthetic-profile",
            "publication_count": 1,
            "latest_publication": {"publication_id": "hybrid-publication-synthetic"},
            "production_trace_cursor": "2026-07-21",
            "financial_source": "authoritative_sql_mirror",
            "online_projection": "trace_only",
            "native_odoo_accounting_writes": False,
        }
        service = ArmsoftMirrorService(
            policy=self.policy,
            repository=self.repository,
            online_application_repository=online_application,
            online_application_queue_repository=online_queue,
            hybrid_trace_repository=hybrid_trace,
            hybrid_publication_repository=hybrid_publication,
        )

        status = service.sync_status()
        unmapped = service.unmapped_records(limit=25)

        self.assertEqual(
            status["online_application_staging"]["cycle_id"],
            "online-stage-synthetic",
        )
        self.assertFalse(status["online_application_staging"]["publication_eligible"])
        self.assertEqual(status["online_application_queue"]["request_counts"], {"waiting": 1})
        self.assertFalse(status["online_application_queue"]["publication_eligible"])
        self.assertEqual(status["hybrid_trace_projection"]["candidate_trace_cursor"], "2026-07-21")
        self.assertFalse(status["hybrid_trace_projection"]["production_cursor_present"])
        self.assertEqual(status["hybrid_trace_publication"]["production_trace_cursor"], "2026-07-21")
        self.assertIn("online-stage-synthetic", service._result_ids(status))
        self.assertIn("hybrid-trace-synthetic", service._result_ids(status))
        self.assertIn("hybrid-publication-synthetic", service._result_ids(status))
        self.assertEqual(
            unmapped["online_application_staging"]["records"][0]["dataset"],
            "transactions",
        )
        self.assertEqual(
            unmapped["hybrid_trace_projection"]["records"][0]["disposition"],
            "sql-journal-only",
        )
        online_application.latest_cycle.assert_called_once_with("synthetic-profile")
        online_queue.status.assert_called_once_with(profile_id="synthetic-profile")
        online_application.unmapped_records.assert_called_once_with(
            "synthetic-profile",
            limit=25,
        )
        hybrid_trace.status.assert_called_once_with("synthetic-profile")
        hybrid_trace.unmapped_records.assert_called_once_with("synthetic-profile", limit=25)
        hybrid_publication.status.assert_called_once_with("synthetic-profile")

    def test_document_trace_can_include_bounded_hybrid_item_projection(self):
        hybrid_trace = mock.Mock()
        hybrid_publication = mock.Mock()
        hybrid_trace.trace_document.return_value = {
            "candidate_id": "hybrid-trace-synthetic",
            "document_isn": PURCHASE_ISN,
            "document_type": "8",
            "disposition": "exact-trace-required",
            "line_entity_keys": [f"invoice_line:{PURCHASE_ISN}:1"],
            "production_publication_eligible": False,
        }
        hybrid_publication.trace_document.return_value = {
            "publication_id": "hybrid-publication-synthetic",
            "candidate_id": "hybrid-trace-synthetic",
            "document_isn": PURCHASE_ISN,
            "document_type": "8",
            "production_publication_eligible": True,
            "financial_source": "authoritative_sql_mirror",
            "online_projection": "trace_only",
        }
        service = ArmsoftMirrorService(
            policy=self.policy,
            repository=self.repository,
            hybrid_trace_repository=hybrid_trace,
            hybrid_publication_repository=hybrid_publication,
        )

        result = service.trace_document(source_isn=PURCHASE_ISN, limit=100)

        self.assertEqual(result["hybrid_trace"]["candidate_id"], "hybrid-trace-synthetic")
        self.assertFalse(result["hybrid_trace"]["production_publication_eligible"])
        self.assertEqual(
            result["hybrid_trace_publication"]["publication_id"],
            "hybrid-publication-synthetic",
        )
        self.assertEqual(result["hybrid_trace_publication"]["online_projection"], "trace_only")
        hybrid_trace.trace_document.assert_called_once_with(
            "synthetic-profile",
            document_isn=PURCHASE_ISN,
        )
        hybrid_publication.trace_document.assert_called_once_with(
            "synthetic-profile",
            document_isn=PURCHASE_ISN,
        )

    def test_sync_now_requires_confirmation_and_only_enqueues_idempotently(self):
        with self.assertRaises(RequestDenied):
            self.service.sync_now(confirm=False, idempotency_key="daily-2026-07-15")

        first = self.service.sync_now(confirm=True, idempotency_key="daily-2026-07-15")
        replay = self.service.sync_now(confirm=True, idempotency_key="daily-2026-07-15")

        self.assertTrue(first["queued"])
        self.assertTrue(first["created"])
        self.assertFalse(first["bulk_fetch_started_inline"])
        self.assertFalse(first["approval_performed"])
        self.assertEqual(first["request_id"], replay["request_id"])
        self.assertFalse(replay["created"])

    def test_source_mode_request_is_immutable_idempotent_and_never_activates(self):
        status = self.service.source_mode_status()

        self.assertEqual(status["configured_mode"], "database_mirror")
        self.assertTrue(status["configured_mode_has_publication"])
        self.assertIsNone(status["latest_request"])
        self.assertTrue(status["request_available"])
        self.assertFalse(status["request_changes_configuration"])
        self.assertFalse(status["request_stores_credentials"])
        self.assertFalse(status["request_activates_connector"])
        self.assertEqual(
            {item["mode"] for item in status["modes"]},
            {"file_import", "database_mirror", "online_api", "hybrid"},
        )

        first = self.service.request_source_mode(
            confirm=True,
            mode="online_api",
            idempotency_key="mode-online-2026-07-18",
        )
        replay = self.service.request_source_mode(
            confirm=True,
            mode="online_api",
            idempotency_key="mode-online-2026-07-18",
        )

        self.assertTrue(first["created"])
        self.assertFalse(replay["created"])
        self.assertEqual(first["request_id"], replay["request_id"])
        self.assertEqual(first["requested_mode"], "online_api")
        self.assertFalse(first["activation_performed"])
        self.assertFalse(first["configuration_changed"])
        self.assertFalse(first["credential_stored"])
        self.assertFalse(first["automatic_switch"])
        self.assertEqual(
            self.service.source_mode_status()["latest_request"]["request_id"],
            first["request_id"],
        )
        with self.assertRaises(RequestDenied):
            self.service.request_source_mode(
                confirm=True,
                mode="hybrid",
                idempotency_key="mode-online-2026-07-18",
            )
        with self.assertRaises(RequestDenied):
            self.service.request_source_mode(
                confirm=True,
                mode="database_mirror",
                idempotency_key="already-configured",
            )
        with self.assertRaises(RequestDenied):
            self.service.request_source_mode(
                confirm=False,
                mode="file_import",
                idempotency_key="not-confirmed",
            )

        with self.repository._connect() as connection:
            requests = connection.execute(
                "SELECT * FROM audit_events WHERE action='a1.armsoft.request_source_mode' AND outcome='allowed'"
            ).fetchall()
        self.assertEqual(len(requests), 1)
        self.assertNotIn("mode-online-2026-07-18", str(dict(requests[0])))
        self.assertNotIn("credential", str(dict(requests[0])).casefold())

    def test_runtime_policy_denies_non_owner_network_and_cross_profile(self):
        base = {
            "A1_MCP_ACTOR": "owner-001",
            "A1_MCP_ROLE": "armsoft_owner",
            "A1_ARMSOFT_PROFILE": "synthetic-profile",
            "A1_ARMSOFT_ALLOWED_PROFILES": "synthetic-profile",
            "A1_ARMSOFT_MIRROR_DB": str(self.policy.mirror_database),
            "A1_MCP_TRANSPORT": "stdio",
            "A1_ARMSOFT_ODOO_COMPANY_ID": "7",
            "A1_ARMSOFT_ODOO_OWNER_USER_IDS": "23",
            "A1_ARMSOFT_ODOO_PEER_UID": "501",
        }
        valid = RuntimePolicy.from_env(base)
        self.assertEqual(valid.profile_id, "synthetic-profile")
        self.assertIsNone(valid.online_application_database)
        self.assertIsNone(valid.online_application_queue_database)
        self.assertIsNone(valid.hybrid_trace_database)
        self.assertIsNone(valid.hybrid_publication_database)

        with self.assertRaises(AuthorizationError):
            RuntimePolicy.from_env({**base, "A1_MCP_ROLE": "viewer"})
        with self.assertRaises(AuthorizationError):
            RuntimePolicy.from_env({**base, "A1_ARMSOFT_ALLOWED_PROFILES": "other-profile"})
        with self.assertRaises(ContractError):
            RuntimePolicy.from_env({**base, "A1_MCP_NETWORK_EXPOSED": "true"})
        with self.assertRaises(ContractError):
            RuntimePolicy.from_env({**base, "A1_ARMSOFT_WRITE_ENABLED": "true"})
        with self.assertRaises(ContractError):
            RuntimePolicy.from_env({key: value for key, value in base.items() if key != "A1_ARMSOFT_ODOO_PEER_UID"})
        with self.assertRaises(ContractError):
            RuntimePolicy.from_env({**base, "A1_ARMSOFT_ONLINE_APPLICATION_DB": "/tmp/application.sqlite3"})
        with self.assertRaises(ContractError):
            RuntimePolicy.from_env({**base, "A1_ARMSOFT_HYBRID_TRACE_DB": "relative.sqlite3"})
        trace_path = str(Path(self.temp.name) / "hybrid.sqlite3")
        with self.assertRaises(ContractError):
            RuntimePolicy.from_env({**base, "A1_ARMSOFT_HYBRID_PUBLICATION_DB": trace_path})
        with self.assertRaises(ContractError):
            RuntimePolicy.from_env(
                {
                    **base,
                    "A1_ARMSOFT_HYBRID_TRACE_DB": trace_path,
                    "A1_ARMSOFT_HYBRID_PUBLICATION_DB": str(Path(self.temp.name) / "other.sqlite3"),
                }
            )
        shared = RuntimePolicy.from_env(
            {
                **base,
                "A1_ARMSOFT_HYBRID_TRACE_DB": trace_path,
                "A1_ARMSOFT_HYBRID_PUBLICATION_DB": trace_path,
            }
        )
        self.assertEqual(shared.hybrid_trace_database, shared.hybrid_publication_database)

    def test_gateway_reads_kernel_authenticated_peer_uid(self):
        left, right = socket.socketpair()
        try:
            self.assertEqual(_peer_uid(left), os.getuid())
        finally:
            left.close()
            right.close()

    def test_gateway_binds_company_and_odoo_actor_and_rejects_cross_company(self):
        dispatcher = GatewayDispatcher(self.service)
        request = {
            "protocol_version": 1,
            "request_id": "gateway-request-001",
            "action": "trace_document",
            "actor_id": 23,
            "company_id": 7,
            "payload": {"source_isn": PURCHASE_ISN, "limit": 20},
        }

        result = dispatcher.dispatch(request, peer_uid=501)
        payable = self.repository.supplier_balances("synthetic-profile")[0]
        supplier_result = dispatcher.dispatch(
            {
                **request,
                "request_id": "gateway-request-balance-001",
                "action": "trace_supplier",
                "payload": {
                    "partner_key": "partner:200",
                    "balance_key": payable["entity_key"],
                    "limit": 20,
                },
            },
            peer_uid=501,
        )
        mode_status = dispatcher.dispatch(
            {
                **request,
                "request_id": "gateway-mode-status-001",
                "action": "source_mode_status",
                "payload": {},
            },
            peer_uid=501,
        )
        mode_request = dispatcher.dispatch(
            {
                **request,
                "request_id": "gateway-mode-request-001",
                "action": "request_source_mode",
                "payload": {
                    "confirm": True,
                    "mode": "file_import",
                    "idempotency_key": "gateway-mode-file-001",
                },
            },
            peer_uid=501,
        )

        self.assertTrue(result["ok"])
        self.assertFalse(result["result"]["amount_only_link_used"])
        self.assertEqual(supplier_result["result"]["balance_key"], payable["entity_key"])
        self.assertEqual(mode_status["result"]["configured_mode"], "database_mirror")
        self.assertEqual(mode_request["result"]["requested_mode"], "file_import")
        self.assertFalse(mode_request["result"]["activation_performed"])
        with self.assertRaises(AuthorizationError):
            dispatcher.dispatch(
                {**request, "request_id": "gateway-request-002", "company_id": 8},
                peer_uid=501,
            )
        with self.assertRaises(AuthorizationError):
            dispatcher.dispatch(
                {**request, "request_id": "gateway-request-003", "actor_id": 24},
                peer_uid=501,
            )
        with self.assertRaises(AuthorizationError):
            dispatcher.dispatch(
                {**request, "request_id": "gateway-request-004"},
                peer_uid=502,
            )
        with self.repository._connect() as connection:
            gateway_audit = connection.execute(
                "SELECT actor, action, outcome FROM audit_events "
                "WHERE action='a1.armsoft.gateway.trace_document' ORDER BY occurred_at, rowid"
            ).fetchall()
        self.assertIn(
            ("odoo-user-23", "allowed"),
            {(row["actor"], row["outcome"]) for row in gateway_audit},
        )
        self.assertIn(
            ("odoo-user-24", "denied"),
            {(row["actor"], row["outcome"]) for row in gateway_audit},
        )

    def test_audit_is_append_only_and_value_redacted(self):
        self.service.trace_document(source_isn=PURCHASE_ISN, limit=20)
        with self.repository._connect() as connection:
            audit = connection.execute("SELECT * FROM audit_events ORDER BY occurred_at").fetchall()
        self.assertEqual(len(audit), 1)
        self.assertEqual(audit[0]["action"], "a1.armsoft.trace_document")
        self.assertNotIn("Synthetic supplier", str(dict(audit[0])))
        self.assertNotIn("SYN-001", str(dict(audit[0])))
        with self.assertRaises(sqlite3.IntegrityError), self.repository._connect() as connection:
            connection.execute("UPDATE audit_events SET outcome='changed'")

    def test_unexpected_service_failure_is_denied_and_audited_without_values(self):
        with (
            mock.patch.object(
                self.repository,
                "trace_document",
                side_effect=RuntimeError("sensitive source value"),
            ),
            self.assertRaises(RuntimeError),
        ):
            self.service.trace_document(document_number="SYN-001", limit=20)
        with self.repository._connect() as connection:
            audit = connection.execute("SELECT * FROM audit_events WHERE action='a1.armsoft.trace_document'").fetchall()
        self.assertEqual(len(audit), 1)
        self.assertEqual(audit[0]["outcome"], "denied")
        self.assertEqual(audit[0]["reason_code"], "RuntimeError")
        self.assertNotIn("sensitive source value", str(dict(audit[0])))

    def test_hash_bound_display_labels_enrich_reads_without_changing_source_values(self):
        entities = self.repository.current_entities("synthetic-profile")
        material = next(item for item in entities if item["entity_type"] == "material")
        source_material_name = material["payload"]["name"]
        partner = next(item for item in entities if item["entity_type"] == "partner")
        unit = next(item for item in entities if item["entity_type"] == "unit")
        path = Path(self.temp.name) / "display-labels.json"
        path.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "profile_id": "synthetic-profile",
                    "approval_sha256": "a" * 64,
                    "labels": [
                        {
                            "entity_type": item["entity_type"],
                            "entity_key": item["entity_key"],
                            "source_content_sha256": item["content_sha256"],
                            "locale": "en_US",
                            "label": label,
                        }
                        for item, label in (
                            (material, "Localized item"),
                            (partner, "Localized supplier"),
                            (unit, "box"),
                        )
                    ],
                }
            ),
            encoding="utf-8",
        )
        os.chmod(path, 0o600)
        labels = DisplayLabelCatalog.load(path, profile_id="synthetic-profile")
        service = ArmsoftMirrorService(
            policy=self.policy,
            repository=self.repository,
            labels=labels,
        )

        trace = service.trace_document(
            source_isn=PURCHASE_ISN,
            limit=100,
            locale="en_US",
        )
        balances = service.supplier_balances(limit=100, locale="en_US")
        line = next(item for item in trace["records"] if item["entity_type"] == "invoice_line")
        raw_material = next(item for item in trace["records"] if item["entity_type"] == "material")

        self.assertEqual(line["item_display_label"], "Localized item")
        self.assertEqual(line["unit_display_label"], "box")
        self.assertEqual(raw_material["display_label"], "Localized item")
        self.assertEqual(raw_material["payload"]["name"], source_material_name)
        self.assertTrue(trace["source_values_unchanged"])
        self.assertIn(
            "Localized supplier",
            {item.get("partner_display_label") for item in balances["records"]},
        )


if __name__ == "__main__":
    unittest.main()
