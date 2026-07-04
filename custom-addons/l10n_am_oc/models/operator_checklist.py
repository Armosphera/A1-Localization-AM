# Part of l10n_am_oc. See LICENSE for copyright/license details.
#
# Operator-checklist model.
#
# A single, minimal model that tracks owner-action items across the
# Odoo Arm project. This is a runtime tracker — the static
# `REVIEW.md` is the source of truth for the project's safety story;
# this model just gives the operator a way to mark items as
# in-progress or done.
#
# The module is intentionally tiny: one model, one view family. No
# `account.move` mutations, no network calls, no DRAFT rates.

import hashlib
import json
from datetime import timedelta

from odoo import _, api, fields, models, tools
from odoo.exceptions import ValidationError


_CATEGORY = [
    ("chart", "Armenian chart (CPA signoff)"),
    ("tax", "Tax rates (CPA / SRC)"),
    ("e_invoice", "E-invoice (SRC spec validation)"),
    ("external_finance", "External finance source-of-record"),
    ("ai", "AI copilot / RAG"),
    ("bank_import", "Bank import (Armenian bank CSVs)"),
    ("payroll", "Payroll (DRAFT until CPA)"),
    ("oca", "OCA submission prep"),
    ("demo", "Demo data / training"),
    ("deployment", "Production deployment"),
    ("other", "Other"),
]

_STATE = [
    ("open", "Open"),
    ("in_progress", "In progress"),
    ("blocked", "Blocked"),
    ("done", "Done"),
]

_PRIORITY = [
    ("0", "Low"),
    ("1", "Normal"),
    ("2", "High"),
]

_BUNDLE_PREVIEW_SOURCE_KIND = [
    ("operator_supplied", "Operator supplied"),
    ("synthetic_proof", "Synthetic proof"),
    ("legacy_unknown", "Legacy unknown"),
]

_SEEDED_ANSWER_REQUESTS = {
    "item_chart_cpa_signoff": {
        "answer_key_text": "\n".join([
            "accountant_name",
            "accountant_role",
            "approval_status",
            "approval_date",
            "approved_chart_version",
            "source_references",
            "exceptions_or_required_changes",
            "approval_phrase",
        ]),
        "evidence_required": "CPA/accountant signoff, source-reference list, and any required chart corrections before production chart use.",
        "blocking_gate": "chart_accountant_approval_gate",
        "completion_criteria": "Accountant-approved validated chart source exists, approval packet is ready or applied, and chart proof remains zero-delta.",
        "safety_notes": "Do not create production accounts, load a production chart, post journals, or mark the draft chart certified from this checklist item alone.",
    },
    "item_tax_rate_mapping_approval": {
        "answer_key_text": "\n".join([
            "reviewer_name",
            "vat_rate_confirmed",
            "profit_tax_rate_confirmed",
            "employee_withholding_rate_confirmed",
            "src_reference_urls",
            "approved_mapping_rows",
            "exceptions_or_required_changes",
            "approval_status",
        ]),
        "evidence_required": "CPA/SRC review evidence for VAT, profit tax, employee withholding, and report mapping rows.",
        "blocking_gate": "tax_report_cpa_approval_gate",
        "completion_criteria": "All production-blocking tax mapping rows are approved and native report implementation scope is explicitly accepted or deferred.",
        "safety_notes": "Do not file returns, certify DRAFT rates, create native account reports, or submit anything to SRC from this checklist item alone.",
    },
    "item_einvoice_src_schema_validation": {
        "answer_key_text": "\n".join([
            "src_schema_version",
            "schema_source_url",
            "pki_signing_requirement",
            "provider_name",
            "provider_contract_status",
            "validation_sample_reference",
            "exceptions_or_required_changes",
            "approval_status",
        ]),
        "evidence_required": "Current SRC schema or provider specification, signing requirement, and validation sample reference.",
        "blocking_gate": "einvoice_local_generator_gate",
        "completion_criteria": "SRC schema/provider requirements are verified and any future submission integration has a separate approved implementation gate.",
        "safety_notes": "Do not sign, upload, call SRC, contact a provider, or enable official submission from this checklist item alone.",
    },
    "item_external_first_source_answers": {
        "answer_key_text": "\n".join([
            "source_family",
            "software_name",
            "software_version",
            "operator_role",
            "import_scope",
            "export_cadence",
            "freshness_tolerance_days",
            "delivery_method",
            "file_format",
            "csv_delimiter",
            "export_language",
            "sample_export_file",
            "header_row_status",
            "account_code_sample",
            "currency_source",
            "chart_alignment_status",
            "trial_balance_headers",
            "general_ledger_headers",
            "sample_file_status",
            "approval_phrase",
        ]),
        "evidence_required": "Filled source answer template plus owner approval through the guarded source-intake approval wizard.",
        "blocking_gate": "external_finance_source_intake_gate",
        "completion_criteria": "At least one source-intake packet has required answers, owner approval, and a profile created with Odoo journal posting disabled.",
        "safety_notes": "Do not create source profiles without required answers and owner approval; do not import source rows or post Odoo journals from this checklist item alone.",
    },
    "item_external_daily_export_sample": {
        "answer_key_text": "\n".join([
            "source_profile",
            "sample_period_start",
            "sample_period_end",
            "export_generated_at",
            "trial_balance_file_reference",
            "general_ledger_file_reference",
            "source_checksum",
            "known_balance_difference",
            "operator_notes",
        ]),
        "evidence_required": "Representative daily TB and/or GL export files or private file references with period and checksum context.",
        "blocking_gate": "external_finance_freshness_gate",
        "completion_criteria": "A confirmed published external dataset exists for the approved source profile and reporting readiness is no longer missing source data.",
        "safety_notes": "Do not treat synthetic proof data as real source data; do not post journals or overwrite source-of-record values from this checklist item alone.",
    },
    "item_ai_source_legal_approval": {
        "answer_key_text": "\n".join([
            "reviewer_name",
            "arlis_am_approval",
            "petekamutner_am_approval",
            "datalex_am_approval",
            "accountant_am_approval",
            "robots_policy_status",
            "storage_policy_status",
            "crawl_policy_status",
            "index_policy_status",
            "exceptions_or_required_changes",
        ]),
        "evidence_required": "Owner/legal approval for each named source plus robots, storage, crawl, and index policy decisions.",
        "blocking_gate": "ai_rag_activation_gate",
        "completion_criteria": "Approved source packets and approved embedding/generation backends exist before any real RAG activation.",
        "safety_notes": "Do not crawl, index, store source content, call models, or create RAG snippets from this checklist item alone.",
    },
    "item_ai_enterprise_access_decision": {
        "answer_key_text": "\n".join([
            "enterprise_ai_access",
            "odoo_online_database",
            "proxy_contract_status",
            "credentials_storage_policy",
            "primary_copilot_path",
            "fallback_embedding_model",
            "fallback_generation_model",
            "approval_status",
        ]),
        "evidence_required": "Decision on Enterprise AI access versus Community RAG fallback, including credential and proxy policy.",
        "blocking_gate": "ai_provider_policy_gate",
        "completion_criteria": "Provider policy is approved for either lawful Enterprise bridge use or explicit Community RAG fallback activation.",
        "safety_notes": "Do not store credentials, call Odoo Online, call local models, or enable AI tool execution from this checklist item alone.",
    },
    "item_oca_submission_prep": {
        "answer_key_text": "\n".join([
            "submission_target",
            "license_policy",
            "module_split_policy",
            "maintainer_names",
            "contribution_policy",
            "repository_url",
            "deferred_modules",
            "approval_status",
        ]),
        "evidence_required": "Maintainer decision on submission target, licensing, module split, and contribution policy.",
        "blocking_gate": "operator_checklist_owner_question_gate",
        "completion_criteria": "The packaging policy is accepted and the relevant README, license, and contribution files are prepared for the chosen route.",
        "safety_notes": "Do not publish, submit upstream, tag a release, or certify production readiness from this checklist item alone.",
    },
}


class ArmeniaOperatorChecklistItem(models.Model):
    _name = "l10n_am_oc.item"
    _description = "Armenia Operator Checklist Item"
    _order = "priority desc, sequence, id"

    name = fields.Char(required=True)
    description = fields.Text()
    category = fields.Selection(_CATEGORY, default="other", required=True, index=True)
    target_module = fields.Char(
        help="Optional: the l10n_am_* module this item is associated with.",
    )
    state = fields.Selection(_STATE, default="open", required=True, index=True)
    priority = fields.Selection(_PRIORITY, default="1", required=True)
    sequence = fields.Integer(default=10)
    due_date = fields.Date()
    owner = fields.Many2one("res.users", default=lambda self: self.env.user)
    opened_at = fields.Datetime(default=fields.Datetime.now, required=True)
    closed_at = fields.Datetime(readonly=True)
    notes = fields.Text()
    answer_key_text = fields.Text(
        string="Required Answer Keys",
        help="One answer key per line. These keys are rendered into the blank answer template.",
    )
    answer_key_count = fields.Integer(
        compute="_compute_answer_template_json",
        string="Answer Key Count",
    )
    answer_template_json = fields.Text(
        compute="_compute_answer_template_json",
        string="Blank Answer Template",
    )
    evidence_required = fields.Text(
        help="Human evidence or attachment expected before this item can be treated as complete.",
    )
    blocking_gate = fields.Char(
        help="The implementation/checker gate that this answer is expected to unblock or inform.",
    )
    completion_criteria = fields.Text(
        help="Concrete condition that should be true before marking the item done.",
    )
    safety_notes = fields.Text(
        help="Safety boundary for this request. It should describe what this item must not do.",
    )
    accounting_mutation_allowed = fields.Boolean(
        default=False,
        readonly=True,
        help="This checklist must not authorize account, tax, move, or journal mutation.",
    )
    external_service_call_allowed = fields.Boolean(
        default=False,
        readonly=True,
        help="This checklist must not authorize live SRC, model, crawler, or provider calls.",
    )
    production_action_allowed = fields.Boolean(
        default=False,
        readonly=True,
        help="This checklist must not by itself enable production actions.",
    )

    def _answer_keys(self):
        self.ensure_one()
        if not self.answer_key_text:
            return []
        return [
            line.strip()
            for line in self.answer_key_text.splitlines()
            if line.strip()
        ]

    def _compute_answer_template_json(self):
        for item in self:
            keys = item._answer_keys()
            payload = {
                "checklist_item": item.name or "",
                "category": item.category or "",
                "target_module": item.target_module or "",
                "blocking_gate": item.blocking_gate or "",
                "answers": {key: "" for key in keys},
                "evidence": "",
                "owner_notes": "",
            }
            item.answer_key_count = len(keys)
            item.answer_template_json = json.dumps(
                payload,
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )

    def action_start(self):
        for item in self:
            if item.state not in ("open", "blocked"):
                continue
            item.state = "in_progress"

    def action_block(self):
        for item in self:
            if item.state in ("done",):
                continue
            item.state = "blocked"

    def action_done(self):
        for item in self:
            item.write({
                "state": "done",
                "closed_at": fields.Datetime.now(),
            })

    def action_reopen(self):
        for item in self:
            item.write({
                "state": "open",
                "closed_at": False,
            })

    def action_open_answer_intake_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Import Answer Preview"),
            "res_model": "l10n_am_oc.answer.intake.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_item_id": self.id},
        }

    @api.model
    def _refresh_seeded_answer_requests(self):
        for xml_id, values in _SEEDED_ANSWER_REQUESTS.items():
            item = self.env.ref(f"l10n_am_oc.{xml_id}", raise_if_not_found=False)
            if item:
                item.write(values)
        return True


class ArmeniaOperatorAnswerIntake(models.Model):
    _name = "l10n_am_oc.answer.intake"
    _description = "Armenia Operator Answer Intake Preview"
    _order = "received_at desc, id desc"

    name = fields.Char(required=True)
    item_id = fields.Many2one("l10n_am_oc.item", required=True, ondelete="cascade")
    category = fields.Selection(related="item_id.category", store=True, readonly=True)
    target_module = fields.Char(related="item_id.target_module", store=True, readonly=True)
    blocking_gate = fields.Char(related="item_id.blocking_gate", store=True, readonly=True)
    received_at = fields.Datetime(default=fields.Datetime.now, required=True)
    received_by = fields.Many2one("res.users", default=lambda self: self.env.user, required=True)
    validation_status = fields.Selection(
        [
            ("invalid_json", "Invalid JSON"),
            ("missing_answers", "Missing answers"),
            ("missing_evidence", "Missing evidence"),
            ("ready_for_review", "Ready for review"),
        ],
        required=True,
        index=True,
    )
    payload_hash = fields.Char(readonly=True)
    answer_key_count = fields.Integer(readonly=True)
    answered_key_count = fields.Integer(readonly=True)
    missing_key_count = fields.Integer(readonly=True)
    unknown_key_count = fields.Integer(readonly=True)
    missing_keys = fields.Text(readonly=True)
    unknown_keys = fields.Text(readonly=True)
    evidence_present = fields.Boolean(readonly=True)
    owner_notes_present = fields.Boolean(readonly=True)
    payload_stored = fields.Boolean(default=False, readonly=True)
    answer_body_stored = fields.Boolean(default=False, readonly=True)
    accounting_mutation_attempted = fields.Boolean(default=False, readonly=True)
    external_service_call_attempted = fields.Boolean(default=False, readonly=True)
    production_action_attempted = fields.Boolean(default=False, readonly=True)

    def action_open_item(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Checklist Item"),
            "res_model": "l10n_am_oc.item",
            "res_id": self.item_id.id,
            "view_mode": "form",
            "target": "current",
        }


class ArmeniaOperatorAnswerBundle(models.Model):
    _name = "l10n_am_oc.answer.bundle"
    _description = "Armenia Current Answer Bundle"
    _order = "generated_at desc, id desc"

    name = fields.Char(required=True)
    generated_at = fields.Datetime(default=fields.Datetime.now, required=True)
    generated_by = fields.Many2one("res.users", default=lambda self: self.env.user, required=True)
    include_done = fields.Boolean(readonly=True)
    high_priority_only = fields.Boolean(readonly=True)
    line_ids = fields.One2many(
        "l10n_am_oc.answer.bundle.line",
        "bundle_id",
        readonly=True,
    )
    item_count = fields.Integer(readonly=True)
    open_item_count = fields.Integer(readonly=True)
    high_priority_count = fields.Integer(readonly=True)
    answer_key_count_total = fields.Integer(readonly=True)
    evidence_request_count = fields.Integer(readonly=True)
    blocking_gate_count = fields.Integer(readonly=True)
    category_summary = fields.Text(readonly=True)
    blocking_gate_summary = fields.Text(readonly=True)
    bundle_payload_json = fields.Text(readonly=True)
    payload_hash = fields.Char(readonly=True)
    template_payload_stored = fields.Boolean(default=True, readonly=True)
    filled_answer_body_stored = fields.Boolean(default=False, readonly=True)
    accounting_mutation_attempted = fields.Boolean(default=False, readonly=True)
    external_service_call_attempted = fields.Boolean(default=False, readonly=True)
    production_action_attempted = fields.Boolean(default=False, readonly=True)

    @api.model
    def create_current_answer_bundle(self, include_done=False, high_priority_only=False):
        items = self.env["l10n_am_oc.item"].search(
            self._answer_request_domain(include_done, high_priority_only),
            order="priority desc, sequence, id",
        )
        payload, counters, line_commands = self._prepare_bundle_payload(
            items,
            include_done=include_done,
            high_priority_only=high_priority_only,
        )
        payload_text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
        payload_hash = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()
        today = fields.Date.context_today(self)
        return self.create({
            "name": _("Current Armenia answer bundle %s") % today,
            "include_done": include_done,
            "high_priority_only": high_priority_only,
            "item_count": counters["item_count"],
            "open_item_count": counters["open_item_count"],
            "high_priority_count": counters["high_priority_count"],
            "answer_key_count_total": counters["answer_key_count_total"],
            "evidence_request_count": counters["evidence_request_count"],
            "blocking_gate_count": counters["blocking_gate_count"],
            "category_summary": counters["category_summary"],
            "blocking_gate_summary": counters["blocking_gate_summary"],
            "bundle_payload_json": payload_text,
            "payload_hash": payload_hash,
            "template_payload_stored": True,
            "filled_answer_body_stored": False,
            "accounting_mutation_attempted": False,
            "external_service_call_attempted": False,
            "production_action_attempted": False,
            "line_ids": line_commands,
        })

    @api.model
    def _answer_request_domain(self, include_done=False, high_priority_only=False):
        domain = [
            ("target_module", "like", "l10n_am%"),
            ("answer_key_text", "!=", False),
            ("answer_key_text", "!=", ""),
        ]
        if not include_done:
            domain.append(("state", "!=", "done"))
        if high_priority_only:
            domain.append(("priority", "=", "2"))
        return domain

    @api.model
    def _prepare_bundle_payload(self, items, include_done=False, high_priority_only=False):
        generated_at = fields.Datetime.to_string(fields.Datetime.now())
        category_counts = {}
        gate_counts = {}
        payload_items = []
        line_commands = []
        answer_key_total = 0
        evidence_count = 0
        for item in items:
            answer_keys = item._answer_keys()
            answer_key_total += len(answer_keys)
            if item.evidence_required:
                evidence_count += 1
            category_counts[item.category] = category_counts.get(item.category, 0) + 1
            if item.blocking_gate:
                gate_counts[item.blocking_gate] = gate_counts.get(item.blocking_gate, 0) + 1
            template = json.loads(item.answer_template_json or "{}")
            payload_items.append({
                "name": item.name,
                "state": item.state,
                "category": item.category,
                "target_module": item.target_module,
                "priority": item.priority,
                "blocking_gate": item.blocking_gate or "",
                "answer_keys": answer_keys,
                "evidence_required": item.evidence_required or "",
                "completion_criteria": item.completion_criteria or "",
                "safety_notes": item.safety_notes or "",
                "answer_template": template,
            })
            line_commands.append((0, 0, {
                "item_id": item.id,
                "name": item.name,
                "state": item.state,
                "category": item.category,
                "target_module": item.target_module,
                "priority": item.priority,
                "answer_key_count": len(answer_keys),
                "answer_key_text": "\n".join(answer_keys),
                "blocking_gate": item.blocking_gate,
                "evidence_required": item.evidence_required,
                "completion_criteria": item.completion_criteria,
                "safety_notes": item.safety_notes,
            }))

        category_summary = "\n".join(
            f"{category}: {count}" for category, count in sorted(category_counts.items())
        )
        gate_summary = "\n".join(
            f"{gate}: {count}" for gate, count in sorted(gate_counts.items())
        )
        payload = {
            "generated_at": generated_at,
            "generated_by": self.env.user.name,
            "include_done": bool(include_done),
            "high_priority_only": bool(high_priority_only),
            "item_count": len(items),
            "answer_key_count_total": answer_key_total,
            "category_summary": category_counts,
            "blocking_gate_summary": gate_counts,
            "items": payload_items,
            "safety": {
                "template_payload_stored": True,
                "filled_answer_body_stored": False,
                "accounting_mutation_attempted": False,
                "external_service_call_attempted": False,
                "production_action_attempted": False,
            },
        }
        counters = {
            "item_count": len(items),
            "open_item_count": len(items.filtered(lambda item: item.state == "open")),
            "high_priority_count": len(items.filtered(lambda item: item.priority == "2")),
            "answer_key_count_total": answer_key_total,
            "evidence_request_count": evidence_count,
            "blocking_gate_count": len(gate_counts),
            "category_summary": category_summary,
            "blocking_gate_summary": gate_summary,
        }
        return payload, counters, line_commands

    def action_open_lines(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Answer Bundle Lines"),
            "res_model": "l10n_am_oc.answer.bundle.line",
            "view_mode": "list,form",
            "domain": [("bundle_id", "=", self.id)],
            "target": "current",
        }

    def action_open_bundle_intake_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Import Bundle Preview"),
            "res_model": "l10n_am_oc.answer.bundle.intake.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_bundle_id": self.id},
        }


class ArmeniaOperatorAnswerBundleLine(models.Model):
    _name = "l10n_am_oc.answer.bundle.line"
    _description = "Armenia Current Answer Bundle Line"
    _order = "priority desc, id"

    bundle_id = fields.Many2one(
        "l10n_am_oc.answer.bundle",
        required=True,
        ondelete="cascade",
    )
    item_id = fields.Many2one("l10n_am_oc.item", required=True, ondelete="restrict")
    name = fields.Char(required=True)
    state = fields.Selection(_STATE, readonly=True)
    category = fields.Selection(_CATEGORY, readonly=True)
    target_module = fields.Char(readonly=True)
    priority = fields.Selection(_PRIORITY, readonly=True)
    answer_key_count = fields.Integer(readonly=True)
    answer_key_text = fields.Text(readonly=True)
    blocking_gate = fields.Char(readonly=True)
    evidence_required = fields.Text(readonly=True)
    completion_criteria = fields.Text(readonly=True)
    safety_notes = fields.Text(readonly=True)

    def action_open_item(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Checklist Item"),
            "res_model": "l10n_am_oc.item",
            "res_id": self.item_id.id,
            "view_mode": "form",
            "target": "current",
        }


class ArmeniaOperatorAnswerBundleIntake(models.Model):
    _name = "l10n_am_oc.answer.bundle.intake"
    _description = "Armenia Current Answer Bundle Intake Preview"
    _order = "received_at desc, id desc"

    name = fields.Char(required=True)
    bundle_id = fields.Many2one("l10n_am_oc.answer.bundle", required=True, ondelete="cascade")
    received_at = fields.Datetime(default=fields.Datetime.now, required=True)
    received_by = fields.Many2one("res.users", default=lambda self: self.env.user, required=True)
    source_kind = fields.Selection(
        _BUNDLE_PREVIEW_SOURCE_KIND,
        default="legacy_unknown",
        required=True,
        readonly=True,
        index=True,
        help="Classifies whether this no-body preview came from a real operator import, a synthetic proof, or legacy data.",
    )
    validation_status = fields.Selection(
        [
            ("invalid_json", "Invalid JSON"),
            ("missing_items", "Missing items"),
            ("missing_answers", "Missing answers"),
            ("missing_evidence", "Missing evidence"),
            ("ready_for_review", "Ready for review"),
        ],
        required=True,
        index=True,
    )
    payload_hash = fields.Char(readonly=True)
    source_bundle_hash = fields.Char(
        related="bundle_id.payload_hash",
        store=True,
        readonly=True,
        string="Source Bundle Hash",
    )
    expected_item_count = fields.Integer(readonly=True)
    matched_item_count = fields.Integer(readonly=True)
    missing_item_count = fields.Integer(readonly=True)
    answer_key_count_total = fields.Integer(readonly=True)
    answered_key_count_total = fields.Integer(readonly=True)
    missing_key_count_total = fields.Integer(readonly=True)
    unknown_key_count_total = fields.Integer(readonly=True)
    evidence_present_count = fields.Integer(readonly=True)
    owner_notes_present_count = fields.Integer(readonly=True)
    missing_items = fields.Text(readonly=True)
    missing_keys = fields.Text(readonly=True)
    unknown_keys = fields.Text(readonly=True)
    payload_stored = fields.Boolean(default=False, readonly=True)
    answer_body_stored = fields.Boolean(default=False, readonly=True)
    accounting_mutation_attempted = fields.Boolean(default=False, readonly=True)
    external_service_call_attempted = fields.Boolean(default=False, readonly=True)
    production_action_attempted = fields.Boolean(default=False, readonly=True)

    def action_open_bundle(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Answer Bundle"),
            "res_model": "l10n_am_oc.answer.bundle",
            "res_id": self.bundle_id.id,
            "view_mode": "form",
            "target": "current",
        }


class ArmeniaOperatorDashboard(models.Model):
    _name = "l10n_am_oc.dashboard"
    _description = "Armenia Operator Readiness Dashboard"
    _auto = False
    _order = "id"

    name = fields.Char(readonly=True)
    snapshot_at = fields.Datetime(readonly=True)
    item_count = fields.Integer(readonly=True)
    open_item_count = fields.Integer(readonly=True)
    in_progress_item_count = fields.Integer(readonly=True)
    blocked_item_count = fields.Integer(readonly=True)
    done_item_count = fields.Integer(readonly=True)
    high_priority_count = fields.Integer(readonly=True)
    current_answer_request_count = fields.Integer(readonly=True)
    answer_key_count_total = fields.Integer(readonly=True)
    evidence_request_count = fields.Integer(readonly=True)
    blocking_gate_count = fields.Integer(readonly=True)
    external_first_source_request_count = fields.Integer(readonly=True)
    single_intake_preview_count = fields.Integer(readonly=True)
    ready_single_intake_preview_count = fields.Integer(readonly=True)
    bundle_count = fields.Integer(readonly=True)
    latest_bundle_id = fields.Many2one("l10n_am_oc.answer.bundle", readonly=True)
    latest_bundle_item_count = fields.Integer(readonly=True)
    latest_bundle_answer_key_count_total = fields.Integer(readonly=True)
    bundle_intake_preview_count = fields.Integer(readonly=True)
    ready_bundle_preview_count = fields.Integer(readonly=True)
    operator_ready_bundle_preview_count = fields.Integer(readonly=True)
    synthetic_ready_bundle_preview_count = fields.Integer(readonly=True)
    latest_bundle_intake_id = fields.Many2one("l10n_am_oc.answer.bundle.intake", readonly=True)
    latest_bundle_intake_source_kind = fields.Selection(
        _BUNDLE_PREVIEW_SOURCE_KIND,
        readonly=True,
    )
    owner_evidence_ready = fields.Boolean(readonly=True)
    readiness_status = fields.Selection(
        [
            ("collect_answers", "Collect answers"),
            ("bundle_generated", "Bundle generated"),
            ("synthetic_proof_only", "Synthetic proof only"),
            ("operator_answers_ready", "Operator answers ready"),
        ],
        readonly=True,
    )
    next_action = fields.Char(readonly=True)
    unsafe_answer_request_count = fields.Integer(readonly=True)
    unsafe_intake_preview_count = fields.Integer(readonly=True)
    answer_body_stored = fields.Boolean(readonly=True)
    accounting_mutation_allowed = fields.Boolean(readonly=True)
    accounting_mutation_attempted = fields.Boolean(readonly=True)
    external_service_call_attempted = fields.Boolean(readonly=True)
    production_action_attempted = fields.Boolean(readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_oc_dashboard AS (
                WITH
                current_items AS (
                    SELECT *
                    FROM l10n_am_oc_item
                    WHERE target_module LIKE 'l10n_am%%'
                      AND state != 'done'
                      AND coalesce(trim(answer_key_text), '') != ''
                ),
                latest_bundle AS (
                    SELECT *
                    FROM l10n_am_oc_answer_bundle
                    ORDER BY generated_at DESC NULLS LAST, id DESC
                    LIMIT 1
                ),
                latest_intake AS (
                    SELECT *
                    FROM l10n_am_oc_answer_bundle_intake
                    ORDER BY received_at DESC NULLS LAST, id DESC
                    LIMIT 1
                ),
                counters AS (
                    SELECT
                        (SELECT count(*)::int FROM l10n_am_oc_item) AS item_count,
                        (SELECT count(*)::int FROM l10n_am_oc_item WHERE state = 'open') AS open_item_count,
                        (SELECT count(*)::int FROM l10n_am_oc_item WHERE state = 'in_progress') AS in_progress_item_count,
                        (SELECT count(*)::int FROM l10n_am_oc_item WHERE state = 'blocked') AS blocked_item_count,
                        (SELECT count(*)::int FROM l10n_am_oc_item WHERE state = 'done') AS done_item_count,
                        (SELECT count(*)::int FROM l10n_am_oc_item WHERE priority = '2') AS high_priority_count,
                        (SELECT count(*)::int FROM current_items) AS current_answer_request_count,
                        (
                            SELECT coalesce(sum(array_length(regexp_split_to_array(trim(answer_key_text), E'\s*\n\s*'), 1)), 0)::int
                            FROM current_items
                        ) AS answer_key_count_total,
                        (SELECT count(*)::int FROM current_items WHERE coalesce(trim(evidence_required), '') != '') AS evidence_request_count,
                        (SELECT count(DISTINCT blocking_gate)::int FROM current_items WHERE coalesce(trim(blocking_gate), '') != '') AS blocking_gate_count,
                        (
                            SELECT count(*)::int
                            FROM current_items
                            WHERE target_module = 'l10n_am_external_finance'
                              AND blocking_gate = 'external_finance_source_intake_gate'
                              AND answer_key_text LIKE '%%software_name%%'
                              AND answer_key_text LIKE '%%trial_balance_headers%%'
                              AND answer_key_text LIKE '%%general_ledger_headers%%'
                        ) AS external_first_source_request_count,
                        (SELECT count(*)::int FROM l10n_am_oc_answer_intake) AS single_intake_preview_count,
                        (
                            SELECT count(*)::int
                            FROM l10n_am_oc_answer_intake
                            WHERE validation_status = 'ready_for_review'
                        ) AS ready_single_intake_preview_count,
                        (SELECT count(*)::int FROM l10n_am_oc_answer_bundle) AS bundle_count,
                        coalesce((SELECT id FROM latest_bundle), NULL) AS latest_bundle_id,
                        coalesce((SELECT item_count FROM latest_bundle), 0) AS latest_bundle_item_count,
                        coalesce((SELECT answer_key_count_total FROM latest_bundle), 0) AS latest_bundle_answer_key_count_total,
                        (SELECT count(*)::int FROM l10n_am_oc_answer_bundle_intake) AS bundle_intake_preview_count,
                        (
                            SELECT count(*)::int
                            FROM l10n_am_oc_answer_bundle_intake
                            WHERE validation_status = 'ready_for_review'
                        ) AS ready_bundle_preview_count,
                        (
                            SELECT count(*)::int
                            FROM l10n_am_oc_answer_bundle_intake
                            WHERE validation_status = 'ready_for_review'
                              AND source_kind = 'operator_supplied'
                        ) AS operator_ready_bundle_preview_count,
                        (
                            SELECT count(*)::int
                            FROM l10n_am_oc_answer_bundle_intake
                            WHERE validation_status = 'ready_for_review'
                              AND source_kind = 'synthetic_proof'
                        ) AS synthetic_ready_bundle_preview_count,
                        coalesce((SELECT id FROM latest_intake), NULL) AS latest_bundle_intake_id,
                        coalesce((SELECT source_kind FROM latest_intake), NULL) AS latest_bundle_intake_source_kind,
                        (
                            SELECT count(*)::int
                            FROM l10n_am_oc_item
                            WHERE coalesce(accounting_mutation_allowed, false)
                               OR coalesce(external_service_call_allowed, false)
                               OR coalesce(production_action_allowed, false)
                        ) AS unsafe_answer_request_count,
                        (
                            SELECT count(*)::int
                            FROM l10n_am_oc_answer_intake
                            WHERE coalesce(payload_stored, false)
                               OR coalesce(answer_body_stored, false)
                               OR coalesce(accounting_mutation_attempted, false)
                               OR coalesce(external_service_call_attempted, false)
                               OR coalesce(production_action_attempted, false)
                        ) + (
                            SELECT count(*)::int
                            FROM l10n_am_oc_answer_bundle_intake
                            WHERE coalesce(payload_stored, false)
                               OR coalesce(answer_body_stored, false)
                               OR coalesce(accounting_mutation_attempted, false)
                               OR coalesce(external_service_call_attempted, false)
                               OR coalesce(production_action_attempted, false)
                        ) AS unsafe_intake_preview_count,
                        (
                            EXISTS (
                                SELECT 1 FROM l10n_am_oc_answer_bundle
                                WHERE coalesce(filled_answer_body_stored, false)
                            )
                            OR EXISTS (
                                SELECT 1 FROM l10n_am_oc_answer_intake
                                WHERE coalesce(answer_body_stored, false)
                            )
                            OR EXISTS (
                                SELECT 1 FROM l10n_am_oc_answer_bundle_intake
                                WHERE coalesce(answer_body_stored, false)
                            )
                        ) AS answer_body_stored,
                        (
                            EXISTS (
                                SELECT 1 FROM l10n_am_oc_item
                                WHERE coalesce(accounting_mutation_allowed, false)
                            )
                        ) AS accounting_mutation_allowed,
                        (
                            EXISTS (
                                SELECT 1 FROM l10n_am_oc_answer_intake
                                WHERE coalesce(accounting_mutation_attempted, false)
                            )
                            OR EXISTS (
                                SELECT 1 FROM l10n_am_oc_answer_bundle
                                WHERE coalesce(accounting_mutation_attempted, false)
                            )
                            OR EXISTS (
                                SELECT 1 FROM l10n_am_oc_answer_bundle_intake
                                WHERE coalesce(accounting_mutation_attempted, false)
                            )
                        ) AS accounting_mutation_attempted,
                        (
                            EXISTS (
                                SELECT 1 FROM l10n_am_oc_answer_intake
                                WHERE coalesce(external_service_call_attempted, false)
                            )
                            OR EXISTS (
                                SELECT 1 FROM l10n_am_oc_answer_bundle
                                WHERE coalesce(external_service_call_attempted, false)
                            )
                            OR EXISTS (
                                SELECT 1 FROM l10n_am_oc_answer_bundle_intake
                                WHERE coalesce(external_service_call_attempted, false)
                            )
                        ) AS external_service_call_attempted,
                        (
                            EXISTS (
                                SELECT 1 FROM l10n_am_oc_answer_intake
                                WHERE coalesce(production_action_attempted, false)
                            )
                            OR EXISTS (
                                SELECT 1 FROM l10n_am_oc_answer_bundle
                                WHERE coalesce(production_action_attempted, false)
                            )
                            OR EXISTS (
                                SELECT 1 FROM l10n_am_oc_answer_bundle_intake
                                WHERE coalesce(production_action_attempted, false)
                            )
                        ) AS production_action_attempted
                )
                SELECT
                    1 AS id,
                    'Owner readiness dashboard'::varchar AS name,
                    now()::timestamp AS snapshot_at,
                    counters.*,
                    (operator_ready_bundle_preview_count > 0) AS owner_evidence_ready,
                    CASE
                        WHEN operator_ready_bundle_preview_count > 0 THEN 'operator_answers_ready'
                        WHEN synthetic_ready_bundle_preview_count > 0 THEN 'synthetic_proof_only'
                        WHEN bundle_count > 0 THEN 'bundle_generated'
                        ELSE 'collect_answers'
                    END::varchar AS readiness_status,
                    CASE
                        WHEN operator_ready_bundle_preview_count > 0
                            THEN 'Review the operator-supplied bundle preview and keep production gates blocked until owner/accountant/legal approval is explicit.'
                        WHEN synthetic_ready_bundle_preview_count > 0
                            THEN 'Import a real operator-supplied bundle preview; synthetic proof does not clear owner evidence.'
                        WHEN bundle_count > 0
                            THEN 'Fill the latest answer bundle JSON and import it as operator supplied.'
                        ELSE 'Generate a current answer bundle and fill the blank owner templates.'
                    END::varchar AS next_action
                FROM counters
            )
        """)

    def action_open_current_answer_requests(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("Current Answer Requests"),
            "res_model": "l10n_am_oc.item",
            "view_mode": "list,form",
            "domain": [
                ("state", "!=", "done"),
                ("target_module", "like", "l10n_am%"),
                ("answer_key_text", "!=", False),
            ],
            "target": "current",
        }

    def action_open_answer_bundles(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("Answer Bundles"),
            "res_model": "l10n_am_oc.answer.bundle",
            "view_mode": "list,form",
            "target": "current",
        }

    def action_open_bundle_intake_previews(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("Bundle Intake Previews"),
            "res_model": "l10n_am_oc.answer.bundle.intake",
            "view_mode": "list,form",
            "target": "current",
        }


class ArmeniaOperatorNotificationRollup(models.Model):
    _name = "l10n_am_oc.notification.rollup"
    _description = "Armenia Operator Notification Rollup"
    _auto = False
    _order = "id"

    name = fields.Char(readonly=True)
    snapshot_at = fields.Datetime(readonly=True)
    today = fields.Date(readonly=True)
    open_item_count = fields.Integer(readonly=True)
    high_priority_open_count = fields.Integer(readonly=True)
    overdue_item_count = fields.Integer(readonly=True)
    due_soon_item_count = fields.Integer(readonly=True)
    no_due_date_item_count = fields.Integer(readonly=True)
    current_answer_request_count = fields.Integer(readonly=True)
    external_first_source_request_count = fields.Integer(readonly=True)
    blocking_gate_count = fields.Integer(readonly=True)
    unsafe_answer_request_count = fields.Integer(readonly=True)
    notification_status = fields.Selection(
        [
            ("overdue", "Overdue"),
            ("due_soon", "Due soon"),
            ("collect_answers", "Collect answers"),
            ("clear", "Clear"),
        ],
        readonly=True,
    )
    next_action = fields.Char(readonly=True)
    sends_email = fields.Boolean(readonly=True)
    creates_activity = fields.Boolean(readonly=True)
    clears_owner_gate = fields.Boolean(readonly=True)
    accounting_mutation_allowed = fields.Boolean(readonly=True)
    external_service_call_allowed = fields.Boolean(readonly=True)
    production_action_allowed = fields.Boolean(readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_oc_notification_rollup AS (
                WITH open_items AS (
                    SELECT *
                    FROM l10n_am_oc_item
                    WHERE target_module LIKE 'l10n_am%%'
                      AND state != 'done'
                ),
                answer_requests AS (
                    SELECT *
                    FROM open_items
                    WHERE coalesce(trim(answer_key_text), '') != ''
                ),
                counters AS (
                    SELECT
                        (SELECT count(*)::int FROM open_items) AS open_item_count,
                        (SELECT count(*)::int FROM open_items WHERE priority = '2') AS high_priority_open_count,
                        (SELECT count(*)::int FROM open_items WHERE due_date < current_date) AS overdue_item_count,
                        (
                            SELECT count(*)::int
                            FROM open_items
                            WHERE due_date >= current_date
                              AND due_date <= (current_date + INTERVAL '7 days')
                        ) AS due_soon_item_count,
                        (SELECT count(*)::int FROM open_items WHERE due_date IS NULL) AS no_due_date_item_count,
                        (SELECT count(*)::int FROM answer_requests) AS current_answer_request_count,
                        (
                            SELECT count(*)::int
                            FROM answer_requests
                            WHERE target_module = 'l10n_am_external_finance'
                              AND blocking_gate = 'external_finance_source_intake_gate'
                              AND answer_key_text LIKE '%%software_name%%'
                              AND answer_key_text LIKE '%%trial_balance_headers%%'
                              AND answer_key_text LIKE '%%general_ledger_headers%%'
                        ) AS external_first_source_request_count,
                        (
                            SELECT count(DISTINCT blocking_gate)::int
                            FROM answer_requests
                            WHERE coalesce(trim(blocking_gate), '') != ''
                        ) AS blocking_gate_count,
                        (
                            SELECT count(*)::int
                            FROM open_items
                            WHERE coalesce(accounting_mutation_allowed, false)
                               OR coalesce(external_service_call_allowed, false)
                               OR coalesce(production_action_allowed, false)
                        ) AS unsafe_answer_request_count,
                        (
                            EXISTS (
                                SELECT 1 FROM open_items
                                WHERE coalesce(accounting_mutation_allowed, false)
                            )
                        ) AS accounting_mutation_allowed,
                        (
                            EXISTS (
                                SELECT 1 FROM open_items
                                WHERE coalesce(external_service_call_allowed, false)
                            )
                        ) AS external_service_call_allowed,
                        (
                            EXISTS (
                                SELECT 1 FROM open_items
                                WHERE coalesce(production_action_allowed, false)
                            )
                        ) AS production_action_allowed
                )
                SELECT
                    1 AS id,
                    'Owner notification rollup'::varchar AS name,
                    now()::timestamp AS snapshot_at,
                    current_date AS today,
                    counters.*,
                    CASE
                        WHEN overdue_item_count > 0 THEN 'overdue'
                        WHEN due_soon_item_count > 0 THEN 'due_soon'
                        WHEN current_answer_request_count > 0 THEN 'collect_answers'
                        ELSE 'clear'
                    END::varchar AS notification_status,
                    CASE
                        WHEN overdue_item_count > 0 THEN 'Review overdue owner-action items and fill the relevant answer templates.'
                        WHEN due_soon_item_count > 0 THEN 'Review due-soon owner-action items and prepare answer evidence.'
                        WHEN current_answer_request_count > 0 THEN 'Continue collecting owner/accountant/legal answers for the open templates.'
                        ELSE 'No open owner notifications.'
                    END::varchar AS next_action,
                    false AS sends_email,
                    false AS creates_activity,
                    false AS clears_owner_gate
                FROM counters
            )
        """)

    def action_open_overdue_items(self):
        today = fields.Date.context_today(self)
        return {
            "type": "ir.actions.act_window",
            "name": _("Overdue Owner Items"),
            "res_model": "l10n_am_oc.item",
            "view_mode": "list,form",
            "domain": [
                ("target_module", "like", "l10n_am%"),
                ("state", "!=", "done"),
                ("due_date", "<", today),
            ],
            "target": "current",
        }

    def action_open_due_soon_items(self):
        today = fields.Date.context_today(self)
        return {
            "type": "ir.actions.act_window",
            "name": _("Due Soon Owner Items"),
            "res_model": "l10n_am_oc.item",
            "view_mode": "list,form",
            "domain": [
                ("target_module", "like", "l10n_am%"),
                ("state", "!=", "done"),
                ("due_date", ">=", today),
                ("due_date", "<=", today + timedelta(days=7)),
            ],
            "target": "current",
        }

    def action_open_answer_requests(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("Current Answer Requests"),
            "res_model": "l10n_am_oc.item",
            "view_mode": "list,form",
            "domain": [
                ("target_module", "like", "l10n_am%"),
                ("state", "!=", "done"),
                ("answer_key_text", "!=", False),
            ],
            "target": "current",
        }


class ArmeniaOperatorEvidenceHandoff(models.Model):
    _name = "l10n_am_oc.evidence.handoff"
    _description = "Armenia Owner Evidence Handoff Queue"
    _auto = False
    _order = "priority desc, sequence, id"

    sequence = fields.Integer(readonly=True)
    item_id = fields.Many2one("l10n_am_oc.item", readonly=True)
    name = fields.Char(readonly=True)
    category = fields.Selection(_CATEGORY, readonly=True)
    target_module = fields.Char(readonly=True)
    item_state = fields.Selection(_STATE, readonly=True)
    priority = fields.Selection(_PRIORITY, readonly=True)
    blocking_gate = fields.Char(readonly=True)
    handoff_status = fields.Selection(
        [
            ("needs_bundle", "Needs current bundle"),
            ("needs_operator_bundle", "Needs operator bundle"),
            ("single_preview_ready", "Single preview ready"),
            ("operator_bundle_ready", "Operator bundle ready"),
        ],
        readonly=True,
    )
    answer_key_count = fields.Integer(readonly=True)
    evidence_required = fields.Text(readonly=True)
    completion_criteria = fields.Text(readonly=True)
    safe_collection_instruction = fields.Text(readonly=True)
    latest_bundle_id = fields.Many2one("l10n_am_oc.answer.bundle", readonly=True)
    latest_bundle_line_id = fields.Many2one("l10n_am_oc.answer.bundle.line", readonly=True)
    latest_bundle_contains_item = fields.Boolean(readonly=True)
    latest_bundle_payload_hash = fields.Char(readonly=True)
    latest_single_preview_id = fields.Many2one("l10n_am_oc.answer.intake", readonly=True)
    latest_single_preview_status = fields.Selection(
        [
            ("invalid_json", "Invalid JSON"),
            ("missing_answers", "Missing answers"),
            ("missing_evidence", "Missing evidence"),
            ("ready_for_review", "Ready for review"),
        ],
        readonly=True,
    )
    latest_single_preview_hash = fields.Char(readonly=True)
    operator_ready_bundle_preview_count = fields.Integer(readonly=True)
    synthetic_ready_bundle_preview_count = fields.Integer(readonly=True)
    requires_private_reference = fields.Boolean(readonly=True)
    stores_answer_body = fields.Boolean(readonly=True)
    creates_odoo_record = fields.Boolean(readonly=True)
    clears_owner_gate = fields.Boolean(readonly=True)
    accounting_mutation_allowed = fields.Boolean(readonly=True)
    external_service_call_allowed = fields.Boolean(readonly=True)
    production_action_allowed = fields.Boolean(readonly=True)
    snapshot_at = fields.Datetime(readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_oc_evidence_handoff AS (
                WITH current_items AS (
                    SELECT *
                    FROM l10n_am_oc_item
                    WHERE target_module LIKE 'l10n_am%%'
                      AND state != 'done'
                      AND coalesce(trim(answer_key_text), '') != ''
                ),
                latest_bundle AS (
                    SELECT *
                    FROM l10n_am_oc_answer_bundle
                    ORDER BY generated_at DESC NULLS LAST, id DESC
                    LIMIT 1
                ),
                latest_single_preview AS (
                    SELECT DISTINCT ON (item_id)
                        id,
                        item_id,
                        validation_status,
                        payload_hash
                    FROM l10n_am_oc_answer_intake
                    ORDER BY item_id, received_at DESC NULLS LAST, id DESC
                ),
                bundle_preview_counts AS (
                    SELECT
                        coalesce((
                            SELECT count(*)::int
                            FROM l10n_am_oc_answer_bundle_intake intake
                            JOIN latest_bundle bundle ON bundle.id = intake.bundle_id
                            WHERE intake.validation_status = 'ready_for_review'
                              AND intake.source_kind = 'operator_supplied'
                        ), 0) AS operator_ready_count,
                        coalesce((
                            SELECT count(*)::int
                            FROM l10n_am_oc_answer_bundle_intake intake
                            JOIN latest_bundle bundle ON bundle.id = intake.bundle_id
                            WHERE intake.validation_status = 'ready_for_review'
                              AND intake.source_kind = 'synthetic_proof'
                        ), 0) AS synthetic_ready_count
                )
                SELECT
                    item.id,
                    item.sequence,
                    item.id AS item_id,
                    item.name::varchar,
                    item.category::varchar,
                    item.target_module::varchar,
                    item.state::varchar AS item_state,
                    item.priority::varchar,
                    item.blocking_gate::varchar,
                    CASE
                        WHEN single_preview.validation_status = 'ready_for_review'
                            THEN 'single_preview_ready'
                        WHEN bundle_counts.operator_ready_count > 0
                             AND bundle_line.id IS NOT NULL
                            THEN 'operator_bundle_ready'
                        WHEN bundle.id IS NULL OR bundle_line.id IS NULL
                            THEN 'needs_bundle'
                        ELSE 'needs_operator_bundle'
                    END::varchar AS handoff_status,
                    coalesce(array_length(regexp_split_to_array(trim(item.answer_key_text), E'\s*\n\s*'), 1), 0)::int AS answer_key_count,
                    item.evidence_required,
                    item.completion_criteria,
                    CASE
                        WHEN single_preview.validation_status = 'ready_for_review'
                            THEN 'Review the no-body single-answer preview and keep owner gates blocked until explicit approval is recorded.'
                        WHEN bundle_counts.operator_ready_count > 0
                             AND bundle_line.id IS NOT NULL
                            THEN 'Review the operator-supplied bundle preview; it stores only counters, hashes, statuses, and key names.'
                        WHEN bundle.id IS NULL OR bundle_line.id IS NULL
                            THEN 'Generate a current answer bundle before collecting this private evidence reference.'
                        ELSE 'Fill the latest bundle outside Odoo, add private evidence references, and import it as operator supplied.'
                    END AS safe_collection_instruction,
                    bundle.id AS latest_bundle_id,
                    bundle_line.id AS latest_bundle_line_id,
                    (bundle_line.id IS NOT NULL) AS latest_bundle_contains_item,
                    bundle.payload_hash::varchar AS latest_bundle_payload_hash,
                    single_preview.id AS latest_single_preview_id,
                    single_preview.validation_status::varchar AS latest_single_preview_status,
                    single_preview.payload_hash::varchar AS latest_single_preview_hash,
                    bundle_counts.operator_ready_count AS operator_ready_bundle_preview_count,
                    bundle_counts.synthetic_ready_count AS synthetic_ready_bundle_preview_count,
                    (coalesce(trim(item.evidence_required), '') != '') AS requires_private_reference,
                    false AS stores_answer_body,
                    false AS creates_odoo_record,
                    false AS clears_owner_gate,
                    false AS accounting_mutation_allowed,
                    false AS external_service_call_allowed,
                    false AS production_action_allowed,
                    now()::timestamp AS snapshot_at
                FROM current_items item
                CROSS JOIN bundle_preview_counts bundle_counts
                LEFT JOIN latest_bundle bundle ON true
                LEFT JOIN l10n_am_oc_answer_bundle_line bundle_line
                    ON bundle_line.bundle_id = bundle.id
                   AND bundle_line.item_id = item.id
                LEFT JOIN latest_single_preview single_preview
                    ON single_preview.item_id = item.id
            )
        """)

    def action_open_item(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Checklist Item"),
            "res_model": "l10n_am_oc.item",
            "res_id": self.item_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_latest_bundle(self):
        self.ensure_one()
        action = {
            "type": "ir.actions.act_window",
            "name": _("Answer Bundles"),
            "res_model": "l10n_am_oc.answer.bundle",
            "view_mode": "list,form",
            "target": "current",
        }
        if self.latest_bundle_id:
            action.update({
                "res_id": self.latest_bundle_id.id,
                "view_mode": "form",
            })
        return action

    def action_open_single_previews(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Single Answer Previews"),
            "res_model": "l10n_am_oc.answer.intake",
            "view_mode": "list,form",
            "domain": [("item_id", "=", self.item_id.id)],
            "target": "current",
        }

    def action_open_bundle_previews(self):
        self.ensure_one()
        domain = []
        if self.latest_bundle_id:
            domain = [("bundle_id", "=", self.latest_bundle_id.id)]
        return {
            "type": "ir.actions.act_window",
            "name": _("Bundle Intake Previews"),
            "res_model": "l10n_am_oc.answer.bundle.intake",
            "view_mode": "list,form",
            "domain": domain,
            "target": "current",
        }


class ArmeniaRecommendedAnswerEvidence(models.Model):
    _name = "l10n_am_oc.recommended.answer.evidence"
    _description = "Armenia Recommended Answer Evidence"
    _order = "sequence, decision_key, id"

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    decision_key = fields.Selection(
        [
            ("first_external_source", "First external source"),
            ("chart_approval", "Chart approval"),
            ("enterprise_ai_path", "Enterprise AI path"),
            ("rag_source_policy", "RAG source policy"),
            ("tax_einvoice_scope", "Tax/e-invoice scope"),
            (
                "hayhashvapah_mcp_connector_contract",
                "HayHashvapah MCP connector contract",
            ),
            ("answer_body_storage", "Answer-body storage policy"),
        ],
        required=True,
    )
    validation_status = fields.Selection(
        [
            ("missing_answers", "Missing answers"),
            ("missing_evidence", "Missing evidence"),
            ("ready_for_review", "Ready for review"),
            ("invalid_json", "Invalid JSON"),
            ("unsafe_payload", "Unsafe payload"),
        ],
        default="ready_for_review",
        required=True,
        readonly=True,
    )
    source_kind = fields.Selection(
        _BUNDLE_PREVIEW_SOURCE_KIND,
        default="operator_supplied",
        required=True,
        readonly=True,
    )
    answer_key_count = fields.Integer(readonly=True)
    answered_key_count = fields.Integer(readonly=True)
    evidence_present = fields.Boolean(readonly=True)
    owner_notes_present = fields.Boolean(readonly=True)
    review_ready = fields.Boolean(readonly=True)
    production_ready = fields.Boolean(readonly=True)
    packet_path = fields.Char(readonly=True)
    validation_path = fields.Char(readonly=True)
    next_action = fields.Text(readonly=True)
    safety_message = fields.Text(readonly=True)
    stores_answer_body = fields.Boolean(readonly=True)
    creates_odoo_record = fields.Boolean(readonly=True)
    clears_owner_gate = fields.Boolean(readonly=True)
    accounting_mutation_allowed = fields.Boolean(readonly=True)
    external_service_call_allowed = fields.Boolean(readonly=True)
    production_action_allowed = fields.Boolean(readonly=True)

    @api.constrains(
        "answer_key_count",
        "answered_key_count",
        "validation_status",
        "source_kind",
        "review_ready",
        "production_ready",
        "stores_answer_body",
        "creates_odoo_record",
        "clears_owner_gate",
        "accounting_mutation_allowed",
        "external_service_call_allowed",
        "production_action_allowed",
    )
    def _check_recommended_answer_evidence_safety(self):
        for evidence in self:
            if evidence.answer_key_count < 0 or evidence.answered_key_count < 0:
                raise ValidationError(_("Recommended evidence counters cannot be negative."))
            if evidence.answered_key_count > evidence.answer_key_count:
                raise ValidationError(_("Answered keys cannot exceed required keys."))
            if evidence.review_ready and (
                evidence.validation_status != "ready_for_review"
                or evidence.source_kind != "operator_supplied"
                or evidence.answered_key_count != evidence.answer_key_count
            ):
                raise ValidationError(
                    _(
                        "Recommended evidence can be review-ready only when it "
                        "is operator supplied, fully answered, and validated."
                    )
                )
            if evidence.production_ready:
                raise ValidationError(
                    _("Recommended answer evidence is review-only and cannot be production-ready.")
                )
            if (
                evidence.stores_answer_body
                or evidence.creates_odoo_record
                or evidence.clears_owner_gate
                or evidence.accounting_mutation_allowed
                or evidence.external_service_call_allowed
                or evidence.production_action_allowed
            ):
                raise ValidationError(
                    _("Recommended answer evidence cannot store bodies or allow runtime actions.")
                )


class ArmeniaOperatorDecisionBoard(models.Model):
    _name = "l10n_am_oc.decision.board"
    _description = "Armenia Owner Decision Board"
    _auto = False
    _order = "sequence, id"

    sequence = fields.Integer(readonly=True)
    decision_key = fields.Char(readonly=True)
    name = fields.Char(readonly=True)
    question = fields.Text(readonly=True)
    status = fields.Selection(
        [
            ("blocked", "Blocked"),
            ("ready_for_review", "Ready for review"),
        ],
        readonly=True,
    )
    recommended_default = fields.Char(readonly=True)
    required_evidence = fields.Text(readonly=True)
    safe_next_action = fields.Text(readonly=True)
    evidence_summary = fields.Text(readonly=True)
    answer_key_text = fields.Text(readonly=True)
    answer_key_count = fields.Integer(readonly=True)
    blocking_gate_text = fields.Char(readonly=True)
    blocked_gate_count = fields.Integer(readonly=True)
    related_item_count = fields.Integer(readonly=True)
    open_related_item_count = fields.Integer(readonly=True)
    related_preview_count = fields.Integer(readonly=True)
    evidence_ready = fields.Boolean(readonly=True)
    production_evidence_ready = fields.Boolean(readonly=True)
    recommended_answer_evidence_id = fields.Many2one(
        "l10n_am_oc.recommended.answer.evidence",
        readonly=True,
    )
    recommended_answer_ready = fields.Boolean(readonly=True)
    recommended_answer_status = fields.Char(readonly=True)
    recommended_answer_source_kind = fields.Char(readonly=True)
    recommended_answer_key_count = fields.Integer(readonly=True)
    recommended_answered_key_count = fields.Integer(readonly=True)
    recommended_answer_packet_path = fields.Char(readonly=True)
    recommended_answer_validation_path = fields.Char(readonly=True)
    recommended_answer_next_action = fields.Text(readonly=True)
    recommended_answer_production_ready = fields.Boolean(readonly=True)
    stores_answer_body = fields.Boolean(readonly=True)
    creates_odoo_record = fields.Boolean(readonly=True)
    clears_owner_gate = fields.Boolean(readonly=True)
    accounting_mutation_allowed = fields.Boolean(readonly=True)
    external_service_call_allowed = fields.Boolean(readonly=True)
    production_action_allowed = fields.Boolean(readonly=True)
    snapshot_at = fields.Datetime(readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_oc_decision_board AS (
                WITH decisions AS (
                    SELECT *
                    FROM (
                        VALUES
                        (
                            1, 10, 'first_external_source',
                            'Choose the first external accounting source',
                            $$Which source should be the first daily source-of-record pilot: Armenian accounting software, 1C, UAE accounting software, or generic CSV/Excel?$$,
                            'armenian_accounting_software_trial_balance_first',
                            $$A filled source answer template, owner-approved source intake, and a real daily TB and/or GL export before freshness and reporting gates can clear.$$,
                            $$Fill the matching Source Answer Template, then use Import Answer Template and Approve Source Intake in Odoo.$$,
                            $$source_family
software_name
software_version
operator_role
import_scope
export_cadence
freshness_tolerance_days
delivery_method
file_format
csv_delimiter
export_language
sample_export_file
header_row_status
account_code_sample
currency_source
chart_alignment_status
trial_balance_headers
general_ledger_headers
sample_file_status
approval_phrase$$,
                            'external_finance_source_intake_gate,external_finance_freshness_gate,external_finance_reporting_readiness_gate'
                        ),
                        (
                            2, 20, 'chart_approval',
                            'Approve or defer the Armenian numbered chart',
                            $$Do we have an accountant/CPA-approved Armenian numbered chart source now, or should the installed chart remain draft-only?$$,
                            'keep_draft_until_accountant_approved_source_exists',
                            $$Accountant-approved chart CSV/source references and a repeat chart-load proof against the approved source.$$,
                            $$Keep the current chart as development draft unless an approved source is provided.$$,
                            $$accountant_name
approval_status
approval_date
approved_chart_version
source_references
exceptions_or_required_changes
approval_phrase$$,
                            'chart_accountant_approval_gate'
                        ),
                        (
                            3, 30, 'enterprise_ai_path',
                            'Choose Enterprise AI bridge or Community RAG fallback',
                            $$Do we have lawful Odoo Enterprise/Odoo Online AI access for this project, or should the open-source Armenian RAG fallback stay primary?$$,
                            'community_rag_fallback_until_enterprise_contract_confirmed',
                            $$Provider policy approval, credential policy, and either Enterprise bridge access or approved local/open-source embedding and generation backends.$$,
                            $$Leave model calls blocked until owner/provider policy approval is recorded.$$,
                            $$enterprise_ai_access
odoo_online_database
proxy_contract_status
credentials_storage_policy
primary_copilot_path
fallback_embedding_model
fallback_generation_model
approval_status$$,
                            'ai_provider_policy_gate,ai_rag_activation_gate'
                        ),
                        (
                            4, 40, 'rag_source_policy',
                            'Approve legal/tax source policy for RAG',
                            $$May the project crawl, store, and index accountant.am, arlis.am, datalex.am, and petekamutner.am content for Armenian accounting/tax RAG?$$,
                            'no_crawl_no_index_until_owner_legal_approval',
                            $$Owner/legal approval for source use, robots posture, storage policy, crawl policy, and index policy before real ingestion.$$,
                            $$Use only synthetic/sample proof packets until source policy is approved.$$,
                            $$reviewer_name
arlis_am_approval
petekamutner_am_approval
datalex_am_approval
accountant_am_approval
robots_policy_status
storage_policy_status
crawl_policy_status
index_policy_status
exceptions_or_required_changes$$,
                            'ai_rag_activation_gate'
                        ),
                        (
                            5, 50, 'tax_einvoice_scope',
                            'Approve tax mappings and e-invoice submission scope',
                            $$Who will approve VAT/profit/withholding mappings and SRC e-invoice schema/provider requirements before any production filing or submission path?$$,
                            'keep_tax_and_einvoice_audit_only_until_cpa_src_review',
                            $$CPA/legal mapping approval plus SRC schema/provider validation before official use.$$,
                            $$Keep tax returns audit-only and e-invoice generation local review-only.$$,
                            $$reviewer_name
vat_rate_confirmed
profit_tax_rate_confirmed
employee_withholding_rate_confirmed
src_reference_urls
approved_mapping_rows
src_schema_version
provider_contract_status
approval_status$$,
                            'tax_report_cpa_approval_gate,einvoice_local_generator_gate'
                        ),
                        (
                            7, 55, 'hayhashvapah_mcp_connector_contract',
                            'Approve HayHashvapah MCP connector contract',
                            $$Which exact HayHashvapah MCP server, transport, tool contract, Tax Service sandbox, credential custody, certificate custody, SRC schema mapping, signature workflow, and pilot-company approval should Odoo use before any MCP or taxservice.am call is enabled?$$,
                            'keep_hayhashvapah_mcp_disabled_until_contract_security_and_src_approval',
                            $$Exact MCP repo/transport review, dry-run payload validation scope, Tax Service sandbox credential custody, certificate/signature custody, SRC e-invoice schema mapping, and owner/SRC/security approvals.$$,
                            $$Keep the Odoo connector disabled/dry-run only; prepare local payloads only after owner-approved contract details are supplied.$$,
                            $$exact_mcp_repo_url
mcp_transport
mcp_server_ref
mcp_tool_contract_review
dry_run_payload_validation_scope
taxservice_sandbox_credentials
credentials_custody_policy
certificate_custody_policy
src_einvoice_schema_mapping
signature_workflow_policy
pilot_company_scope
live_submission_approval_status
approval_status$$,
                            'einvoice_hayhashvapah_mcp_contract_gate,hayhashvapah_mcp_connector_catalog_gate,hayhashvapah_mcp_answer_packet_gate,hayhashvapah_mcp_answer_validation_gate,tax_einvoice_review_package_gate'
                        ),
                        (
                            6, 60, 'answer_body_storage',
                            'Decide answer-body storage policy',
                            $$Should filled owner/operator answer bodies remain outside Odoo permanently, or should we later add a private encrypted attachment/storage path?$$,
                            'metadata_only_until_private_encrypted_storage_is_approved',
                            $$Owner decision on whether Odoo may store filled answer bodies. Current previews store only hashes, counters, statuses, and key names.$$,
                            $$Keep no-body previews as the only supported path until storage policy is approved.$$,
                            $$storage_policy
allowed_storage_location
encryption_required
retention_policy
operator_access_policy
approval_status$$,
                            'operator_answer_bundle_operator_evidence_gate'
                        )
                    ) AS row(
                        id,
                        sequence,
                        decision_key,
                        name,
                        question,
                        recommended_default,
                        required_evidence,
                        safe_next_action,
                        answer_key_text,
                        blocking_gate_text
                    )
                ),
                recommended_evidence AS (
                    SELECT DISTINCT ON (decision_key)
                        *
                    FROM l10n_am_oc_recommended_answer_evidence
                    WHERE active
                    ORDER BY decision_key, sequence, id
                ),
                scored AS (
                    SELECT
                        decisions.*,
                        recommended.id AS recommended_answer_evidence_id,
                        coalesce(recommended.validation_status, '')::varchar AS recommended_answer_status,
                        coalesce(recommended.source_kind, '')::varchar AS recommended_answer_source_kind,
                        coalesce(recommended.answer_key_count, 0)::integer AS recommended_answer_key_count,
                        coalesce(recommended.answered_key_count, 0)::integer AS recommended_answered_key_count,
                        coalesce(recommended.packet_path, '')::varchar AS recommended_answer_packet_path,
                        coalesce(recommended.validation_path, '')::varchar AS recommended_answer_validation_path,
                        recommended.next_action AS recommended_answer_next_action,
                        coalesce(recommended.production_ready, false) AS recommended_answer_production_ready,
                        (
                            recommended.id IS NOT NULL
                            AND recommended.validation_status = 'ready_for_review'
                            AND recommended.source_kind = 'operator_supplied'
                            AND recommended.review_ready
                            AND recommended.answered_key_count = recommended.answer_key_count
                            AND NOT coalesce(recommended.production_ready, false)
                            AND NOT coalesce(recommended.stores_answer_body, false)
                            AND NOT coalesce(recommended.creates_odoo_record, false)
                            AND NOT coalesce(recommended.clears_owner_gate, false)
                            AND NOT coalesce(recommended.accounting_mutation_allowed, false)
                            AND NOT coalesce(recommended.external_service_call_allowed, false)
                            AND NOT coalesce(recommended.production_action_allowed, false)
                        ) AS recommended_answer_ready,
                        coalesce(array_length(regexp_split_to_array(trim(answer_key_text), E'\s*\n\s*'), 1), 0)::int AS answer_key_count,
                        coalesce(array_length(string_to_array(blocking_gate_text, ','), 1), 0)::int AS blocked_gate_count,
                        (
                            SELECT count(*)::int
                            FROM l10n_am_oc_item item
                            WHERE item.blocking_gate = ANY(string_to_array(decisions.blocking_gate_text, ','))
                              AND item.target_module LIKE 'l10n_am%%'
                        ) AS related_item_count,
                        (
                            SELECT count(*)::int
                            FROM l10n_am_oc_item item
                            WHERE item.blocking_gate = ANY(string_to_array(decisions.blocking_gate_text, ','))
                              AND item.target_module LIKE 'l10n_am%%'
                              AND item.state != 'done'
                        ) AS open_related_item_count,
                        (
                            SELECT count(*)::int
                            FROM l10n_am_oc_answer_bundle_intake intake
                            WHERE decisions.decision_key = 'answer_body_storage'
                              AND intake.validation_status = 'ready_for_review'
                              AND intake.source_kind = 'operator_supplied'
                        ) AS related_preview_count,
                        CASE decisions.decision_key
                            WHEN 'first_external_source' THEN coalesce((
                                WITH request AS (
                                    SELECT
                                        count(*)::integer AS total,
                                        count(*) filter (where request_status = 'collect_answers')::integer AS collect_answers,
                                        count(*) filter (where request_status = 'complete_answers')::integer AS complete_answers,
                                        count(*) filter (where request_status = 'owner_review')::integer AS owner_review,
                                        count(*) filter (where request_status = 'import_ready')::integer AS import_ready,
                                        count(*) filter (where onboarding_package_id IS NOT NULL)::integer AS package_backed,
                                        count(*) filter (where has_answer_template)::integer AS template_backed,
                                        count(*) filter (where safe_to_import)::integer AS safe_to_import,
                                        count(*) filter (where creates_source_profile OR imports_source_rows OR creates_mappings OR confirms_batches OR publishes_reports OR posts_journals OR owner_approval)::integer AS unsafe_rows,
                                        coalesce(min(required_question_count), 0)::integer AS min_required_questions,
                                        coalesce(min(blocking_question_count), 0)::integer AS min_blocking_questions,
                                        coalesce(min(trial_balance_template_header_count), 0)::integer AS min_trial_balance_headers,
                                        coalesce(min(general_ledger_template_header_count), 0)::integer AS min_general_ledger_headers
                                    FROM l10n_am_external_first_source_request_line
                                ),
                                daily AS (
                                    SELECT
                                        count(*)::integer AS total,
                                        count(*) filter (where action_status = 'collect_first_source_answers')::integer AS collect_first_source_answers,
                                        count(*) filter (where answer_needed)::integer AS answer_needed,
                                        count(*) filter (where owner_review_needed)::integer AS owner_review_needed,
                                        count(*) filter (where import_needed)::integer AS import_needed,
                                        count(*) filter (where safe_to_import)::integer AS safe_to_import,
                                        count(*) filter (where allow_odoo_journal_posting)::integer AS journal_posting_enabled,
                                        coalesce(sum(source_intake_count), 0)::integer AS source_intake_count,
                                        coalesce(sum(ready_source_intake_count), 0)::integer AS ready_source_intake_count,
                                        coalesce(sum(profile_created_source_intake_count), 0)::integer AS profile_created_source_intake_count,
                                        coalesce(sum(missing_answer_source_intake_count), 0)::integer AS missing_answer_source_intake_count
                                    FROM l10n_am_external_daily_import_checklist_line
                                    WHERE source_of_record_role = 'primary_external'
                                )
                                SELECT concat(
                                    'First source requests: ', request.total::text,
                                    '; collect answers: ', request.collect_answers::text,
                                    '; complete answers: ', request.complete_answers::text,
                                    '; owner review: ', request.owner_review::text,
                                    '; import ready: ', request.import_ready::text,
                                    '; package backed: ', request.package_backed::text,
                                    '; template backed: ', request.template_backed::text,
                                    '; required/blocking answers min: ', request.min_required_questions::text, '/', request.min_blocking_questions::text,
                                    '; TB/GL starter headers min: ', request.min_trial_balance_headers::text, '/', request.min_general_ledger_headers::text,
                                    '; source intakes: ', daily.source_intake_count::text,
                                    '; ready/profile created/missing: ', daily.ready_source_intake_count::text, '/', daily.profile_created_source_intake_count::text, '/', daily.missing_answer_source_intake_count::text,
                                    '; daily rows: ', daily.total::text,
                                    '; daily collect answers: ', daily.collect_first_source_answers::text,
                                    '; answer needed: ', daily.answer_needed::text,
                                    '; owner review needed: ', daily.owner_review_needed::text,
                                    '; import needed: ', daily.import_needed::text,
                                    '; safe to import: ', daily.safe_to_import::text,
                                    '; unsafe rows: ', request.unsafe_rows::text,
                                    '; journal posting enabled: ', daily.journal_posting_enabled::text,
                                    '; next: collect_first_source_answers'
                                )
                                FROM request, daily
                            ), 'No external first-source request rows found; run the l10n_am_external_finance first-source gates.')
                            WHEN 'chart_approval' THEN coalesce((
                                SELECT concat(
                                    'Development replacement proven: ', checklist.development_replacement_proven::text,
                                    '; production ready: ', checklist.production_replacement_ready::text,
                                    '; proof: ', checklist.proof_state,
                                    '; packet: ', checklist.packet_state,
                                    '; accounts/taxes: ', checklist.account_count::text, '/', checklist.tax_count::text,
                                    '; template accounts/taxes: ', checklist.account_template_rows::text, '/', checklist.tax_template_rows::text,
                                    '; missing required: ', checklist.missing_required_code_count::text,
                                    '; POS receivable: ', coalesce(checklist.pos_receivable_code, 'none'),
                                    '; rollback: ', checklist.rollback_confirmed::text,
                                    '; accounting deltas: ', checklist.account_account_count_delta::text, '/', checklist.account_tax_count_delta::text,
                                    '; journal posting: ', checklist.journal_posting_attempted::text,
                                    '; next: ', checklist.next_action,
                                    '; message: ', checklist.action_message
                                )
                                FROM l10n_am_chart_replacement_checklist_line checklist
                                WHERE checklist.chart_template_code = 'am'
                                LIMIT 1
                            ), 'No chart replacement checklist row found; run the l10n_am chart replacement proof.')
                            WHEN 'rag_source_policy' THEN coalesce((
                                WITH packet AS (
                                    SELECT
                                        count(*)::integer AS total,
                                        count(distinct source_id)::integer AS distinct_sources,
                                        count(*) filter (where state = 'blocked')::integer AS blocked,
                                        count(*) filter (where state = 'ready_for_source_update')::integer AS ready_for_source_update,
                                        count(*) filter (where state = 'applied_to_source')::integer AS applied_to_source,
                                        count(*) filter (where owner_approval_status = 'approved')::integer AS owner_approved,
                                        count(*) filter (where legal_review_status = 'approved')::integer AS legal_approved,
                                        count(*) filter (where robots_review_status in ('allowed', 'not_required'))::integer AS robots_allowed,
                                        count(*) filter (where storage_policy <> 'metadata_only')::integer AS storage_enabled,
                                        count(*) filter (where crawl_policy <> 'disabled')::integer AS crawl_policy_enabled,
                                        count(*) filter (where index_policy = 'approved')::integer AS index_policy_enabled,
                                        count(*) filter (where source_write_applied)::integer AS source_write_applied,
                                        count(*) filter (
                                            where crawl_attempted
                                               or index_attempted
                                               or model_calls_attempted
                                               or credentials_stored
                                               or accounting_record_mutation_allowed
                                               or journal_posting_allowed
                                               or filing_submission_allowed
                                        )::integer AS unsafe_packets
                                    FROM l10n_am_ai_source_approval_packet
                                ),
                                checklist AS (
                                    SELECT
                                        count(*)::integer AS total,
                                        count(distinct source_id)::integer AS distinct_sources,
                                        count(*) filter (where packet_id IS NOT NULL)::integer AS packet_rows,
                                        count(*) filter (where packet_state = 'missing_packet')::integer AS missing_packets,
                                        count(*) filter (where safe_to_ingest)::integer AS safe_to_ingest,
                                        count(*) filter (where NOT safe_to_ingest)::integer AS blocked,
                                        count(*) filter (where next_action = 'owner_approval')::integer AS owner_approval_next,
                                        count(*) filter (where next_action = 'legal_review')::integer AS legal_review_next,
                                        count(*) filter (where next_action = 'robots_review')::integer AS robots_review_next,
                                        count(*) filter (where next_action = 'storage_policy')::integer AS storage_policy_next,
                                        count(*) filter (where next_action = 'crawl_policy')::integer AS crawl_policy_next,
                                        count(*) filter (where next_action = 'index_policy')::integer AS index_policy_next,
                                        count(*) filter (where next_action = 'apply_packet')::integer AS apply_packet_next,
                                        count(*) filter (where source_write_applied)::integer AS source_write_applied,
                                        count(*) filter (where crawl_allowed)::integer AS crawl_allowed,
                                        count(*) filter (where index_allowed)::integer AS index_allowed,
                                        count(*) filter (
                                            where crawl_attempted
                                               or index_attempted
                                               or model_calls_attempted
                                               or credentials_stored
                                               or accounting_record_mutation_allowed
                                               or journal_posting_allowed
                                               or filing_submission_allowed
                                        )::integer AS unsafe_rows,
                                        coalesce(sum(blocker_count), 0)::integer AS blocker_count
                                    FROM l10n_am_ai_rag_ingestion_checklist_line
                                )
                                SELECT concat(
                                    'RAG source packets: ', packet.total::text,
                                    '; sources: ', packet.distinct_sources::text,
                                    '; blocked: ', packet.blocked::text,
                                    '; ready/applied: ', packet.ready_for_source_update::text, '/', packet.applied_to_source::text,
                                    '; owner/legal approved: ', packet.owner_approved::text, '/', packet.legal_approved::text,
                                    '; robots allowed: ', packet.robots_allowed::text,
                                    '; storage/crawl/index policies enabled: ', packet.storage_enabled::text, '/', packet.crawl_policy_enabled::text, '/', packet.index_policy_enabled::text,
                                    '; checklist rows: ', checklist.total::text,
                                    '; packet rows/missing: ', checklist.packet_rows::text, '/', checklist.missing_packets::text,
                                    '; safe to ingest: ', checklist.safe_to_ingest::text,
                                    '; blocked rows: ', checklist.blocked::text,
                                    '; owner/legal/robots next: ', checklist.owner_approval_next::text, '/', checklist.legal_review_next::text, '/', checklist.robots_review_next::text,
                                    '; storage/crawl/index next: ', checklist.storage_policy_next::text, '/', checklist.crawl_policy_next::text, '/', checklist.index_policy_next::text,
                                    '; apply packet next: ', checklist.apply_packet_next::text,
                                    '; source writes applied: ', checklist.source_write_applied::text,
                                    '; crawl/index allowed: ', checklist.crawl_allowed::text, '/', checklist.index_allowed::text,
                                    '; unsafe packets/rows: ', packet.unsafe_packets::text, '/', checklist.unsafe_rows::text,
                                    '; blocker count: ', checklist.blocker_count::text,
                                    '; next: owner_legal_source_policy_approval'
                                )
                                FROM packet, checklist
                            ), 'No RAG source approval/checklist rows found; run the l10n_am_ai RAG source gates.')
                            WHEN 'tax_einvoice_scope' THEN coalesce((
                                WITH mappings AS (
                                    SELECT
                                        count(*)::integer AS total,
                                        count(*) filter (where active)::integer AS active,
                                        count(*) filter (where report_kind = 'vat')::integer AS vat,
                                        count(*) filter (where report_kind = 'profit_tax')::integer AS profit_tax,
                                        count(*) filter (where report_kind = 'employee_income_tax')::integer AS employee_income_tax,
                                        count(*) filter (where required_for_certification)::integer AS required_for_certification,
                                        count(*) filter (where review_status = 'approved')::integer AS approved,
                                        count(*) filter (where review_status = 'needs_cpa_review')::integer AS needs_cpa_review,
                                        count(*) filter (where implementation_state = 'metadata_only')::integer AS metadata_only,
                                        count(*) filter (where implementation_state = 'account_report_implemented')::integer AS account_report_implemented,
                                        count(*) filter (where blocks_production)::integer AS blocks_production
                                    FROM l10n_am_tax_report_mapping
                                ),
                                tax_returns AS (
                                    SELECT
                                        (select count(*)::integer from l10n_am_tax_return) AS total,
                                        (select count(*)::integer from l10n_am_tax_return where state = 'reviewed') AS reviewed,
                                        (select count(*)::integer from l10n_am_tax_return where not src_submission_blocked) AS unblocked,
                                        (select count(*)::integer from l10n_am_tax_return where filing_submission_attempted) AS filing_attempted,
                                        (
                                            select count(*)::integer
                                            from ir_model_fields_selection selection
                                            join ir_model_fields field on field.id = selection.field_id
                                            where field.model = 'l10n_am.tax.return'
                                              and field.name = 'state'
                                              and selection.value = 'filed'
                                        ) AS filed_state_options,
                                        (
                                            select count(*)::integer
                                            from ir_act_report_xml
                                            where model = 'l10n_am.tax.return'
                                        ) AS report_actions,
                                        (
                                            select count(*)::integer
                                            from ir_ui_view
                                            where key in (
                                                'l10n_am_tax.report_tax_return_vat',
                                                'l10n_am_tax.report_tax_return_profit',
                                                'l10n_am_tax.report_tax_return_employee'
                                            )
                                        ) AS report_templates,
                                        (
                                            select count(*)::integer
                                            from ir_act_window
                                            where res_model in (
                                                'l10n_am_tax.vat.return.wizard',
                                                'l10n_am_tax.profit.wizard',
                                                'l10n_am_tax.employee.wizard'
                                            )
                                        ) AS wizard_actions
                                ),
                                einvoice AS (
                                    SELECT
                                        (select count(*)::integer from l10n_am_einvoice_document) AS documents,
                                        (select count(*)::integer from l10n_am_einvoice_document where state in ('ready_for_upload', 'archived')) AS operator_upload_rows,
                                        (select count(*)::integer from l10n_am_einvoice_document where not src_submission_blocked) AS unblocked,
                                        (select count(*)::integer from l10n_am_einvoice_document where src_submission_attempted) AS src_attempted,
                                        (select count(*)::integer from l10n_am_einvoice_document where pki_signing_attempted) AS pki_attempted,
                                        (select count(*)::integer from l10n_am_einvoice_document where provider_upload_attempted) AS provider_upload_attempted,
                                        (select count(*)::integer from ir_model where model = 'l10n_am.einvoice.document') AS document_models,
                                        (select count(*)::integer from ir_model where model = 'l10n_am.einvoice.document.line') AS document_line_models,
                                        (select count(*)::integer from ir_model where model = 'l10n_am.einvoice.ubl') AS ubl_models,
                                        (
                                            select count(*)::integer
                                            from ir_model_fields
                                            where model = 'l10n_am.einvoice.document'
                                              and name in (
                                                  'schema_validation_status',
                                                  'official_submission_status',
                                                  'src_submission_blocked',
                                                  'src_submission_attempted',
                                                  'pki_signing_attempted',
                                                  'provider_upload_attempted'
                                              )
                                        ) AS safety_fields,
                                        (select count(*)::integer from ir_act_window where res_model = 'l10n_am.einvoice.generate.wizard') AS wizard_actions
                                )
                                SELECT concat(
                                    'Tax mappings: ', mappings.total::text,
                                    '; active: ', mappings.active::text,
                                    '; required/approved/needs review: ', mappings.required_for_certification::text, '/', mappings.approved::text, '/', mappings.needs_cpa_review::text,
                                    '; VAT/profit/withholding: ', mappings.vat::text, '/', mappings.profit_tax::text, '/', mappings.employee_income_tax::text,
                                    '; metadata/account reports/blocks production: ', mappings.metadata_only::text, '/', mappings.account_report_implemented::text, '/', mappings.blocks_production::text,
                                    '; tax returns: ', tax_returns.total::text,
                                    '; reviewed/unblocked/filing attempted: ', tax_returns.reviewed::text, '/', tax_returns.unblocked::text, '/', tax_returns.filing_attempted::text,
                                    '; filed state options: ', tax_returns.filed_state_options::text,
                                    '; return report actions/templates/wizards: ', tax_returns.report_actions::text, '/', tax_returns.report_templates::text, '/', tax_returns.wizard_actions::text,
                                    '; e-invoice documents: ', einvoice.documents::text,
                                    '; operator uploads: ', einvoice.operator_upload_rows::text,
                                    '; unblocked/SRC/PKI/provider attempts: ', einvoice.unblocked::text, '/', einvoice.src_attempted::text, '/', einvoice.pki_attempted::text, '/', einvoice.provider_upload_attempted::text,
                                    '; e-invoice models/wizard/safety fields: ', einvoice.document_models::text, '/', einvoice.document_line_models::text, '/', einvoice.ubl_models::text, '/', einvoice.wizard_actions::text, '/', einvoice.safety_fields::text,
                                    '; next: cpa_src_review'
                                )
                                FROM mappings, tax_returns, einvoice
                            ), 'No tax/e-invoice evidence rows found; run the l10n_am_tax and l10n_am_einvoice gates.')
                            WHEN 'hayhashvapah_mcp_connector_contract' THEN coalesce((
                                WITH profile AS (
                                    SELECT
                                        (select count(*)::integer from ir_model where model = 'l10n_am.einvoice.mcp.profile') AS profile_models,
                                        (select count(*)::integer from ir_model where model = 'l10n_am.einvoice.mcp.request') AS request_models,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_profile) AS profiles,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_profile where active) AS active_profiles,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_profile where mode in ('disabled', 'dry_run')) AS disabled_or_dry_run_profiles,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_profile where mode not in ('disabled', 'dry_run')) AS unsafe_profiles,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_profile where coalesce(fiscal_engine_source_repo_url, '') = 'https://github.com/SamStep74/A1-Localization-AM') AS fiscal_source_repo_rows,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_profile where coalesce(exact_mcp_repo_url, '') <> '') AS exact_repo_rows,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_profile where credentials_policy != 'not_stored' or certificate_policy != 'not_stored') AS unsafe_custody_rows
                                ),
                                tool_contract AS (
                                    SELECT
                                        (select count(*)::integer from ir_model where model = 'l10n_am.einvoice.mcp.tool.contract') AS models,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_tool_contract) AS total,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_tool_contract where active) AS active,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_tool_contract where not enabled_by_default) AS disabled,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_tool_contract where phase = 'production_only') AS production_only,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_tool_contract where connects_to_taxservice) AS taxservice_domain,
                                        (
                                            select count(*)::integer
                                            from l10n_am_einvoice_mcp_tool_contract
                                            where coalesce(input_schema_json, '') <> ''
                                              and coalesce(output_schema_json, '') <> ''
                                              and coalesce(schema_checksum, '') <> ''
                                        ) AS schema_backed,
                                        (
                                            select count(*)::integer
                                            from l10n_am_einvoice_mcp_tool_contract
                                            where enabled_by_default
                                               or network_call_allowed
                                               or starts_mcp_server
                                               or stores_credentials
                                               or stores_private_keys
                                               or signs_einvoices
                                               or submits_einvoices
                                               or posts_journals
                                        ) AS unsafe_rows
                                ),
                                request AS (
                                    SELECT
                                        (select count(*)::integer from l10n_am_einvoice_mcp_request) AS requests,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_request where state = 'prepared') AS prepared_requests,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_request where not mcp_call_blocked) AS unblocked_mcp_requests,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_request where mcp_call_attempted) AS mcp_attempted,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_request where not taxservice_submission_blocked) AS unblocked_taxservice_requests,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_request where taxservice_submission_attempted) AS taxservice_attempted,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_request where credentials_stored or private_key_stored) AS secret_storage_rows,
                                        (
                                            select count(*)::integer
                                            from ir_model_fields
                                            where model = 'l10n_am.einvoice.mcp.request'
                                              and name in (
                                                  'mcp_call_blocked',
                                                  'mcp_call_attempted',
                                                  'taxservice_submission_blocked',
                                                  'taxservice_submission_attempted',
                                                  'credentials_stored',
                                                  'private_key_stored'
                                              )
                                        ) AS safety_fields,
                                        (select count(*)::integer from ir_act_window where res_model in ('l10n_am.einvoice.mcp.profile', 'l10n_am.einvoice.mcp.request')) AS actions,
                                        (select count(*)::integer from ir_ui_view where model in ('l10n_am.einvoice.mcp.profile', 'l10n_am.einvoice.mcp.request')) AS views
                                ),
                                preview AS (
                                    SELECT
                                        (select count(*)::integer from ir_model where model = 'l10n_am.einvoice.mcp.answer.preview') AS models,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_answer_preview) AS total,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_answer_preview where validation_status = 'ready_for_contract_review') AS contract_ready,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_answer_preview where validation_status = 'ready_for_dry_run_review') AS dry_run_ready,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_answer_preview where validation_status = 'ready_for_sandbox_review') AS sandbox_ready,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_answer_preview where validation_status = 'ready_for_live_review') AS live_ready,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_answer_preview where validation_status in ('invalid_json', 'invalid_values', 'unsafe_payload')) AS rejected,
                                        (select count(*)::integer from l10n_am_einvoice_mcp_answer_preview where answer_body_stored or payload_stored) AS stored_body_or_payload,
                                        (
                                            select count(*)::integer
                                            from l10n_am_einvoice_mcp_answer_preview
                                            where enables_mcp_calls
                                               or starts_mcp_server
                                               or connects_to_mcp
                                               or connects_to_taxservice
                                               or reads_credentials
                                               or stores_credentials
                                               or stores_certificates
                                               or stores_private_keys
                                               or signs_einvoices
                                               or submits_einvoices
                                               or polls_taxservice_status
                                               or cancels_einvoices
                                               or mutates_accounting_records
                                               or posts_journals
                                               or files_tax_returns
                                               or runs_model_calls
                                        ) AS unsafe_payloads,
                                        (select count(*)::integer from ir_act_window where res_model in ('l10n_am.einvoice.mcp.answer.preview', 'l10n_am.einvoice.mcp.answer.preview.wizard')) AS actions,
                                        (select count(*)::integer from ir_ui_view where model in ('l10n_am.einvoice.mcp.answer.preview', 'l10n_am.einvoice.mcp.answer.preview.wizard')) AS views
                                )
                                SELECT concat(
                                    'HayHashvapah MCP profiles: ', profile.profiles::text,
                                    '; active: ', profile.active_profiles::text,
                                    '; disabled/dry-run profiles: ', profile.disabled_or_dry_run_profiles::text,
                                    '; unsafe profiles: ', profile.unsafe_profiles::text,
                                    '; fiscal source repo rows: ', profile.fiscal_source_repo_rows::text,
                                    '; exact repo rows: ', profile.exact_repo_rows::text,
                                    '; unsafe custody rows: ', profile.unsafe_custody_rows::text,
                                    '; MCP models: ', profile.profile_models::text, '/', profile.request_models::text,
                                    '; tool contract models: ', tool_contract.models::text,
                                    '; tool contracts: ', tool_contract.total::text,
                                    '; disabled/schema-backed/unsafe: ', tool_contract.disabled::text, '/', tool_contract.schema_backed::text, '/', tool_contract.unsafe_rows::text,
                                    '; production/taxservice-domain contracts: ', tool_contract.production_only::text, '/', tool_contract.taxservice_domain::text,
                                    '; requests: ', request.requests::text,
                                    '; prepared requests: ', request.prepared_requests::text,
                                    '; unblocked requests: ', request.unblocked_mcp_requests::text,
                                    '; MCP attempts: ', request.mcp_attempted::text,
                                    '; unblocked Tax Service requests: ', request.unblocked_taxservice_requests::text,
                                    '; Tax Service attempts: ', request.taxservice_attempted::text,
                                    '; secret storage rows: ', request.secret_storage_rows::text,
                                    '; request safety fields: ', request.safety_fields::text,
                                    '; views/actions: ', request.views::text, '/', request.actions::text,
                                    '; answer preview models: ', preview.models::text,
                                    '; answer previews: ', preview.total::text,
                                    '; preview contract/dry-run/sandbox/live ready: ', preview.contract_ready::text, '/', preview.dry_run_ready::text, '/', preview.sandbox_ready::text, '/', preview.live_ready::text,
                                    '; preview rejected/unsafe/stored-body: ', preview.rejected::text, '/', preview.unsafe_payloads::text, '/', preview.stored_body_or_payload::text,
                                    '; preview views/actions: ', preview.views::text, '/', preview.actions::text,
                                    '; next: fill_hayhashvapah_mcp_answer_packet'
                                )
                                FROM profile, tool_contract, request, preview
                            ), 'No HayHashvapah MCP connector evidence found; install/update l10n_am_einvoice and keep external calls blocked.')
                            ELSE decisions.required_evidence
                        END AS evidence_summary,
                        CASE decisions.decision_key
                            WHEN 'first_external_source' THEN (
                                EXISTS (
                                    SELECT 1
                                    FROM l10n_am_external_source_intake
                                    WHERE readiness_status = 'profile_created'
                                )
                                AND EXISTS (
                                    SELECT 1
                                    FROM l10n_am_external_reporting_readiness_line
                                    WHERE reporting_ready
                                )
                            )
                            WHEN 'chart_approval' THEN EXISTS (
                                SELECT 1
                                FROM l10n_am_chart_source
                                WHERE source_kind = 'accountant_approved'
                                  AND state = 'validated'
                            )
                            WHEN 'enterprise_ai_path' THEN EXISTS (
                                SELECT 1
                                FROM l10n_am_ai_provider_policy
                                WHERE state = 'ready_for_activation'
                            )
                            WHEN 'rag_source_policy' THEN (
                                (
                                    SELECT count(*)::int
                                    FROM l10n_am_ai_source_approval_packet
                                    WHERE owner_approval_status = 'approved'
                                      AND legal_review_status = 'approved'
                                      AND robots_review_status IN ('allowed', 'not_required')
                                      AND index_policy = 'approved'
                                ) >= 4
                            )
                            WHEN 'tax_einvoice_scope' THEN (
                                EXISTS (
                                    SELECT 1
                                    FROM l10n_am_tax_report_mapping
                                    WHERE required_for_certification
                                )
                                AND NOT EXISTS (
                                    SELECT 1
                                    FROM l10n_am_tax_report_mapping
                                    WHERE required_for_certification
                                      AND review_status != 'approved'
                                )
                                AND EXISTS (
                                    SELECT 1
                                    FROM l10n_am_oc_item
                                    WHERE blocking_gate = 'einvoice_local_generator_gate'
                                      AND state = 'done'
                                )
                            )
                            WHEN 'hayhashvapah_mcp_connector_contract' THEN false
                            WHEN 'answer_body_storage' THEN EXISTS (
                                SELECT 1
                                FROM l10n_am_oc_answer_bundle_intake
                                WHERE validation_status = 'ready_for_review'
                                  AND source_kind = 'operator_supplied'
                            )
                            ELSE false
                        END AS production_evidence_ready
                    FROM decisions
                    LEFT JOIN recommended_evidence recommended
                        ON recommended.decision_key = decisions.decision_key
                )
                SELECT
                    id,
                    sequence,
                    decision_key::varchar,
                    name::varchar,
                    question,
                    CASE
                        WHEN production_evidence_ready OR recommended_answer_ready THEN 'ready_for_review'
                        ELSE 'blocked'
                    END::varchar AS status,
                    recommended_default::varchar,
                    required_evidence,
                    safe_next_action,
                    evidence_summary,
                    answer_key_text,
                    answer_key_count,
                    blocking_gate_text::varchar,
                    blocked_gate_count,
                    related_item_count,
                    open_related_item_count,
                    related_preview_count,
                    production_evidence_ready OR recommended_answer_ready AS evidence_ready,
                    production_evidence_ready,
                    recommended_answer_evidence_id,
                    recommended_answer_ready,
                    recommended_answer_status,
                    recommended_answer_source_kind,
                    recommended_answer_key_count,
                    recommended_answered_key_count,
                    recommended_answer_packet_path,
                    recommended_answer_validation_path,
                    recommended_answer_next_action,
                    recommended_answer_production_ready,
                    false AS stores_answer_body,
                    false AS creates_odoo_record,
                    false AS clears_owner_gate,
                    false AS accounting_mutation_allowed,
                    false AS external_service_call_allowed,
                    false AS production_action_allowed,
                    now()::timestamp AS snapshot_at
                FROM scored
            )
        """)

    def action_open_related_items(self):
        self.ensure_one()
        if self.decision_key == "answer_body_storage":
            return {
                "type": "ir.actions.act_window",
                "name": _("Bundle Intake Previews"),
                "res_model": "l10n_am_oc.answer.bundle.intake",
                "view_mode": "list,form",
                "domain": [("source_kind", "=", "operator_supplied")],
                "target": "current",
            }
        gates = [
            gate.strip()
            for gate in (self.blocking_gate_text or "").split(",")
            if gate.strip()
        ]
        return {
            "type": "ir.actions.act_window",
            "name": _("Related Owner Items"),
            "res_model": "l10n_am_oc.item",
            "view_mode": "list,form",
            "domain": [
                ("target_module", "like", "l10n_am%"),
                ("blocking_gate", "in", gates),
            ],
            "target": "current",
        }


class ArmeniaOperatorAnswerBundleWizard(models.TransientModel):
    _name = "l10n_am_oc.answer.bundle.wizard"
    _description = "Armenia Current Answer Bundle Wizard"

    include_done = fields.Boolean(
        help="Include checklist items already marked done.",
    )
    high_priority_only = fields.Boolean(
        help="Limit the bundle to high-priority answer requests.",
    )

    def action_create_bundle(self):
        self.ensure_one()
        bundle = self.env["l10n_am_oc.answer.bundle"].create_current_answer_bundle(
            include_done=self.include_done,
            high_priority_only=self.high_priority_only,
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Current Answer Bundle"),
            "res_model": "l10n_am_oc.answer.bundle",
            "res_id": bundle.id,
            "view_mode": "form",
            "target": "current",
        }


class ArmeniaOperatorAnswerBundleIntakeWizard(models.TransientModel):
    _name = "l10n_am_oc.answer.bundle.intake.wizard"
    _description = "Armenia Current Answer Bundle Intake Preview Wizard"

    bundle_id = fields.Many2one("l10n_am_oc.answer.bundle", required=True)
    source_kind = fields.Selection(
        _BUNDLE_PREVIEW_SOURCE_KIND,
        default="operator_supplied",
        required=True,
        help="Use synthetic proof only for parser/test evidence; it does not count as operator-supplied readiness.",
    )
    bundle_payload = fields.Text(required=True)

    def action_create_preview(self):
        self.ensure_one()
        preview = self.env["l10n_am_oc.answer.bundle.intake"].create(
            self._prepare_preview_values()
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Answer Bundle Intake Preview"),
            "res_model": "l10n_am_oc.answer.bundle.intake",
            "res_id": preview.id,
            "view_mode": "form",
            "target": "current",
        }

    def _prepare_preview_values(self):
        self.ensure_one()
        payload_text = self.bundle_payload or ""
        bundle_lines = self.bundle_id.line_ids
        expected_names = bundle_lines.mapped("name")
        expected_key_total = sum(bundle_lines.mapped("answer_key_count"))
        payload_hash = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()
        base_values = {
            "name": _("%s intake preview") % self.bundle_id.name,
            "bundle_id": self.bundle_id.id,
            "source_kind": self.source_kind or "operator_supplied",
            "payload_hash": payload_hash,
            "expected_item_count": len(bundle_lines),
            "matched_item_count": 0,
            "missing_item_count": len(bundle_lines),
            "answer_key_count_total": expected_key_total,
            "answered_key_count_total": 0,
            "missing_key_count_total": expected_key_total,
            "unknown_key_count_total": 0,
            "evidence_present_count": 0,
            "owner_notes_present_count": 0,
            "missing_items": "\n".join(expected_names),
            "missing_keys": "",
            "unknown_keys": "",
            "payload_stored": False,
            "answer_body_stored": False,
            "accounting_mutation_attempted": False,
            "external_service_call_attempted": False,
            "production_action_attempted": False,
        }
        try:
            payload = json.loads(payload_text)
        except (TypeError, ValueError):
            return {
                **base_values,
                "validation_status": "invalid_json",
                "missing_keys": "valid_json",
            }

        payload_items = payload.get("items") if isinstance(payload, dict) else None
        if not isinstance(payload_items, list):
            return {
                **base_values,
                "validation_status": "invalid_json",
                "missing_keys": "items",
            }

        item_payloads = {}
        for payload_item in payload_items:
            if not isinstance(payload_item, dict):
                continue
            payload_name = payload_item.get("name") or ""
            template = payload_item.get("answer_template")
            if isinstance(template, dict) and template.get("checklist_item"):
                payload_name = template.get("checklist_item")
            if payload_name:
                item_payloads[payload_name] = payload_item

        matched_count = 0
        answered_count = 0
        unknown_count = 0
        evidence_count = 0
        owner_notes_count = 0
        missing_items = []
        missing_key_lines = []
        unknown_key_lines = []
        for line in bundle_lines:
            payload_item = item_payloads.get(line.name)
            if not payload_item:
                missing_items.append(line.name)
                missing_key_lines.extend(
                    f"{line.name}: {key}" for key in self._line_answer_keys(line)
                )
                continue
            matched_count += 1
            answers = self._payload_answers(payload_item)
            expected_keys = self._line_answer_keys(line)
            expected_key_set = set(expected_keys)
            answered_keys = [
                key for key in expected_keys if str(answers.get(key) or "").strip()
            ]
            missing_keys = [key for key in expected_keys if key not in answered_keys]
            unknown_keys = sorted(set(answers) - expected_key_set)
            answered_count += len(answered_keys)
            unknown_count += len(unknown_keys)
            missing_key_lines.extend(f"{line.name}: {key}" for key in missing_keys)
            unknown_key_lines.extend(f"{line.name}: {key}" for key in unknown_keys)
            evidence = self._payload_value(payload_item, "evidence")
            owner_notes = self._payload_value(payload_item, "owner_notes")
            if str(evidence or "").strip():
                evidence_count += 1
            if str(owner_notes or "").strip():
                owner_notes_count += 1

        missing_key_count = len(missing_key_lines)
        if missing_items:
            validation_status = "missing_items"
        elif missing_key_count:
            validation_status = "missing_answers"
        elif evidence_count < len(bundle_lines):
            validation_status = "missing_evidence"
        else:
            validation_status = "ready_for_review"
        return {
            **base_values,
            "validation_status": validation_status,
            "matched_item_count": matched_count,
            "missing_item_count": len(missing_items),
            "answered_key_count_total": answered_count,
            "missing_key_count_total": missing_key_count,
            "unknown_key_count_total": unknown_count,
            "evidence_present_count": evidence_count,
            "owner_notes_present_count": owner_notes_count,
            "missing_items": "\n".join(missing_items),
            "missing_keys": "\n".join(missing_key_lines),
            "unknown_keys": "\n".join(unknown_key_lines),
        }

    @staticmethod
    def _line_answer_keys(line):
        return [
            key.strip()
            for key in (line.answer_key_text or "").splitlines()
            if key.strip()
        ]

    @staticmethod
    def _payload_answers(payload_item):
        template = payload_item.get("answer_template")
        if isinstance(template, dict) and isinstance(template.get("answers"), dict):
            return template["answers"]
        answers = payload_item.get("answers")
        return answers if isinstance(answers, dict) else {}

    @staticmethod
    def _payload_value(payload_item, key):
        template = payload_item.get("answer_template")
        if isinstance(template, dict) and key in template:
            return template.get(key)
        return payload_item.get(key)


class ArmeniaOperatorAnswerIntakeWizard(models.TransientModel):
    _name = "l10n_am_oc.answer.intake.wizard"
    _description = "Armenia Operator Answer Intake Preview Wizard"

    item_id = fields.Many2one("l10n_am_oc.item", required=True)
    answer_payload = fields.Text(required=True)

    def action_create_preview(self):
        self.ensure_one()
        preview = self.env["l10n_am_oc.answer.intake"].create(
            self._prepare_preview_values()
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Answer Intake Preview"),
            "res_model": "l10n_am_oc.answer.intake",
            "res_id": preview.id,
            "view_mode": "form",
            "target": "current",
        }

    def _prepare_preview_values(self):
        self.ensure_one()
        payload_text = self.answer_payload or ""
        expected_keys = self.item_id._answer_keys()
        payload_hash = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()
        base_values = {
            "name": _("%s answer preview") % self.item_id.name,
            "item_id": self.item_id.id,
            "payload_hash": payload_hash,
            "answer_key_count": len(expected_keys),
            "answered_key_count": 0,
            "missing_key_count": len(expected_keys),
            "unknown_key_count": 0,
            "missing_keys": "\n".join(expected_keys),
            "unknown_keys": "",
            "evidence_present": False,
            "owner_notes_present": False,
            "payload_stored": False,
            "answer_body_stored": False,
            "accounting_mutation_attempted": False,
            "external_service_call_attempted": False,
            "production_action_attempted": False,
        }
        try:
            payload = json.loads(payload_text)
        except (TypeError, ValueError):
            return {
                **base_values,
                "validation_status": "invalid_json",
                "missing_keys": "\n".join(expected_keys + ["valid_json"]),
                "missing_key_count": len(expected_keys) + 1,
            }

        answers = payload.get("answers") if isinstance(payload, dict) else None
        if not isinstance(answers, dict):
            return {
                **base_values,
                "validation_status": "invalid_json",
                "missing_keys": "\n".join(expected_keys + ["answers"]),
                "missing_key_count": len(expected_keys) + 1,
            }

        answered_keys = [
            key
            for key in expected_keys
            if str(answers.get(key) or "").strip()
        ]
        missing_keys = [key for key in expected_keys if key not in answered_keys]
        unknown_keys = sorted(set(answers) - set(expected_keys))
        evidence_present = bool(str(payload.get("evidence") or "").strip())
        owner_notes_present = bool(str(payload.get("owner_notes") or "").strip())
        if missing_keys:
            validation_status = "missing_answers"
        elif not evidence_present:
            validation_status = "missing_evidence"
        else:
            validation_status = "ready_for_review"
        return {
            **base_values,
            "validation_status": validation_status,
            "answered_key_count": len(answered_keys),
            "missing_key_count": len(missing_keys),
            "unknown_key_count": len(unknown_keys),
            "missing_keys": "\n".join(missing_keys),
            "unknown_keys": "\n".join(unknown_keys),
            "evidence_present": evidence_present,
            "owner_notes_present": owner_notes_present,
        }
