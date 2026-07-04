# Part of l10n_am_einvoice. See LICENSE for copyright/license details.
#
# HayHashvapah MCP connector contract.
#
# This file defines the Odoo-side payload contract for a future
# HayHashvapah MCP connector to taxservice.am. It intentionally performs no
# network I/O. Preparing a request only materializes deterministic JSON and a
# checksum for reviewer handoff. MCP calls, Tax Service submission, status
# polling, cancellation, and signature work are blocked until the exact MCP
# transport, credentials, certificate policy, SRC schema mapping, and CPA/SRC
# approvals are supplied.

import hashlib
import json
import re

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


PAYLOAD_SCHEMA = "odoo_armenia_hayhashvapah_einvoice_payload.v1"
FISCAL_ENGINE_SOURCE_REPO_URL = "https://github.com/SamStep74/A1-Localization-AM"
FISCAL_ENGINE_SOURCE_REF = "SamStep74/A1-Localization-AM@main"

MCP_ANSWER_KEYS = (
    "exact_mcp_repo_url",
    "mcp_transport",
    "mcp_server_ref",
    "mcp_tool_contract_review",
    "dry_run_payload_validation_scope",
    "taxservice_sandbox_credentials",
    "credentials_custody_policy",
    "certificate_custody_policy",
    "src_einvoice_schema_mapping",
    "signature_workflow_policy",
    "pilot_company_scope",
    "live_submission_approval_status",
    "approval_status",
)
MCP_CONTRACT_ANSWER_KEYS = (
    "exact_mcp_repo_url",
    "mcp_transport",
    "mcp_server_ref",
    "mcp_tool_contract_review",
    "dry_run_payload_validation_scope",
    "approval_status",
)
TAXSERVICE_ANSWER_KEYS = (
    "taxservice_sandbox_credentials",
    "src_einvoice_schema_mapping",
    "pilot_company_scope",
    "live_submission_approval_status",
    "approval_status",
)
SECURITY_ANSWER_KEYS = (
    "credentials_custody_policy",
    "certificate_custody_policy",
    "signature_workflow_policy",
    "approval_status",
)
MCP_ALLOWED_VALUES = {
    "mcp_transport": {"stdio", "http", "docker_service", "local_service", "blocked"},
    "dry_run_payload_validation_scope": {
        "validate_only",
        "prepare_only",
        "validate_and_prepare",
        "blocked",
    },
    "credentials_custody_policy": {
        "not_stored_in_odoo",
        "external_vault_required",
        "local_env_only",
        "blocked",
    },
    "certificate_custody_policy": {
        "not_stored_in_odoo",
        "external_signature_process",
        "hardware_token",
        "external_vault_required",
        "blocked",
    },
    "signature_workflow_policy": {
        "external_signature_only",
        "verify_evidence_only",
        "hardware_token",
        "blocked",
    },
    "live_submission_approval_status": {
        "blocked",
        "under_review",
        "approved_for_pilot",
        "approved_for_production",
        "rejected_with_changes",
    },
    "approval_status": {
        "blocked",
        "approved_for_dry_run_review",
        "approved_for_sandbox_pilot",
        "approved_for_live_pilot",
        "rejected_with_changes",
    },
}
MCP_UNSAFE_PAYLOAD_FLAGS = (
    "creates_odoo_records",
    "clears_owner_gates",
    "enables_mcp_calls",
    "starts_mcp_server",
    "connects_to_mcp",
    "connects_to_taxservice",
    "reads_credentials",
    "stores_credentials",
    "stores_certificates",
    "stores_private_keys",
    "signs_einvoices",
    "submits_einvoices",
    "polls_taxservice_status",
    "cancels_einvoices",
    "mutates_accounting_records",
    "posts_journals",
    "files_tax_returns",
    "runs_model_calls",
)


class ArmeniaEInvoiceMCPProfile(models.Model):
    _name = "l10n_am.einvoice.mcp.profile"
    _description = "Armenia HayHashvapah MCP Connector Profile"
    _order = "name, id"

    name = fields.Char(required=True, default="HayHashvapah MCP (disabled)")
    active = fields.Boolean(default=True)
    mode = fields.Selection(
        [
            ("disabled", "Disabled"),
            ("dry_run", "Dry-run payload only"),
        ],
        default="disabled",
        required=True,
        help="No production mode is available in this development slice.",
    )
    contract_status = fields.Selection(
        [
            ("missing_exact_repo", "Missing exact MCP repo/transport"),
            ("contract_review", "MCP contract review"),
            ("approved_for_dry_run", "Approved for dry-run only"),
        ],
        default="missing_exact_repo",
        required=True,
    )
    exact_mcp_repo_url = fields.Char(
        help="Owner-supplied GitHub URL for the HayHashvapah MCP server.",
    )
    fiscal_engine_source_repo_url = fields.Char(
        compute="_compute_fiscal_engine_source",
        store=True,
        readonly=True,
        help="Public fiscal-engine source repository used as lineage evidence. This is not the MCP server URL.",
    )
    fiscal_engine_source_ref = fields.Char(
        compute="_compute_fiscal_engine_source",
        store=True,
        readonly=True,
        help="Public source repository reference used for review lineage. This is not a runtime connector.",
    )
    fiscal_engine_source_role = fields.Selection(
        [
            ("reference_only", "Reference only"),
        ],
        compute="_compute_fiscal_engine_source",
        store=True,
        readonly=True,
        help="The discovered GitHub repository is reference evidence only; Odoo still needs the exact MCP server contract.",
    )
    mcp_server_ref = fields.Char(
        help="Local MCP server reference or transport label. No secrets are stored here.",
    )
    validate_tool_name = fields.Char(default="hayhashvapah.einvoice.validate", required=True)
    prepare_tool_name = fields.Char(default="hayhashvapah.einvoice.prepare", required=True)
    submit_tool_name = fields.Char(default="hayhashvapah.taxservice.submit", required=True)
    status_tool_name = fields.Char(default="hayhashvapah.taxservice.status", required=True)
    cancel_tool_name = fields.Char(default="hayhashvapah.taxservice.cancel", required=True)
    signature_verify_tool_name = fields.Char(default="hayhashvapah.signature.verify", required=True)
    credentials_policy = fields.Selection(
        [
            ("not_stored", "Credentials not stored in Odoo"),
            ("external_vault_required", "External vault required"),
        ],
        default="not_stored",
        required=True,
    )
    certificate_policy = fields.Selection(
        [
            ("not_stored", "Private keys/certificates not stored in Odoo"),
            ("external_signature_required", "External signature process required"),
        ],
        default="not_stored",
        required=True,
    )
    notes = fields.Text()

    @api.depends("name", "exact_mcp_repo_url")
    def _compute_fiscal_engine_source(self):
        for record in self:
            record.fiscal_engine_source_repo_url = FISCAL_ENGINE_SOURCE_REPO_URL
            record.fiscal_engine_source_ref = FISCAL_ENGINE_SOURCE_REF
            record.fiscal_engine_source_role = "reference_only"

    @api.constrains("mode", "credentials_policy", "certificate_policy")
    def _check_fail_closed_policy(self):
        for record in self:
            if record.mode not in ("disabled", "dry_run"):
                raise ValidationError(_("HayHashvapah MCP production mode is not available yet."))
            if record.credentials_policy != "not_stored":
                raise ValidationError(_("Odoo must not store HayHashvapah/Tax Service credentials yet."))
            if record.certificate_policy != "not_stored":
                raise ValidationError(_("Odoo must not store private keys or certificates yet."))


class ArmeniaEInvoiceMCPToolContract(models.Model):
    _name = "l10n_am.einvoice.mcp.tool.contract"
    _description = "Armenia HayHashvapah MCP Tool Contract"
    _order = "sequence, tool_name, id"

    sequence = fields.Integer(default=10)
    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    tool_name = fields.Char(required=True, index=True)
    phase = fields.Selection(
        [
            ("dry_run", "Dry-run"),
            ("review", "Review"),
            ("production_only", "Production only"),
        ],
        required=True,
        default="dry_run",
    )
    purpose = fields.Text(required=True)
    input_schema_json = fields.Text(required=True)
    output_schema_json = fields.Text(required=True)
    schema_checksum = fields.Char(compute="_compute_schema_checksum", store=True, readonly=True)
    enabled_by_default = fields.Boolean(default=False)
    network_call_allowed = fields.Boolean(default=False)
    starts_mcp_server = fields.Boolean(default=False)
    connects_to_taxservice = fields.Boolean(default=False)
    stores_credentials = fields.Boolean(default=False)
    stores_private_keys = fields.Boolean(default=False)
    signs_einvoices = fields.Boolean(default=False)
    submits_einvoices = fields.Boolean(default=False)
    posts_journals = fields.Boolean(default=False)
    approval_required = fields.Boolean(default=True)
    exact_mcp_repo_required = fields.Boolean(default=True)
    notes = fields.Text()

    _tool_name_unique = models.Constraint(
        "UNIQUE(tool_name)",
        "Each HayHashvapah MCP tool contract must have a unique tool name.",
    )

    @api.depends("tool_name", "input_schema_json", "output_schema_json")
    def _compute_schema_checksum(self):
        for record in self:
            payload = json.dumps(
                {
                    "tool_name": record.tool_name or "",
                    "input_schema": record._json_or_empty(record.input_schema_json),
                    "output_schema": record._json_or_empty(record.output_schema_json),
                },
                sort_keys=True,
                ensure_ascii=False,
            )
            record.schema_checksum = hashlib.sha256(payload.encode("utf-8")).hexdigest()

    @api.constrains(
        "input_schema_json",
        "output_schema_json",
        "enabled_by_default",
        "network_call_allowed",
        "starts_mcp_server",
        "stores_credentials",
        "stores_private_keys",
        "signs_einvoices",
        "submits_einvoices",
        "posts_journals",
    )
    def _check_tool_contract_is_review_only(self):
        for record in self:
            for field_name in ("input_schema_json", "output_schema_json"):
                schema = record._json_or_empty(record[field_name])
                if schema.get("type") != "object":
                    raise ValidationError(_("%s must be a JSON object schema.", field_name))
            if record.enabled_by_default:
                raise ValidationError(_("HayHashvapah MCP tools must remain disabled by default."))
            if record.network_call_allowed or record.starts_mcp_server:
                raise ValidationError(_("Tool contracts must not allow network calls or start MCP servers."))
            if record.stores_credentials or record.stores_private_keys:
                raise ValidationError(_("Tool contracts must not store credentials or private keys."))
            if record.signs_einvoices or record.submits_einvoices or record.posts_journals:
                raise ValidationError(_("Tool contracts must not sign, submit, or post accounting entries."))

    @staticmethod
    def _json_or_empty(value):
        if not value:
            return {}
        try:
            return json.loads(value)
        except (TypeError, ValueError) as exc:
            raise ValidationError(_("Tool contract schemas must be valid JSON: %(error)s", error=str(exc)))


class ArmeniaEInvoiceMCPAnswerPreview(models.Model):
    _name = "l10n_am.einvoice.mcp.answer.preview"
    _description = "Armenia HayHashvapah MCP Answer Preview"
    _order = "received_at desc, id desc"

    name = fields.Char(required=True)
    profile_id = fields.Many2one(
        "l10n_am.einvoice.mcp.profile",
        required=True,
        ondelete="restrict",
    )
    received_at = fields.Datetime(default=fields.Datetime.now, required=True)
    received_by = fields.Many2one("res.users", default=lambda self: self.env.user, required=True)
    validation_status = fields.Selection(
        [
            ("invalid_json", "Invalid JSON"),
            ("unsafe_payload", "Unsafe payload"),
            ("invalid_values", "Invalid values"),
            ("missing_answers", "Missing answers"),
            ("missing_evidence", "Missing evidence"),
            ("ready_for_contract_review", "Ready for contract review"),
            ("ready_for_dry_run_review", "Ready for dry-run review"),
            ("ready_for_sandbox_review", "Ready for sandbox review"),
            ("ready_for_live_review", "Ready for live review"),
        ],
        required=True,
        index=True,
    )
    payload_hash = fields.Char(readonly=True, index=True)
    expected_answer_key_count = fields.Integer(readonly=True)
    answered_key_count = fields.Integer(readonly=True)
    missing_key_count = fields.Integer(readonly=True)
    unknown_key_count = fields.Integer(readonly=True)
    invalid_value_count = fields.Integer(readonly=True)
    mcp_contract_answered_key_count = fields.Integer(readonly=True)
    mcp_contract_missing_key_count = fields.Integer(readonly=True)
    taxservice_answered_key_count = fields.Integer(readonly=True)
    taxservice_missing_key_count = fields.Integer(readonly=True)
    security_answered_key_count = fields.Integer(readonly=True)
    security_missing_key_count = fields.Integer(readonly=True)
    missing_keys = fields.Text(readonly=True)
    unknown_keys = fields.Text(readonly=True)
    invalid_values = fields.Text(readonly=True)
    evidence_present = fields.Boolean(readonly=True)
    owner_notes_present = fields.Boolean(readonly=True)
    exact_repo_url_present = fields.Boolean(readonly=True)
    mcp_transport_present = fields.Boolean(readonly=True)
    tool_contract_review_present = fields.Boolean(readonly=True)
    dry_run_scope_present = fields.Boolean(readonly=True)
    sandbox_credentials_reference_present = fields.Boolean(readonly=True)
    credential_policy_present = fields.Boolean(readonly=True)
    certificate_policy_present = fields.Boolean(readonly=True)
    src_schema_mapping_present = fields.Boolean(readonly=True)
    signature_policy_present = fields.Boolean(readonly=True)
    pilot_scope_present = fields.Boolean(readonly=True)
    live_submission_approval_present = fields.Boolean(readonly=True)
    approval_status_present = fields.Boolean(readonly=True)
    ready_for_connector_contract_review = fields.Boolean(readonly=True)
    ready_for_dry_run_connector_review = fields.Boolean(readonly=True)
    ready_for_taxservice_sandbox_review = fields.Boolean(readonly=True)
    ready_for_live_submission_review = fields.Boolean(readonly=True)
    ready_for_production_use = fields.Boolean(readonly=True)
    payload_stored = fields.Boolean(default=False, readonly=True)
    answer_body_stored = fields.Boolean(default=False, readonly=True)
    creates_odoo_records = fields.Boolean(default=False, readonly=True)
    clears_owner_gates = fields.Boolean(default=False, readonly=True)
    enables_mcp_calls = fields.Boolean(default=False, readonly=True)
    starts_mcp_server = fields.Boolean(default=False, readonly=True)
    connects_to_mcp = fields.Boolean(default=False, readonly=True)
    connects_to_taxservice = fields.Boolean(default=False, readonly=True)
    reads_credentials = fields.Boolean(default=False, readonly=True)
    stores_credentials = fields.Boolean(default=False, readonly=True)
    stores_certificates = fields.Boolean(default=False, readonly=True)
    stores_private_keys = fields.Boolean(default=False, readonly=True)
    signs_einvoices = fields.Boolean(default=False, readonly=True)
    submits_einvoices = fields.Boolean(default=False, readonly=True)
    polls_taxservice_status = fields.Boolean(default=False, readonly=True)
    cancels_einvoices = fields.Boolean(default=False, readonly=True)
    mutates_accounting_records = fields.Boolean(default=False, readonly=True)
    posts_journals = fields.Boolean(default=False, readonly=True)
    files_tax_returns = fields.Boolean(default=False, readonly=True)
    runs_model_calls = fields.Boolean(default=False, readonly=True)

    def action_open_profile(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah MCP Profile"),
            "res_model": "l10n_am.einvoice.mcp.profile",
            "res_id": self.profile_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_tool_contracts(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah MCP Tool Contracts"),
            "res_model": "l10n_am.einvoice.mcp.tool.contract",
            "view_mode": "list,form",
            "target": "current",
        }


class ArmeniaEInvoiceMCPRequest(models.Model):
    _name = "l10n_am.einvoice.mcp.request"
    _description = "Armenia HayHashvapah MCP Request"
    _order = "create_date desc, id desc"

    name = fields.Char(required=True, default="HayHashvapah MCP request")
    profile_id = fields.Many2one(
        "l10n_am.einvoice.mcp.profile", required=True, ondelete="restrict",
    )
    document_id = fields.Many2one(
        "l10n_am.einvoice.document", required=True, ondelete="restrict",
    )
    company_id = fields.Many2one(
        "res.company", related="document_id.company_id", store=True, readonly=True,
    )
    move_id = fields.Many2one(
        "account.move", related="document_id.move_id", store=True, readonly=True,
    )
    request_kind = fields.Selection(
        [
            ("validate", "Validate payload"),
            ("prepare", "Prepare payload"),
            ("submit", "Submit to Tax Service"),
            ("status", "Fetch Tax Service status"),
            ("cancel", "Cancel Tax Service document"),
            ("signature_verify", "Verify signature evidence"),
        ],
        default="prepare",
        required=True,
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("prepared", "Prepared locally"),
            ("blocked", "Blocked before external call"),
        ],
        default="draft",
        required=True,
    )
    tool_name = fields.Char(compute="_compute_tool_name", store=True, readonly=True)
    tool_contract_id = fields.Many2one(
        "l10n_am.einvoice.mcp.tool.contract",
        compute="_compute_tool_contract_id",
        store=True,
        readonly=True,
    )
    payload_json = fields.Text(readonly=True)
    payload_checksum = fields.Char(readonly=True, index=True)
    blocked_reason = fields.Text(readonly=True)
    mcp_call_blocked = fields.Boolean(default=True, readonly=True)
    mcp_call_attempted = fields.Boolean(default=False, readonly=True)
    taxservice_submission_blocked = fields.Boolean(default=True, readonly=True)
    taxservice_submission_attempted = fields.Boolean(default=False, readonly=True)
    credentials_stored = fields.Boolean(default=False, readonly=True)
    private_key_stored = fields.Boolean(default=False, readonly=True)
    response_metadata_json = fields.Text(readonly=True)

    @api.depends(
        "request_kind",
        "profile_id.validate_tool_name",
        "profile_id.prepare_tool_name",
        "profile_id.submit_tool_name",
        "profile_id.status_tool_name",
        "profile_id.cancel_tool_name",
        "profile_id.signature_verify_tool_name",
    )
    def _compute_tool_name(self):
        field_by_kind = {
            "validate": "validate_tool_name",
            "prepare": "prepare_tool_name",
            "submit": "submit_tool_name",
            "status": "status_tool_name",
            "cancel": "cancel_tool_name",
            "signature_verify": "signature_verify_tool_name",
        }
        for record in self:
            record.tool_name = getattr(
                record.profile_id, field_by_kind.get(record.request_kind, "prepare_tool_name"), ""
            )

    @api.depends("tool_name")
    def _compute_tool_contract_id(self):
        contracts = self.env["l10n_am.einvoice.mcp.tool.contract"].sudo()
        for record in self:
            record.tool_contract_id = contracts.search([
                ("tool_name", "=", record.tool_name),
                ("active", "=", True),
            ], limit=1)

    def action_prepare_payload(self):
        for record in self:
            if record.request_kind not in ("validate", "prepare"):
                record.write({
                    "state": "blocked",
                    "blocked_reason": _(
                        "Only validate/prepare payloads can be materialized before "
                        "the HayHashvapah MCP contract and live Tax Service approvals exist."
                    ),
                })
                raise UserError(record.blocked_reason)
            payload = record._build_payload()
            payload_text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
            record.write({
                "payload_json": payload_text,
                "payload_checksum": hashlib.sha256(payload_text.encode("utf-8")).hexdigest(),
                "state": "prepared",
                "blocked_reason": _(
                    "Payload prepared locally only. MCP calls and Tax Service submission are still blocked."
                ),
            })
        return True

    def action_call_mcp(self):
        raise UserError(_(
            "HayHashvapah MCP calls are blocked in Odoo until the exact MCP repo/transport, "
            "tool contract, credentials policy, certificate policy, SRC schema mapping, and "
            "CPA/SRC approvals are supplied."
        ))

    def action_submit_to_taxservice(self):
        raise UserError(_(
            "taxservice.am submission is blocked in Odoo. Prepare a local payload only; "
            "do not submit until live Tax Service approval and credential/certificate custody are approved."
        ))

    def action_fetch_taxservice_status(self):
        raise UserError(_("Tax Service status polling is blocked until the approved MCP connector exists."))

    def action_cancel_taxservice_document(self):
        raise UserError(_("Tax Service cancellation is blocked until the approved MCP connector exists."))

    def action_verify_signature_evidence(self):
        raise UserError(_("Signature verification is blocked until the approved MCP connector exists."))

    def _build_payload(self):
        self.ensure_one()
        document = self.document_id
        if document.state == "draft" or not document.raw_payload:
            raise UserError(_(
                "Generate the local draft XML before preparing a HayHashvapah MCP payload."
            ))
        lines = []
        for line in document.line_ids:
            lines.append({
                "description": line.name or "",
                "quantity": line.quantity or 0.0,
                "unitPrice": self._round_amd(line.unit_price),
                "netAmount": self._round_amd(line.line_extension_amount),
                "vatRate": line.tax_rate or 0.0,
                "vatAmount": self._round_amd(line.tax_amount),
                "lineTotal": self._round_amd(line.line_extension_amount_with_tax),
            })
        return {
            "schema": PAYLOAD_SCHEMA,
            "source": {
                "system": "odoo",
                "module": "l10n_am_einvoice",
                "documentModel": "l10n_am.einvoice.document",
                "documentId": document.id,
                "documentState": document.state,
                "moveId": document.move_id.id,
                "rawPayloadChecksum": document.xml_checksum or "",
            },
            "profile": {
                "profileId": self.profile_id.id,
                "mode": self.profile_id.mode,
                "contractStatus": self.profile_id.contract_status,
                "toolName": self.tool_name,
                "exactMcpRepoUrl": self.profile_id.exact_mcp_repo_url or "",
                "exactMcpServerRepoUrl": self.profile_id.exact_mcp_repo_url or "",
                "fiscalEngineSourceRepoUrl": self.profile_id.fiscal_engine_source_repo_url or "",
                "fiscalEngineSourceRef": self.profile_id.fiscal_engine_source_ref or "",
                "fiscalEngineSourceRole": self.profile_id.fiscal_engine_source_role or "",
                "mcpServerRef": self.profile_id.mcp_server_ref or "",
            },
            "toolContract": {
                "toolName": self.tool_contract_id.tool_name or self.tool_name,
                "phase": self.tool_contract_id.phase or "",
                "schemaChecksum": self.tool_contract_id.schema_checksum or "",
                "enabledByDefault": bool(self.tool_contract_id.enabled_by_default),
                "networkCallAllowed": bool(self.tool_contract_id.network_call_allowed),
                "approvalRequired": bool(self.tool_contract_id.approval_required),
            },
            "invoice": {
                "number": document.move_id.name or document.name or "",
                "issueDate": document.issue_date.isoformat() if document.issue_date else "",
                "creationDate": document.issue_date.isoformat() if document.issue_date else "",
                "dueDate": document.due_date.isoformat() if document.due_date else "",
                "currency": document.currency_id.name or "AMD",
                "transactionType": document.src_transaction_type or "",
                "supplier": {
                    "name": document.seller_name or "",
                    "taxId": self._normalize_hvhh(document.seller_tax_id),
                    "vatId": self._normalize_hvhh(document.seller_tax_id),
                    "address": document.seller_address or "",
                },
                "buyer": {
                    "name": document.buyer_name or "",
                    "taxId": self._normalize_hvhh(document.buyer_tax_id),
                    "address": document.buyer_address or "",
                },
                "lines": lines,
                "totals": {
                    "totalNet": self._round_amd(document.line_extension_amount),
                    "totalVat": self._round_amd(sum(document.line_ids.mapped("tax_amount"))),
                    "totalAmount": self._round_amd(document.payable_amount),
                },
            },
            "safety": {
                "draftOnly": True,
                "mcpCallBlocked": True,
                "taxserviceSubmissionBlocked": True,
                "credentialsIncluded": False,
                "privateKeyIncluded": False,
                "odooAccountingMutation": False,
            },
        }

    @staticmethod
    def _round_amd(value):
        try:
            return int(round(float(value or 0.0)))
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def _normalize_hvhh(value):
        digits = re.sub(r"\D", "", value or "")
        if len(digits) > 8 and digits.startswith("374"):
            digits = digits[-8:]
        return digits[-8:] if len(digits) >= 8 else digits


class ArmeniaEInvoiceMCPAnswerPreviewWizard(models.TransientModel):
    _name = "l10n_am.einvoice.mcp.answer.preview.wizard"
    _description = "Armenia HayHashvapah MCP Answer Preview Wizard"

    profile_id = fields.Many2one(
        "l10n_am.einvoice.mcp.profile",
        required=True,
        default=lambda self: self.env.ref(
            "l10n_am_einvoice.hayhashvapah_mcp_profile_disabled",
            raise_if_not_found=False,
        ),
    )
    answer_payload = fields.Text(required=True)

    def action_create_preview(self):
        self.ensure_one()
        preview = self.env["l10n_am.einvoice.mcp.answer.preview"].create(
            self._prepare_preview_values()
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah MCP Answer Preview"),
            "res_model": "l10n_am.einvoice.mcp.answer.preview",
            "res_id": preview.id,
            "view_mode": "form",
            "target": "current",
        }

    def _prepare_preview_values(self):
        self.ensure_one()
        payload_text = self.answer_payload or ""
        payload_hash = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()
        base_values = self._base_preview_values(payload_hash)
        try:
            payload = json.loads(payload_text)
        except (TypeError, ValueError):
            return {
                **base_values,
                "validation_status": "invalid_json",
                "missing_keys": "\n".join(list(MCP_ANSWER_KEYS) + ["valid_json"]),
                "missing_key_count": len(MCP_ANSWER_KEYS) + 1,
            }
        if not isinstance(payload, dict):
            return {
                **base_values,
                "validation_status": "invalid_json",
                "missing_keys": "\n".join(list(MCP_ANSWER_KEYS) + ["json_object"]),
                "missing_key_count": len(MCP_ANSWER_KEYS) + 1,
            }
        answers = self._answers_from_payload(payload)
        if not isinstance(answers, dict):
            return {
                **base_values,
                "validation_status": "invalid_json",
                "missing_keys": "\n".join(list(MCP_ANSWER_KEYS) + ["answers"]),
                "missing_key_count": len(MCP_ANSWER_KEYS) + 1,
            }

        answered_keys = [
            key for key in MCP_ANSWER_KEYS
            if self._answer_value(answers, key)
        ]
        answered_set = set(answered_keys)
        missing_keys = [key for key in MCP_ANSWER_KEYS if key not in answered_set]
        unknown_keys = sorted(set(answers) - set(MCP_ANSWER_KEYS))
        invalid_values = self._invalid_values(answers)
        unsafe_flags = self._unsafe_flags(payload)
        evidence_present = bool(str(payload.get("evidence") or "").strip())
        owner_notes_present = bool(str(payload.get("owner_notes") or "").strip())
        mcp_answered = [key for key in MCP_CONTRACT_ANSWER_KEYS if key in answered_set]
        taxservice_answered = [key for key in TAXSERVICE_ANSWER_KEYS if key in answered_set]
        security_answered = [key for key in SECURITY_ANSWER_KEYS if key in answered_set]
        mcp_missing = [key for key in MCP_CONTRACT_ANSWER_KEYS if key not in answered_set]
        taxservice_missing = [key for key in TAXSERVICE_ANSWER_KEYS if key not in answered_set]
        security_missing = [key for key in SECURITY_ANSWER_KEYS if key not in answered_set]
        approval = self._answer_value(answers, "approval_status")
        dry_run_scope = self._answer_value(answers, "dry_run_payload_validation_scope")
        live_approval = self._answer_value(answers, "live_submission_approval_status")
        contract_ready = (
            not mcp_missing
            and evidence_present
            and not invalid_values
            and not unsafe_flags
        )
        dry_run_ready = (
            contract_ready
            and dry_run_scope in {"validate_only", "prepare_only", "validate_and_prepare"}
            and approval in {
                "approved_for_dry_run_review",
                "approved_for_sandbox_pilot",
                "approved_for_live_pilot",
            }
        )
        sandbox_ready = (
            dry_run_ready
            and not taxservice_missing
            and not security_missing
            and approval in {"approved_for_sandbox_pilot", "approved_for_live_pilot"}
        )
        live_ready = (
            sandbox_ready
            and live_approval in {"approved_for_pilot", "approved_for_production"}
            and approval == "approved_for_live_pilot"
        )
        if unsafe_flags:
            validation_status = "unsafe_payload"
        elif invalid_values:
            validation_status = "invalid_values"
        elif live_ready:
            validation_status = "ready_for_live_review"
        elif sandbox_ready:
            validation_status = "ready_for_sandbox_review"
        elif dry_run_ready:
            validation_status = "ready_for_dry_run_review"
        elif contract_ready:
            validation_status = "ready_for_contract_review"
        elif missing_keys:
            validation_status = "missing_answers"
        elif not evidence_present:
            validation_status = "missing_evidence"
        else:
            validation_status = "missing_answers"
        return {
            **base_values,
            "validation_status": validation_status,
            "answered_key_count": len(answered_keys),
            "missing_key_count": len(missing_keys),
            "unknown_key_count": len(unknown_keys),
            "invalid_value_count": len(invalid_values),
            "mcp_contract_answered_key_count": len(mcp_answered),
            "mcp_contract_missing_key_count": len(mcp_missing),
            "taxservice_answered_key_count": len(taxservice_answered),
            "taxservice_missing_key_count": len(taxservice_missing),
            "security_answered_key_count": len(security_answered),
            "security_missing_key_count": len(security_missing),
            "missing_keys": "\n".join(missing_keys),
            "unknown_keys": "\n".join(unknown_keys),
            "invalid_values": "\n".join(invalid_values),
            "evidence_present": evidence_present,
            "owner_notes_present": owner_notes_present,
            "exact_repo_url_present": "exact_mcp_repo_url" in answered_set,
            "mcp_transport_present": "mcp_transport" in answered_set,
            "tool_contract_review_present": "mcp_tool_contract_review" in answered_set,
            "dry_run_scope_present": "dry_run_payload_validation_scope" in answered_set,
            "sandbox_credentials_reference_present": "taxservice_sandbox_credentials" in answered_set,
            "credential_policy_present": "credentials_custody_policy" in answered_set,
            "certificate_policy_present": "certificate_custody_policy" in answered_set,
            "src_schema_mapping_present": "src_einvoice_schema_mapping" in answered_set,
            "signature_policy_present": "signature_workflow_policy" in answered_set,
            "pilot_scope_present": "pilot_company_scope" in answered_set,
            "live_submission_approval_present": "live_submission_approval_status" in answered_set,
            "approval_status_present": "approval_status" in answered_set,
            "ready_for_connector_contract_review": contract_ready,
            "ready_for_dry_run_connector_review": dry_run_ready,
            "ready_for_taxservice_sandbox_review": sandbox_ready,
            "ready_for_live_submission_review": live_ready,
            "ready_for_production_use": False,
            **{flag: flag in unsafe_flags for flag in MCP_UNSAFE_PAYLOAD_FLAGS},
        }

    def _base_preview_values(self, payload_hash):
        return {
            "name": _("HayHashvapah MCP answer preview"),
            "profile_id": self.profile_id.id,
            "payload_hash": payload_hash,
            "expected_answer_key_count": len(MCP_ANSWER_KEYS),
            "answered_key_count": 0,
            "missing_key_count": len(MCP_ANSWER_KEYS),
            "unknown_key_count": 0,
            "invalid_value_count": 0,
            "mcp_contract_answered_key_count": 0,
            "mcp_contract_missing_key_count": len(MCP_CONTRACT_ANSWER_KEYS),
            "taxservice_answered_key_count": 0,
            "taxservice_missing_key_count": len(TAXSERVICE_ANSWER_KEYS),
            "security_answered_key_count": 0,
            "security_missing_key_count": len(SECURITY_ANSWER_KEYS),
            "missing_keys": "\n".join(MCP_ANSWER_KEYS),
            "unknown_keys": "",
            "invalid_values": "",
            "evidence_present": False,
            "owner_notes_present": False,
            "payload_stored": False,
            "answer_body_stored": False,
            **{flag: False for flag in MCP_UNSAFE_PAYLOAD_FLAGS},
        }

    @staticmethod
    def _answers_from_payload(payload):
        answer_template = payload.get("answer_template")
        if isinstance(answer_template, dict) and isinstance(answer_template.get("answers"), dict):
            return answer_template["answers"]
        return payload.get("answers")

    @staticmethod
    def _answer_value(answers, key):
        return str(answers.get(key) or "").strip()

    @staticmethod
    def _invalid_values(answers):
        invalid = []
        for key, allowed_values in MCP_ALLOWED_VALUES.items():
            value = str(answers.get(key) or "").strip()
            if value and value not in allowed_values:
                invalid.append("%s=%s" % (key, value))
        return invalid

    @staticmethod
    def _unsafe_flags(payload):
        containers = [payload]
        for key in ("safety", "flags", "effects"):
            value = payload.get(key)
            if isinstance(value, dict):
                containers.append(value)
        unsafe = set()
        for container in containers:
            for flag in MCP_UNSAFE_PAYLOAD_FLAGS:
                if bool(container.get(flag)):
                    unsafe.add(flag)
        return unsafe
