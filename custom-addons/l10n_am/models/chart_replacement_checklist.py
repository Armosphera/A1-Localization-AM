from odoo import _, api, fields, models, tools
from odoo.exceptions import UserError


class ArmeniaChartReplacementChecklistLine(models.Model):
    _name = "l10n_am.chart.replacement.checklist.line"
    _description = "Armenia Chart Replacement Checklist Line"
    _auto = False
    _order = "chart_template_code, id"

    chart_template_code = fields.Char(readonly=True)
    latest_proof_id = fields.Many2one("l10n_am.chart.load.proof", readonly=True)
    approval_packet_id = fields.Many2one("l10n_am.chart.approval.packet", readonly=True)
    chart_source_id = fields.Many2one("l10n_am.chart.source", readonly=True)
    proof_state = fields.Selection(
        [
            ("missing", "Missing"),
            ("draft", "Draft"),
            ("passed", "Passed"),
            ("failed", "Failed"),
        ],
        readonly=True,
    )
    packet_state = fields.Selection(
        [
            ("missing", "Missing"),
            ("draft", "Draft"),
            ("blocked", "Blocked"),
            ("ready_for_source_apply", "Ready for Source Apply"),
            ("applied_to_source", "Applied to Source"),
            ("rejected", "Rejected"),
        ],
        readonly=True,
    )
    accountant_approval_status = fields.Selection(
        [
            ("pending", "Pending"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        readonly=True,
    )
    cpa_review_status = fields.Selection(
        [
            ("pending", "Pending"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        readonly=True,
    )
    tax_mapping_review_status = fields.Selection(
        [
            ("pending", "Pending"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        readonly=True,
    )
    source_document_reference = fields.Char(readonly=True)
    approval_reference = fields.Char(readonly=True)
    country_code = fields.Char(readonly=True)
    fiscal_country_code = fields.Char(readonly=True)
    account_count = fields.Integer(readonly=True)
    tax_count = fields.Integer(readonly=True)
    account_template_rows = fields.Integer(readonly=True)
    account_group_rows = fields.Integer(readonly=True)
    tax_group_rows = fields.Integer(readonly=True)
    tax_template_rows = fields.Integer(readonly=True)
    fiscal_position_rows = fields.Integer(readonly=True)
    required_codes_present = fields.Char(readonly=True)
    required_codes_missing = fields.Char(readonly=True)
    missing_required_code_count = fields.Integer(readonly=True)
    non_digit_code_count = fields.Integer(readonly=True)
    non_4_digit_code_count = fields.Integer(readonly=True)
    duplicate_code_count = fields.Integer(readonly=True)
    pos_receivable_code = fields.Char(readonly=True)
    sale_tax_name = fields.Char(readonly=True)
    purchase_tax_name = fields.Char(readonly=True)
    rollback_confirmed = fields.Boolean(readonly=True)
    source_write_applied = fields.Boolean(readonly=True)
    account_account_count_delta = fields.Integer(readonly=True)
    account_tax_count_delta = fields.Integer(readonly=True)
    journal_posting_attempted = fields.Boolean(readonly=True)
    development_replacement_proven = fields.Boolean(readonly=True)
    production_replacement_ready = fields.Boolean(readonly=True)
    blocker_count = fields.Integer(readonly=True)
    next_action = fields.Selection(
        [
            ("run_chart_load_proof", "Run chart load proof"),
            ("accountant_approval", "Accountant approval"),
            ("cpa_review", "CPA review"),
            ("tax_mapping_review", "Tax mapping review"),
            ("source_reference", "Source references"),
            ("apply_source_candidate", "Create source candidate"),
            ("production_ready", "Production ready"),
        ],
        readonly=True,
    )
    action_message = fields.Text(readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        raise UserError(_("Chart replacement checklist lines are read-only."))

    def write(self, vals):
        raise UserError(_("Chart replacement checklist lines are read-only."))

    def unlink(self):
        raise UserError(_("Chart replacement checklist lines are read-only."))

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(
            f"""
            create or replace view {self._table} as (
                with seed(chart_template_code) as (
                    values ('am'::varchar)
                )
                select
                    1 as id,
                    seed.chart_template_code as chart_template_code,
                    proof.id as latest_proof_id,
                    packet.id as approval_packet_id,
                    packet.chart_source_id as chart_source_id,
                    coalesce(proof.state, 'missing') as proof_state,
                    coalesce(packet.state, 'missing') as packet_state,
                    coalesce(packet.accountant_approval_status, 'pending') as accountant_approval_status,
                    coalesce(packet.cpa_review_status, 'pending') as cpa_review_status,
                    coalesce(packet.tax_mapping_review_status, 'pending') as tax_mapping_review_status,
                    packet.source_document_reference as source_document_reference,
                    packet.approval_reference as approval_reference,
                    proof.country_code as country_code,
                    proof.fiscal_country_code as fiscal_country_code,
                    coalesce(proof.account_count, 0) as account_count,
                    coalesce(proof.tax_count, 0) as tax_count,
                    coalesce(packet.account_template_rows, 0) as account_template_rows,
                    coalesce(packet.account_group_rows, 0) as account_group_rows,
                    coalesce(packet.tax_group_rows, 0) as tax_group_rows,
                    coalesce(packet.tax_template_rows, 0) as tax_template_rows,
                    coalesce(packet.fiscal_position_rows, 0) as fiscal_position_rows,
                    coalesce(proof.required_codes_present, packet.required_codes_present) as required_codes_present,
                    coalesce(proof.required_codes_missing, packet.required_codes_missing) as required_codes_missing,
                    coalesce(proof.missing_required_code_count, packet.missing_required_code_count, 0) as missing_required_code_count,
                    coalesce(packet.non_digit_code_count, 0) as non_digit_code_count,
                    coalesce(packet.non_4_digit_code_count, 0) as non_4_digit_code_count,
                    coalesce(packet.duplicate_code_count, 0) as duplicate_code_count,
                    proof.pos_receivable_code as pos_receivable_code,
                    proof.sale_tax_name as sale_tax_name,
                    proof.purchase_tax_name as purchase_tax_name,
                    coalesce(proof.rollback_confirmed, false) as rollback_confirmed,
                    coalesce(packet.source_write_applied, false) as source_write_applied,
                    coalesce(packet.account_account_count_delta, 0) as account_account_count_delta,
                    coalesce(packet.account_tax_count_delta, 0) as account_tax_count_delta,
                    coalesce(proof.journal_posting_attempted, false)
                        or coalesce(packet.journal_posting_attempted, false) as journal_posting_attempted,
                    (
                        proof.state = 'passed'
                        and proof.chart_template_code = seed.chart_template_code
                        and proof.country_code = 'AM'
                        and proof.fiscal_country_code = 'AM'
                        and coalesce(proof.account_count, 0) >= 90
                        and coalesce(proof.tax_count, 0) >= 4
                        and coalesce(proof.missing_required_code_count, 0) = 0
                        and proof.pos_receivable_code = '1310'
                        and coalesce(proof.rollback_confirmed, false)
                        and not coalesce(proof.journal_posting_attempted, false)
                    ) as development_replacement_proven,
                    (
                        proof.state = 'passed'
                        and packet.state = 'applied_to_source'
                        and coalesce(packet.accountant_approval_status, 'pending') = 'approved'
                        and coalesce(packet.cpa_review_status, 'pending') = 'approved'
                        and coalesce(packet.tax_mapping_review_status, 'pending') = 'approved'
                        and coalesce(packet.source_document_reference, '') <> ''
                        and coalesce(packet.approval_reference, '') <> ''
                        and coalesce(packet.source_write_applied, false)
                        and coalesce(packet.account_account_count_delta, 0) = 0
                        and coalesce(packet.account_tax_count_delta, 0) = 0
                        and not coalesce(packet.journal_posting_attempted, false)
                        and not coalesce(proof.journal_posting_attempted, false)
                    ) as production_replacement_ready,
                    (
                        case when proof.id is null or proof.state <> 'passed' then 1 else 0 end
                        + case when coalesce(packet.accountant_approval_status, 'pending') <> 'approved' then 1 else 0 end
                        + case when coalesce(packet.cpa_review_status, 'pending') <> 'approved' then 1 else 0 end
                        + case when coalesce(packet.tax_mapping_review_status, 'pending') <> 'approved' then 1 else 0 end
                        + case when coalesce(packet.source_document_reference, '') = '' then 1 else 0 end
                        + case when coalesce(packet.approval_reference, '') = '' then 1 else 0 end
                        + case when coalesce(packet.non_digit_code_count, 0) <> 0 then 1 else 0 end
                        + case when coalesce(packet.non_4_digit_code_count, 0) <> 0 then 1 else 0 end
                        + case when coalesce(packet.duplicate_code_count, 0) <> 0 then 1 else 0 end
                        + case when coalesce(proof.missing_required_code_count, packet.missing_required_code_count, 0) <> 0 then 1 else 0 end
                        + case when coalesce(packet.account_account_count_delta, 0) <> 0 then 1 else 0 end
                        + case when coalesce(packet.account_tax_count_delta, 0) <> 0 then 1 else 0 end
                        + case when coalesce(proof.journal_posting_attempted, false) or coalesce(packet.journal_posting_attempted, false) then 1 else 0 end
                    ) as blocker_count,
                    case
                        when proof.id is null or proof.state <> 'passed' then 'run_chart_load_proof'
                        when coalesce(packet.accountant_approval_status, 'pending') <> 'approved' then 'accountant_approval'
                        when coalesce(packet.cpa_review_status, 'pending') <> 'approved' then 'cpa_review'
                        when coalesce(packet.tax_mapping_review_status, 'pending') <> 'approved' then 'tax_mapping_review'
                        when coalesce(packet.source_document_reference, '') = '' or coalesce(packet.approval_reference, '') = '' then 'source_reference'
                        when coalesce(packet.state, 'missing') <> 'applied_to_source' or not coalesce(packet.source_write_applied, false) then 'apply_source_candidate'
                        else 'production_ready'
                    end as next_action,
                    case
                        when proof.id is null or proof.state <> 'passed'
                            then 'Run the rollback chart-load proof to prove Odoo loads chart am for an Armenia company.'
                        when coalesce(packet.accountant_approval_status, 'pending') <> 'approved'
                            then 'Development replacement is proven; accountant approval is still required before production replacement.'
                        when coalesce(packet.cpa_review_status, 'pending') <> 'approved'
                            then 'CPA review is still required before production replacement.'
                        when coalesce(packet.tax_mapping_review_status, 'pending') <> 'approved'
                            then 'Tax mapping review is still required before production replacement.'
                        when coalesce(packet.source_document_reference, '') = '' or coalesce(packet.approval_reference, '') = ''
                            then 'Source document and approval references are required before creating the approved chart source candidate.'
                        when coalesce(packet.state, 'missing') <> 'applied_to_source' or not coalesce(packet.source_write_applied, false)
                            then 'Approved packet can create only a review source candidate; it must not create live accounts, taxes, journals, or postings.'
                        else 'Production replacement evidence is ready; this checklist did not create accounts, taxes, journals, postings, or filings.'
                    end as action_message
                from seed
                left join lateral (
                    select *
                    from l10n_am_chart_load_proof proof
                    where proof.chart_template_code = seed.chart_template_code
                    order by proof.run_at desc nulls last, proof.id desc
                    limit 1
                ) proof on true
                left join l10n_am_chart_approval_packet packet
                    on packet.chart_template_code = seed.chart_template_code
            )
            """
        )
