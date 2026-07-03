from odoo import _, fields, models


class ArmeniaTaxReportMapping(models.Model):
    _name = "l10n_am.tax.report.mapping"
    _description = "Armenia Tax Report Mapping Candidate"
    _order = "report_kind, sequence, box_code"

    sequence = fields.Integer(default=100, required=True)
    active = fields.Boolean(default=True)
    report_kind = fields.Selection(
        [
            ("vat", "VAT return"),
            ("profit_tax", "Profit tax return"),
            ("employee_income_tax", "Employee income tax withholding"),
            ("other", "Other tax report"),
        ],
        required=True,
        default="vat",
    )
    report_code = fields.Char(required=True, index=True)
    box_code = fields.Char(required=True, index=True)
    box_name = fields.Char(required=True)
    box_name_hy = fields.Char()
    metric_kind = fields.Selection(
        [
            ("base_amount", "Base amount"),
            ("tax_amount", "Tax amount"),
            ("payable", "Payable"),
            ("credit", "Credit / recoverable"),
            ("informational", "Informational"),
        ],
        required=True,
        default="informational",
    )
    mapping_basis = fields.Selection(
        [
            ("odoo_tax", "Odoo tax"),
            ("account_codes", "Account codes"),
            ("external_source", "External source data"),
            ("manual_review", "Manual review"),
        ],
        required=True,
        default="manual_review",
    )
    mapped_tax_template_ids = fields.Char(
        help="Comma-separated Armenia chart-template tax IDs used by this report box.",
    )
    mapped_account_codes = fields.Char(
        help="Comma-separated Armenia chart account codes or ranges used by this report box.",
    )
    formula_note = fields.Text()
    legal_source_domain = fields.Selection(
        [
            ("arlis.am", "arlis.am"),
            ("petekamutner.am", "petekamutner.am"),
            ("accountant.am", "accountant.am"),
            ("datalex.am", "datalex.am"),
            ("owner_supplied", "Owner/accountant supplied"),
            ("unknown", "Unknown"),
        ],
        required=True,
        default="unknown",
    )
    legal_source_reference = fields.Char()
    review_status = fields.Selection(
        [
            ("needs_cpa_review", "Needs CPA review"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        required=True,
        default="needs_cpa_review",
    )
    implementation_state = fields.Selection(
        [
            ("metadata_only", "Metadata only"),
            ("ready_for_account_report", "Ready for Odoo account.report"),
            ("account_report_implemented", "Odoo account.report implemented"),
        ],
        required=True,
        default="metadata_only",
    )
    required_for_certification = fields.Boolean(default=True)
    blocks_production = fields.Boolean(default=True)
    safety_message = fields.Text(
        default=lambda self: _(
            "Mapping metadata only. Do not treat this as a certified Armenian tax return, "
            "do not create filings, and do not submit anything without accountant/legal approval."
        )
    )

    _tax_report_mapping_unique = models.Constraint(
        "UNIQUE(report_code, box_code)",
        "Only one Armenia tax report mapping is allowed per report code and box code.",
    )
