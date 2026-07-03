import csv
import hashlib
from pathlib import Path

from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.modules.module import get_module_path


REQUIRED_APPROVAL_CODES = ("1110", "1210", "1310", "3110", "6110", "7110")


class ArmeniaChartApprovalPacket(models.Model):
    _name = "l10n_am.chart.approval.packet"
    _description = "Armenia Chart Accountant Approval Packet"
    _order = "chart_template_code, id"

    name = fields.Char(required=True, default=lambda self: _("Armenia chart accountant approval packet"))
    chart_template_code = fields.Char(required=True, default="am")
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("blocked", "Blocked"),
            ("ready_for_source_apply", "Ready for Source Apply"),
            ("applied_to_source", "Applied to Source"),
            ("rejected", "Rejected"),
        ],
        required=True,
        default="draft",
        readonly=True,
    )
    accountant_approval_status = fields.Selection(
        [
            ("pending", "Pending"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        required=True,
        default="pending",
    )
    cpa_review_status = fields.Selection(
        [
            ("pending", "Pending"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        required=True,
        default="pending",
    )
    tax_mapping_review_status = fields.Selection(
        [
            ("pending", "Pending"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        required=True,
        default="pending",
    )
    source_document_reference = fields.Char()
    approval_reference = fields.Char()
    chart_load_proof_id = fields.Many2one("l10n_am.chart.load.proof", readonly=True)
    chart_source_id = fields.Many2one("l10n_am.chart.source", readonly=True)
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
    source_checksum = fields.Char(readonly=True)
    last_evaluated_at = fields.Datetime(readonly=True)
    applied_at = fields.Datetime(readonly=True)
    approval_blockers = fields.Text(readonly=True)
    result_message = fields.Text(readonly=True)
    source_write_applied = fields.Boolean(readonly=True, default=False)
    account_account_count_delta = fields.Integer(readonly=True)
    account_tax_count_delta = fields.Integer(readonly=True)
    journal_posting_attempted = fields.Boolean(readonly=True, default=False)
    notes = fields.Text()

    _chart_template_unique = models.Constraint(
        "UNIQUE(chart_template_code)",
        "Only one Armenia chart approval packet is allowed per chart template.",
    )

    def action_evaluate_packet(self):
        for packet in self:
            evidence = packet._collect_template_evidence()
            latest_proof = packet._latest_chart_load_proof()
            blockers = packet._get_approval_blockers(evidence, latest_proof)
            rejected = any(status == "rejected" for status in (
                packet.accountant_approval_status,
                packet.cpa_review_status,
                packet.tax_mapping_review_status,
            ))
            state = "rejected" if rejected else ("blocked" if blockers else "ready_for_source_apply")
            packet.write({
                **evidence,
                "chart_load_proof_id": latest_proof.id or False,
                "state": state,
                "approval_blockers": "\n".join(blockers),
                "result_message": packet._format_result_message(state, blockers),
                "last_evaluated_at": fields.Datetime.now(),
                "journal_posting_attempted": False,
            })
        return True

    def action_apply_to_source(self):
        for packet in self:
            packet.action_evaluate_packet()
            if packet.state != "ready_for_source_apply":
                raise UserError(_("Chart approval packet is not ready to create an accountant-approved source candidate."))

            before_accounts = self.env["account.account"].sudo().search_count([])
            before_taxes = self.env["account.tax"].sudo().search_count([])
            source = packet._create_chart_source_from_template()
            after_accounts = self.env["account.account"].sudo().search_count([])
            after_taxes = self.env["account.tax"].sudo().search_count([])

            packet.write({
                "state": "applied_to_source",
                "chart_source_id": source.id,
                "source_write_applied": True,
                "applied_at": fields.Datetime.now(),
                "account_account_count_delta": after_accounts - before_accounts,
                "account_tax_count_delta": after_taxes - before_taxes,
                "journal_posting_attempted": False,
                "result_message": _(
                    "Accountant-approved chart source candidate was created from the template CSVs. "
                    "No account.account, account.tax, journal entry, or posting was created."
                ),
            })
        return True

    def _get_approval_blockers(self, evidence, latest_proof):
        self.ensure_one()
        blockers = []
        if self.accountant_approval_status != "approved":
            blockers.append(_("accountant approval is not approved"))
        if self.cpa_review_status != "approved":
            blockers.append(_("CPA review is not approved"))
        if self.tax_mapping_review_status != "approved":
            blockers.append(_("tax mapping review is not approved"))
        if not self.source_document_reference:
            blockers.append(_("source document reference is missing"))
        if not self.approval_reference:
            blockers.append(_("approval reference is missing"))
        if evidence["account_template_rows"] < 90:
            blockers.append(_("chart template has fewer than 90 accounts"))
        if evidence["tax_template_rows"] < 4:
            blockers.append(_("chart template has fewer than 4 taxes"))
        if evidence["missing_required_code_count"]:
            blockers.append(_("required account codes are missing"))
        if evidence["non_digit_code_count"] or evidence["non_4_digit_code_count"]:
            blockers.append(_("account codes must be four-digit numeric values"))
        if evidence["duplicate_code_count"]:
            blockers.append(_("duplicate account codes exist"))
        if not latest_proof or latest_proof.state != "passed":
            blockers.append(_("latest chart-load proof has not passed"))
        elif latest_proof.chart_template_code != self.chart_template_code:
            blockers.append(_("latest chart-load proof is for a different chart template"))
        elif not latest_proof.rollback_confirmed:
            blockers.append(_("latest chart-load proof did not confirm rollback"))
        elif latest_proof.journal_posting_attempted:
            blockers.append(_("latest chart-load proof attempted journal posting"))
        return blockers

    def _collect_template_evidence(self):
        base = Path(get_module_path("l10n_am")) / "data" / "template"
        accounts = self._read_csv(base / "account.account-am.csv")
        groups = self._read_csv(base / "account.group-am.csv")
        tax_groups = self._read_csv(base / "account.tax.group-am.csv")
        taxes = [row for row in self._read_csv(base / "account.tax-am.csv") if row.get("id")]
        fiscal_positions = self._read_csv(base / "account.fiscal.position-am.csv")

        codes = [row.get("code", "") for row in accounts]
        duplicate_codes = {code for code in codes if code and codes.count(code) > 1}
        code_set = set(codes)
        missing_codes = sorted(set(REQUIRED_APPROVAL_CODES).difference(code_set))
        present_codes = sorted(set(REQUIRED_APPROVAL_CODES).intersection(code_set))
        checksum = hashlib.sha256()
        for filename in (
            "account.account-am.csv",
            "account.group-am.csv",
            "account.tax.group-am.csv",
            "account.tax-am.csv",
            "account.fiscal.position-am.csv",
        ):
            checksum.update((base / filename).read_bytes())

        return {
            "account_template_rows": len(accounts),
            "account_group_rows": len(groups),
            "tax_group_rows": len(tax_groups),
            "tax_template_rows": len(taxes),
            "fiscal_position_rows": len(fiscal_positions),
            "required_codes_present": ", ".join(present_codes),
            "required_codes_missing": ", ".join(missing_codes),
            "missing_required_code_count": len(missing_codes),
            "non_digit_code_count": len([code for code in codes if not code.isdigit()]),
            "non_4_digit_code_count": len([code for code in codes if len(code) != 4]),
            "duplicate_code_count": len(duplicate_codes),
            "source_checksum": checksum.hexdigest(),
        }

    def _create_chart_source_from_template(self):
        self.ensure_one()
        base = Path(get_module_path("l10n_am")) / "data" / "template"
        source = self.env["l10n_am.chart.source"].sudo().create({
            "name": _("Accountant-approved %(chart)s chart source", chart=self.chart_template_code),
            "source_kind": "accountant_approved",
            "approval_reference": self.approval_reference,
            "source_file_name": "l10n_am/data/template/account.account-am.csv",
            "source_checksum": self.source_checksum,
            "chart_template_code": self.chart_template_code,
            "line_ids": [
                (0, 0, self._source_line_values(sequence, row))
                for sequence, row in enumerate(self._read_csv(base / "account.account-am.csv"), start=1)
            ],
        })
        source.action_validate()
        if source.state != "validated":
            raise UserError(_("Generated chart source did not validate: %(message)s", message=source.validation_message))
        return source

    def _source_line_values(self, sequence, row):
        return {
            "sequence": sequence,
            "template_xml_id": row.get("id"),
            "code": row.get("code"),
            "name": row.get("name"),
            "name_hy": row.get("name@hy"),
            "account_type": row.get("account_type"),
            "reconcile": row.get("reconcile") in ("True", "true", "1"),
            "non_trade": row.get("non_trade") in ("True", "true", "1"),
            "tag_ids_text": row.get("tag_ids"),
            "tax_ids_text": row.get("tax_ids"),
            "raw_payload": row,
        }

    def _latest_chart_load_proof(self):
        return self.env["l10n_am.chart.load.proof"].search([
            ("chart_template_code", "=", self.chart_template_code),
        ], order="run_at desc, id desc", limit=1)

    def _format_result_message(self, state, blockers):
        if state == "ready_for_source_apply":
            return _(
                "Chart approval packet is ready to create a review-only accountant-approved chart source. "
                "This did not create Odoo accounts, taxes, journals, or postings."
            )
        if state == "rejected":
            return _("Chart approval packet is rejected or explicitly blocked: %(blockers)s", blockers=", ".join(blockers))
        return _("Chart approval packet is blocked: %(blockers)s", blockers=", ".join(blockers))

    @staticmethod
    def _read_csv(path):
        with open(path, newline="", encoding="utf-8") as handle:
            return list(csv.DictReader(handle))
