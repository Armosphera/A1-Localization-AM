import base64
import json

from odoo import _, fields, models
from odoo.exceptions import UserError


PRIVATE_EXPORT_PREFLIGHT_SCHEMA = "odoo_armenia_armosphera_private_export_preflight.v1"
ARMOSPHERA_PUBLIC_PREFLIGHT_BRIDGE_JSON = "docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.json"
ARMOSPHERA_PUBLIC_PREFLIGHT_BRIDGE_MD = "docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.md"
ARMOSPHERA_PUBLIC_RECEIPT_VALIDATION_JSON = "docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.json"
ARMOSPHERA_PUBLIC_RECEIPT_VALIDATION_MD = "docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.md"
ARMOSPHERA_PUBLIC_RECEIPT_VALIDATION_COMMAND = (
    "python3 tools/odoo_private_review_receipt_validate.py "
    "--receipt-json docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.json "
    "--json-out docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.json "
    "--markdown-out docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.md"
)


class ArmeniaExternalPrivateExportReceiptImportWizard(models.TransientModel):
    _name = "l10n_am.external.private.export.receipt.import.wizard"
    _description = "Armenia External Private Export Receipt Import Wizard"

    receipt_id = fields.Many2one("l10n_am.external.private.export.receipt", required=True)
    receipt_json_file = fields.Binary(required=True)
    receipt_json_file_name = fields.Char(required=True)
    safety_message = fields.Text(
        readonly=True,
        default=lambda self: _(
            "Imports aggregate private preflight status only. Does not store private file paths, "
            "file names, hashes, rows, row values, numeric totals, partner names, reports, "
            "journal entries, external calls, or AI calls."
        ),
    )

    def action_import_private_preflight_receipt(self):
        self.ensure_one()
        packet = self._load_packet()
        summary = packet.get("summary") or {}
        safety = packet.get("safety") or {}
        directory = packet.get("private_evidence_directory") or {}
        self._validate_packet(packet, summary, safety)
        next_action_code = self._next_action_code(packet["preflight_status"], summary)
        next_action = self._next_action(packet["preflight_status"], summary)
        bridge_status, validation_status, public_route_next_action = self._public_receipt_route(
            packet["preflight_status"],
            summary,
        )

        self.receipt_id.sudo().write({
            "receipt_status": packet["preflight_status"],
            "canonical_export_request_path": packet.get("canonical_export_request_path") or "",
            "preflight_json_path": self.receipt_id.preflight_json_path,
            "preflight_markdown_path": self.receipt_id.preflight_markdown_path,
            "private_evidence_location": packet.get("private_evidence_location") or self.receipt_id.private_evidence_location,
            "public_receipt_bridge_path": ARMOSPHERA_PUBLIC_PREFLIGHT_BRIDGE_JSON,
            "public_receipt_bridge_markdown_path": ARMOSPHERA_PUBLIC_PREFLIGHT_BRIDGE_MD,
            "public_receipt_validation_path": ARMOSPHERA_PUBLIC_RECEIPT_VALIDATION_JSON,
            "public_receipt_validation_markdown_path": ARMOSPHERA_PUBLIC_RECEIPT_VALIDATION_MD,
            "public_receipt_validation_command_template": ARMOSPHERA_PUBLIC_RECEIPT_VALIDATION_COMMAND,
            "public_receipt_bridge_status": bridge_status,
            "public_receipt_validation_route_status": validation_status,
            "public_receipt_route_next_action": public_route_next_action,
            "private_evidence_directory_status": directory.get("status") or "waiting_for_canonical_pair_files",
            "private_evidence_directory_next_action_code": (
                directory.get("next_action_code") or "place_canonical_private_exports"
            ),
            "private_evidence_directory_exists": bool(directory.get("directory_exists")),
            "private_evidence_directory_is_directory": bool(directory.get("directory_is_directory")),
            "private_evidence_directory_gitignored": bool(directory.get("location_is_gitignored")),
            "private_evidence_directory_file_count": int(directory.get("top_level_file_count") or 0),
            "canonical_trial_balance_candidate_count": int(
                directory.get("canonical_trial_balance_candidate_count") or 0
            ),
            "canonical_general_ledger_candidate_count": int(
                directory.get("canonical_general_ledger_candidate_count") or 0
            ),
            "canonical_pair_candidate_ready": bool(directory.get("canonical_pair_candidate_ready")),
            "private_evidence_directory_command": directory.get("create_directory_command") or "",
            "required_file_count": int(summary.get("required_file_count") or 0),
            "supplied_file_count": int(summary.get("supplied_file_count") or 0),
            "missing_file_count": int(summary.get("missing_file_count") or 0),
            "header_ready_count": int(summary.get("header_ready_count") or 0),
            "sample_ready_count": int(summary.get("sample_ready_count") or 0),
            "can_proceed_to_guarded_import_review": bool(
                summary.get("can_proceed_to_guarded_import_review")
            ),
            "can_import_now": False,
            "can_clear_freshness_gate": False,
            "can_publish_reports": False,
            "can_post_journals": False,
            "odoo_pair_preflight_status": "waiting_for_odoo_pair_preflight",
            "odoo_pair_preflight_ready": False,
            "odoo_pair_preflight_header_ready_count": 0,
            "odoo_pair_preflight_sample_ready_count": 0,
            "odoo_pair_preflight_error_count": 0,
            "odoo_pair_preflight_warning_count": 0,
            "odoo_pair_preflight_summary": _(
                "Odoo pair preflight must be rerun after this private export receipt update."
            ),
            "public_pending_receipt": bool(safety.get("public_pending_receipt")),
            "reads_private_files": bool(safety.get("reads_private_files")),
            "stores_full_private_paths": False,
            "stores_private_file_names": False,
            "stores_private_file_hashes": False,
            "stores_source_rows": False,
            "stores_row_values": False,
            "stores_numeric_totals": False,
            "stores_partner_names": False,
            "next_action_code": next_action_code,
            "next_action": next_action,
            "safety_message": _(
                "Imported aggregate private preflight status from %(file)s. Odoo retained only "
                "status, counts, readiness flags, handoff paths, and safety booleans. Private "
                "paths, file names, hashes, rows, row values, numeric totals, and partner names "
                "were not copied.",
                file=self.receipt_json_file_name,
            ),
            "notes": _(
                "Last private preflight JSON import: status %(status)s, generated %(generated)s. "
                "This is an operator checkpoint only; guarded Odoo upload/preflight/import review "
                "still controls source rows and reporting.",
                status=packet["preflight_status"],
                generated=packet.get("generated_at") or _("unknown"),
            ),
        })
        self.write({"receipt_json_file": False})
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Export Receipt"),
            "res_model": "l10n_am.external.private.export.receipt",
            "res_id": self.receipt_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def _load_packet(self):
        if not self.receipt_json_file:
            raise UserError(_("Upload the private export preflight JSON receipt."))
        try:
            text = base64.b64decode(self.receipt_json_file).decode("utf-8")
            packet = json.loads(text)
        except Exception as exc:
            raise UserError(_("The uploaded private preflight receipt is not valid UTF-8 JSON.")) from exc
        if not isinstance(packet, dict):
            raise UserError(_("The uploaded private preflight receipt must be a JSON object."))
        return packet

    def _validate_packet(self, packet, summary, safety):
        receipt = self.receipt_id
        directory = packet.get("private_evidence_directory") or {}
        if packet.get("schema") != PRIVATE_EXPORT_PREFLIGHT_SCHEMA:
            raise UserError(_("Unsupported private preflight receipt schema."))
        if packet.get("dataset_owner") != receipt.dataset_owner:
            raise UserError(_("The private preflight receipt is for a different dataset owner."))
        if packet.get("source_family") != receipt.source_family:
            raise UserError(_("The private preflight receipt is for a different source family."))
        if packet.get("preflight_status") not in dict(receipt._fields["receipt_status"].selection):
            raise UserError(_("Unsupported private preflight status."))
        required_count = int(summary.get("required_file_count") or 0)
        supplied_count = int(summary.get("supplied_file_count") or 0)
        missing_count = int(summary.get("missing_file_count") or 0)
        if required_count <= 0 or supplied_count < 0 or missing_count < 0:
            raise UserError(_("Private preflight receipt file counters are invalid."))
        if supplied_count + missing_count != required_count:
            raise UserError(_("Private preflight receipt supplied/missing counts do not match required files."))
        if int(summary.get("header_ready_count") or 0) < 0 or int(summary.get("sample_ready_count") or 0) < 0:
            raise UserError(_("Private preflight readiness counters cannot be negative."))
        if bool(summary.get("can_import_now")):
            raise UserError(_("Private preflight receipts cannot mark Odoo import as ready."))
        if bool(summary.get("can_clear_freshness_gate")):
            raise UserError(_("Private preflight receipts cannot clear freshness gates."))
        if bool(summary.get("can_publish_reports")):
            raise UserError(_("Private preflight receipts cannot publish reports."))
        if bool(summary.get("can_post_journals")):
            raise UserError(_("Private preflight receipts cannot post journals."))

        if packet.get("private_evidence_location") != "private/armosphera-llc-tb-gl/":
            raise UserError(_("Private preflight receipt has an unexpected private evidence location."))
        allowed_directory_statuses = {
            "missing_private_evidence_directory",
            "blocked_private_evidence_location_not_directory",
            "waiting_for_canonical_pair_files",
            "canonical_pair_candidates_present",
        }
        allowed_directory_actions = {
            "create_private_evidence_directory",
            "replace_private_evidence_location_with_directory",
            "place_canonical_private_exports",
            "run_private_preflight_with_explicit_paths",
        }
        if directory.get("location") != "private/armosphera-llc-tb-gl/":
            raise UserError(_("Private preflight receipt directory location is unexpected."))
        if directory.get("status") not in allowed_directory_statuses:
            raise UserError(_("Private preflight receipt directory status is unsupported."))
        if directory.get("next_action_code") not in allowed_directory_actions:
            raise UserError(_("Private preflight receipt directory next action is unsupported."))
        directory_counters = [
            int(directory.get("top_level_file_count") or 0),
            int(directory.get("canonical_trial_balance_candidate_count") or 0),
            int(directory.get("canonical_general_ledger_candidate_count") or 0),
        ]
        if any(counter < 0 for counter in directory_counters):
            raise UserError(_("Private evidence directory counters cannot be negative."))
        if bool(directory.get("stores_directory_path")):
            raise UserError(_("Private evidence directory status cannot store private directory paths."))
        if bool(directory.get("stores_file_names")):
            raise UserError(_("Private evidence directory status cannot store private file names."))
        if bool(directory.get("stores_file_hashes")):
            raise UserError(_("Private evidence directory status cannot store private file hashes."))
        if bool(directory.get("reads_file_bodies")):
            raise UserError(_("Private evidence directory status cannot read private file bodies."))
        if bool(directory.get("stores_source_rows")):
            raise UserError(_("Private evidence directory status cannot store source rows."))
        if bool(directory.get("stores_row_values")):
            raise UserError(_("Private evidence directory status cannot store row values."))
        if bool(directory.get("stores_numeric_totals")):
            raise UserError(_("Private evidence directory status cannot store numeric totals."))
        if bool(directory.get("stores_partner_names")):
            raise UserError(_("Private evidence directory status cannot store partner names."))
        pair_candidate_ready = bool(directory.get("canonical_pair_candidate_ready"))
        if pair_candidate_ready and not (
            directory_counters[1] > 0 and directory_counters[2] > 0
        ):
            raise UserError(_("Private evidence directory pair candidate readiness needs both TB and GL candidates."))

        unsafe_safety_flags = (
            "stores_full_private_paths",
            "stores_source_rows",
            "renders_source_rows",
            "stores_row_values",
            "stores_numeric_totals",
            "stores_partner_names",
            "creates_odoo_records",
            "creates_source_intake",
            "creates_source_profile",
            "creates_mappings",
            "creates_import_runs",
            "creates_import_batches",
            "creates_import_lines",
            "imports_source_rows",
            "publishes_reports",
            "posts_journals",
            "calls_external_services",
            "calls_ai_models",
            "clears_external_freshness_gate",
            "production_ready",
        )
        unsafe = [flag for flag in unsafe_safety_flags if bool(safety.get(flag))]
        if unsafe:
            raise UserError(_(
                "Private preflight receipt has unsafe safety flags: %(flags)s",
                flags=", ".join(sorted(unsafe)),
            ))
        if packet.get("canonical_export_request_ready") is not True:
            raise UserError(_("Canonical export request is not marked ready in the private preflight receipt."))

    def _next_action_code(self, status, summary):
        if status == "waiting_for_private_exports":
            return "export_canonical_pair"
        if status == "waiting_for_complete_private_export_pair":
            return "run_private_preflight"
        if status == "private_exports_ready_for_guarded_import_review" and bool(
            summary.get("can_proceed_to_guarded_import_review")
        ):
            return "run_odoo_pair_preflight"
        return "review_private_export_errors"

    def _next_action(self, status, summary):
        if status == "waiting_for_private_exports":
            return _(
                "Export the canonical Armosphera LLC trial balance CSV and general ledger CSV outside git, "
                "then run private export preflight with the matching closed period."
            )
        if status == "waiting_for_complete_private_export_pair":
            return _(
                "Supply both private trial-balance and general-ledger exports, then rerun private export preflight."
            )
        if status == "private_exports_ready_for_guarded_import_review" and bool(
            summary.get("can_proceed_to_guarded_import_review")
        ):
            return _(
                "Run Odoo paired TB/GL preflight with the same files, then use guarded paired import for review."
            )
        return _("Review the private export preflight errors before any Odoo upload or import review.")

    def _public_receipt_route(self, status, summary):
        if status == "private_exports_ready_for_guarded_import_review" and bool(
            summary.get("can_proceed_to_guarded_import_review")
        ):
            return (
                "ready_for_public_validation",
                "run_public_bridge_validation",
                _(
                    "Regenerate the public Armosphera preflight-to-receipt bridge and run the "
                    "public validation command, then import only that aggregate validation JSON "
                    "into the private review receipt status surface."
                ),
            )
        if status == "blocked_private_export_preflight_failed":
            return (
                "blocked_private_preflight_failed",
                "blocked_private_preflight_failed",
                _(
                    "Fix the private TB/GL export pair outside public git, rerun private preflight, "
                    "and only then regenerate the public aggregate bridge and validation artifacts."
                ),
            )
        return (
            "waiting_for_private_preflight",
            "waiting_for_private_preflight",
            _(
                "Run the private Armosphera TB/GL preflight first; the public aggregate receipt "
                "bridge and validation route stay pending until that private preflight is ready."
            ),
        )
