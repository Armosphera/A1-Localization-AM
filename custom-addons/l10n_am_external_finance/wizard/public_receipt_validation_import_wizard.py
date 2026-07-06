import base64
import json

from odoo import _, fields, models
from odoo.exceptions import UserError


PUBLIC_RECEIPT_VALIDATION_SCHEMA = "odoo_armenia_private_review_receipt_validation.v1"
PUBLIC_RECEIPT_TEMPLATE_SCHEMA = "odoo_armenia_private_review_receipt_template.v1"
ARMOSPHERA_BUNDLE_ID = "armosphera_current_tb_gl_bundle"


class ArmeniaExternalPublicReceiptValidationImportWizard(models.TransientModel):
    _name = "l10n_am.external.public.receipt.validation.import.wizard"
    _description = "Armenia External Public Receipt Validation Import Wizard"

    receipt_id = fields.Many2one("l10n_am.external.private.export.receipt", required=True)
    validation_json_file = fields.Binary(required=True)
    validation_json_file_name = fields.Char(required=True)
    safety_message = fields.Text(
        readonly=True,
        default=lambda self: _(
            "Imports public aggregate receipt-validation metadata only. Does not store receipt "
            "values, private file paths, file names, hashes, headers, rows, amounts, partner "
            "names, approvals, credentials, certificates, keys, reports, journal entries, "
            "external calls, or AI calls."
        ),
    )

    def action_import_public_validation(self):
        self.ensure_one()
        packet = self._load_packet()
        summary = packet.get("summary") or {}
        self._validate_packet(packet, summary)
        import_status, route_status, next_action = self._validation_route(packet, summary)

        self.receipt_id.sudo().write({
            "public_validation_import_status": import_status,
            "public_validation_status_code": packet.get("validation_status") or "",
            "public_validation_payload_hash": packet.get("payload_hash") or "",
            "public_validation_validated_at": packet.get("validated_at") or "",
            "public_validation_receipt_count": int(summary.get("receipt_count") or 0),
            "public_validation_matched_receipt_count": int(summary.get("matched_receipt_count") or 0),
            "public_validation_blocked_gate_count": int(summary.get("blocked_gate_count") or 0),
            "public_validation_expected_field_count": int(summary.get("expected_public_receipt_field_count") or 0),
            "public_validation_filled_field_count": int(summary.get("filled_public_receipt_field_count") or 0),
            "public_validation_missing_value_count": int(
                summary.get("missing_public_receipt_field_value_count") or 0
            ),
            "public_validation_unknown_field_count": int(summary.get("unknown_public_receipt_field_count") or 0),
            "public_validation_unsafe_key_count": int(summary.get("unsafe_key_count") or 0),
            "public_validation_ready_bundle_count": int(summary.get("receipt_ready_count") or 0),
            "public_validation_clearable_gate_count": int(
                summary.get("can_clear_gate_from_validation_count") or 0
            ),
            "public_validation_production_ready": bool(summary.get("production_ready")),
            "public_receipt_validation_route_status": route_status,
            "public_receipt_route_next_action": next_action,
            "public_validation_next_action": next_action,
            "public_validation_safety_message": _(
                "Imported public validation metadata from %(file)s. Odoo retained only schema, "
                "status, public payload hash, aggregate counts, and safety booleans; no private "
                "receipt values or source evidence were copied.",
                file=self.validation_json_file_name,
            ),
        })
        self.write({"validation_json_file": False})
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Export Receipt"),
            "res_model": "l10n_am.external.private.export.receipt",
            "res_id": self.receipt_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def _load_packet(self):
        if not self.validation_json_file:
            raise UserError(_("Upload the public receipt validation JSON."))
        try:
            text = base64.b64decode(self.validation_json_file).decode("utf-8")
            packet = json.loads(text)
        except Exception as exc:
            raise UserError(_("The uploaded public receipt validation is not valid UTF-8 JSON.")) from exc
        if not isinstance(packet, dict):
            raise UserError(_("The uploaded public receipt validation must be a JSON object."))
        return packet

    def _validate_packet(self, packet, summary):
        if packet.get("schema") != PUBLIC_RECEIPT_VALIDATION_SCHEMA:
            raise UserError(_("Unsupported public receipt validation schema."))
        if packet.get("source_template_schema") != PUBLIC_RECEIPT_TEMPLATE_SCHEMA:
            raise UserError(_("Public receipt validation source template schema is unsupported."))
        payload_path = packet.get("payload_path") or ""
        if payload_path and payload_path != self.receipt_id.public_receipt_bridge_path:
            raise UserError(_("Public receipt validation is for a different bridge artifact."))
        if packet.get("validation_status") not in {
            "missing_receipt_values",
            "receipt_values_present_but_not_ready",
            "ready_for_public_sync_review",
        }:
            raise UserError(_("Public receipt validation status is not safe to import."))

        int_keys = (
            "receipt_count",
            "matched_receipt_count",
            "unknown_receipt_count",
            "blocked_gate_count",
            "expected_public_receipt_field_count",
            "provided_public_receipt_field_count",
            "filled_public_receipt_field_count",
            "missing_public_receipt_field_value_count",
            "unknown_public_receipt_field_count",
            "unsafe_key_count",
            "receipt_ready_count",
            "can_clear_gate_from_validation_count",
        )
        counters = {key: int(summary.get(key) or 0) for key in int_keys}
        if any(value < 0 for value in counters.values()):
            raise UserError(_("Public receipt validation counters cannot be negative."))
        if counters["filled_public_receipt_field_count"] > counters["expected_public_receipt_field_count"]:
            raise UserError(_("Public receipt validation filled fields cannot exceed expected fields."))
        if counters["receipt_ready_count"] > counters["receipt_count"]:
            raise UserError(_("Public receipt validation ready receipts cannot exceed receipt count."))
        if counters["unknown_receipt_count"] or counters["unknown_public_receipt_field_count"]:
            raise UserError(_("Public receipt validation with unknown receipts or fields is not safe to import."))
        if counters["unsafe_key_count"] or packet.get("unsafe_key_paths"):
            raise UserError(_("Public receipt validation with unsafe keys is not safe to import."))
        if counters["can_clear_gate_from_validation_count"]:
            raise UserError(_("Public receipt validation cannot clear owner, approval, or private-data gates."))
        if bool(summary.get("production_ready")):
            raise UserError(_("Public receipt validation cannot mark production ready."))

        receipts = packet.get("receipts") or []
        if not isinstance(receipts, list):
            raise UserError(_("Public receipt validation receipts must be a list."))
        bundle = next(
            (
                receipt
                for receipt in receipts
                if isinstance(receipt, dict) and receipt.get("bundle_id") == ARMOSPHERA_BUNDLE_ID
            ),
            None,
        )
        if not bundle:
            raise UserError(_("Public receipt validation does not include the Armosphera TB/GL bundle."))
        if int(bundle.get("unknown_public_receipt_field_count") or 0):
            raise UserError(_("Armosphera public validation bundle has unknown fields."))
        if bool(bundle.get("can_clear_gate_from_validation")):
            raise UserError(_("Armosphera public validation bundle cannot clear gates."))

        safety = packet.get("safety") or {}
        required_true = (
            "read_only",
            "metadata_only",
            "payload_hash_only",
            "does_not_echo_receipt_values",
        )
        required_false = (
            "stores_filled_receipt_values",
            "stores_private_file_paths",
            "stores_private_file_names",
            "stores_private_hashes",
            "stores_source_headers",
            "stores_source_rows",
            "stores_amounts_or_totals",
            "stores_partner_names",
            "stores_taxpayer_identifiers",
            "stores_credentials",
            "stores_certificates",
            "stores_private_keys",
            "imports_files",
            "connects_to_odoo",
            "creates_odoo_records",
            "clears_owner_gates",
            "approves_chart",
            "approves_tax_mapping",
            "files_tax_returns",
            "signs_or_submits_einvoices",
            "publishes_reports",
            "posts_journals",
            "calls_taxservice",
            "calls_external_services",
            "calls_ai_models",
        )
        missing_true = [key for key in required_true if not bool(safety.get(key))]
        unsafe_false = [key for key in required_false if bool(safety.get(key))]
        if missing_true or unsafe_false:
            raise UserError(_(
                "Public receipt validation safety flags are not acceptable: %(flags)s",
                flags=", ".join(sorted(missing_true + unsafe_false)),
            ))

    def _validation_route(self, packet, summary):
        if packet.get("validation_status") == "ready_for_public_sync_review":
            return (
                "public_validation_ready_for_review",
                "public_validation_imported",
                _(
                    "Public aggregate validation is ready for review. Continue Odoo TB/GL pair "
                    "preflight and guarded import review, but do not clear production gates from "
                    "public validation alone."
                ),
            )
        if int(summary.get("missing_public_receipt_field_value_count") or 0):
            return (
                "public_validation_missing_values",
                "public_validation_imported",
                _(
                    "Public aggregate validation was imported and still has missing receipt values. "
                    "Complete the private Armosphera evidence review outside public git, regenerate "
                    "the bridge and validation artifacts, then import the refreshed validation JSON."
                ),
            )
        return (
            "public_validation_invalid",
            "public_validation_invalid",
            _("Review and regenerate the public aggregate validation artifact before continuing."),
        )
