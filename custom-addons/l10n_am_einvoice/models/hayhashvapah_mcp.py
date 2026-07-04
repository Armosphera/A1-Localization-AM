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

    @api.constrains("mode", "credentials_policy", "certificate_policy")
    def _check_fail_closed_policy(self):
        for record in self:
            if record.mode not in ("disabled", "dry_run"):
                raise ValidationError(_("HayHashvapah MCP production mode is not available yet."))
            if record.credentials_policy != "not_stored":
                raise ValidationError(_("Odoo must not store HayHashvapah/Tax Service credentials yet."))
            if record.certificate_policy != "not_stored":
                raise ValidationError(_("Odoo must not store private keys or certificates yet."))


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
                "mcpServerRef": self.profile_id.mcp_server_ref or "",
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
