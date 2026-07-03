# Part of l10n_am_bank_import. See LICENSE for copyright/license details.
#
# Bank statement import wizard.
#
# Picks a profile + uploads a file → detects parser → creates run + lines.
# No Odoo accounting records are ever created by this wizard; everything
# is parked in the bank's run/lines where the accountant reviews.
#
# Auto-match attempts (best-effort):
#   * For each line with an IBAN, search ``res.partner.bank`` for a match
#     and link via ``partner_name`` heuristic.
#   * For each line with a non-empty ref, search open
#     ``account.move.line`` rows in the same currency with matching ref;
#     propose a match of state='suggested' with confidence='medium'.
#
# The wizard itself never accepts/rejects matches. The accountant uses
# the bank statement run's form view to accept/reject.

import base64
import hashlib
import logging

from odoo import _, fields, models
from odoo.exceptions import UserError

from odoo.addons.l10n_am_bank_import.parsers import (
    parse_camt_052,
    parse_mt940,
    parse_generic_csv,
)


_logger = logging.getLogger(__name__)


class ArmeniaBankStatementImportWizard(models.TransientModel):
    _name = "l10n_am.bank.statement.import.wizard"
    _description = "Armenia Bank Statement Import Wizard"

    profile_id = fields.Many2one(
        "l10n_am.bank.statement.profile", required=True
    )
    source_file = fields.Binary(required=True)
    source_file_name = fields.Char(required=True)
    parser_kind_override = fields.Selection([
        ("auto", "Auto-detect from file"),
        ("camt_052", "CAMT.052 (XML)"),
        ("mt940", "MT940 (text)"),
        ("generic_csv", "Generic CSV / Excel"),
        ("armenian_csv", "Armenian bank CSV"),
    ], default="auto", required=True)

    def action_import_statement(self):
        self.ensure_one()
        profile = self.profile_id
        if not profile.active:
            raise UserError(_("Pick an active bank statement profile."))
        content = base64.b64decode(self.source_file)
        kind = self._resolve_parser_kind(content)
        text_content = self._decode(content)
        raw_lines = self._parse(text_content, kind=kind, profile=profile)

        if not raw_lines:
            raise UserError(
                _("Parser produced no lines. Check the file format or profile column mapping.")
            )

        checksum = hashlib.sha256(content).hexdigest()
        period_start, period_end = self._period_bounds(raw_lines)
        name = (
            f"{profile.name} {period_start} to {period_end}"
        )
        run = self.env["l10n_am.bank.statement.run"].create({
            "profile_id": profile.id,
            "name": name,
            "source_file_name": self.source_file_name,
            "source_checksum": checksum,
            "parser_kind": kind,
            "currency_id": profile.currency_id.id,
            "period_start": period_start,
            "period_end": period_end,
            "state": "parsed",
            "finished_at": fields.Datetime.now(),
        })
        line_values = []
        for raw in raw_lines:
            line_values.append({
                "run_id": run.id,
                "sequence": len(line_values) + 1,
                "date": raw.get("date"),
                "value_date": raw.get("value_date"),
                "ref": raw.get("ref") or f"{(self.source_file_name or 'line')}-{len(line_values)+1}",
                "partner_name": raw.get("partner_name") or "",
                "iban": raw.get("iban") or "",
                "account_number": raw.get("account_number") or "",
                "label": raw.get("label") or "",
                "debit": raw.get("debit", 0.0),
                "credit": raw.get("credit", 0.0),
                "raw_payload": raw.get("raw_payload", {}),
            })
        if line_values:
            self.env["l10n_am.bank.statement.line"].create(line_values)
        run.action_recompute_totals()
        self._auto_match(run)
        return {
            "type": "ir.actions.act_window",
            "name": _("Bank Statement Run"),
            "res_model": "l10n_am.bank.statement.run",
            "res_id": run.id,
            "view_mode": "form",
            "target": "current",
        }

    def _resolve_parser_kind(self, content):
        if self.parser_kind_override and self.parser_kind_override != "auto":
            return self.parser_kind_override
        # Heuristic: CAMT.052 starts with '<'; MT940 starts with ':20:'; CSV starts with a printable header.
        head = content[:80].lower()
        if head.startswith(b"<?xml") or head.startswith(b"<document") or head.startswith(b"<"):
            return "camt_052"
        if head.startswith(b":20:"):
            return "mt940"
        # Default to generic CSV; profile.column_field_map is required.
        if not self.profile_id.column_field_map:
            raise UserError(_(
                "Could not auto-detect parser kind, and the profile has no "
                "column_field_map. Pick a parser explicitly or configure the profile."
            ))
        return "generic_csv"

    def _decode(self, content):
        # Already best-effort decoded at the parser level for CSV;
        # for CAMT.052 and MT940, decode UTF-8 (with fallbacks).
        for enc in ("utf-8-sig", "utf-8", "cp1251", "latin-1"):
            try:
                return content.decode(enc)
            except UnicodeDecodeError:
                continue
        return content.decode("utf-8", errors="replace")

    def _parse(self, text_content, *, kind, profile):
        settings = profile.get_parser_settings()
        if kind == "camt_052":
            return parse_camt_052(text_content, currency_id=profile.currency_id)
        if kind == "mt940":
            return parse_mt940(
                text_content,
                currency_id=profile.currency_id,
            )
        # Generic CSV and Armenian bank CSV share the path — Armenian
        # banks' CSVs use the same column_map mechanism, and pre-seeded
        # profiles ship a few ready-made mappings.
        return parse_generic_csv(text_content, **settings)

    @staticmethod
    def _period_bounds(raw_lines):
        dates = [
            line.get("date") for line in raw_lines
            if line.get("date") is not None
        ]
        if not dates:
            return None, None
        return min(dates), max(dates)

    def _auto_match(self, run):
        """Best-effort auto-match. Never mutates Odoo Accounting."""
        PartnerBank = self.env["res.partner.bank"]
        Line = self.env["l10n_am.bank.statement.line"]
        MoveLine = self.env["account.move.line"]
        for line in run.line_ids:
            matches_to_create = []
            # IBAN → res.partner.bank
            if line.iban:
                partner_bank = PartnerBank.search([
                    ("acc_number", "=", line.iban),
                    ("partner_id.country_id.code", "in", ["AM", "AM", "AZ", "GE"]),  # rough
                ], limit=1)
                if partner_bank:
                    matches_to_create.append({
                        "line_id": line.id,
                        "candidate_model": "res.partner",
                        "candidate_id": partner_bank.partner_id.id,
                        "candidate_label": partner_bank.partner_id.display_name,
                        "confidence": "high",
                        "rationale": _(
                            "IBAN %s matches partner bank account on %s"
                        ) % (line.iban, partner_bank.partner_id.display_name),
                        "state": "suggested",
                    })
            # ref → open account.move.line with same ref + currency
            if line.ref and not matches_to_create:
                candidates = MoveLine.search([
                    ("ref", "ilike", line.ref),
                    ("move_id.state", "=", "posted"),
                    ("move_id.currency_id", "=", run.currency_id.id),
                ], limit=3)
                for candidate in candidates:
                    amount_currency = (
                        candidate.amount_currency or 0.0
                    )
                    match_amount = -line.amount  # bank flow sign vs AR/AP
                    if abs(amount_currency - match_amount) < 0.01:
                        matches_to_create.append({
                            "line_id": line.id,
                            "candidate_model": "account.move.line",
                            "candidate_id": candidate.id,
                            "candidate_label": "%s / %s" % (
                                candidate.move_id.name, candidate.account_id.display_name
                            ),
                            "confidence": "medium",
                            "rationale": _(
                                "Ref %s matches account.move.line on %s"
                            ) % (line.ref, candidate.move_id.name),
                            "state": "suggested",
                        })
                        break
            if matches_to_create:
                self.env["l10n_am.bank.statement.match"].create(matches_to_create)
                if line.match_state == "unmatched":
                    line.write({"match_state": "suggested"})
