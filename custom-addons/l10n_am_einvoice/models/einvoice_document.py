# Part of l10n_am_einvoice. See LICENSE for copyright/license details.
#
# DRAFT e-invoice document model.
#
# This module produces **UBL 2.1** invoice XML locally. It does NOT
# contact the Armenian State Revenue Committee (SRC) e-invoice
# platform, does NOT perform PKI signing, and does NOT submit. The
# generated XML is **DRAFT** and **NOT FOR FILING**. The operator is
# expected to:
#
#   1. Review the rendered XML for accuracy.
#   2. Apply qualified e-Signature PKI (Armenian commercial CA) outside
#      Odoo.
#   3. Use the official external signing/upload process outside this
#      module if the XML is later approved for operational use.
#
# When the operator signs off locally, ``action_mark_signed_off`` flips
# state to ``signed_off`` for internal review tracking only. The XML is
# read-only once the document is in any state past ``draft``; only state
# transitions are allowed. Explicit safety fields record that Odoo did
# not sign, upload, submit to SRC, or validate against SRC's live schema.
#
# This module NEVER mutates Odoo Accounting beyond the
# ``l10n_am.einvoice.document`` and ``...line`` rows.

import hashlib
import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


DOCUMENT_STATE = [
    ("draft", "Draft"),
    ("generated", "Generated (DRAFT XML)"),
    ("signed_off", "Internally reviewed (DRAFT — NOT FOR FILING)"),
    ("ready_for_upload", "Prepared for external handoff (DRAFT)"),
    ("archived", "Archived internal review copy"),
]


class ArmeniaEInvoiceDocument(models.Model):
    _name = "l10n_am.einvoice.document"
    _description = "Armenia E-Invoice (UBL 2.1) Document"
    _order = "issue_date desc, id desc"

    name = fields.Char(required=True, default="Armenia e-invoice")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    partner_id = fields.Many2one("res.partner", required=True)
    move_id = fields.Many2one(
        "account.move", required=True, ondelete="restrict",
        help="Posted customer invoice (out_invoice) this document mirrors.",
    )
    state = fields.Selection(
        DOCUMENT_STATE, default="draft", required=True, index=True,
    )
    issue_date = fields.Date(required=True, default=fields.Date.context_today)
    due_date = fields.Date()
    src_transaction_type = fields.Char(
        string="SRC Transaction Type",
        help=(
            "DRAFT HayHashvapah/SRC transaction type. Required by the "
            "official e-invoice process before any approved external submission."
        ),
    )
    currency_id = fields.Many2one(
        "res.currency", required=True,
        default=lambda self: self.env.company.currency_id,
    )
    # Buyer
    buyer_name = fields.Char(compute="_compute_parties", store=True)
    buyer_tax_id = fields.Char(compute="_compute_parties", store=True)
    buyer_address = fields.Char(compute="_compute_parties", store=True)
    # Seller
    seller_name = fields.Char(compute="_compute_parties", store=True)
    seller_tax_id = fields.Char(compute="_compute_parties", store=True)
    seller_address = fields.Char(compute="_compute_parties", store=True)
    # Totals
    line_extension_amount = fields.Monetary(
        currency_field="currency_id", compute="_compute_totals",
        store=True, readonly=True,
    )
    tax_inclusive_amount = fields.Monetary(
        currency_field="currency_id", compute="_compute_totals",
        store=True, readonly=True,
    )
    payable_amount = fields.Monetary(
        currency_field="currency_id", compute="_compute_totals",
        store=True, readonly=True,
    )
    # XML payload (DRAFT UBL 2.1)
    raw_payload = fields.Text(readonly=True)
    xml_checksum = fields.Char(readonly=True, index=True)
    line_ids = fields.One2many("l10n_am.einvoice.document.line", "document_id")
    notes = fields.Text()
    schema_validation_status = fields.Selection(
        [
            ("not_validated", "Not validated against SRC schema"),
            ("external_validation_required", "External SRC schema validation required"),
            ("validated_externally", "Validated outside Odoo"),
        ],
        default="not_validated",
        required=True,
        readonly=True,
    )
    official_submission_status = fields.Selection(
        [
            ("development_draft", "Development draft"),
            ("operator_review", "Operator review"),
            ("external_process_only", "External process only"),
        ],
        default="development_draft",
        required=True,
        readonly=True,
    )
    src_submission_blocked = fields.Boolean(
        default=True,
        readonly=True,
        help="This module has no SRC submission adapter. Submission stays outside Odoo.",
    )
    src_submission_attempted = fields.Boolean(default=False, readonly=True)
    pki_signing_attempted = fields.Boolean(
        default=False,
        readonly=True,
        help="Qualified e-signature PKI is not performed inside this module.",
    )
    provider_upload_attempted = fields.Boolean(
        default=False,
        readonly=True,
        help="Commercial e-invoice provider upload is not performed inside this module.",
    )

    @api.depends("move_id")
    def _compute_parties(self):
        for record in self:
            if not record.move_id:
                record.buyer_name = record.buyer_tax_id = record.buyer_address = ""
                record.seller_name = record.seller_tax_id = record.seller_address = ""
                continue
            invoice = record.move_id
            record.buyer_name = invoice.partner_id.display_name or ""
            record.buyer_tax_id = invoice.partner_id.vat or ""
            record.buyer_address = " ".join(filter(None, [
                invoice.partner_id.street, invoice.partner_id.street2,
                invoice.partner_id.city, invoice.partner_id.state_id.name or "",
                invoice.partner_id.zip,
            ]))
            company = invoice.company_id
            record.seller_name = company.display_name or ""
            record.seller_tax_id = company.vat or ""
            record.seller_address = " ".join(filter(None, [
                company.street, company.street2, company.city,
                company.state_id.name or "", company.zip,
            ]))

    @api.depends("line_ids", "line_ids.line_extension_amount",
                 "line_ids.tax_amount")
    def _compute_totals(self):
        for record in self:
            record.line_extension_amount = sum(
                record.line_ids.mapped("line_extension_amount")
            )
            record.tax_inclusive_amount = sum(
                record.line_ids.mapped("line_extension_amount_with_tax")
            )
            record.payable_amount = record.tax_inclusive_amount

    def action_generate(self):
        for record in self:
            if record.state not in ("draft",):
                raise UserError(_(
                    "Documents can only be generated from 'draft' state; "
                    "current state is %s." % record.state
                ))
            if record.move_id.state != "posted":
                raise UserError(_(
                    "The linked account.move must be posted before "
                    "generating the UBL 2.1 XML."
                ))
            record.line_ids.unlink()
            line_vals = []
            for move_line in record.move_id.invoice_line_ids:
                line_vals.append((0, 0, {
                    "name": move_line.name or "",
                    "quantity": move_line.quantity,
                    "unit_price": move_line.price_unit,
                    "tax_rate": 0.0,  # DRAFT — operator must wire this
                    "tax_amount": 0.0,
                }))
            if line_vals:
                record.write({"line_ids": line_vals})
            xml = self.env["l10n_am.einvoice.ubl"].generate(record)
            record.write({
                "raw_payload": xml,
                "xml_checksum": hashlib.sha256(
                    (xml or "").encode("utf-8")
                ).hexdigest(),
                "state": "generated",
                "schema_validation_status": "external_validation_required",
                "official_submission_status": "operator_review",
            })
        return True

    def action_mark_signed_off(self):
        for record in self:
            if record.state != "generated":
                raise UserError(_(
                    "Only 'generated' documents can be marked internally reviewed; current "
                    "state is %s." % record.state
                ))
            record.state = "signed_off"
        return True

    def action_mark_ready_for_upload(self):
        for record in self:
            if record.state != "signed_off":
                raise UserError(_(
                    "Only 'signed_off' documents can be marked ready; current "
                    "state is %s." % record.state
                ))
            record.state = "ready_for_upload"
        return True

    def action_mark_archived(self):
        for record in self:
            if record.state != "ready_for_upload":
                raise UserError(_(
                    "Only 'ready_for_upload' documents can be archived; "
                    "current state is %s." % record.state
                ))
            record.state = "archived"
        return True

    def action_sign_in_odoo(self):
        raise UserError(_(
            "PKI signing is intentionally disabled in Odoo for Armenia e-invoices. "
            "Use the approved external qualified e-signature process after CPA/legal review."
        ))

    def action_upload_to_provider(self):
        raise UserError(_(
            "Provider upload is intentionally disabled in Odoo for Armenia e-invoices. "
            "This module only prepares a local draft XML review packet."
        ))

    def action_submit_to_src(self):
        raise UserError(_(
            "SRC submission is intentionally disabled in Odoo for Armenia e-invoices. "
            "Validate/sign/upload through the official external process."
        ))

    def action_prepare_hayhashvapah_mcp_payload(self):
        self.ensure_one()
        profile = self.env["l10n_am.einvoice.mcp.profile"].search(
            [("active", "=", True)], limit=1
        )
        if not profile:
            raise UserError(_(
                "No HayHashvapah MCP connector profile is configured. "
                "Create a disabled/dry-run profile before preparing a payload."
            ))
        request = self.env["l10n_am.einvoice.mcp.request"].create({
            "name": "%s HayHashvapah MCP payload" % (self.name or self.move_id.name),
            "profile_id": profile.id,
            "document_id": self.id,
            "request_kind": "prepare",
        })
        request.action_prepare_payload()
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah MCP Payload"),
            "res_model": "l10n_am.einvoice.mcp.request",
            "view_mode": "form",
            "res_id": request.id,
            "target": "current",
        }

    def action_reset_to_draft(self):
        for record in self:
            record.write({
                "state": "draft",
                "xml_checksum": False,
                "schema_validation_status": "not_validated",
                "official_submission_status": "development_draft",
            })
            record.raw_payload = False
        return True


class ArmeniaEInvoiceDocumentLine(models.Model):
    _name = "l10n_am.einvoice.document.line"
    _description = "Armenia E-Invoice Document Line"
    _order = "sequence, id"

    document_id = fields.Many2one(
        "l10n_am.einvoice.document", required=True, ondelete="cascade",
        index=True,
    )
    currency_id = fields.Many2one(
        "res.currency", related="document_id.currency_id", store=True,
    )
    sequence = fields.Integer(default=10)
    name = fields.Char(required=True)
    quantity = fields.Float(digits="Product Unit of Measure", default=1.0)
    unit_price = fields.Monetary(currency_field="currency_id", default=0.0)
    tax_rate = fields.Float(help="DRAFT — verify with current Armenian Tax Code.")
    tax_amount = fields.Monetary(currency_field="currency_id", default=0.0)
    line_extension_amount = fields.Monetary(
        currency_field="currency_id", compute="_compute_line",
        store=True, readonly=True,
    )
    line_extension_amount_with_tax = fields.Monetary(
        currency_field="currency_id", compute="_compute_line",
        store=True, readonly=True,
    )

    @api.depends("quantity", "unit_price", "tax_amount")
    def _compute_line(self):
        for line in self:
            ext = (line.quantity or 0.0) * (line.unit_price or 0.0)
            line.line_extension_amount = ext
            line.line_extension_amount_with_tax = ext + (line.tax_amount or 0.0)
