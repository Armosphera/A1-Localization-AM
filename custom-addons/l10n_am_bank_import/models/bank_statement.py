# Part of l10n_am_bank_import. See LICENSE for copyright/license details.
#
# Bank statement import lane.
#
# Four persistent models:
#   * Profile  — identifies a single bank source and a parser kind
#                (CAMT.052 / MT940 / generic_csv) plus column mapping.
#   * Run      — one ingested file, with checksum for idempotent re-imports.
#   * Line     — one parsed statement row, currency, debit/credit, IBAN,
#                partner_name, ref, raw_payload, match state.
#   * Match    — match proposal between a Line and an Odoo
#                account.move.line candidate.
#
# Safety
# ------
#
# The lane is read-only by default — it never creates ``account.move``
# rows. Statements live in *parsed* tables that the accountant reviews.
# A separate explicit "post reconciliation" action would create journal
# entries; that action is intentionally NOT implemented in v0.1.0 —
# the operator moves approved matches into their bookkeeping tool
# of choice (or into Odoo Accounting) through the documented workflow.

import base64
import hashlib
import logging
import re
from datetime import datetime

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.l10n_am_bank_import.parsers import (
    parse_camt_052,
    parse_mt940,
    parse_generic_csv,
)

_logger = logging.getLogger(__name__)


PARSER_KIND_SELECTION = [
    ("camt_052", "ISO 20022 CAMT.052 (XML)"),
    ("mt940", "SWIFT MT940 / STA (text)"),
    ("generic_csv", "Generic CSV / Excel"),
    ("armenian_csv", "Armenian bank CSV (Ameriabank profile)"),
]


_LINE_MATCH_STATE = [
    ("unmatched", "Unmatched"),
    ("suggested", "Suggested"),
    ("auto", "Auto-matched"),
    ("manual", "Manually matched"),
    ("rejected", "Manually rejected"),
]


class ArmeniaBankStatementProfile(models.Model):
    _name = "l10n_am.bank.statement.profile"
    _description = "Armenia Bank Statement Profile"
    _order = "sequence, name"

    sequence = fields.Integer(default=100)
    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    partner_bank_id = fields.Many2one(
        "res.partner.bank",
        help="Optional reference to the Armenian bank account this profile reads.",
        domain="[('partner_id', '=', bank_partner_id)]",
    )
    bank_partner_id = fields.Many2one(
        "res.partner",
        string="Bank",
        help="Res.partner row for the issuing bank (e.g., Ameriabank, Ardshinbank).",
    )
    parser_kind = fields.Selection(
        PARSER_KIND_SELECTION, required=True, default="camt_052"
    )
    currency_id = fields.Many2one("res.currency", required=True)
    language = fields.Selection(
        [("hy", "Armenian"), ("ru", "Russian"), ("en", "English")],
        default="hy",
    )
    delimiter = fields.Char(
        help="Used by generic_csv and armenian_csv parsers.",
        default=",",
    )
    date_format = fields.Char(default="%Y-%m-%d")
    decimal_separator = fields.Char(default=".")
    thousands_separator = fields.Char(default="")
    skip_header_lines = fields.Integer(default=0)
    # Generic CSV column → field mapping. Each entry is "internal_field:source_header".
    # Example: "value_date:Value Date / posted_date:Date / amount:Amount"
    column_field_map = fields.Char(
        help="One mapping per line. Available keys: date, value_date, ref, partner_name, iban, debit, credit, amount.",
    )
    notes = fields.Text()
    expected_import_frequency = fields.Selection(
        [
            ("daily", "Daily"),
            ("weekly", "Weekly"),
            ("monthly", "Monthly"),
            ("on_demand", "On demand"),
        ],
        default="daily",
        required=True,
    )
    freshness_tolerance_days = fields.Integer(default=1)

    _statement_profile_unique = models.Constraint(
        "UNIQUE(company_id, bank_partner_id, parser_kind, currency_id)",
        "Only one profile per company+bank+parser+currency combination.",
    )

    def get_column_map(self):
        """Parse ``column_field_map`` into a dict.

        Returns an empty dict when no mapping is configured (parser
        uses positional defaults).
        """
        self.ensure_one()
        result = {}
        if not self.column_field_map:
            return result
        for line in (self.column_field_map or "").splitlines():
            line = line.strip()
            if not line or ":" not in line:
                continue
            key, _, value = line.partition(":")
            key = key.strip()
            value = value.strip()
            if key and value:
                result[key] = value
        return result

    def get_parser_settings(self):
        """Return kwargs for the appropriate parser."""
        self.ensure_one()
        return {
            "currency_id": self.currency_id,
            "language": self.language,
            "delimiter": self.delimiter,
            "date_format": self.date_format,
            "decimal_separator": self.decimal_separator,
            "thousands_separator": self.thousands_separator,
            "skip_header_lines": self.skip_header_lines,
            "column_map": self.get_column_map(),
        }


class ArmeniaBankStatementRun(models.Model):
    _name = "l10n_am.bank.statement.run"
    _description = "Armenia Bank Statement Import Run"
    _order = "started_at desc, id desc"

    profile_id = fields.Many2one(
        "l10n_am.bank.statement.profile", required=True, ondelete="restrict"
    )
    company_id = fields.Many2one(
        related="profile_id.company_id", store=True, readonly=True
    )
    name = fields.Char(required=True)
    source_file_name = fields.Char()
    source_checksum = fields.Char(index=True)
    parser_kind = fields.Selection(
        PARSER_KIND_SELECTION, required=True, readonly=True,
    )
    run_type = fields.Selection(
        [
            ("manual_upload", "Manual upload"),
            ("scheduled_placeholder", "Scheduled placeholder"),
            ("api_placeholder", "API placeholder"),
        ],
        default="manual_upload",
        required=True,
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("parsed", "Parsed"),
            ("failed", "Failed"),
            ("reviewed", "Reviewed"),
        ],
        default="draft",
        required=True,
    )
    period_start = fields.Date()
    period_end = fields.Date()
    line_count = fields.Integer(readonly=True)
    matched_line_count = fields.Integer(
        compute="_compute_match_counts", store=True, readonly=True,
    )
    unmatched_line_count = fields.Integer(
        compute="_compute_match_counts", store=True, readonly=True,
    )
    total_debit = fields.Monetary(
        currency_field="currency_id", readonly=True,
    )
    total_credit = fields.Monetary(
        currency_field="currency_id", readonly=True,
    )
    balance_difference = fields.Monetary(
        currency_field="currency_id", readonly=True,
    )
    currency_id = fields.Many2one("res.currency", required=True)
    started_at = fields.Datetime(default=fields.Datetime.now, required=True)
    finished_at = fields.Datetime(readonly=True)
    result_message = fields.Text(readonly=True)
    line_ids = fields.One2many(
        "l10n_am.bank.statement.line", "run_id", readonly=True,
    )
    match_ids = fields.One2many(
        "l10n_am.bank.statement.match", "run_id", readonly=True,
    )

    @api.depends("line_ids", "line_ids.match_state")
    def _compute_match_counts(self):
        for run in self:
            lines = run.line_ids
            run.matched_line_count = sum(
                1 for line in lines
                if line.match_state in ("auto", "manual")
            )
            run.unmatched_line_count = len(lines.filtered(lambda line: line.match_state == "unmatched"))

    @api.model
    def _idempotency_hash(self, profile_id, source_checksum, period_start, period_end):
        base = f"{profile_id}|{source_checksum}|{period_start}|{period_end}"
        return hashlib.sha256(base.encode("utf-8")).hexdigest()

    def action_recompute_totals(self):
        for run in self:
            lines = run.line_ids
            total_debit = sum(lines.mapped("debit"))
            total_credit = sum(lines.mapped("credit"))
            balance_diff = total_debit - total_credit
            run.write({
                "line_count": len(lines),
                "total_debit": total_debit,
                "total_credit": total_credit,
                "balance_difference": balance_diff,
            })
        return True


class ArmeniaBankStatementLine(models.Model):
    _name = "l10n_am.bank.statement.line"
    _description = "Armenia Bank Statement Line"
    _order = "date desc, id desc"

    run_id = fields.Many2one(
        "l10n_am.bank.statement.run", required=True, ondelete="cascade",
        index=True,
    )
    profile_id = fields.Many2one(
        related="run_id.profile_id", store=True, readonly=True,
    )
    company_id = fields.Many2one(
        related="run_id.company_id", store=True, readonly=True,
    )
    sequence = fields.Integer(default=10)
    date = fields.Date(required=True)
    value_date = fields.Date()
    ref = fields.Char()
    partner_name = fields.Char()
    iban = fields.Char()
    account_number = fields.Char()
    label = fields.Char()
    debit = fields.Monetary(
        currency_field="currency_id", default=0.0,
    )
    credit = fields.Monetary(
        currency_field="currency_id", default=0.0,
    )
    currency_id = fields.Many2one(
        related="run_id.currency_id", store=True, readonly=True,
    )
    amount = fields.Monetary(
        currency_field="currency_id",
        compute="_compute_amount", store=True, readonly=True,
    )
    match_state = fields.Selection(
        _LINE_MATCH_STATE, default="unmatched", readonly=True, index=True,
    )
    raw_payload = fields.Json()
    statement_signature = fields.Char(
        index=True,
        help="SHA-256 of (date|value_date|ref|amount|currency) for idempotency.",
    )

    @api.depends("debit", "credit")
    def _compute_amount(self):
        for line in self:
            line.amount = (line.credit or 0.0) - (line.debit or 0.0)

    @api.model
    def create(self, vals_list):
        if isinstance(vals_list, dict):
            vals_list = [vals_list]
        for vals in vals_list:
            signature = self._signature(
                vals.get("date"),
                vals.get("value_date"),
                vals.get("ref"),
                vals.get("debit", 0.0),
                vals.get("credit", 0.0),
                (vals.get("currency_id") or "").__class__.__name__,
            )
            vals.setdefault("statement_signature", signature)
        return super().create(vals_list)

    @staticmethod
    def _signature(date, value_date, ref, debit, credit, _currency_holder):
        parts = [
            str(date or ""),
            str(value_date or ""),
            str(ref or ""),
            f"{(debit or 0.0):.4f}",
            f"{(credit or 0.0):.4f}",
        ]
        return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


class ArmeniaBankStatementMatch(models.Model):
    _name = "l10n_am.bank.statement.match"
    _description = "Armenia Bank Statement Match Proposal"
    _order = "create_date desc, id desc"

    line_id = fields.Many2one(
        "l10n_am.bank.statement.line", required=True, ondelete="cascade",
        index=True,
    )
    run_id = fields.Many2one(
        related="line_id.run_id", store=True, readonly=True,
    )
    company_id = fields.Many2one(
        related="line_id.company_id", store=True, readonly=True,
    )
    candidate_model = fields.Selection(
        [
            ("account.move.line", "Account move line"),
            ("res.partner", "Partner"),
            ("none", "None (rejected)"),
        ],
        default="account.move.line",
    )
    candidate_id = fields.Integer()
    candidate_label = fields.Char()
    confidence = fields.Selection(
        [("high", "High"), ("medium", "Medium"), ("low", "Low")],
        default="low",
    )
    rationale = fields.Char()
    state = fields.Selection(
        [
            ("auto", "Auto-match"),
            ("manual", "Manually accepted"),
            ("suggested", "Suggested (not yet accepted)"),
            ("rejected", "Manually rejected"),
        ],
        default="suggested",
    )
    reviewed_by = fields.Many2one("res.users")
    reviewed_on = fields.Datetime()

    def action_accept(self):
        for match in self:
            match.write({
                "state": "manual",
                "reviewed_by": self.env.user.id,
                "reviewed_on": fields.Datetime.now(),
            })
            match.line_id.write({"match_state": "manual"})
        return True

    def action_reject(self):
        for match in self:
            match.write({
                "state": "rejected",
                "reviewed_by": self.env.user.id,
                "reviewed_on": fields.Datetime.now(),
            })
            match.line_id.write({"match_state": "rejected"})
        return True
