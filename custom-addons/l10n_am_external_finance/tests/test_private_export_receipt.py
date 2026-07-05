# Part of l10n_am_external_finance. See LICENSE for copyright/license details.

import base64
import json
from datetime import date

from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am_external_finance")
class TestExternalPrivateExportReceipt(TransactionCase):
    """Verify Armosphera private export receipts are no-row operator evidence."""

    def _private_preflight_packet(self, **overrides):
        packet = {
            "schema": "odoo_armenia_armosphera_private_export_preflight.v1",
            "generated_at": "2026-07-04T13:30:00+00:00",
            "dataset_owner": "Armosphera LLC",
            "source_family": "armenian_software",
            "canonical_export_request_path": "docs/odoo-armenia-armosphera-canonical-export-request-latest.json",
            "canonical_export_request_ready": True,
            "canonical_production_status": "blocked_until_private_exports_preflight_and_review_pass",
            "preflight_status": "private_exports_ready_for_guarded_import_review",
            "private_evidence_location": "private/armosphera-llc-tb-gl/",
            "private_evidence_directory": {
                "location": "private/armosphera-llc-tb-gl/",
                "location_is_gitignored": True,
                "directory_exists": True,
                "directory_is_directory": True,
                "top_level_file_count": 2,
                "canonical_trial_balance_candidate_count": 1,
                "canonical_general_ledger_candidate_count": 1,
                "canonical_pair_candidate_ready": True,
                "status": "canonical_pair_candidates_present",
                "next_action_code": "run_private_preflight_with_explicit_paths",
                "create_directory_command": 'mkdir -p "$ODOO_ARMENIA_ROOT/private/armosphera-llc-tb-gl"',
                "stores_directory_path": False,
                "stores_file_names": False,
                "stores_file_hashes": False,
                "reads_file_bodies": False,
                "stores_source_rows": False,
                "stores_row_values": False,
                "stores_numeric_totals": False,
                "stores_partner_names": False,
            },
            "period": {
                "period_start": "2026-07-01",
                "period_end": "2026-07-31",
                "required_for_sample_preflight": True,
            },
            "summary": {
                "required_file_count": 2,
                "supplied_file_count": 2,
                "missing_file_count": 0,
                "header_ready_count": 2,
                "sample_ready_count": 2,
                "can_proceed_to_guarded_import_review": True,
                "can_import_now": False,
                "can_clear_freshness_gate": False,
                "can_publish_reports": False,
                "can_post_journals": False,
            },
            "private_export_slots": {
                "trial_balance": {
                    "supplied": True,
                    "status": "ready_for_guarded_import_review",
                    "file_metadata": {
                        "stored_full_path": False,
                        "stored_file_name": True,
                        "file_name": "private-armosphera-tb.csv",
                    },
                },
                "general_ledger": {
                    "supplied": True,
                    "status": "ready_for_guarded_import_review",
                    "file_metadata": {
                        "stored_full_path": False,
                        "stored_file_name": True,
                        "file_name": "private-armosphera-gl.csv",
                    },
                },
            },
            "safety": {
                "public_pending_receipt": False,
                "reads_private_files": True,
                "stores_full_private_paths": False,
                "stores_private_file_names": True,
                "stores_private_file_hashes": False,
                "stores_source_rows": False,
                "renders_source_rows": False,
                "stores_row_values": False,
                "stores_numeric_totals": False,
                "stores_partner_names": False,
                "creates_odoo_records": False,
                "creates_source_intake": False,
                "creates_source_profile": False,
                "creates_mappings": False,
                "creates_import_runs": False,
                "creates_import_batches": False,
                "creates_import_lines": False,
                "imports_source_rows": False,
                "publishes_reports": False,
                "posts_journals": False,
                "calls_external_services": False,
                "calls_ai_models": False,
                "clears_external_freshness_gate": False,
                "production_ready": False,
            },
        }
        for key, value in overrides.items():
            if isinstance(value, dict) and isinstance(packet.get(key), dict):
                packet[key].update(value)
            else:
                packet[key] = value
        return packet

    def _encoded_packet(self, packet):
        return base64.b64encode(json.dumps(packet).encode("utf-8"))

    def _public_validation_packet(self, **overrides):
        packet = {
            "schema": "odoo_armenia_private_review_receipt_validation.v1",
            "validated_at": "2026-07-05T09:00:00+00:00",
            "payload_hash": "abc123publicpayload",
            "payload_path": "docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.json",
            "source_template_schema": "odoo_armenia_private_review_receipt_template.v1",
            "source_template_generated_at": "2026-07-05T08:59:00+00:00",
            "source_contract_schema": "odoo_armenia_private_review_receipt_contract.v1",
            "source_contract_status": "ready_for_private_receipt_authoring",
            "source_placement_status": "ready_for_private_evidence_collection",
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
            "receipts": [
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
                    "missing_public_receipt_field_keys": ["private_review_completed"],
                    "receipt_status": "receipt_values_present_but_not_ready",
                    "receipt_ready": False,
                    "can_clear_gate_from_validation": False,
                },
            ],
            "safety": {
                "read_only": True,
                "metadata_only": True,
                "payload_hash_only": True,
                "does_not_echo_receipt_values": True,
                "stores_filled_receipt_values": False,
                "stores_private_file_paths": False,
                "stores_private_file_names": False,
                "stores_private_hashes": False,
                "stores_source_headers": False,
                "stores_source_rows": False,
                "stores_amounts_or_totals": False,
                "stores_partner_names": False,
                "stores_taxpayer_identifiers": False,
                "stores_credentials": False,
                "stores_certificates": False,
                "stores_private_keys": False,
                "imports_files": False,
                "connects_to_odoo": False,
                "creates_odoo_records": False,
                "clears_owner_gates": False,
                "approves_chart": False,
                "approves_tax_mapping": False,
                "files_tax_returns": False,
                "signs_or_submits_einvoices": False,
                "publishes_reports": False,
                "posts_journals": False,
                "calls_taxservice": False,
                "calls_external_services": False,
                "calls_ai_models": False,
            },
        }
        for key, value in overrides.items():
            if isinstance(value, dict) and isinstance(packet.get(key), dict):
                packet[key].update(value)
            else:
                packet[key] = value
        return packet

    def _csv_payload(self, text):
        return base64.b64encode(text.encode("utf-8-sig"))

    def test_seeded_armosphera_canonical_export_request_is_ready_and_safe(self):
        request = self.env.ref(
            "l10n_am_external_finance.external_canonical_export_request_armosphera"
        )

        self.assertEqual(request.dataset_owner, "Armosphera LLC")
        self.assertEqual(request.profile_id.source_family, "armenian_software")
        self.assertEqual(request.source_family, "armenian_software")
        self.assertEqual(request.import_mode, "both")
        self.assertEqual(request.request_status, "ready_for_source_system_export")
        self.assertEqual(
            request.production_status,
            "blocked_until_private_exports_preflight_and_review_pass",
        )
        self.assertIn("canonical-export-request", request.canonical_export_request_path)
        self.assertIn("canonical-trial-balance-template", request.trial_balance_template_path)
        self.assertIn("canonical-general-ledger-template", request.general_ledger_template_path)
        self.assertEqual(request.private_evidence_location, "private/armosphera-llc-tb-gl/")
        self.assertIn("odoo_armosphera_private_export_preflight.py", request.private_preflight_command_template)
        self.assertIn("$PRIVATE_TB_CSV", request.private_preflight_command_template)
        self.assertIn("$PRIVATE_GL_CSV", request.private_preflight_command_template)
        self.assertIn("--period-start YYYY-MM-DD", request.private_preflight_command_template)
        self.assertEqual(request.trial_balance_filename_pattern, "armosphera_llc_trial_balance_YYYY-MM-DD.csv")
        self.assertEqual(request.general_ledger_filename_pattern, "armosphera_llc_general_ledger_YYYY-MM-DD.csv")
        self.assertEqual(
            request.pilot_period_recommendation_path,
            "docs/odoo-armenia-armosphera-pilot-period-recommendation-latest.json",
        )
        self.assertEqual(request.recommended_period_policy, "latest_fully_closed_calendar_month")
        self.assertEqual(request.recommended_period_status, "recommended_closed_period_selected")
        self.assertEqual(request.recommended_period_label, "2026-06")
        self.assertEqual(request.recommended_period_start, date(2026, 6, 1))
        self.assertEqual(request.recommended_period_end, date(2026, 6, 30))
        self.assertEqual(request.trial_balance_recommended_file_name, "armosphera_llc_trial_balance_2026-06-30.csv")
        self.assertEqual(request.general_ledger_recommended_file_name, "armosphera_llc_general_ledger_2026-06-30.csv")
        self.assertIn("--period-start 2026-06-01", request.period_prefilled_private_preflight_command)
        self.assertIn("--period-end 2026-06-30", request.period_prefilled_private_preflight_command)
        self.assertEqual(request.expected_file_format, "CSV")
        self.assertEqual(request.expected_delimiter, ",")
        self.assertEqual(request.expected_encoding, "UTF-8")
        self.assertTrue(request.requires_closed_period)
        self.assertEqual(request.trial_balance_required_header_count, 8)
        self.assertEqual(request.general_ledger_required_header_count, 10)
        self.assertEqual(request.required_file_count, 2)
        self.assertFalse(request.stores_source_rows)
        self.assertFalse(request.stores_row_values)
        self.assertFalse(request.stores_numeric_totals)
        self.assertFalse(request.stores_partner_names)
        self.assertFalse(request.can_import_now)
        self.assertFalse(request.can_clear_freshness_gate)
        self.assertFalse(request.can_publish_reports)
        self.assertFalse(request.can_post_journals)
        self.assertIn("source accounting system", request.next_action)
        self.assertIn("Read-only", request.safety_message)

        profile_action = request.action_open_source_profile()
        receipts_action = request.action_open_private_export_receipts()
        self.assertEqual(profile_action["res_model"], "l10n_am.external.source.profile")
        self.assertEqual(profile_action["res_id"], request.profile_id.id)
        self.assertEqual(receipts_action["res_model"], "l10n_am.external.private.export.receipt")
        self.assertEqual(receipts_action["domain"], [("canonical_export_request_id", "=", request.id)])

    def test_seeded_armosphera_receipt_is_pending_and_safe(self):
        receipt = self.env.ref(
            "l10n_am_external_finance.external_private_export_receipt_armosphera_pending"
        )

        self.assertEqual(receipt.dataset_owner, "Armosphera LLC")
        self.assertEqual(receipt.source_family, "armenian_software")
        self.assertEqual(receipt.import_mode, "both")
        self.assertEqual(receipt.receipt_status, "waiting_for_private_exports")
        self.assertEqual(receipt.profile_id.source_family, "armenian_software")
        self.assertEqual(
            receipt.canonical_export_request_id,
            self.env.ref("l10n_am_external_finance.external_canonical_export_request_armosphera"),
        )
        self.assertEqual(receipt.required_file_count, 2)
        self.assertEqual(receipt.supplied_file_count, 0)
        self.assertEqual(receipt.missing_file_count, 2)
        self.assertEqual(receipt.header_ready_count, 0)
        self.assertEqual(receipt.sample_ready_count, 0)
        self.assertFalse(receipt.can_proceed_to_guarded_import_review)
        self.assertFalse(receipt.can_import_now)
        self.assertFalse(receipt.can_clear_freshness_gate)
        self.assertFalse(receipt.can_publish_reports)
        self.assertFalse(receipt.can_post_journals)
        self.assertEqual(receipt.odoo_pair_preflight_status, "waiting_for_odoo_pair_preflight")
        self.assertFalse(receipt.odoo_pair_preflight_ready)
        self.assertEqual(receipt.odoo_pair_preflight_header_ready_count, 0)
        self.assertEqual(receipt.odoo_pair_preflight_sample_ready_count, 0)
        self.assertEqual(receipt.odoo_pair_preflight_error_count, 0)
        self.assertEqual(receipt.odoo_pair_preflight_warning_count, 0)
        self.assertIn("not run", receipt.odoo_pair_preflight_summary)
        self.assertTrue(receipt.public_pending_receipt)
        self.assertFalse(receipt.reads_private_files)
        self.assertFalse(receipt.stores_full_private_paths)
        self.assertFalse(receipt.stores_private_file_names)
        self.assertFalse(receipt.stores_private_file_hashes)
        self.assertFalse(receipt.stores_source_rows)
        self.assertFalse(receipt.stores_row_values)
        self.assertFalse(receipt.stores_numeric_totals)
        self.assertFalse(receipt.stores_partner_names)
        self.assertIn("canonical-export-request", receipt.canonical_export_request_path)
        self.assertIn("private-export-preflight", receipt.preflight_json_path)
        self.assertEqual(receipt.private_evidence_location, "private/armosphera-llc-tb-gl/")
        self.assertIn("odoo_armosphera_private_export_preflight.py", receipt.private_preflight_command_template)
        self.assertIn("$PRIVATE_TB_CSV", receipt.private_preflight_command_template)
        self.assertIn("$PRIVATE_GL_CSV", receipt.private_preflight_command_template)
        self.assertIn("--json-out", receipt.private_preflight_command_template)
        self.assertEqual(
            receipt.public_receipt_bridge_path,
            "docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.json",
        )
        self.assertEqual(
            receipt.public_receipt_bridge_markdown_path,
            "docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.md",
        )
        self.assertEqual(
            receipt.public_receipt_validation_path,
            "docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.json",
        )
        self.assertEqual(
            receipt.public_receipt_validation_markdown_path,
            "docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.md",
        )
        self.assertIn("odoo_private_review_receipt_validate.py", receipt.public_receipt_validation_command_template)
        self.assertIn("armosphera-private-preflight-receipt-bridge-latest.json", receipt.public_receipt_validation_command_template)
        self.assertNotIn("$PRIVATE_TB_CSV", receipt.public_receipt_validation_command_template)
        self.assertNotIn("$PRIVATE_GL_CSV", receipt.public_receipt_validation_command_template)
        self.assertEqual(receipt.public_receipt_bridge_status, "waiting_for_private_preflight")
        self.assertEqual(receipt.public_receipt_validation_route_status, "waiting_for_private_preflight")
        self.assertIn("private preflight", receipt.public_receipt_route_next_action)
        self.assertEqual(receipt.public_validation_import_status, "waiting_for_public_validation")
        self.assertFalse(receipt.public_validation_status_code)
        self.assertFalse(receipt.public_validation_payload_hash)
        self.assertEqual(receipt.public_validation_receipt_count, 0)
        self.assertEqual(receipt.public_validation_filled_field_count, 0)
        self.assertEqual(receipt.public_validation_missing_value_count, 0)
        self.assertEqual(receipt.public_validation_clearable_gate_count, 0)
        self.assertFalse(receipt.public_validation_production_ready)
        self.assertIn("public aggregate", receipt.public_validation_next_action)
        self.assertEqual(receipt.private_evidence_directory_status, "waiting_for_canonical_pair_files")
        self.assertEqual(receipt.private_evidence_directory_next_action_code, "place_canonical_private_exports")
        self.assertTrue(receipt.private_evidence_directory_exists)
        self.assertTrue(receipt.private_evidence_directory_is_directory)
        self.assertTrue(receipt.private_evidence_directory_gitignored)
        self.assertEqual(receipt.private_evidence_directory_file_count, 0)
        self.assertEqual(receipt.canonical_trial_balance_candidate_count, 0)
        self.assertEqual(receipt.canonical_general_ledger_candidate_count, 0)
        self.assertFalse(receipt.canonical_pair_candidate_ready)
        self.assertIn("armosphera-llc-tb-gl", receipt.private_evidence_directory_command)
        self.assertEqual(receipt.next_action_code, "export_canonical_pair")

        profile = receipt.profile_id
        profile.invalidate_recordset()
        self.assertEqual(profile.current_dataset_owner, "Armosphera LLC")
        self.assertEqual(
            profile.current_dataset_description,
            "Armosphera LLC trial balance and general ledger",
        )
        self.assertEqual(profile.current_dataset_receipt_status, "waiting_for_private_exports")
        self.assertEqual(profile.current_dataset_next_action_code, "export_canonical_pair")
        self.assertEqual(profile.current_dataset_required_file_count, 2)
        self.assertEqual(profile.current_dataset_supplied_file_count, 0)
        self.assertEqual(profile.current_dataset_missing_file_count, 2)
        self.assertEqual(profile.current_dataset_private_evidence_location, "private/armosphera-llc-tb-gl/")
        self.assertFalse(profile.current_dataset_ready_for_guarded_import_review)
        self.assertFalse(profile.current_dataset_can_clear_freshness_gate)
        self.assertFalse(profile.current_dataset_can_post_journals)
        self.assertIn("Public pending receipt", profile.current_dataset_safety_message)

        request_lines = self.env["l10n_am.external.private.export.request.line"].search([
            ("receipt_id", "=", receipt.id),
        ])
        self.assertEqual(set(request_lines.mapped("import_kind")), {"trial_balance", "general_ledger"})
        self.assertEqual(len(request_lines), 2)
        self.assertEqual(set(request_lines.mapped("slot_status")), {"pending_private_export"})
        self.assertEqual(set(request_lines.mapped("line_next_action_code")), {"export_private_file"})
        self.assertEqual(set(request_lines.mapped("slot_specific_status_known")), {True})
        for line in request_lines:
            self.assertEqual(line.dataset_owner, "Armosphera LLC")
            self.assertEqual(line.receipt_id, receipt)
            self.assertEqual(line.canonical_export_request_id, receipt.canonical_export_request_id)
            self.assertEqual(line.profile_id, receipt.profile_id)
            self.assertIn("armosphera_llc_", line.expected_file_name_pattern)
            self.assertIn("YYYY-MM-DD.csv", line.expected_file_name_pattern)
            self.assertGreater(line.required_header_count, 0)
            self.assertEqual(line.expected_file_format, "CSV")
            self.assertEqual(line.expected_delimiter, ",")
            self.assertEqual(line.expected_encoding, "UTF-8")
            self.assertTrue(line.requires_closed_period)
            self.assertFalse(line.supplied_file)
            self.assertFalse(line.header_ready)
            self.assertFalse(line.sample_ready)
            self.assertFalse(line.safe_to_open_pair_preflight)
            self.assertFalse(line.safe_to_open_pair_import)
            self.assertFalse(line.reads_private_files)
            self.assertFalse(line.stores_full_private_paths)
            self.assertFalse(line.stores_private_file_names)
            self.assertFalse(line.stores_private_file_hashes)
            self.assertFalse(line.stores_source_rows)
            self.assertFalse(line.stores_row_values)
            self.assertFalse(line.stores_numeric_totals)
            self.assertFalse(line.stores_partner_names)
            self.assertFalse(line.creates_import_runs)
            self.assertFalse(line.creates_import_batches)
            self.assertFalse(line.creates_import_lines)
            self.assertFalse(line.can_import_now)
            self.assertFalse(line.can_clear_freshness_gate)
            self.assertFalse(line.can_publish_reports)
            self.assertFalse(line.can_post_journals)
            self.assertFalse(line.automatic_fetch_enabled)

        action = receipt.action_open_private_export_request_lines()
        self.assertEqual(action["res_model"], "l10n_am.external.private.export.request.line")
        self.assertEqual(action["domain"], [("receipt_id", "=", receipt.id)])
        line_action = request_lines[0].action_open_receipt()
        self.assertEqual(line_action["res_model"], "l10n_am.external.private.export.receipt")
        self.assertEqual(line_action["res_id"], receipt.id)
        current_request_action = profile.action_open_current_dataset_canonical_export_request()
        current_receipt_action = profile.action_open_current_dataset_private_export_receipt()
        self.assertEqual(current_request_action["res_model"], "l10n_am.external.canonical.export.request")
        self.assertEqual(current_request_action["res_id"], receipt.canonical_export_request_id.id)
        self.assertEqual(current_receipt_action["res_model"], "l10n_am.external.private.export.receipt")
        self.assertEqual(current_receipt_action["res_id"], receipt.id)

    def test_private_export_file_request_navigation_is_noop(self):
        receipt = self.env.ref(
            "l10n_am_external_finance.external_private_export_receipt_armosphera_pending"
        )
        request_line = self.env["l10n_am.external.private.export.request.line"].search([
            ("receipt_id", "=", receipt.id),
        ], limit=1)
        before = {
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }

        receipt_action = request_line.action_open_receipt()
        request_action = request_line.action_open_canonical_export_request()
        profile_action = request_line.action_open_source_profile()
        pair_action = request_line.action_open_pair_readiness()
        with self.assertRaisesRegex(UserError, "not ready for Odoo TB/GL pair preflight"):
            request_line.action_open_pair_preflight_wizard()
        with self.assertRaisesRegex(UserError, "not ready for guarded TB/GL pair import review"):
            request_line.action_open_pair_import_wizard()

        self.assertEqual(receipt_action["res_model"], "l10n_am.external.private.export.receipt")
        self.assertEqual(receipt_action["res_id"], receipt.id)
        self.assertEqual(request_action["res_model"], "l10n_am.external.canonical.export.request")
        self.assertEqual(request_action["res_id"], receipt.canonical_export_request_id.id)
        self.assertEqual(profile_action["res_model"], "l10n_am.external.source.profile")
        self.assertEqual(profile_action["res_id"], receipt.profile_id.id)
        self.assertEqual(pair_action["res_model"], "l10n_am.external.daily.import.pair.line")
        self.assertEqual(pair_action["res_id"], receipt.profile_id.id)

        after = {
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }
        self.assertEqual(after, before)

    def test_private_export_handoff_queue_rolls_up_receipt_and_pair_state(self):
        receipt = self.env.ref(
            "l10n_am_external_finance.external_private_export_receipt_armosphera_pending"
        )
        before = {
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }

        handoff = self.env["l10n_am.external.private.export.handoff.line"].search([
            ("receipt_id", "=", receipt.id),
        ])

        self.assertEqual(len(handoff), 1)
        self.assertEqual(handoff.dataset_owner, "Armosphera LLC")
        self.assertEqual(handoff.receipt_id, receipt)
        self.assertEqual(handoff.profile_id, receipt.profile_id)
        self.assertEqual(handoff.canonical_export_request_id, receipt.canonical_export_request_id)
        self.assertEqual(handoff.receipt_status, "waiting_for_private_exports")
        self.assertEqual(handoff.receipt_next_action_code, "export_canonical_pair")
        self.assertEqual(handoff.pair_next_action_code, "export_canonical_pair")
        self.assertEqual(
            handoff.public_receipt_bridge_path,
            "docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.json",
        )
        self.assertEqual(
            handoff.public_receipt_validation_path,
            "docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.json",
        )
        self.assertIn("odoo_private_review_receipt_validate.py", handoff.public_receipt_validation_command_template)
        self.assertEqual(handoff.public_receipt_bridge_status, "waiting_for_private_preflight")
        self.assertEqual(handoff.public_receipt_validation_route_status, "waiting_for_private_preflight")
        self.assertIn("private preflight", handoff.public_receipt_route_next_action)
        self.assertEqual(handoff.required_file_count, 2)
        self.assertEqual(handoff.supplied_file_count, 0)
        self.assertEqual(handoff.missing_file_count, 2)
        self.assertEqual(handoff.private_evidence_directory_status, "waiting_for_canonical_pair_files")
        self.assertEqual(handoff.private_evidence_directory_next_action_code, "place_canonical_private_exports")
        self.assertTrue(handoff.private_evidence_directory_exists)
        self.assertTrue(handoff.private_evidence_directory_is_directory)
        self.assertTrue(handoff.private_evidence_directory_gitignored)
        self.assertEqual(handoff.private_evidence_directory_file_count, 0)
        self.assertEqual(handoff.canonical_trial_balance_candidate_count, 0)
        self.assertEqual(handoff.canonical_general_ledger_candidate_count, 0)
        self.assertFalse(handoff.canonical_pair_candidate_ready)
        self.assertEqual(handoff.private_file_request_count, 2)
        self.assertEqual(handoff.pending_file_request_count, 2)
        self.assertEqual(handoff.ready_file_request_count, 0)
        self.assertTrue(handoff.pair_contracts_ready)
        self.assertFalse(handoff.pair_manual_upload_ready)
        self.assertFalse(handoff.private_export_pair_ready)
        self.assertFalse(handoff.odoo_pair_preflight_ready)
        self.assertFalse(handoff.safe_to_open_pair_preflight)
        self.assertFalse(handoff.safe_to_open_pair_import)
        self.assertFalse(handoff.reporting_ready)
        self.assertFalse(handoff.unsafe_handoff)
        self.assertFalse(handoff.stores_source_rows)
        self.assertFalse(handoff.stores_row_values)
        self.assertFalse(handoff.can_import_now)
        self.assertFalse(handoff.can_clear_freshness_gate)
        self.assertFalse(handoff.can_post_journals)
        self.assertFalse(handoff.automatic_fetch_enabled)
        self.assertFalse(handoff.creates_odoo_accounting_records)

        receipt_action = handoff.action_open_receipt()
        request_line_action = handoff.action_open_private_export_request_lines()
        pair_action = handoff.action_open_pair_readiness()

        self.assertEqual(receipt_action["res_model"], "l10n_am.external.private.export.receipt")
        self.assertEqual(receipt_action["res_id"], receipt.id)
        self.assertEqual(request_line_action["res_model"], "l10n_am.external.private.export.request.line")
        self.assertEqual(request_line_action["domain"], [("receipt_id", "=", receipt.id)])
        self.assertEqual(pair_action["res_model"], "l10n_am.external.daily.import.pair.line")
        self.assertEqual(pair_action["res_id"], handoff.pair_line_id.id)

        after = {
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }
        self.assertEqual(after, before)

    def test_receipt_actions_are_handoffs_only_until_private_pair_ready(self):
        receipt = self.env.ref(
            "l10n_am_external_finance.external_private_export_receipt_armosphera_pending"
        )
        before = {
            "canonical_requests": self.env["l10n_am.external.canonical.export.request"].search_count([]),
            "intakes": self.env["l10n_am.external.source.intake"].search_count([]),
            "profiles": self.env["l10n_am.external.source.profile"].search_count([]),
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }

        profile_action = receipt.action_open_source_profile()
        request_action = receipt.action_open_canonical_export_request()
        preflight_action = receipt.action_open_pair_preflight_wizard()
        public_validation_action = receipt.action_open_public_validation_import_wizard()
        with self.assertRaisesRegex(UserError, "not ready for guarded import review"):
            receipt.action_open_pair_import_wizard()

        self.assertEqual(profile_action["res_model"], "l10n_am.external.source.profile")
        self.assertEqual(profile_action["res_id"], receipt.profile_id.id)
        self.assertEqual(request_action["res_model"], "l10n_am.external.canonical.export.request")
        self.assertEqual(request_action["res_id"], receipt.canonical_export_request_id.id)
        self.assertEqual(preflight_action["res_model"], "l10n_am.external.file.pair.preflight.wizard")
        self.assertEqual(preflight_action["target"], "new")
        self.assertEqual(preflight_action["context"]["default_profile_id"], receipt.profile_id.id)
        self.assertEqual(preflight_action["context"]["default_private_export_receipt_id"], receipt.id)
        self.assertEqual(
            public_validation_action["res_model"],
            "l10n_am.external.public.receipt.validation.import.wizard",
        )
        self.assertEqual(public_validation_action["context"]["default_receipt_id"], receipt.id)

        after = {
            "canonical_requests": self.env["l10n_am.external.canonical.export.request"].search_count([]),
            "intakes": self.env["l10n_am.external.source.intake"].search_count([]),
            "profiles": self.env["l10n_am.external.source.profile"].search_count([]),
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }
        self.assertEqual(after, before)

    def test_import_public_validation_updates_metadata_only(self):
        receipt = self.env.ref(
            "l10n_am_external_finance.external_private_export_receipt_armosphera_pending"
        )
        before = {
            "canonical_requests": self.env["l10n_am.external.canonical.export.request"].search_count([]),
            "intakes": self.env["l10n_am.external.source.intake"].search_count([]),
            "profiles": self.env["l10n_am.external.source.profile"].search_count([]),
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }
        wizard = self.env["l10n_am.external.public.receipt.validation.import.wizard"].create({
            "receipt_id": receipt.id,
            "validation_json_file": self._encoded_packet(self._public_validation_packet()),
            "validation_json_file_name": "armosphera-public-validation.json",
        })

        action = wizard.action_import_public_validation()
        receipt.invalidate_recordset()

        self.assertEqual(action["res_model"], "l10n_am.external.private.export.receipt")
        self.assertEqual(action["res_id"], receipt.id)
        self.assertEqual(receipt.public_validation_import_status, "public_validation_missing_values")
        self.assertEqual(receipt.public_receipt_validation_route_status, "public_validation_imported")
        self.assertEqual(receipt.public_validation_status_code, "missing_receipt_values")
        self.assertEqual(receipt.public_validation_payload_hash, "abc123publicpayload")
        self.assertEqual(receipt.public_validation_validated_at, "2026-07-05T09:00:00+00:00")
        self.assertEqual(receipt.public_validation_receipt_count, 3)
        self.assertEqual(receipt.public_validation_matched_receipt_count, 3)
        self.assertEqual(receipt.public_validation_blocked_gate_count, 9)
        self.assertEqual(receipt.public_validation_expected_field_count, 63)
        self.assertEqual(receipt.public_validation_filled_field_count, 9)
        self.assertEqual(receipt.public_validation_missing_value_count, 54)
        self.assertEqual(receipt.public_validation_unknown_field_count, 0)
        self.assertEqual(receipt.public_validation_unsafe_key_count, 0)
        self.assertEqual(receipt.public_validation_ready_bundle_count, 0)
        self.assertEqual(receipt.public_validation_clearable_gate_count, 0)
        self.assertFalse(receipt.public_validation_production_ready)
        self.assertIn("missing receipt values", receipt.public_validation_next_action)
        self.assertIn("no private", receipt.public_validation_safety_message.lower())
        self.assertFalse(receipt.can_import_now)
        self.assertFalse(receipt.can_clear_freshness_gate)
        self.assertFalse(receipt.can_publish_reports)
        self.assertFalse(receipt.can_post_journals)
        self.assertFalse(receipt.stores_full_private_paths)
        self.assertFalse(receipt.stores_private_file_names)
        self.assertFalse(receipt.stores_private_file_hashes)
        self.assertFalse(receipt.stores_source_rows)
        self.assertFalse(receipt.stores_row_values)
        self.assertFalse(receipt.stores_numeric_totals)
        self.assertFalse(receipt.stores_partner_names)
        self.assertFalse(wizard.validation_json_file)

        handoff = self.env["l10n_am.external.private.export.handoff.line"].search([
            ("receipt_id", "=", receipt.id),
        ])
        self.assertEqual(handoff.public_validation_import_status, "public_validation_missing_values")
        self.assertEqual(handoff.public_validation_missing_value_count, 54)
        self.assertEqual(handoff.public_validation_clearable_gate_count, 0)
        self.assertFalse(handoff.public_validation_production_ready)

        after = {
            "canonical_requests": self.env["l10n_am.external.canonical.export.request"].search_count([]),
            "intakes": self.env["l10n_am.external.source.intake"].search_count([]),
            "profiles": self.env["l10n_am.external.source.profile"].search_count([]),
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }
        self.assertEqual(after, before)

    def test_import_public_validation_rejects_unsafe_packet(self):
        receipt = self.env.ref(
            "l10n_am_external_finance.external_private_export_receipt_armosphera_pending"
        )
        unsafe = self._public_validation_packet(
            safety={"stores_source_rows": True},
            summary={"unsafe_key_count": 1},
            unsafe_key_paths=["receipts[0].source_rows"],
        )
        wizard = self.env["l10n_am.external.public.receipt.validation.import.wizard"].create({
            "receipt_id": receipt.id,
            "validation_json_file": self._encoded_packet(unsafe),
            "validation_json_file_name": "unsafe-public-validation.json",
        })

        with self.assertRaisesRegex(UserError, "unsafe keys"):
            wizard.action_import_public_validation()

    def test_prepare_armosphera_receipts_links_intake_created_profiles(self):
        profile = self.env["l10n_am.external.source.profile"].create({
            "name": "Armosphera LLC TB/GL export test profile",
            "company_id": self.env.company.id,
            "source_family": "armenian_software",
            "import_mode": "both",
            "source_of_record_role": "primary_external",
            "expected_import_frequency": "daily",
            "freshness_tolerance_days": 1,
            "allow_odoo_journal_posting": False,
        })
        before = {
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }

        self.env["l10n_am.external.private.export.receipt"].action_prepare_armosphera_private_export_receipts()

        request = self.env["l10n_am.external.canonical.export.request"].search([
            ("dataset_owner", "=", "Armosphera LLC"),
            ("profile_id", "=", profile.id),
        ])
        receipt = self.env["l10n_am.external.private.export.receipt"].search([
            ("dataset_owner", "=", "Armosphera LLC"),
            ("profile_id", "=", profile.id),
        ])
        request_lines = self.env["l10n_am.external.private.export.request.line"].search([
            ("receipt_id", "=", receipt.id),
        ])

        self.assertEqual(len(request), 1)
        self.assertEqual(len(receipt), 1)
        self.assertEqual(request.profile_id, profile)
        self.assertEqual(receipt.profile_id, profile)
        self.assertEqual(receipt.canonical_export_request_id, request)
        self.assertEqual(receipt.receipt_status, "waiting_for_private_exports")
        self.assertEqual(receipt.next_action_code, "export_canonical_pair")
        self.assertEqual(request.private_evidence_location, "private/armosphera-llc-tb-gl/")
        self.assertEqual(receipt.private_evidence_location, "private/armosphera-llc-tb-gl/")
        self.assertEqual(request.recommended_period_start, date(2026, 6, 1))
        self.assertEqual(request.recommended_period_end, date(2026, 6, 30))
        self.assertEqual(receipt.recommended_period_start, date(2026, 6, 1))
        self.assertEqual(receipt.recommended_period_end, date(2026, 6, 30))
        self.assertEqual(receipt.trial_balance_recommended_file_name, "armosphera_llc_trial_balance_2026-06-30.csv")
        self.assertEqual(receipt.general_ledger_recommended_file_name, "armosphera_llc_general_ledger_2026-06-30.csv")
        self.assertEqual(
            receipt.public_receipt_bridge_path,
            "docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.json",
        )
        self.assertEqual(
            receipt.public_receipt_validation_path,
            "docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.json",
        )
        self.assertEqual(receipt.public_receipt_validation_route_status, "waiting_for_private_preflight")
        profile.invalidate_recordset()
        self.assertEqual(profile.current_dataset_owner, "Armosphera LLC")
        self.assertEqual(profile.current_dataset_receipt_status, "waiting_for_private_exports")
        self.assertEqual(profile.current_dataset_next_action_code, "export_canonical_pair")
        self.assertEqual(profile.current_dataset_required_file_count, 2)
        self.assertEqual(profile.current_dataset_supplied_file_count, 0)
        self.assertEqual(profile.current_dataset_missing_file_count, 2)
        self.assertFalse(profile.current_dataset_can_clear_freshness_gate)
        self.assertFalse(profile.current_dataset_can_post_journals)
        self.assertEqual(
            profile.action_open_current_dataset_private_export_receipt()["res_id"],
            receipt.id,
        )
        self.assertIn("$PRIVATE_TB_CSV", request.private_preflight_command_template)
        self.assertIn("$PRIVATE_GL_CSV", receipt.private_preflight_command_template)
        self.assertFalse(receipt.can_import_now)
        self.assertFalse(receipt.can_clear_freshness_gate)
        self.assertFalse(receipt.can_publish_reports)
        self.assertFalse(receipt.can_post_journals)
        self.assertEqual(set(request_lines.mapped("import_kind")), {"trial_balance", "general_ledger"})
        self.assertEqual(set(request_lines.mapped("slot_status")), {"pending_private_export"})
        self.assertEqual(set(request_lines.mapped("recommended_period_label")), {"2026-06"})
        self.assertEqual(
            set(request_lines.mapped("expected_file_name")),
            {
                "armosphera_llc_trial_balance_2026-06-30.csv",
                "armosphera_llc_general_ledger_2026-06-30.csv",
            },
        )
        self.assertEqual(set(request_lines.mapped("automatic_fetch_enabled")), {False})
        self.assertEqual(set(request_lines.mapped("stores_source_rows")), {False})

        self.env["l10n_am.external.private.export.receipt"].action_prepare_armosphera_private_export_receipts()
        self.assertEqual(
            self.env["l10n_am.external.canonical.export.request"].search_count([
                ("dataset_owner", "=", "Armosphera LLC"),
                ("profile_id", "=", profile.id),
            ]),
            1,
        )
        self.assertEqual(
            self.env["l10n_am.external.private.export.receipt"].search_count([
                ("dataset_owner", "=", "Armosphera LLC"),
                ("profile_id", "=", profile.id),
            ]),
            1,
        )
        after = {
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }
        self.assertEqual(after, before)

    def test_canonical_export_request_constraints_block_unsafe_claims(self):
        profile = self.env.ref("l10n_am_external_finance.external_source_profile_armenian_software")
        values = {
            "name": "Unsafe canonical export request",
            "dataset_owner": "Armosphera LLC",
            "profile_id": profile.id,
            "source_family": "armenian_software",
            "import_mode": "both",
            "request_status": "ready_for_source_system_export",
            "production_status": "blocked_until_private_exports_preflight_and_review_pass",
            "required_file_count": 2,
            "trial_balance_required_header_count": 8,
            "general_ledger_required_header_count": 10,
            "can_import_now": True,
        }

        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env["l10n_am.external.canonical.export.request"].create(values)

        values["can_import_now"] = False
        values["required_file_count"] = 1
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env["l10n_am.external.canonical.export.request"].create(values)

    def test_receipt_constraints_block_unsafe_readiness_claims(self):
        profile = self.env.ref("l10n_am_external_finance.external_source_profile_armenian_software")
        values = {
            "name": "Unsafe private export receipt",
            "dataset_owner": "Armosphera LLC",
            "profile_id": profile.id,
            "source_family": "armenian_software",
            "import_mode": "both",
            "receipt_status": "waiting_for_private_exports",
            "required_file_count": 2,
            "supplied_file_count": 0,
            "missing_file_count": 2,
            "can_import_now": True,
        }

        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env["l10n_am.external.private.export.receipt"].create(values)

        values["can_import_now"] = False
        values["supplied_file_count"] = 1
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env["l10n_am.external.private.export.receipt"].create(values)

        values["supplied_file_count"] = 0
        values["odoo_pair_preflight_status"] = "odoo_pair_preflight_ready"
        values["odoo_pair_preflight_ready"] = False
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env["l10n_am.external.private.export.receipt"].create(values)

        values["odoo_pair_preflight_status"] = "waiting_for_odoo_pair_preflight"
        values["public_receipt_validation_command_template"] = (
            "python3 tools/odoo_private_review_receipt_validate.py --receipt-json $PRIVATE_TB_CSV"
        )
        with self.assertRaises(ValidationError), self.cr.savepoint():
            self.env["l10n_am.external.private.export.receipt"].create(values)

    def test_import_private_preflight_updates_aggregate_status_only(self):
        receipt = self.env.ref(
            "l10n_am_external_finance.external_private_export_receipt_armosphera_pending"
        )
        before = {
            "canonical_requests": self.env["l10n_am.external.canonical.export.request"].search_count([]),
            "intakes": self.env["l10n_am.external.source.intake"].search_count([]),
            "profiles": self.env["l10n_am.external.source.profile"].search_count([]),
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }
        wizard = self.env["l10n_am.external.private.export.receipt.import.wizard"].create({
            "receipt_id": receipt.id,
            "receipt_json_file": self._encoded_packet(self._private_preflight_packet()),
            "receipt_json_file_name": "armosphera-private-preflight.json",
        })

        action = wizard.action_import_private_preflight_receipt()
        receipt.invalidate_recordset()

        self.assertEqual(action["res_model"], "l10n_am.external.private.export.receipt")
        self.assertEqual(action["res_id"], receipt.id)
        self.assertEqual(receipt.receipt_status, "private_exports_ready_for_guarded_import_review")
        self.assertEqual(receipt.supplied_file_count, 2)
        self.assertEqual(receipt.missing_file_count, 0)
        self.assertEqual(receipt.header_ready_count, 2)
        self.assertEqual(receipt.sample_ready_count, 2)
        self.assertTrue(receipt.can_proceed_to_guarded_import_review)
        self.assertFalse(receipt.can_import_now)
        self.assertFalse(receipt.can_clear_freshness_gate)
        self.assertFalse(receipt.can_publish_reports)
        self.assertFalse(receipt.can_post_journals)
        self.assertEqual(receipt.odoo_pair_preflight_status, "waiting_for_odoo_pair_preflight")
        self.assertFalse(receipt.odoo_pair_preflight_ready)
        self.assertEqual(receipt.odoo_pair_preflight_header_ready_count, 0)
        self.assertEqual(receipt.odoo_pair_preflight_sample_ready_count, 0)
        self.assertEqual(receipt.odoo_pair_preflight_error_count, 0)
        self.assertEqual(receipt.odoo_pair_preflight_warning_count, 0)
        self.assertIn("must be rerun", receipt.odoo_pair_preflight_summary)
        self.assertFalse(receipt.public_pending_receipt)
        self.assertTrue(receipt.reads_private_files)
        self.assertFalse(receipt.stores_full_private_paths)
        self.assertFalse(receipt.stores_private_file_names)
        self.assertFalse(receipt.stores_private_file_hashes)
        self.assertFalse(receipt.stores_source_rows)
        self.assertFalse(receipt.stores_row_values)
        self.assertFalse(receipt.stores_numeric_totals)
        self.assertFalse(receipt.stores_partner_names)
        self.assertEqual(receipt.private_evidence_directory_status, "canonical_pair_candidates_present")
        self.assertEqual(receipt.private_evidence_directory_next_action_code, "run_private_preflight_with_explicit_paths")
        self.assertTrue(receipt.private_evidence_directory_exists)
        self.assertTrue(receipt.private_evidence_directory_is_directory)
        self.assertTrue(receipt.private_evidence_directory_gitignored)
        self.assertEqual(receipt.private_evidence_directory_file_count, 2)
        self.assertEqual(receipt.canonical_trial_balance_candidate_count, 1)
        self.assertEqual(receipt.canonical_general_ledger_candidate_count, 1)
        self.assertTrue(receipt.canonical_pair_candidate_ready)
        self.assertEqual(receipt.next_action_code, "run_odoo_pair_preflight")
        self.assertEqual(receipt.public_receipt_bridge_status, "ready_for_public_validation")
        self.assertEqual(receipt.public_receipt_validation_route_status, "run_public_bridge_validation")
        self.assertIn("public Armosphera", receipt.public_receipt_route_next_action)
        self.assertIn("public validation", receipt.public_receipt_route_next_action)
        self.assertIn("not copied", receipt.safety_message)
        with self.assertRaisesRegex(UserError, "Odoo TB/GL pair preflight is not ready"):
            receipt.action_open_pair_import_wizard()

        request_lines = self.env["l10n_am.external.private.export.request.line"].search([
            ("receipt_id", "=", receipt.id),
        ])
        self.assertEqual(len(request_lines), 2)
        self.assertEqual(set(request_lines.mapped("slot_status")), {"ready_for_guarded_import_review"})
        self.assertEqual(set(request_lines.mapped("line_next_action_code")), {"run_odoo_pair_preflight"})
        self.assertEqual(set(request_lines.mapped("supplied_file")), {True})
        self.assertEqual(set(request_lines.mapped("header_ready")), {True})
        self.assertEqual(set(request_lines.mapped("sample_ready")), {True})
        self.assertEqual(set(request_lines.mapped("safe_to_open_pair_preflight")), {True})
        self.assertEqual(set(request_lines.mapped("safe_to_open_pair_import")), {False})
        self.assertEqual(set(request_lines.mapped("reads_private_files")), {False})
        self.assertEqual(set(request_lines.mapped("stores_private_file_names")), {False})
        self.assertEqual(set(request_lines.mapped("stores_source_rows")), {False})
        self.assertEqual(set(request_lines.mapped("can_import_now")), {False})
        self.assertEqual(set(request_lines.mapped("can_post_journals")), {False})
        preflight_action = request_lines[0].action_open_pair_preflight_wizard()
        self.assertEqual(preflight_action["res_model"], "l10n_am.external.file.pair.preflight.wizard")
        self.assertEqual(preflight_action["context"]["default_profile_id"], receipt.profile_id.id)
        self.assertEqual(preflight_action["context"]["default_private_export_receipt_id"], receipt.id)

        pair_wizard = self.env["l10n_am.external.file.pair.preflight.wizard"].create({
            "profile_id": receipt.profile_id.id,
            "private_export_receipt_id": receipt.id,
            "period_start": "2026-07-01",
            "period_end": "2026-07-31",
            "trial_balance_file_name": "armosphera-tb-private.csv",
            "trial_balance_file": self._csv_payload(
                "հաշիվ,հաշվի անվանում,սկզբնական դեբետ,սկզբնական կրեդիտ,դեբետ,կրեդիտ,"
                "վերջնական դեբետ,վերջնական կրեդիտ\n"
                "1110,Դրամարկղ,0,0,100.00,0,100.00,0\n"
                "6110,Հասույթ,0,0,0,100.00,0,100.00\n"
            ),
            "general_ledger_file_name": "armosphera-gl-private.csv",
            "general_ledger_file": self._csv_payload(
                "ամսաթիվ,գրանցում,մատյան,փաստաթուղթ,գործընկեր,հաշիվ,"
                "հաշվի անվանում,նկարագրություն,դեբետ,կրեդիտ\n"
                "2026-07-03,ԳՐ-001,ԳՄ,Փ-001,Գործընկեր,1110,Դրամարկղ,Տող,100.00,0\n"
                "2026-07-03,ԳՐ-001,ԳՄ,Փ-001,Գործընկեր,6110,Հասույթ,Տող,0,100.00\n"
            ),
        })
        pair_action = pair_wizard.action_run_pair_preflight()
        receipt.invalidate_recordset()

        self.assertEqual(pair_action["res_model"], "l10n_am.external.file.pair.preflight.wizard")
        self.assertEqual(receipt.odoo_pair_preflight_status, "odoo_pair_preflight_ready")
        self.assertTrue(receipt.odoo_pair_preflight_ready)
        self.assertEqual(receipt.odoo_pair_preflight_header_ready_count, 2)
        self.assertEqual(receipt.odoo_pair_preflight_sample_ready_count, 2)
        self.assertEqual(receipt.odoo_pair_preflight_error_count, 0)
        self.assertEqual(receipt.odoo_pair_preflight_warning_count, 0)
        self.assertIn("aggregate only", receipt.odoo_pair_preflight_summary)
        self.assertIn("No source rows", receipt.odoo_pair_preflight_summary)
        self.assertEqual(receipt.next_action_code, "run_guarded_pair_import")
        request_lines = self.env["l10n_am.external.private.export.request.line"].search([
            ("receipt_id", "=", receipt.id),
        ])
        self.assertEqual(set(request_lines.mapped("line_next_action_code")), {"run_guarded_pair_import"})
        self.assertEqual(set(request_lines.mapped("safe_to_open_pair_import")), {True})
        line_import_action = request_lines[0].action_open_pair_import_wizard()
        self.assertEqual(line_import_action["res_model"], "l10n_am.external.file.pair.import.wizard")
        self.assertEqual(line_import_action["context"]["default_profile_id"], receipt.profile_id.id)
        self.assertEqual(line_import_action["context"]["default_private_export_receipt_id"], receipt.id)
        import_action = receipt.action_open_pair_import_wizard()
        self.assertEqual(import_action["res_model"], "l10n_am.external.file.pair.import.wizard")
        self.assertEqual(import_action["context"]["default_profile_id"], receipt.profile_id.id)
        self.assertEqual(import_action["context"]["default_private_export_receipt_id"], receipt.id)
        self.assertFalse(wizard.receipt_json_file)

        after = {
            "canonical_requests": self.env["l10n_am.external.canonical.export.request"].search_count([]),
            "intakes": self.env["l10n_am.external.source.intake"].search_count([]),
            "profiles": self.env["l10n_am.external.source.profile"].search_count([]),
            "runs": self.env["l10n_am.external.import.run"].search_count([]),
            "batches": self.env["l10n_am.external.import.batch"].search_count([]),
            "lines": self.env["l10n_am.external.import.line"].search_count([]),
            "moves": self.env["account.move"].search_count([]),
            "move_lines": self.env["account.move.line"].search_count([]),
        }
        self.assertEqual(after, before)

    def test_import_private_preflight_rejects_unsafe_packet(self):
        receipt = self.env.ref(
            "l10n_am_external_finance.external_private_export_receipt_armosphera_pending"
        )
        packet = self._private_preflight_packet(
            summary={"can_import_now": True},
            safety={"stores_row_values": True},
        )
        wizard = self.env["l10n_am.external.private.export.receipt.import.wizard"].create({
            "receipt_id": receipt.id,
            "receipt_json_file": self._encoded_packet(packet),
            "receipt_json_file_name": "unsafe-private-preflight.json",
        })

        with self.assertRaisesRegex(UserError, "cannot mark Odoo import as ready"), self.cr.savepoint():
            wizard.action_import_private_preflight_receipt()

        receipt.invalidate_recordset()
        self.assertEqual(receipt.receipt_status, "waiting_for_private_exports")
        self.assertEqual(receipt.supplied_file_count, 0)
        self.assertFalse(receipt.can_proceed_to_guarded_import_review)

    def test_import_private_preflight_rejects_directory_private_names(self):
        receipt = self.env.ref(
            "l10n_am_external_finance.external_private_export_receipt_armosphera_pending"
        )
        packet = self._private_preflight_packet(
            private_evidence_directory={"stores_file_names": True},
        )
        wizard = self.env["l10n_am.external.private.export.receipt.import.wizard"].create({
            "receipt_id": receipt.id,
            "receipt_json_file": self._encoded_packet(packet),
            "receipt_json_file_name": "unsafe-private-directory.json",
        })

        with self.assertRaisesRegex(UserError, "cannot store private file names"), self.cr.savepoint():
            wizard.action_import_private_preflight_receipt()

        receipt.invalidate_recordset()
        self.assertEqual(receipt.private_evidence_directory_status, "waiting_for_canonical_pair_files")
        self.assertEqual(receipt.private_evidence_directory_file_count, 0)
