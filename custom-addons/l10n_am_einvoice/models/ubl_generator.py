# Part of l10n_am_einvoice. See LICENSE for copyright/license details.
#
# DRAFT UBL 2.1 generator.
#
# Produces a draft UBL 2.1 invoice XML local to Odoo. The operator
# reviews the XML and (separately) applies qualified e-Signature PKI
# before submitting to the Armenian SRC e-invoice platform via the
# authorized commercial e-invoice service provider.
#
# **DRAFT NOTICE**:
# - The XML namespace and element names follow UBL 2.1 (OASIS). The
#   Armenian SRC e-invoice spec is a 2016+ Armenian overlay on UBL 2.1;
#   the SRC may require local extensions (e.g., `cac:AdditionalAtrributes`
#   for Armenian-specific tax-class codes) that this draft does NOT
#   generate. CPA + SRC-spec verification is required before any
#   output of this generator is submitted to SRC.
# - This module does NOT include a UBL 2.1 schema-validator. The
#   operator should validate generated XML against the SRC-published
#   XSD before submission.

import html
import logging
from datetime import datetime

from odoo import _, models

_logger = logging.getLogger(__name__)


class ArmeniaEInvoiceUBLGenerator(models.AbstractModel):
    _name = "l10n_am.einvoice.ubl"
    _description = "Armenia E-Invoice UBL 2.1 Generator (DRAFT)"

    def generate(self, record):
        """Return a UBL 2.1 invoice XML string for the given document.

        DRAFT — operator must validate namespace + schema before submit.
        """
        lines_xml = self._render_lines(record)
        return (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"'
            ' xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"'
            ' xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"'
            ' xmlns:ext="urn:oasis:names:specification:ubl:schema:xsd:CommonExtensionComponents-2">'
            f'<cbc:ID>{html.escape(record.move_id.name or "")}</cbc:ID>'
            f'<cbc:IssueDate>{record.issue_date.isoformat() if record.issue_date else ""}</cbc:IssueDate>'
            f'<cbc:DocumentCurrencyCode>{record.currency_id.name or ""}</cbc:DocumentCurrencyCode>'
            f'<cac:AccountingSupplierParty><cac:Party><cac:PartyName><cbc:Name>{html.escape(record.seller_name or "")}</cbc:Name></cac:PartyName>'
            f'<cac:PartyTaxScheme><cbc:CompanyID>{html.escape(record.seller_tax_id or "")}</cbc:CompanyID></cac:PartyTaxScheme></cac:Party></cac:AccountingSupplierParty>'
            f'<cac:AccountingCustomerParty><cac:Party><cac:PartyName><cbc:Name>{html.escape(record.buyer_name or "")}</cbc:Name></cac:PartyName>'
            f'<cac:PartyTaxScheme><cbc:CompanyID>{html.escape(record.buyer_tax_id or "")}</cbc:CompanyID></cac:PartyTaxScheme></cac:Party></cac:AccountingCustomerParty>'
            f'{lines_xml}'
            f'<cac:LegalMonetaryTotal>'
            f'<cbc:LineExtensionAmount currencyID="{record.currency_id.name or ""}">{record.line_extension_amount or 0:.2f}</cbc:LineExtensionAmount>'
            f'<cbc:PayableAmount currencyID="{record.currency_id.name or ""}">{record.payable_amount or 0:.2f}</cbc:PayableAmount>'
            f'</cac:LegalMonetaryTotal>'
            '</Invoice>'
        )

    def _render_lines(self, record):
        out = []
        for line in record.line_ids:
            ext = line.line_extension_amount or 0.0
            total = line.line_extension_amount_with_tax or 0.0
            tax = line.tax_amount or 0.0
            cur = record.currency_id.name or ""
            out.append(
                f'<cac:InvoiceLine>'
                f'<cbc:ID>{line.sequence}</cbc:ID>'
                f'<cbc:LineExtensionAmount currencyID="{cur}">{ext:.2f}</cbc:LineExtensionAmount>'
                f'<cac:TaxTotal><cbc:TaxAmount currencyID="{cur}">{tax:.2f}</cbc:TaxAmount></cac:TaxTotal>'
                f'<cac:Item><cbc:Description>{html.escape(line.name or "")}</cbc:Description></cac:Item>'
                f'<cac:Price><cbc:PriceAmount currencyID="{cur}">{(line.unit_price or 0):.2f}</cbc:PriceAmount></cac:Price>'
                f'<cbc:InvoicedQuantity unitCode="C62">{line.quantity or 0:.2f}</cbc:InvoicedQuantity>'
                f'</cac:InvoiceLine>'
            )
        return "".join(out)
