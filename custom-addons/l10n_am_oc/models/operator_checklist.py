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

import base64
import hashlib
import json
from datetime import timedelta
from pathlib import Path

from odoo import _, api, fields, models, tools
from odoo.exceptions import UserError, ValidationError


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

_PRIVATE_REVIEW_RECEIPT_SOURCE_KIND = [
    ("operator_supplied", "Operator supplied"),
    ("public_generated", "Public generated"),
    ("synthetic_proof", "Synthetic proof"),
    ("legacy_unknown", "Legacy unknown"),
]

_PUBLIC_VALIDATION_DOCS_ROOT = Path("/workspace/odoo-armenia-docs")
_PUBLIC_VALIDATION_ARTIFACT_PREFIX = "docs/odoo-armenia-"

_PRIVATE_REVIEW_RECEIPT_VALIDATION_STATUS = [
    ("invalid_json", "Invalid JSON"),
    ("invalid_shape", "Invalid shape"),
    ("schema_mismatch", "Schema mismatch"),
    ("unsafe_or_invalid_receipt_shape", "Unsafe or invalid receipt shape"),
    ("missing_receipt_values", "Missing receipt values"),
    ("receipt_values_present_but_not_ready", "Receipt values present but not ready"),
    ("ready_for_public_sync_review", "Ready for public sync review"),
]

_PRIVATE_REVIEW_RECEIPT_STATUS = [
    ("unknown", "Unknown"),
    ("blank_waiting_for_private_review", "Blank waiting for private review"),
    ("missing_receipt_values", "Missing receipt values"),
    ("receipt_values_present_but_not_ready", "Receipt values present but not ready"),
    ("ready_for_private_review_receipt", "Ready for private receipt review"),
    ("ready_for_public_sync", "Ready for public sync"),
    ("reviewed_ready", "Reviewed ready"),
]

_PRIVATE_REVIEW_VALIDATION_ROUTE_STATUS = [
    ("import_pending", "Import pending"),
    ("imported_needs_review", "Imported needs review"),
    ("imported_metadata_ready", "Imported metadata ready"),
]


def _sql_view_exists(env, table_name):
    env.cr.execute("SELECT to_regclass(%s)", (table_name,))
    return bool(env.cr.fetchone()[0])


def _ensure_sql_view(env, model_name):
    model = env[model_name]
    if _sql_view_exists(env, model._table):
        return
    init = getattr(model, "init", None)
    if init:
        init()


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
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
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
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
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
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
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


class ArmeniaPrivateReviewReceiptIntake(models.Model):
    _name = "l10n_am_oc.private.review.receipt.intake"
    _description = "Armenia Private Review Receipt Intake Preview"
    _order = "received_at desc, id desc"

    name = fields.Char(required=True)
    received_at = fields.Datetime(default=fields.Datetime.now, required=True)
    received_by = fields.Many2one("res.users", default=lambda self: self.env.user, required=True)
    source_kind = fields.Selection(
        _PRIVATE_REVIEW_RECEIPT_SOURCE_KIND,
        default="operator_supplied",
        required=True,
        readonly=True,
        index=True,
        help="Classifies whether this aggregate-only receipt validation came from a real operator import, a generated public validation packet, a synthetic proof, or legacy data.",
    )
    validation_status = fields.Selection(
        _PRIVATE_REVIEW_RECEIPT_VALIDATION_STATUS,
        required=True,
        index=True,
    )
    payload_hash = fields.Char(readonly=True)
    source_template_schema = fields.Char(readonly=True)
    source_contract_schema = fields.Char(readonly=True)
    source_contract_status = fields.Char(readonly=True)
    source_placement_status = fields.Char(readonly=True)
    receipt_count = fields.Integer(readonly=True)
    matched_receipt_count = fields.Integer(readonly=True)
    unknown_receipt_count = fields.Integer(readonly=True)
    blocked_gate_count = fields.Integer(readonly=True)
    expected_public_receipt_field_count = fields.Integer(readonly=True)
    provided_public_receipt_field_count = fields.Integer(readonly=True)
    filled_public_receipt_field_count = fields.Integer(readonly=True)
    missing_public_receipt_field_value_count = fields.Integer(readonly=True)
    unknown_public_receipt_field_count = fields.Integer(readonly=True)
    unsafe_key_count = fields.Integer(readonly=True)
    receipt_ready_count = fields.Integer(readonly=True)
    can_clear_gate_from_validation_count = fields.Integer(readonly=True)
    production_ready = fields.Boolean(readonly=True)
    unknown_receipt_ids = fields.Text(readonly=True)
    unknown_public_receipt_field_keys = fields.Text(readonly=True)
    unsafe_key_paths = fields.Text(readonly=True)
    line_ids = fields.One2many(
        "l10n_am_oc.private.review.receipt.intake.line",
        "intake_id",
        readonly=True,
    )
    payload_stored = fields.Boolean(default=False, readonly=True)
    receipt_value_body_stored = fields.Boolean(default=False, readonly=True)
    stores_private_file_paths = fields.Boolean(default=False, readonly=True)
    stores_private_file_names = fields.Boolean(default=False, readonly=True)
    stores_private_hashes = fields.Boolean(default=False, readonly=True)
    stores_source_headers = fields.Boolean(default=False, readonly=True)
    stores_source_rows = fields.Boolean(default=False, readonly=True)
    stores_amounts_or_totals = fields.Boolean(default=False, readonly=True)
    stores_partner_names = fields.Boolean(default=False, readonly=True)
    stores_taxpayer_identifiers = fields.Boolean(default=False, readonly=True)
    stores_credentials = fields.Boolean(default=False, readonly=True)
    stores_certificates = fields.Boolean(default=False, readonly=True)
    stores_private_keys = fields.Boolean(default=False, readonly=True)
    imports_files = fields.Boolean(default=False, readonly=True)
    clears_owner_gates = fields.Boolean(default=False, readonly=True)
    approves_chart = fields.Boolean(default=False, readonly=True)
    approves_tax_mapping = fields.Boolean(default=False, readonly=True)
    files_tax_returns = fields.Boolean(default=False, readonly=True)
    signs_or_submits_einvoices = fields.Boolean(default=False, readonly=True)
    publishes_reports = fields.Boolean(default=False, readonly=True)
    posts_journals = fields.Boolean(default=False, readonly=True)
    calls_taxservice = fields.Boolean(default=False, readonly=True)
    calls_external_services = fields.Boolean(default=False, readonly=True)
    calls_ai_models = fields.Boolean(default=False, readonly=True)

    def action_open_lines(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Receipt Intake Lines"),
            "res_model": "l10n_am_oc.private.review.receipt.intake.line",
            "view_mode": "list,form",
            "domain": [("intake_id", "=", self.id)],
            "target": "current",
        }


class ArmeniaPrivateReviewReceiptIntakeLine(models.Model):
    _name = "l10n_am_oc.private.review.receipt.intake.line"
    _description = "Armenia Private Review Receipt Intake Line"
    _order = "sequence, id"

    intake_id = fields.Many2one(
        "l10n_am_oc.private.review.receipt.intake",
        required=True,
        ondelete="cascade",
    )
    sequence = fields.Integer(default=10, readonly=True)
    bundle_id = fields.Char(required=True, readonly=True)
    bundle_name = fields.Char(readonly=True)
    public_receipt_schema_id = fields.Char(readonly=True)
    blocked_gate_count = fields.Integer(readonly=True)
    expected_public_receipt_field_count = fields.Integer(readonly=True)
    provided_public_receipt_field_count = fields.Integer(readonly=True)
    filled_public_receipt_field_count = fields.Integer(readonly=True)
    missing_public_receipt_field_value_count = fields.Integer(readonly=True)
    unknown_public_receipt_field_count = fields.Integer(readonly=True)
    missing_public_receipt_field_keys = fields.Text(readonly=True)
    receipt_status = fields.Selection(_PRIVATE_REVIEW_RECEIPT_STATUS, readonly=True)
    receipt_ready = fields.Boolean(readonly=True)
    can_clear_gate_from_validation = fields.Boolean(readonly=True)

    def action_open_intake(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Receipt Intake"),
            "res_model": "l10n_am_oc.private.review.receipt.intake",
            "res_id": self.intake_id.id,
            "view_mode": "form",
            "target": "current",
        }


class ArmeniaPrivateReviewReceiptStatus(models.Model):
    _name = "l10n_am_oc.private.review.receipt.status"
    _description = "Armenia Private Review Receipt Status"
    _auto = False
    _order = "sequence, id"

    sequence = fields.Integer(readonly=True)
    bundle_id = fields.Char(readonly=True)
    bundle_name = fields.Char(readonly=True)
    receipt_status = fields.Selection(_PRIVATE_REVIEW_RECEIPT_STATUS, readonly=True)
    validation_status = fields.Selection(_PRIVATE_REVIEW_RECEIPT_VALIDATION_STATUS, readonly=True)
    latest_intake_id = fields.Many2one(
        "l10n_am_oc.private.review.receipt.intake",
        readonly=True,
    )
    latest_intake_line_id = fields.Many2one(
        "l10n_am_oc.private.review.receipt.intake.line",
        readonly=True,
    )
    latest_intake_source_kind = fields.Selection(
        _PRIVATE_REVIEW_RECEIPT_SOURCE_KIND,
        readonly=True,
    )
    latest_payload_hash = fields.Char(readonly=True)
    latest_received_at = fields.Datetime(readonly=True)
    private_evidence_location_template = fields.Char(readonly=True)
    private_receipt_output_template = fields.Char(readonly=True)
    public_validation_artifact_path = fields.Char(readonly=True)
    public_validation_markdown_path = fields.Char(readonly=True)
    public_validation_command_template = fields.Text(readonly=True)
    validation_route_status = fields.Selection(
        _PRIVATE_REVIEW_VALIDATION_ROUTE_STATUS,
        readonly=True,
    )
    safe_public_output = fields.Text(readonly=True)
    blocked_gate_text = fields.Text(readonly=True)
    blocked_gate_count = fields.Integer(readonly=True)
    allowed_public_receipt_field_count = fields.Integer(readonly=True)
    provided_public_receipt_field_count = fields.Integer(readonly=True)
    filled_public_receipt_field_count = fields.Integer(readonly=True)
    missing_public_receipt_field_value_count = fields.Integer(readonly=True)
    unknown_public_receipt_field_count = fields.Integer(readonly=True)
    unsafe_key_count = fields.Integer(readonly=True)
    receipt_ready = fields.Boolean(readonly=True)
    can_clear_gate_from_receipt = fields.Boolean(readonly=True)
    next_action = fields.Text(readonly=True)
    stores_private_file_paths = fields.Boolean(readonly=True)
    stores_private_file_names = fields.Boolean(readonly=True)
    stores_private_hashes = fields.Boolean(readonly=True)
    stores_source_rows = fields.Boolean(readonly=True)
    stores_amounts_or_totals = fields.Boolean(readonly=True)
    stores_credentials = fields.Boolean(readonly=True)
    stores_certificates = fields.Boolean(readonly=True)
    stores_private_keys = fields.Boolean(readonly=True)
    imports_files = fields.Boolean(readonly=True)
    clears_owner_gates = fields.Boolean(readonly=True)
    approves_chart = fields.Boolean(readonly=True)
    approves_tax_mapping = fields.Boolean(readonly=True)
    publishes_reports = fields.Boolean(readonly=True)
    posts_journals = fields.Boolean(readonly=True)
    calls_taxservice = fields.Boolean(readonly=True)
    calls_external_services = fields.Boolean(readonly=True)
    calls_ai_models = fields.Boolean(readonly=True)
    snapshot_at = fields.Datetime(readonly=True)

    def action_open_public_generated_intake_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Import Public Generated Receipt Validation"),
            "res_model": "l10n_am_oc.private.review.receipt.intake.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_source_kind": "public_generated",
                "default_validation_payload": self._read_public_validation_artifact(),
            },
        }

    def _read_public_validation_artifact(self):
        self.ensure_one()
        artifact_path = str(self.public_validation_artifact_path or "").strip()
        if not (
            artifact_path.startswith(_PUBLIC_VALIDATION_ARTIFACT_PREFIX)
            and artifact_path.endswith(".json")
        ):
            raise UserError(
                _(
                    "Only public docs/odoo-armenia-*.json validation artifacts can be loaded."
                )
            )
        relative_path = Path(artifact_path.removeprefix("docs/"))
        if any(part in ("", ".", "..") for part in relative_path.parts):
            raise UserError(_("Public validation artifact paths cannot contain traversal segments."))
        docs_root = _PUBLIC_VALIDATION_DOCS_ROOT.resolve()
        artifact_file = (docs_root / relative_path).resolve()
        try:
            artifact_file.relative_to(docs_root)
        except ValueError as exc:
            raise UserError(_("Public validation artifact must stay inside the read-only docs mount.")) from exc
        if not artifact_file.exists():
            raise UserError(
                _(
                    "Public validation artifact is not mounted in Odoo. Expected %s."
                )
                % artifact_file
            )
        if artifact_file.stat().st_size > 1024 * 1024:
            raise UserError(_("Public validation artifact is too large for receipt-preview import."))
        return artifact_file.read_text(encoding="utf-8")

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_oc_private_review_receipt_status AS (
                WITH receipt_rows AS (
                    SELECT *
                    FROM (
                        VALUES
                        (
                            1,
                            'accountant_chart_approval_bundle',
                            'Accountant chart approval bundle',
                            'chart_accountant_approval_gate',
                            20,
                            'private/accountant-chart-approval/',
                            'private/accountant-chart-approval/private-review-receipt.json',
                            'docs/odoo-armenia-private-review-receipt-validation-latest.json',
                            'docs/odoo-armenia-private-review-receipt-validation-latest.md',
                            'python3 tools/odoo_private_review_receipt_validate.py --json-out docs/odoo-armenia-private-review-receipt-validation-latest.json --markdown-out docs/odoo-armenia-private-review-receipt-validation-latest.md',
                            'updated chart review package and sync-check counters only'
                        ),
                        (
                            2,
                            'cpa_src_tax_and_e_invoice_approval_bundle',
                            'CPA/SRC tax and e-invoice approval bundle',
                            'tax_report_cpa_approval_gate',
                            21,
                            'private/cpa-src-tax-einvoice-approval/',
                            'private/cpa-src-tax-einvoice-approval/private-review-receipt.json',
                            'docs/odoo-armenia-private-review-receipt-validation-latest.json',
                            'docs/odoo-armenia-private-review-receipt-validation-latest.md',
                            'python3 tools/odoo_private_review_receipt_validate.py --json-out docs/odoo-armenia-private-review-receipt-validation-latest.json --markdown-out docs/odoo-armenia-private-review-receipt-validation-latest.md',
                            'updated tax/e-invoice review package and connector-contract counters only'
                        ),
                        (
                            3,
                            'armosphera_current_tb_gl_bundle',
                            'Armosphera current TB/GL bundle',
                            'external_finance_freshness_gate,external_finance_reporting_readiness_gate,external_finance_statement_consumer_gate,external_finance_balance_sheet_presentation_gate,external_finance_analysis_metric_gate,external_finance_ratio_gate,external_finance_trend_gate',
                            22,
                            'private/armosphera-llc-tb-gl/',
                            'private/armosphera-llc-tb-gl/private-review-receipt.json',
                            'docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.json',
                            'docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.md',
                            'python3 tools/odoo_private_review_receipt_validate.py --receipt-json docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.json --json-out docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.json --markdown-out docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.md',
                            'private preflight aggregate counts, guarded import-review counters, and no-posting reporting readiness counters'
                        )
                    ) AS row(
                        sequence,
                        bundle_id,
                        bundle_name,
                        blocked_gate_text,
                        allowed_public_receipt_field_count,
                        private_evidence_location_template,
                        private_receipt_output_template,
                        public_validation_artifact_path,
                        public_validation_markdown_path,
                        public_validation_command_template,
                        safe_public_output
                    )
                ),
                latest_receipt_lines AS (
                    SELECT *
                    FROM (
                        SELECT
                            line.id AS intake_line_id,
                            line.intake_id,
                            line.bundle_id,
                            intake.source_kind,
                            intake.validation_status,
                            intake.payload_hash,
                            intake.received_at,
                            line.receipt_status,
                            line.provided_public_receipt_field_count,
                            line.filled_public_receipt_field_count,
                            line.missing_public_receipt_field_value_count,
                            line.unknown_public_receipt_field_count,
                            intake.unsafe_key_count,
                            line.receipt_ready,
                            line.can_clear_gate_from_validation,
                            row_number() OVER (
                                PARTITION BY line.bundle_id
                                ORDER BY intake.received_at DESC NULLS LAST, intake.id DESC, line.id DESC
                            ) AS rank
                        FROM l10n_am_oc_private_review_receipt_intake_line line
                        JOIN l10n_am_oc_private_review_receipt_intake intake
                          ON intake.id = line.intake_id
                    ) ranked
                    WHERE rank = 1
                )
                SELECT
                    receipt_rows.sequence AS id,
                    receipt_rows.sequence,
                    receipt_rows.bundle_id::varchar,
                    receipt_rows.bundle_name::varchar,
                    coalesce(latest_receipt_lines.receipt_status, 'blank_waiting_for_private_review')::varchar AS receipt_status,
                    coalesce(latest_receipt_lines.validation_status, 'missing_receipt_values')::varchar AS validation_status,
                    latest_receipt_lines.intake_id AS latest_intake_id,
                    latest_receipt_lines.intake_line_id AS latest_intake_line_id,
                    latest_receipt_lines.source_kind::varchar AS latest_intake_source_kind,
                    latest_receipt_lines.payload_hash::varchar AS latest_payload_hash,
                    latest_receipt_lines.received_at::timestamp AS latest_received_at,
                    private_evidence_location_template::varchar,
                    private_receipt_output_template::varchar,
                    public_validation_artifact_path::varchar,
                    public_validation_markdown_path::varchar,
                    public_validation_command_template,
                    CASE
                        WHEN latest_receipt_lines.intake_id IS NULL THEN 'import_pending'
                        WHEN coalesce(latest_receipt_lines.unsafe_key_count, 0) > 0
                          OR coalesce(latest_receipt_lines.unknown_public_receipt_field_count, 0) > 0 THEN
                            'imported_needs_review'
                        ELSE 'imported_metadata_ready'
                    END::varchar AS validation_route_status,
                    safe_public_output,
                    blocked_gate_text,
                    coalesce(array_length(string_to_array(blocked_gate_text, ','), 1), 0)::int AS blocked_gate_count,
                    allowed_public_receipt_field_count,
                    coalesce(latest_receipt_lines.provided_public_receipt_field_count, allowed_public_receipt_field_count)::int AS provided_public_receipt_field_count,
                    coalesce(latest_receipt_lines.filled_public_receipt_field_count, 0)::int AS filled_public_receipt_field_count,
                    coalesce(latest_receipt_lines.missing_public_receipt_field_value_count, allowed_public_receipt_field_count)::int AS missing_public_receipt_field_value_count,
                    coalesce(latest_receipt_lines.unknown_public_receipt_field_count, 0)::int AS unknown_public_receipt_field_count,
                    coalesce(latest_receipt_lines.unsafe_key_count, 0)::int AS unsafe_key_count,
                    coalesce(latest_receipt_lines.receipt_ready, false) AS receipt_ready,
                    false AS can_clear_gate_from_receipt,
                    CASE
                        WHEN latest_receipt_lines.intake_id IS NULL THEN
                            'Fill the private aggregate receipt outside public git, run the metadata-only validator, and import only its aggregate validation JSON.'
                        WHEN coalesce(latest_receipt_lines.unsafe_key_count, 0) > 0
                          OR coalesce(latest_receipt_lines.unknown_public_receipt_field_count, 0) > 0 THEN
                            'Fix unsafe or unknown receipt metadata in the private review flow, rerun validation, and import a clean aggregate validation JSON.'
                        WHEN coalesce(latest_receipt_lines.receipt_ready, false) THEN
                            'Review the imported aggregate receipt metadata and regenerate the public proof packets; approval gates remain controlled by their native chart, tax, and external-finance evidence.'
                        ELSE
                            'Continue private review, rerun metadata-only validation, and import the refreshed aggregate validation JSON.'
                    END AS next_action,
                    false AS stores_private_file_paths,
                    false AS stores_private_file_names,
                    false AS stores_private_hashes,
                    false AS stores_source_rows,
                    false AS stores_amounts_or_totals,
                    false AS stores_credentials,
                    false AS stores_certificates,
                    false AS stores_private_keys,
                    false AS imports_files,
                    false AS clears_owner_gates,
                    false AS approves_chart,
                    false AS approves_tax_mapping,
                    false AS publishes_reports,
                    false AS posts_journals,
                    false AS calls_taxservice,
                    false AS calls_external_services,
                    false AS calls_ai_models,
                    now()::timestamp AS snapshot_at
                FROM receipt_rows
                LEFT JOIN latest_receipt_lines
                  ON latest_receipt_lines.bundle_id = receipt_rows.bundle_id
            )
        """)

    def action_open_latest_intake(self):
        self.ensure_one()
        if self.latest_intake_id:
            return {
                "type": "ir.actions.act_window",
                "name": _("Private Receipt Intake Preview"),
                "res_model": "l10n_am_oc.private.review.receipt.intake",
                "res_id": self.latest_intake_id.id,
                "view_mode": "form",
                "target": "current",
            }
        return self.action_open_intake_wizard()

    def action_open_intake_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Import Receipt Validation"),
            "res_model": "l10n_am_oc.private.review.receipt.intake.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_source_kind": "operator_supplied"},
        }

    def _blocked_gate_names(self):
        self.ensure_one()
        return [
            gate.strip()
            for gate in (self.blocked_gate_text or "").split(",")
            if gate.strip()
        ]

    def action_open_remaining_blockers(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Remaining Blocker Resolution"),
            "res_model": "l10n_am_oc.remaining.blocker.resolution",
            "view_mode": "list,form",
            "target": "current",
            "domain": [("gate_name", "in", self._blocked_gate_names())],
            "context": {"search_default_blocked": 1},
        }

    def action_open_private_review_runbook(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Review Runbook"),
            "res_model": "l10n_am_oc.private.review.runbook",
            "view_mode": "list,form",
            "target": "current",
            "domain": [("bundle_id", "=", self.bundle_id)],
        }

    def action_open_evidence_placement(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Evidence Placement"),
            "res_model": "l10n_am_oc.private.evidence.placement",
            "view_mode": "list,form",
            "target": "current",
            "domain": [("bundle_id", "=", self.bundle_id)],
        }

    def action_open_cutover_phase(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Production Cutover Rehearsal Queue"),
            "res_model": "l10n_am_oc.production.cutover.rehearsal.queue",
            "view_mode": "list,form",
            "target": "current",
            "domain": [("bundle_id", "=", self.bundle_id)],
        }


class ArmeniaPublicValidationArtifactQueue(models.Model):
    _name = "l10n_am_oc.public.validation.artifact.queue"
    _description = "Armenia Public Validation Artifact Queue"
    _auto = False
    _order = "sequence, id"

    sequence = fields.Integer(readonly=True)
    bundle_id = fields.Char(readonly=True)
    bundle_name = fields.Char(readonly=True)
    receipt_status = fields.Selection(_PRIVATE_REVIEW_RECEIPT_STATUS, readonly=True)
    validation_status = fields.Selection(_PRIVATE_REVIEW_RECEIPT_VALIDATION_STATUS, readonly=True)
    latest_intake_id = fields.Many2one(
        "l10n_am_oc.private.review.receipt.intake",
        readonly=True,
    )
    latest_intake_source_kind = fields.Selection(
        _PRIVATE_REVIEW_RECEIPT_SOURCE_KIND,
        readonly=True,
    )
    public_validation_artifact_path = fields.Char(readonly=True)
    public_validation_markdown_path = fields.Char(readonly=True)
    public_validation_command_template = fields.Text(readonly=True)
    validation_route_status = fields.Selection(
        _PRIVATE_REVIEW_VALIDATION_ROUTE_STATUS,
        readonly=True,
    )
    artifact_route_status = fields.Selection(
        [
            ("loadable_public_artifact", "Loadable public artifact"),
            ("missing_public_artifact", "Missing public artifact"),
        ],
        readonly=True,
    )
    blocked_gate_count = fields.Integer(readonly=True)
    allowed_public_receipt_field_count = fields.Integer(readonly=True)
    filled_public_receipt_field_count = fields.Integer(readonly=True)
    missing_public_receipt_field_value_count = fields.Integer(readonly=True)
    unsafe_key_count = fields.Integer(readonly=True)
    receipt_ready = fields.Boolean(readonly=True)
    can_clear_gate_from_receipt = fields.Boolean(readonly=True)
    next_action = fields.Text(readonly=True)
    stores_private_file_paths = fields.Boolean(readonly=True)
    stores_private_file_names = fields.Boolean(readonly=True)
    stores_private_hashes = fields.Boolean(readonly=True)
    stores_source_rows = fields.Boolean(readonly=True)
    stores_amounts_or_totals = fields.Boolean(readonly=True)
    stores_credentials = fields.Boolean(readonly=True)
    stores_certificates = fields.Boolean(readonly=True)
    stores_private_keys = fields.Boolean(readonly=True)
    imports_files = fields.Boolean(readonly=True)
    clears_owner_gates = fields.Boolean(readonly=True)
    approves_chart = fields.Boolean(readonly=True)
    approves_tax_mapping = fields.Boolean(readonly=True)
    publishes_reports = fields.Boolean(readonly=True)
    posts_journals = fields.Boolean(readonly=True)
    calls_taxservice = fields.Boolean(readonly=True)
    calls_external_services = fields.Boolean(readonly=True)
    calls_ai_models = fields.Boolean(readonly=True)
    snapshot_at = fields.Datetime(readonly=True)

    def action_load_public_validation(self):
        self.ensure_one()
        return self._receipt_status_record().action_open_public_generated_intake_wizard()

    def action_load_external_finance_validation(self):
        self.ensure_one()
        if self.bundle_id != "armosphera_current_tb_gl_bundle":
            raise UserError(_("Only the Armosphera TB/GL bundle has an external-finance receipt route."))
        receipt = self.env.ref(
            "l10n_am_external_finance.external_private_export_receipt_armosphera_pending",
            raise_if_not_found=False,
        )
        if not receipt or not receipt.exists():
            receipt = self.env["l10n_am.external.private.export.receipt"].search([
                ("dataset_owner", "=", "Armosphera LLC"),
                ("source_family", "=", "armenian_software"),
                ("import_mode", "=", "both"),
                ("public_receipt_validation_path", "=", self.public_validation_artifact_path),
                ("active", "=", True),
            ], order="id", limit=1)
        if not receipt:
            raise UserError(_("No Armosphera external-finance private export receipt is available."))
        payload = self._receipt_status_record()._read_public_validation_artifact()
        return {
            "type": "ir.actions.act_window",
            "name": _("Import External Finance Public Validation"),
            "res_model": "l10n_am.external.public.receipt.validation.import.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_receipt_id": receipt.id,
                "default_validation_json_file": base64.b64encode(payload.encode("utf-8")).decode("ascii"),
                "default_validation_json_file_name": Path(self.public_validation_artifact_path).name,
            },
        }

    def action_open_receipt_status(self):
        self.ensure_one()
        receipt_status = self._receipt_status_record()
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Review Receipt Status"),
            "res_model": "l10n_am_oc.private.review.receipt.status",
            "res_id": receipt_status.id,
            "view_mode": "form",
            "target": "current",
        }

    def _receipt_status_record(self):
        self.ensure_one()
        receipt_status = self.env["l10n_am_oc.private.review.receipt.status"].search([
            ("bundle_id", "=", self.bundle_id),
        ], limit=1)
        if not receipt_status:
            raise UserError(_("No private review receipt status row exists for %s.") % self.bundle_id)
        return receipt_status

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_oc_public_validation_artifact_queue AS (
                SELECT
                    status.id,
                    status.sequence,
                    status.bundle_id,
                    status.bundle_name,
                    status.receipt_status,
                    status.validation_status,
                    status.latest_intake_id,
                    status.latest_intake_source_kind,
                    status.public_validation_artifact_path,
                    status.public_validation_markdown_path,
                    status.public_validation_command_template,
                    status.validation_route_status,
                    CASE
                        WHEN status.public_validation_artifact_path LIKE 'docs/odoo-armenia-%.json'
                         AND status.public_validation_command_template ILIKE '%odoo_private_review_receipt_validate.py%'
                        THEN 'loadable_public_artifact'
                        ELSE 'missing_public_artifact'
                    END::varchar AS artifact_route_status,
                    status.blocked_gate_count,
                    status.allowed_public_receipt_field_count,
                    status.filled_public_receipt_field_count,
                    status.missing_public_receipt_field_value_count,
                    status.unsafe_key_count,
                    status.receipt_ready,
                    false AS can_clear_gate_from_receipt,
                    CASE
                        WHEN status.public_validation_artifact_path LIKE 'docs/odoo-armenia-%.json' THEN
                            'Open Load Public Validation to preload this generated aggregate validation artifact as public_generated metadata; it does not clear gates or import private values.'
                        ELSE
                            'Regenerate the public metadata-only validation artifact before loading this receipt route.'
                    END AS next_action,
                    false AS stores_private_file_paths,
                    false AS stores_private_file_names,
                    false AS stores_private_hashes,
                    false AS stores_source_rows,
                    false AS stores_amounts_or_totals,
                    false AS stores_credentials,
                    false AS stores_certificates,
                    false AS stores_private_keys,
                    false AS imports_files,
                    false AS clears_owner_gates,
                    false AS approves_chart,
                    false AS approves_tax_mapping,
                    false AS publishes_reports,
                    false AS posts_journals,
                    false AS calls_taxservice,
                    false AS calls_external_services,
                    false AS calls_ai_models,
                    status.snapshot_at
                FROM l10n_am_oc_private_review_receipt_status status
            )
        """)


class ArmeniaPrivateEvidencePlacement(models.Model):
    _name = "l10n_am_oc.private.evidence.placement"
    _description = "Armenia Private Evidence Placement Queue"
    _auto = False
    _order = "sequence, item_sequence, id"

    sequence = fields.Integer(readonly=True)
    item_sequence = fields.Integer(readonly=True)
    bundle_id = fields.Char(readonly=True)
    bundle_name = fields.Char(readonly=True)
    phase = fields.Selection(
        [
            ("regulated_chart_review", "Regulated chart review"),
            ("regulated_tax_einvoice_review", "Regulated tax/e-invoice review"),
            ("private_armosphera_tb_gl_review", "Private Armosphera TB/GL review"),
        ],
        readonly=True,
    )
    evidence_key = fields.Char(readonly=True)
    evidence_label = fields.Char(readonly=True)
    placement_status = fields.Selection(
        [
            ("waiting_for_private_evidence", "Waiting for private evidence"),
            ("unsafe_or_unknown_receipt_metadata", "Unsafe or unknown receipt metadata"),
            ("aggregate_receipt_ready", "Aggregate receipt ready"),
        ],
        readonly=True,
    )
    private_evidence_location_template = fields.Char(readonly=True)
    directory_ready = fields.Boolean(readonly=True)
    safe_private_directory_template = fields.Boolean(readonly=True)
    approval_phrase_required = fields.Text(readonly=True)
    approval_phrase_entered_present = fields.Boolean(readonly=True)
    approval_phrase_matches_required = fields.Boolean(readonly=True)
    regulated_approval_required = fields.Boolean(readonly=True)
    private_data_required = fields.Boolean(readonly=True)
    blocked_gate_text = fields.Text(readonly=True)
    blocked_gate_count = fields.Integer(readonly=True)
    odoo_surfaces_text = fields.Text(readonly=True)
    public_live_count_gate_name = fields.Char(readonly=True)
    public_live_count_artifact_path = fields.Char(readonly=True)
    public_live_count_status_expected = fields.Char(readonly=True)
    public_live_count_refresh_command = fields.Text(readonly=True)
    public_live_count_safety_text = fields.Text(readonly=True)
    forbidden_until_validated_text = fields.Text(readonly=True)
    safe_public_output = fields.Text(readonly=True)
    receipt_status_row_id = fields.Many2one(
        "l10n_am_oc.private.review.receipt.status",
        readonly=True,
    )
    receipt_status = fields.Selection(_PRIVATE_REVIEW_RECEIPT_STATUS, readonly=True)
    receipt_ready = fields.Boolean(readonly=True)
    receipt_missing_public_value_count = fields.Integer(readonly=True)
    receipt_unknown_public_field_count = fields.Integer(readonly=True)
    receipt_unsafe_key_count = fields.Integer(readonly=True)
    evidence_item_present = fields.Boolean(readonly=True)
    evidence_item_missing = fields.Boolean(readonly=True)
    ready_for_private_review = fields.Boolean(readonly=True)
    can_clear_gate_from_placement = fields.Boolean(readonly=True)
    next_action = fields.Text(readonly=True)
    stores_private_evidence = fields.Boolean(readonly=True)
    stores_private_receipt_values = fields.Boolean(readonly=True)
    stores_private_file_paths = fields.Boolean(readonly=True)
    stores_private_file_names = fields.Boolean(readonly=True)
    stores_private_hashes = fields.Boolean(readonly=True)
    stores_source_rows = fields.Boolean(readonly=True)
    stores_amounts_or_totals = fields.Boolean(readonly=True)
    stores_credentials = fields.Boolean(readonly=True)
    stores_certificates = fields.Boolean(readonly=True)
    stores_private_keys = fields.Boolean(readonly=True)
    imports_files = fields.Boolean(readonly=True)
    clears_owner_gates = fields.Boolean(readonly=True)
    approves_chart = fields.Boolean(readonly=True)
    approves_tax_mapping = fields.Boolean(readonly=True)
    files_tax_returns = fields.Boolean(readonly=True)
    signs_or_submits_einvoices = fields.Boolean(readonly=True)
    publishes_reports = fields.Boolean(readonly=True)
    posts_journals = fields.Boolean(readonly=True)
    calls_taxservice = fields.Boolean(readonly=True)
    calls_external_services = fields.Boolean(readonly=True)
    calls_ai_models = fields.Boolean(readonly=True)
    production_ready = fields.Boolean(readonly=True)
    snapshot_at = fields.Datetime(readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        _ensure_sql_view(self.env, "l10n_am_oc.private.review.receipt.status")
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_oc_private_evidence_placement AS (
                WITH bundle_rows AS (
                    SELECT *
                    FROM (
                        VALUES
                        (
                            1,
                            'accountant_chart_approval_bundle',
                            'Accountant chart approval bundle',
                            'regulated_chart_review',
                            'private/accountant-chart-approval/',
                            true,
                            true,
                            'I approve this Armenian chart source for production review',
                            false,
                            false,
                            true,
                            false,
                            'chart_accountant_approval_gate',
                            $txt$Armenia Chart Review > Import Chart Source
Armenia Chart Review > Run Chart Load Proof
Armenia Chart Review > Chart Replacement Checklist
Armenia Chart Review > Chart Approval Packets$txt$,
                            $txt$clear accountant approval gates from delegated recommendations alone
create production accounts from the unapproved chart
mark chart approval packets production-ready
post journals against the draft chart as production evidence
replace the production chart source$txt$,
                            'updated chart review package and sync-check counters only'
                        ),
                        (
                            2,
                            'cpa_src_tax_and_e_invoice_approval_bundle',
                            'CPA/SRC tax and e-invoice approval bundle',
                            'regulated_tax_einvoice_review',
                            'private/cpa-src-tax-einvoice-approval/',
                            true,
                            true,
                            'I approve this Armenian tax and e-invoice scope for production review',
                            false,
                            false,
                            true,
                            false,
                            'tax_report_cpa_approval_gate',
                            $txt$Armenia Chart Review > Tax Report Mappings
Armenia Tax > DRAFT tax return wizards and reports
Armenia E-Invoice > HayHashvapah MCP Tool Contracts
Armenia E-Invoice > API Adapter Candidates
Armenia E-Invoice > Answer Previews$txt$,
                            $txt$enable TaxService or HayHashvapah runtime calls
file tax returns
post journals or mutate accounting records through tax/e-invoice workflows
sign or submit e-invoices
store credentials, private keys, or certificates in Odoo$txt$,
                            'updated tax/e-invoice review package and connector-contract counters only'
                        ),
                        (
                            3,
                            'armosphera_current_tb_gl_bundle',
                            'Armosphera current TB/GL bundle',
                            'private_armosphera_tb_gl_review',
                            'private/armosphera-llc-tb-gl/',
                            true,
                            true,
                            'I confirm the Armosphera current TB/GL evidence is complete for guarded import review',
                            false,
                            false,
                            false,
                            true,
                            'external_finance_freshness_gate,external_finance_reporting_readiness_gate,external_finance_statement_consumer_gate,external_finance_balance_sheet_presentation_gate,external_finance_analysis_metric_gate,external_finance_ratio_gate,external_finance_trend_gate',
                            $txt$External Finance > Canonical Export Requests
External Finance > Private Export Receipts
External Finance > Private Export File Requests
External Finance > Daily TB/GL Pair Readiness
External Finance > Import Private Preflight JSON
External Finance > paired TB/GL import-for-review wizard$txt$,
                            $txt$clear freshness/reporting gates without a current reviewed TB/GL pair
create Odoo accounting journal entries from the external import lane
publish financial statements from stale or missing source data
store private source rows in git or public artifacts
treat management-balance or bank-statement files as canonical TB/GL$txt$,
                            'private preflight aggregate counts, guarded import-review counters, and no-posting reporting readiness counters'
                        )
                    ) AS row(
                        sequence,
                        bundle_id,
                        bundle_name,
                        phase,
                        private_evidence_location_template,
                        directory_ready,
                        safe_private_directory_template,
                        approval_phrase_required,
                        approval_phrase_entered_present,
                        approval_phrase_matches_required,
                        regulated_approval_required,
                        private_data_required,
                        blocked_gate_text,
                        odoo_surfaces_text,
                        forbidden_until_validated_text,
                        safe_public_output
                    )
                ),
                evidence_rows AS (
                    SELECT *
                    FROM (
                        VALUES
                        ('accountant_chart_approval_bundle', 1, 'approved_chart_source_file_or_signed_accountant_review_reference', 'approved chart source file or signed accountant review reference'),
                        ('accountant_chart_approval_bundle', 2, 'reviewer_identity_licence_or_firm_reference', 'reviewer identity/licence or firm reference'),
                        ('accountant_chart_approval_bundle', 3, 'approval_date_and_scope_covering_production_chart_replacement', 'approval date and scope covering production chart replacement'),
                        ('accountant_chart_approval_bundle', 4, 'source_csv_template_checksum_and_validation_output', 'source CSV/template checksum and validation output'),
                        ('accountant_chart_approval_bundle', 5, 'chart_load_proof_after_the_approved_source_is_applied_in_a_non_production_review', 'chart-load proof after the approved source is applied in a non-production review database'),
                        ('cpa_src_tax_and_e_invoice_approval_bundle', 1, 'cpa_approved_tax_mapping_and_return_line_review', 'CPA-approved tax mapping and return-line review'),
                        ('cpa_src_tax_and_e_invoice_approval_bundle', 2, 'src_or_authorized_provider_sandbox_approval_evidence', 'SRC or authorized provider sandbox approval evidence'),
                        ('cpa_src_tax_and_e_invoice_approval_bundle', 3, 'credential_certificate_and_signing_custody_policy', 'credential, certificate, and signing custody policy'),
                        ('cpa_src_tax_and_e_invoice_approval_bundle', 4, 'taxservice_hayhashvapah_adapter_or_mcp_contract_review', 'TaxService/HayHashvapah adapter or MCP contract review'),
                        ('cpa_src_tax_and_e_invoice_approval_bundle', 5, 'explicit_live_filing_submission_approval_for_the_pilot_company_and_period', 'explicit live filing/submission approval for the pilot company and period'),
                        ('armosphera_current_tb_gl_bundle', 1, 'current_closed_period_canonical_trial_balance_csv', 'current closed-period canonical trial balance CSV'),
                        ('armosphera_current_tb_gl_bundle', 2, 'current_closed_period_canonical_general_ledger_csv', 'current closed-period canonical general ledger CSV'),
                        ('armosphera_current_tb_gl_bundle', 3, 'private_preflight_aggregate_json_with_header_and_bounded_sample_status_only', 'private preflight aggregate JSON with header and bounded sample status only'),
                        ('armosphera_current_tb_gl_bundle', 4, 'odoo_pair_preflight_receipt_showing_both_files_are_ready', 'Odoo pair-preflight receipt showing both files are ready'),
                        ('armosphera_current_tb_gl_bundle', 5, 'guarded_import_review_batches_and_reviewer_approval_to_publish_source_of_record_', 'guarded import-review batches and reviewer approval to publish source-of-record summaries')
                    ) AS row(
                        bundle_id,
                        item_sequence,
                        evidence_key,
                        evidence_label
                    )
                )
                SELECT
                    (bundle_rows.sequence * 100 + evidence_rows.item_sequence) AS id,
                    (bundle_rows.sequence * 10) AS sequence,
                    evidence_rows.item_sequence,
                    bundle_rows.bundle_id::varchar,
                    bundle_rows.bundle_name::varchar,
                    bundle_rows.phase::varchar,
                    evidence_rows.evidence_key::varchar,
                    evidence_rows.evidence_label::varchar,
                    CASE
                        WHEN coalesce(receipt_status.unsafe_key_count, 0) > 0
                          OR coalesce(receipt_status.unknown_public_receipt_field_count, 0) > 0
                            THEN 'unsafe_or_unknown_receipt_metadata'
                        WHEN coalesce(receipt_status.receipt_ready, false)
                            THEN 'aggregate_receipt_ready'
                        ELSE 'waiting_for_private_evidence'
                    END::varchar AS placement_status,
                    bundle_rows.private_evidence_location_template::varchar,
                    bundle_rows.directory_ready,
                    bundle_rows.safe_private_directory_template,
                    bundle_rows.approval_phrase_required,
                    bundle_rows.approval_phrase_entered_present,
                    bundle_rows.approval_phrase_matches_required,
                    bundle_rows.regulated_approval_required,
                    bundle_rows.private_data_required,
                    bundle_rows.blocked_gate_text,
                    coalesce(array_length(string_to_array(bundle_rows.blocked_gate_text, ','), 1), 0)::int AS blocked_gate_count,
                    bundle_rows.odoo_surfaces_text,
                    CASE
                        WHEN bundle_rows.bundle_id = 'armosphera_current_tb_gl_bundle'
                        THEN 'armosphera_private_drop_zone_live_count_gate'
                        ELSE ''::varchar
                    END AS public_live_count_gate_name,
                    CASE
                        WHEN bundle_rows.bundle_id = 'armosphera_current_tb_gl_bundle'
                        THEN 'docs/odoo-armenia-sync-check-latest.json'
                        ELSE ''::varchar
                    END AS public_live_count_artifact_path,
                    CASE
                        WHEN bundle_rows.bundle_id = 'armosphera_current_tb_gl_bundle'
                        THEN 'live_counts_match_generated_preflight_counts'
                        ELSE ''::varchar
                    END AS public_live_count_status_expected,
                    CASE
                        WHEN bundle_rows.bundle_id = 'armosphera_current_tb_gl_bundle'
                        THEN './tools/odoo_armenia_sync_check.py --json-out docs/odoo-armenia-sync-check-latest.json --markdown-out docs/odoo-armenia-sync-check-latest.md'
                        ELSE ''::text
                    END AS public_live_count_refresh_command,
                    CASE
                        WHEN bundle_rows.bundle_id = 'armosphera_current_tb_gl_bundle'
                        THEN 'Counts-only public sync comparison; no private filenames, full paths, hashes, source rows, partner names, amounts, or totals.'
                        ELSE ''::text
                    END AS public_live_count_safety_text,
                    bundle_rows.forbidden_until_validated_text,
                    bundle_rows.safe_public_output,
                    receipt_status.id AS receipt_status_row_id,
                    coalesce(receipt_status.receipt_status, 'blank_waiting_for_private_review')::varchar AS receipt_status,
                    coalesce(receipt_status.receipt_ready, false) AS receipt_ready,
                    coalesce(receipt_status.missing_public_receipt_field_value_count, 0)::int AS receipt_missing_public_value_count,
                    coalesce(receipt_status.unknown_public_receipt_field_count, 0)::int AS receipt_unknown_public_field_count,
                    coalesce(receipt_status.unsafe_key_count, 0)::int AS receipt_unsafe_key_count,
                    coalesce(receipt_status.receipt_ready, false) AS evidence_item_present,
                    (NOT coalesce(receipt_status.receipt_ready, false)) AS evidence_item_missing,
                    (
                        coalesce(receipt_status.receipt_ready, false)
                        AND bundle_rows.approval_phrase_matches_required
                    ) AS ready_for_private_review,
                    false AS can_clear_gate_from_placement,
                    CASE
                        WHEN coalesce(receipt_status.unsafe_key_count, 0) > 0
                          OR coalesce(receipt_status.unknown_public_receipt_field_count, 0) > 0 THEN
                            'Fix unsafe or unknown aggregate receipt metadata outside public git, rerun validation, and import a clean aggregate preview.'
                        WHEN coalesce(receipt_status.receipt_ready, false)
                          AND NOT bundle_rows.approval_phrase_matches_required THEN
                            'Review the aggregate receipt and confirm the required approval phrase privately before public sync review.'
                        WHEN coalesce(receipt_status.receipt_ready, false) THEN
                            'Regenerate public aggregate packets and keep native production gates blocked until their verification gates pass.'
                        ELSE
                            'Place or review this evidence in the private drop zone, then run the bundle-specific validator and import only aggregate validation JSON.'
                    END AS next_action,
                    false AS stores_private_evidence,
                    false AS stores_private_receipt_values,
                    false AS stores_private_file_paths,
                    false AS stores_private_file_names,
                    false AS stores_private_hashes,
                    false AS stores_source_rows,
                    false AS stores_amounts_or_totals,
                    false AS stores_credentials,
                    false AS stores_certificates,
                    false AS stores_private_keys,
                    false AS imports_files,
                    false AS clears_owner_gates,
                    false AS approves_chart,
                    false AS approves_tax_mapping,
                    false AS files_tax_returns,
                    false AS signs_or_submits_einvoices,
                    false AS publishes_reports,
                    false AS posts_journals,
                    false AS calls_taxservice,
                    false AS calls_external_services,
                    false AS calls_ai_models,
                    false AS production_ready,
                    now()::timestamp AS snapshot_at
                FROM evidence_rows
                JOIN bundle_rows
                  ON bundle_rows.bundle_id = evidence_rows.bundle_id
                LEFT JOIN l10n_am_oc_private_review_receipt_status receipt_status
                  ON receipt_status.bundle_id = bundle_rows.bundle_id
            )
        """)

    def action_open_receipt_status(self):
        self.ensure_one()
        if self.receipt_status_row_id:
            return {
                "type": "ir.actions.act_window",
                "name": _("Private Review Receipt Status"),
                "res_model": "l10n_am_oc.private.review.receipt.status",
                "res_id": self.receipt_status_row_id.id,
                "view_mode": "form",
                "target": "current",
            }
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Review Receipt Status"),
            "res_model": "l10n_am_oc.private.review.receipt.status",
            "view_mode": "list,form",
            "target": "current",
        }

    def _blocked_gate_names(self):
        self.ensure_one()
        return [
            gate.strip()
            for gate in (self.blocked_gate_text or "").split(",")
            if gate.strip()
        ]

    def action_open_remaining_blockers(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Remaining Blocker Resolution"),
            "res_model": "l10n_am_oc.remaining.blocker.resolution",
            "view_mode": "list,form",
            "target": "current",
            "domain": [("gate_name", "in", self._blocked_gate_names())],
            "context": {"search_default_blocked": 1},
        }

    def action_open_private_review_runbook(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Review Runbook"),
            "res_model": "l10n_am_oc.private.review.runbook",
            "view_mode": "list,form",
            "target": "current",
            "domain": [("bundle_id", "=", self.bundle_id)],
        }


class ArmeniaPrivateReviewRunbook(models.Model):
    _name = "l10n_am_oc.private.review.runbook"
    _description = "Armenia Private Review Runbook Queue"
    _auto = False
    _order = "sequence, id"

    sequence = fields.Integer(readonly=True)
    bundle_id = fields.Char(readonly=True)
    bundle_name = fields.Char(readonly=True)
    phase = fields.Selection(
        [
            ("regulated_chart_review", "Regulated chart review"),
            ("regulated_tax_einvoice_review", "Regulated tax/e-invoice review"),
            ("private_armosphera_tb_gl_review", "Private Armosphera TB/GL review"),
        ],
        readonly=True,
    )
    runbook_status = fields.Selection(
        [
            ("waiting_for_evidence", "Waiting for evidence"),
            ("unsafe_or_unknown_receipt_metadata", "Unsafe or unknown receipt metadata"),
            ("ready_for_private_review", "Ready for private review"),
        ],
        readonly=True,
    )
    private_evidence_location_template = fields.Char(readonly=True)
    safe_private_directory_template = fields.Boolean(readonly=True)
    private_directory_command = fields.Text(readonly=True)
    private_directory_command_count = fields.Integer(readonly=True)
    private_review_goal = fields.Text(readonly=True)
    public_refresh_commands_text = fields.Text(readonly=True)
    public_refresh_command_count = fields.Integer(readonly=True)
    command_template_count = fields.Integer(readonly=True)
    odoo_surfaces_text = fields.Text(readonly=True)
    odoo_surface_count = fields.Integer(readonly=True)
    expected_public_outputs_text = fields.Text(readonly=True)
    expected_public_output_count = fields.Integer(readonly=True)
    blocked_gate_text = fields.Text(readonly=True)
    blocked_gate_count = fields.Integer(readonly=True)
    evidence_slot_count = fields.Integer(readonly=True)
    complete_evidence_slot_count = fields.Integer(readonly=True)
    missing_evidence_slot_count = fields.Integer(readonly=True)
    approval_phrase_required = fields.Text(readonly=True)
    approval_phrase_matches_required = fields.Boolean(readonly=True)
    regulated_approval_required = fields.Boolean(readonly=True)
    private_data_required = fields.Boolean(readonly=True)
    receipt_status_row_id = fields.Many2one(
        "l10n_am_oc.private.review.receipt.status",
        readonly=True,
    )
    receipt_status = fields.Selection(_PRIVATE_REVIEW_RECEIPT_STATUS, readonly=True)
    validation_status = fields.Selection(_PRIVATE_REVIEW_RECEIPT_VALIDATION_STATUS, readonly=True)
    receipt_ready = fields.Boolean(readonly=True)
    receipt_missing_public_value_count = fields.Integer(readonly=True)
    receipt_unknown_public_field_count = fields.Integer(readonly=True)
    receipt_unsafe_key_count = fields.Integer(readonly=True)
    ready_for_private_review = fields.Boolean(readonly=True)
    can_clear_gate_from_runbook = fields.Boolean(readonly=True)
    next_action = fields.Text(readonly=True)
    safe_public_output = fields.Text(readonly=True)
    forbidden_until_validated_text = fields.Text(readonly=True)
    stores_private_evidence = fields.Boolean(readonly=True)
    stores_private_receipt_values = fields.Boolean(readonly=True)
    stores_private_file_paths = fields.Boolean(readonly=True)
    stores_private_file_names = fields.Boolean(readonly=True)
    stores_private_hashes = fields.Boolean(readonly=True)
    stores_source_rows = fields.Boolean(readonly=True)
    stores_amounts_or_totals = fields.Boolean(readonly=True)
    stores_credentials = fields.Boolean(readonly=True)
    stores_certificates = fields.Boolean(readonly=True)
    stores_private_keys = fields.Boolean(readonly=True)
    imports_files = fields.Boolean(readonly=True)
    creates_odoo_records = fields.Boolean(readonly=True)
    clears_owner_gates = fields.Boolean(readonly=True)
    approves_chart = fields.Boolean(readonly=True)
    approves_tax_mapping = fields.Boolean(readonly=True)
    files_tax_returns = fields.Boolean(readonly=True)
    signs_or_submits_einvoices = fields.Boolean(readonly=True)
    publishes_reports = fields.Boolean(readonly=True)
    posts_journals = fields.Boolean(readonly=True)
    calls_taxservice = fields.Boolean(readonly=True)
    calls_external_services = fields.Boolean(readonly=True)
    calls_ai_models = fields.Boolean(readonly=True)
    production_ready = fields.Boolean(readonly=True)
    snapshot_at = fields.Datetime(readonly=True)

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        _ensure_sql_view(self.env, "l10n_am_oc.private.review.receipt.status")
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_oc_private_review_runbook AS (
                WITH runbook_rows AS (
                    SELECT *
                    FROM (
                        VALUES
                        (
                            1,
                            'accountant_chart_approval_bundle',
                            'Accountant chart approval bundle',
                            'regulated_chart_review',
                            'private/accountant-chart-approval/',
                            true,
                            'mkdir -p "$ODOO_ARMENIA_ROOT/private/accountant-chart-approval"',
                            'A licensed Armenian accountant/CPA approves the numbered chart source, source checksum, review scope, and non-production chart-load proof.',
                            $txt$./tools/odoo_chart_replacement_review_package.py --root "$ODOO_ARMENIA_ROOT" --json-out docs/odoo-armenia-chart-replacement-review-package-latest.json --markdown-out docs/odoo-armenia-chart-replacement-review-package-latest.md$txt$,
                            1,
                            $txt$Armenia Chart Review > Import Chart Source
Armenia Chart Review > Run Chart Load Proof
Armenia Chart Review > Chart Replacement Checklist
Armenia Chart Review > Chart Approval Packets$txt$,
                            4,
                            $txt$docs/odoo-armenia-chart-replacement-review-package-latest.json
docs/odoo-armenia-chart-replacement-review-package-latest.md
docs/odoo-armenia-sync-check-latest.json
docs/odoo-armenia-sync-check-latest.md$txt$,
                            4,
                            'chart_accountant_approval_gate',
                            'I approve this Armenian chart source for production review',
                            true,
                            false,
                            $txt$clear accountant approval gates from delegated recommendations alone
create production accounts from the unapproved chart
mark chart approval packets production-ready
post journals against the draft chart as production evidence
replace the production chart source$txt$,
                            'updated chart review package and sync-check counters only'
                        ),
                        (
                            2,
                            'cpa_src_tax_and_e_invoice_approval_bundle',
                            'CPA/SRC tax and e-invoice approval bundle',
                            'regulated_tax_einvoice_review',
                            'private/cpa-src-tax-einvoice-approval/',
                            true,
                            'mkdir -p "$ODOO_ARMENIA_ROOT/private/cpa-src-tax-einvoice-approval"',
                            'A CPA/SRC reviewer approves tax mappings, filing/submission scope, credential custody, and the TaxService/HayHashvapah contract path.',
                            $txt$./tools/odoo_tax_einvoice_review_package.py --root "$ODOO_ARMENIA_ROOT" --sync-check docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-tax-einvoice-review-package-latest.json --markdown-out docs/odoo-armenia-tax-einvoice-review-package-latest.md
./tools/odoo_hayhashvapah_mcp_connector_catalog.py --root "$ODOO_ARMENIA_ROOT" --json-out docs/odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.json --markdown-out docs/odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.md$txt$,
                            2,
                            $txt$Armenia Chart Review > Tax Report Mappings
Armenia Tax > DRAFT tax return wizards and reports
Armenia E-Invoice > HayHashvapah MCP Tool Contracts
Armenia E-Invoice > API Adapter Candidates
Armenia E-Invoice > Answer Previews$txt$,
                            5,
                            $txt$docs/odoo-armenia-tax-einvoice-review-package-latest.json
docs/odoo-armenia-tax-einvoice-review-package-latest.md
docs/odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.json
docs/odoo-armenia-hayhashvapah-mcp-connector-catalog-latest.md
docs/odoo-armenia-sync-check-latest.json
docs/odoo-armenia-sync-check-latest.md$txt$,
                            6,
                            'tax_report_cpa_approval_gate',
                            'I approve this Armenian tax and e-invoice scope for production review',
                            true,
                            false,
                            $txt$enable TaxService or HayHashvapah runtime calls
file tax returns
post journals or mutate accounting records through tax/e-invoice workflows
sign or submit e-invoices
store credentials, private keys, or certificates in Odoo$txt$,
                            'updated tax/e-invoice review package and connector-contract counters only'
                        ),
                        (
                            3,
                            'armosphera_current_tb_gl_bundle',
                            'Armosphera current TB/GL bundle',
                            'private_armosphera_tb_gl_review',
                            'private/armosphera-llc-tb-gl/',
                            true,
                            'mkdir -p "$ODOO_ARMENIA_ROOT/private/armosphera-llc-tb-gl"',
                            'The current Armosphera LLC canonical TB/GL pair is privately preflighted, Odoo pair-preflighted, imported to draft review batches, reviewed, and published through the no-posting external source-of-record lane.',
                            $txt$python3 tools/odoo_armosphera_private_export_preflight.py --root "$ODOO_ARMENIA_ROOT" --json-out docs/odoo-armenia-armosphera-private-export-preflight-latest.json --markdown-out docs/odoo-armenia-armosphera-private-export-preflight-latest.md
python3 tools/odoo_armosphera_private_export_preflight.py --root "$ODOO_ARMENIA_ROOT" --auto-detect-private-pair --period-start YYYY-MM-DD --period-end YYYY-MM-DD --json-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.json" --markdown-out "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.md"
Import the private preflight aggregate JSON through External Finance > Private Export Receipts > Import Private Preflight JSON.
Run External Finance > Daily TB/GL Pair Readiness > Preflight TB/GL Pair, then Import TB/GL Pair only after both private and Odoo pair preflights are ready.
python3 tools/odoo_armosphera_private_preflight_receipt_bridge.py --root "$ODOO_ARMENIA_ROOT" --preflight-json "private/armosphera-llc-tb-gl/armosphera-private-export-preflight-YYYY-MM-DD.json" --odoo-pair-preflight-status odoo_pair_preflight_ready --draft-import-review-batch-count "$DRAFT_IMPORT_REVIEW_BATCH_COUNT" --private-review-completed --approval-phrase-matched --review-date-present --safety-flags-confirmed --json-out "private/armosphera-llc-tb-gl/private-review-receipt-from-preflight-YYYY-MM-DD.json" --markdown-out "private/armosphera-llc-tb-gl/private-review-receipt-from-preflight-YYYY-MM-DD.md"
python3 tools/odoo_private_review_receipt_validate.py --receipt-json docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.json --json-out docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.json --markdown-out docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.md$txt$,
                            6,
                            $txt$External Finance > Canonical Export Requests
External Finance > Private Export Receipts
External Finance > Private Export File Requests
External Finance > Daily TB/GL Pair Readiness
External Finance > Import Private Preflight JSON
External Finance > paired TB/GL import-for-review wizard$txt$,
                            6,
                            $txt$docs/odoo-armenia-armosphera-private-export-preflight-latest.json
docs/odoo-armenia-armosphera-private-export-preflight-latest.md
docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.json
docs/odoo-armenia-armosphera-private-preflight-receipt-bridge-latest.md
docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.json
docs/odoo-armenia-armosphera-private-preflight-receipt-validation-latest.md
docs/odoo-armenia-sync-check-latest.json
docs/odoo-armenia-sync-check-latest.md$txt$,
                            8,
                            'external_finance_freshness_gate,external_finance_reporting_readiness_gate,external_finance_statement_consumer_gate,external_finance_balance_sheet_presentation_gate,external_finance_analysis_metric_gate,external_finance_ratio_gate,external_finance_trend_gate',
                            'I confirm the Armosphera current TB/GL evidence is complete for guarded import review',
                            false,
                            true,
                            $txt$clear freshness/reporting gates without a current reviewed TB/GL pair
create Odoo accounting journal entries from the external import lane
publish financial statements from stale or missing source data
store private source rows in git or public artifacts
treat management-balance or bank-statement files as canonical TB/GL$txt$,
                            'private preflight aggregate counts, guarded import-review counters, and no-posting reporting readiness counters'
                        )
                    ) AS row(
                        sequence,
                        bundle_id,
                        bundle_name,
                        phase,
                        private_evidence_location_template,
                        safe_private_directory_template,
                        private_directory_command,
                        private_review_goal,
                        public_refresh_commands_text,
                        public_refresh_command_count,
                        odoo_surfaces_text,
                        odoo_surface_count,
                        expected_public_outputs_text,
                        expected_public_output_count,
                        blocked_gate_text,
                        approval_phrase_required,
                        regulated_approval_required,
                        private_data_required,
                        forbidden_until_validated_text,
                        safe_public_output
                    )
                )
                SELECT
                    runbook_rows.sequence AS id,
                    (runbook_rows.sequence * 10) AS sequence,
                    runbook_rows.bundle_id::varchar,
                    runbook_rows.bundle_name::varchar,
                    runbook_rows.phase::varchar,
                    CASE
                        WHEN coalesce(receipt_status.unsafe_key_count, 0) > 0
                          OR coalesce(receipt_status.unknown_public_receipt_field_count, 0) > 0
                            THEN 'unsafe_or_unknown_receipt_metadata'
                        ELSE 'waiting_for_evidence'
                    END::varchar AS runbook_status,
                    runbook_rows.private_evidence_location_template::varchar,
                    runbook_rows.safe_private_directory_template,
                    runbook_rows.private_directory_command,
                    1::int AS private_directory_command_count,
                    runbook_rows.private_review_goal,
                    runbook_rows.public_refresh_commands_text,
                    runbook_rows.public_refresh_command_count,
                    (1 + runbook_rows.public_refresh_command_count)::int AS command_template_count,
                    runbook_rows.odoo_surfaces_text,
                    runbook_rows.odoo_surface_count,
                    runbook_rows.expected_public_outputs_text,
                    runbook_rows.expected_public_output_count,
                    runbook_rows.blocked_gate_text,
                    coalesce(array_length(string_to_array(runbook_rows.blocked_gate_text, ','), 1), 0)::int AS blocked_gate_count,
                    5::int AS evidence_slot_count,
                    CASE WHEN coalesce(receipt_status.receipt_ready, false) THEN 5 ELSE 0 END::int AS complete_evidence_slot_count,
                    CASE WHEN coalesce(receipt_status.receipt_ready, false) THEN 0 ELSE 5 END::int AS missing_evidence_slot_count,
                    runbook_rows.approval_phrase_required,
                    false AS approval_phrase_matches_required,
                    runbook_rows.regulated_approval_required,
                    runbook_rows.private_data_required,
                    receipt_status.id AS receipt_status_row_id,
                    coalesce(receipt_status.receipt_status, 'blank_waiting_for_private_review')::varchar AS receipt_status,
                    coalesce(receipt_status.validation_status, 'missing_receipt_values')::varchar AS validation_status,
                    coalesce(receipt_status.receipt_ready, false) AS receipt_ready,
                    coalesce(receipt_status.missing_public_receipt_field_value_count, 0)::int AS receipt_missing_public_value_count,
                    coalesce(receipt_status.unknown_public_receipt_field_count, 0)::int AS receipt_unknown_public_field_count,
                    coalesce(receipt_status.unsafe_key_count, 0)::int AS receipt_unsafe_key_count,
                    false AS ready_for_private_review,
                    false AS can_clear_gate_from_runbook,
                    CASE
                        WHEN coalesce(receipt_status.unsafe_key_count, 0) > 0
                          OR coalesce(receipt_status.unknown_public_receipt_field_count, 0) > 0 THEN
                            'Fix unsafe or unknown aggregate receipt metadata, rerun validation, then refresh this public runbook.'
                        WHEN NOT coalesce(receipt_status.receipt_ready, false) THEN
                            'Collect the missing private evidence slots, validate outside public git, and import only aggregate validation metadata.'
                        ELSE
                            'Review the aggregate receipt privately, confirm the required approval phrase outside public git, and keep native gates authoritative.'
                    END AS next_action,
                    runbook_rows.safe_public_output,
                    runbook_rows.forbidden_until_validated_text,
                    false AS stores_private_evidence,
                    false AS stores_private_receipt_values,
                    false AS stores_private_file_paths,
                    false AS stores_private_file_names,
                    false AS stores_private_hashes,
                    false AS stores_source_rows,
                    false AS stores_amounts_or_totals,
                    false AS stores_credentials,
                    false AS stores_certificates,
                    false AS stores_private_keys,
                    false AS imports_files,
                    false AS creates_odoo_records,
                    false AS clears_owner_gates,
                    false AS approves_chart,
                    false AS approves_tax_mapping,
                    false AS files_tax_returns,
                    false AS signs_or_submits_einvoices,
                    false AS publishes_reports,
                    false AS posts_journals,
                    false AS calls_taxservice,
                    false AS calls_external_services,
                    false AS calls_ai_models,
                    false AS production_ready,
                    now()::timestamp AS snapshot_at
                FROM runbook_rows
                LEFT JOIN l10n_am_oc_private_review_receipt_status receipt_status
                  ON receipt_status.bundle_id = runbook_rows.bundle_id
            )
        """)

    def action_open_evidence_placement(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Evidence Placement"),
            "res_model": "l10n_am_oc.private.evidence.placement",
            "view_mode": "list,form",
            "target": "current",
            "domain": [("bundle_id", "=", self.bundle_id)],
        }

    def _blocked_gate_names(self):
        self.ensure_one()
        return [
            gate.strip()
            for gate in (self.blocked_gate_text or "").split(",")
            if gate.strip()
        ]

    def action_open_remaining_blockers(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Remaining Blocker Resolution"),
            "res_model": "l10n_am_oc.remaining.blocker.resolution",
            "view_mode": "list,form",
            "target": "current",
            "domain": [("gate_name", "in", self._blocked_gate_names())],
            "context": {"search_default_blocked": 1},
        }

    def action_open_cutover_phase(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Production Cutover Rehearsal Queue"),
            "res_model": "l10n_am_oc.production.cutover.rehearsal.queue",
            "view_mode": "list,form",
            "target": "current",
            "domain": [("bundle_id", "=", self.bundle_id)],
        }

    def action_open_receipt_status(self):
        self.ensure_one()
        if self.receipt_status_row_id:
            return {
                "type": "ir.actions.act_window",
                "name": _("Private Review Receipt Status"),
                "res_model": "l10n_am_oc.private.review.receipt.status",
                "res_id": self.receipt_status_row_id.id,
                "view_mode": "form",
                "target": "current",
            }
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Review Receipt Status"),
            "res_model": "l10n_am_oc.private.review.receipt.status",
            "view_mode": "list,form",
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


class ArmeniaGoalRecommendedAnswer(models.Model):
    _name = "l10n_am_oc.goal.recommended.answer"
    _description = "Armenia Goal Recommended Answer"
    _order = "sequence, key, id"

    sequence = fields.Integer(default=10, readonly=True)
    key = fields.Char(required=True, readonly=True)
    question = fields.Text(required=True, readonly=True)
    recommended_answer = fields.Text(required=True, readonly=True)
    answer_status = fields.Selection(
        [
            ("development_answer_accepted", "Development answer accepted"),
            (
                "development_answer_accepted_activation_blocked",
                "Development answer accepted, activation blocked",
            ),
            (
                "development_answer_accepted_private_data_blocked",
                "Development answer accepted, private data blocked",
            ),
            (
                "development_answer_accepted_code_import_blocked",
                "Development answer accepted, code import blocked",
            ),
            (
                "review_ready_regulated_approval_blocked",
                "Review ready, regulated approval blocked",
            ),
            (
                "metadata_only_answer_accepted_crawl_blocked",
                "Metadata-only answer accepted, crawl blocked",
            ),
            (
                "contract_review_ready_runtime_blocked",
                "Contract review ready, runtime blocked",
            ),
            (
                "selected_dataset_private_evidence_blocked",
                "Selected dataset, private evidence blocked",
            ),
            ("metadata_only_answer_accepted", "Metadata-only answer accepted"),
            ("not_complete_production_blocked", "Not complete, production blocked"),
        ],
        required=True,
        readonly=True,
    )
    residual_gate = fields.Char(readonly=True)
    evidence_gate_text = fields.Text(readonly=True)
    evidence_gate_count = fields.Integer(readonly=True)
    evidence_pass_count = fields.Integer(readonly=True)
    evidence_blocked_count = fields.Integer(readonly=True)
    evidence_missing_count = fields.Integer(readonly=True)
    safe_evidence_statuses = fields.Boolean(readonly=True)
    recommended_answer_filled = fields.Boolean(readonly=True)
    production_blocker_count = fields.Integer(readonly=True)
    packet_path = fields.Char(readonly=True)
    sync_path = fields.Char(readonly=True)
    safety_message = fields.Text(readonly=True)
    stores_private_evidence = fields.Boolean(readonly=True)
    stores_private_receipt_values = fields.Boolean(readonly=True)
    stores_source_rows = fields.Boolean(readonly=True)
    stores_amounts = fields.Boolean(readonly=True)
    stores_credentials = fields.Boolean(readonly=True)
    stores_certificates = fields.Boolean(readonly=True)
    stores_private_keys = fields.Boolean(readonly=True)
    creates_odoo_record = fields.Boolean(readonly=True)
    clears_owner_gate = fields.Boolean(readonly=True)
    approves_chart = fields.Boolean(readonly=True)
    approves_tax_mapping = fields.Boolean(readonly=True)
    imports_files = fields.Boolean(readonly=True)
    posts_journals = fields.Boolean(readonly=True)
    files_tax_returns = fields.Boolean(readonly=True)
    signs_or_submits_einvoices = fields.Boolean(readonly=True)
    calls_taxservice = fields.Boolean(readonly=True)
    calls_external_services = fields.Boolean(readonly=True)
    crawls_sources = fields.Boolean(readonly=True)
    indexes_sources = fields.Boolean(readonly=True)
    calls_ai_models = fields.Boolean(readonly=True)
    production_ready = fields.Boolean(readonly=True)

    @api.constrains(
        "recommended_answer",
        "recommended_answer_filled",
        "evidence_gate_count",
        "evidence_pass_count",
        "evidence_blocked_count",
        "evidence_missing_count",
        "safe_evidence_statuses",
        "production_ready",
        "stores_private_evidence",
        "stores_private_receipt_values",
        "stores_source_rows",
        "stores_amounts",
        "stores_credentials",
        "stores_certificates",
        "stores_private_keys",
        "creates_odoo_record",
        "clears_owner_gate",
        "approves_chart",
        "approves_tax_mapping",
        "imports_files",
        "posts_journals",
        "files_tax_returns",
        "signs_or_submits_einvoices",
        "calls_taxservice",
        "calls_external_services",
        "crawls_sources",
        "indexes_sources",
        "calls_ai_models",
    )
    def _check_goal_recommended_answer_safety(self):
        for answer in self:
            if not (answer.recommended_answer or "").strip():
                raise ValidationError(_("Goal recommended answers cannot be blank."))
            if not answer.recommended_answer_filled:
                raise ValidationError(_("Goal recommended answer rows must be marked filled."))
            if (
                answer.evidence_pass_count < 0
                or answer.evidence_blocked_count < 0
                or answer.evidence_missing_count < 0
                or answer.evidence_gate_count < 0
            ):
                raise ValidationError(_("Goal evidence counters cannot be negative."))
            if (
                answer.evidence_pass_count
                + answer.evidence_blocked_count
                + answer.evidence_missing_count
                > answer.evidence_gate_count
            ):
                raise ValidationError(_("Goal evidence counters exceed the declared gate count."))
            if answer.safe_evidence_statuses and answer.evidence_missing_count:
                raise ValidationError(_("Safe goal evidence cannot have missing gates."))
            if answer.production_ready:
                raise ValidationError(_("Goal recommended answers are review-only and not production-ready."))
            if (
                answer.stores_private_evidence
                or answer.stores_private_receipt_values
                or answer.stores_source_rows
                or answer.stores_amounts
                or answer.stores_credentials
                or answer.stores_certificates
                or answer.stores_private_keys
                or answer.creates_odoo_record
                or answer.clears_owner_gate
                or answer.approves_chart
                or answer.approves_tax_mapping
                or answer.imports_files
                or answer.posts_journals
                or answer.files_tax_returns
                or answer.signs_or_submits_einvoices
                or answer.calls_taxservice
                or answer.calls_external_services
                or answer.crawls_sources
                or answer.indexes_sources
                or answer.calls_ai_models
            ):
                raise ValidationError(
                    _("Goal recommended answer rows cannot enable private, external, or production actions.")
                )


class ArmeniaGithubProductResearchBacklog(models.Model):
    _name = "l10n_am_oc.github.product.research.backlog"
    _description = "Armenia GitHub Product Research Backlog"
    _order = "sequence, key, id"

    sequence = fields.Integer(default=10, readonly=True)
    key = fields.Char(required=True, readonly=True)
    priority = fields.Selection(
        [
            ("high", "High"),
            ("medium", "Medium"),
        ],
        required=True,
        readonly=True,
    )
    research_status = fields.Char(required=True, readonly=True)
    implementation_lane = fields.Char(required=True, readonly=True)
    target_module_text = fields.Text(required=True, readonly=True)
    target_module_count = fields.Integer(readonly=True)
    recommendation = fields.Text(required=True, readonly=True)
    safe_next_action = fields.Text(required=True, readonly=True)
    evidence_source_text = fields.Text(readonly=True)
    goal_answer_key = fields.Char(readonly=True)
    catalog_path = fields.Char(readonly=True)
    high_priority = fields.Boolean(readonly=True)
    safe_evidence_statuses = fields.Boolean(readonly=True)
    metadata_only = fields.Boolean(readonly=True)
    review_only = fields.Boolean(readonly=True)
    development_candidate = fields.Boolean(readonly=True)
    blocked_by_regulated_review = fields.Boolean(readonly=True)
    blocked_by_contract_review = fields.Boolean(readonly=True)
    comparison_only = fields.Boolean(readonly=True)
    future_module_candidate = fields.Boolean(readonly=True)
    production_ready = fields.Boolean(readonly=True)
    stores_private_source = fields.Boolean(readonly=True)
    stores_private_evidence = fields.Boolean(readonly=True)
    stores_source_rows = fields.Boolean(readonly=True)
    stores_amounts = fields.Boolean(readonly=True)
    stores_credentials = fields.Boolean(readonly=True)
    stores_certificates = fields.Boolean(readonly=True)
    stores_private_keys = fields.Boolean(readonly=True)
    copies_external_code = fields.Boolean(readonly=True)
    imports_external_code = fields.Boolean(readonly=True)
    creates_runtime_records = fields.Boolean(readonly=True)
    mutates_odoo_records = fields.Boolean(readonly=True)
    clears_owner_gate = fields.Boolean(readonly=True)
    approves_chart = fields.Boolean(readonly=True)
    approves_tax_mapping = fields.Boolean(readonly=True)
    imports_files = fields.Boolean(readonly=True)
    posts_journals = fields.Boolean(readonly=True)
    files_tax_returns = fields.Boolean(readonly=True)
    signs_or_submits_einvoices = fields.Boolean(readonly=True)
    connects_to_mcp = fields.Boolean(readonly=True)
    connects_to_taxservice = fields.Boolean(readonly=True)
    calls_external_services = fields.Boolean(readonly=True)
    crawls_sources = fields.Boolean(readonly=True)
    indexes_sources = fields.Boolean(readonly=True)
    calls_ai_models = fields.Boolean(readonly=True)

    @api.constrains(
        "key",
        "priority",
        "research_status",
        "implementation_lane",
        "target_module_text",
        "target_module_count",
        "recommendation",
        "safe_next_action",
        "high_priority",
        "safe_evidence_statuses",
        "metadata_only",
        "review_only",
        "production_ready",
        "stores_private_source",
        "stores_private_evidence",
        "stores_source_rows",
        "stores_amounts",
        "stores_credentials",
        "stores_certificates",
        "stores_private_keys",
        "copies_external_code",
        "imports_external_code",
        "creates_runtime_records",
        "mutates_odoo_records",
        "clears_owner_gate",
        "approves_chart",
        "approves_tax_mapping",
        "imports_files",
        "posts_journals",
        "files_tax_returns",
        "signs_or_submits_einvoices",
        "connects_to_mcp",
        "connects_to_taxservice",
        "calls_external_services",
        "crawls_sources",
        "indexes_sources",
        "calls_ai_models",
    )
    def _check_github_product_research_backlog_safety(self):
        for row in self:
            if not (row.key or "").strip():
                raise ValidationError(_("GitHub product research rows must have a key."))
            if not (row.research_status or "").strip():
                raise ValidationError(_("GitHub product research rows must have a status."))
            if not (row.implementation_lane or "").strip():
                raise ValidationError(_("GitHub product research rows must have an implementation lane."))
            if not (row.target_module_text or "").strip():
                raise ValidationError(_("GitHub product research rows must name target modules."))
            if row.target_module_count < 1:
                raise ValidationError(_("GitHub product research rows must target at least one module."))
            if not (row.recommendation or "").strip():
                raise ValidationError(_("GitHub product research rows must have a recommendation."))
            if not (row.safe_next_action or "").strip():
                raise ValidationError(_("GitHub product research rows must have a safe next action."))
            if (row.priority == "high") != bool(row.high_priority):
                raise ValidationError(_("GitHub product research high-priority flags must match priority."))
            if not row.safe_evidence_statuses or not row.metadata_only or not row.review_only:
                raise ValidationError(_("GitHub product research rows must remain safe, metadata-only, and review-only."))
            if row.production_ready:
                raise ValidationError(_("GitHub product research rows are not production-ready gate clearances."))
            if (
                row.stores_private_source
                or row.stores_private_evidence
                or row.stores_source_rows
                or row.stores_amounts
                or row.stores_credentials
                or row.stores_certificates
                or row.stores_private_keys
                or row.copies_external_code
                or row.imports_external_code
                or row.creates_runtime_records
                or row.mutates_odoo_records
                or row.clears_owner_gate
                or row.approves_chart
                or row.approves_tax_mapping
                or row.imports_files
                or row.posts_journals
                or row.files_tax_returns
                or row.signs_or_submits_einvoices
                or row.connects_to_mcp
                or row.connects_to_taxservice
                or row.calls_external_services
                or row.crawls_sources
                or row.indexes_sources
                or row.calls_ai_models
            ):
                raise ValidationError(
                    _("GitHub product research rows cannot copy code, store private data, or enable runtime actions.")
                )

    def action_open_goal_recommended_answer(self):
        self.ensure_one()
        if self.goal_answer_key:
            goal = self.env["l10n_am_oc.goal.recommended.answer"].search(
                [("key", "=", self.goal_answer_key)],
                limit=1,
            )
            if goal:
                return {
                    "type": "ir.actions.act_window",
                    "name": _("Goal Recommended Answer"),
                    "res_model": "l10n_am_oc.goal.recommended.answer",
                    "res_id": goal.id,
                    "view_mode": "form",
                    "target": "current",
                }
        return {
            "type": "ir.actions.act_window",
            "name": _("Goal Recommended Answers"),
            "res_model": "l10n_am_oc.goal.recommended.answer",
            "view_mode": "list,form",
            "target": "current",
            "domain": [("key", "=", self.goal_answer_key or "")],
        }

    def action_open_opening_statement_cases(self):
        self.ensure_one()
        if self.key != "external_finance_opening_balance_and_statement_cases":
            raise UserError(_("Opening/statement cases are only linked to the external-finance research row."))
        return {
            "type": "ir.actions.act_window",
            "name": _("External Opening and Statement Cases"),
            "res_model": "l10n_am.external.opening.statement.case",
            "view_mode": "list,form",
            "target": "current",
            "domain": [("key", "in", [
                "armenian_tb_opening_current_assets",
                "armenian_tb_opening_current_liabilities",
                "one_c_gl_income_activity",
                "uae_gl_expense_activity",
                "generic_balance_sheet_consumer",
                "generic_profit_loss_consumer",
                "one_c_ratio_trend_consumer",
                "uae_dashboard_consumer",
            ])],
        }

    def action_open_identity_validation_rules(self):
        self.ensure_one()
        if self.key != "hhvh_phone_region_identity_validators":
            raise UserError(_("Identity validation rules are only linked to the HHVH/phone research row."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Armenia Identity Validation Rules"),
            "res_model": "l10n_am.identity.validation.rule",
            "view_mode": "list,form",
            "target": "current",
            "domain": [("validator_kind", "in", [
                "taxpayer_id",
                "phone_e164",
                "phone_fixed_region",
                "phone_mobile",
            ])],
        }

    def action_open_hayhashvapah_contract_evidence(self):
        self.ensure_one()
        if self.key not in (
            "einvoice_schema_and_line_consistency",
            "hayhashvapah_mcp_exact_contract_pin",
            "connector_config_vault_safety_alignment",
        ):
            raise UserError(_("HayHashvapah contract evidence is only linked to connector and e-invoice research rows."))
        return {
            "type": "ir.actions.act_window",
            "name": _("HayHashvapah MCP Contract Evidence"),
            "res_model": "l10n_am.einvoice.mcp.profile",
            "view_mode": "list,form",
            "target": "current",
            "domain": [("mode", "in", ["disabled", "dry_run"])],
        }

    def action_open_external_adapter_contracts(self):
        self.ensure_one()
        if self.key not in (
            "external_finance_opening_balance_and_statement_cases",
            "connector_config_vault_safety_alignment",
        ):
            raise UserError(_("External adapter contracts are only linked to external-finance research rows."))
        return {
            "type": "ir.actions.act_window",
            "name": _("External Finance Adapter Contracts"),
            "res_model": "l10n_am.external.adapter.contract",
            "view_mode": "list,form",
            "target": "current",
            "domain": [("source_family", "in", [
                "armenian_software",
                "one_c",
                "uae",
                "generic",
            ])],
        }


class ArmeniaObjectiveCompletionGap(models.Model):
    _name = "l10n_am_oc.objective.completion.gap"
    _description = "Armenia Objective Completion Gap"
    _order = "sequence, key, id"

    sequence = fields.Integer(default=10, readonly=True)
    key = fields.Char(required=True, readonly=True)
    label = fields.Char(required=True, readonly=True)
    objective_text = fields.Text(required=True, readonly=True)
    completion_standard = fields.Text(required=True, readonly=True)
    completion_status = fields.Selection(
        [
            ("complete_for_development", "Complete for development"),
            (
                "development_ready_production_blocked",
                "Development ready, production blocked",
            ),
            ("incomplete", "Incomplete"),
        ],
        required=True,
        readonly=True,
    )
    proof_gate_text = fields.Text(readonly=True)
    production_blocker_gate_text = fields.Text(readonly=True)
    proof_gate_count = fields.Integer(readonly=True)
    proof_gate_pass_count = fields.Integer(readonly=True)
    production_blocker_gate_count = fields.Integer(readonly=True)
    active_production_blocker_count = fields.Integer(readonly=True)
    safe_evidence_statuses = fields.Boolean(readonly=True)
    development_complete = fields.Boolean(readonly=True)
    production_blocked = fields.Boolean(readonly=True)
    production_ready = fields.Boolean(readonly=True)
    packet_path = fields.Char(readonly=True)
    sync_path = fields.Char(readonly=True)
    safety_message = fields.Text(readonly=True)
    stores_private_evidence = fields.Boolean(readonly=True)
    stores_private_receipt_values = fields.Boolean(readonly=True)
    stores_source_rows = fields.Boolean(readonly=True)
    stores_amounts = fields.Boolean(readonly=True)
    stores_credentials = fields.Boolean(readonly=True)
    stores_certificates = fields.Boolean(readonly=True)
    stores_private_keys = fields.Boolean(readonly=True)
    creates_odoo_record = fields.Boolean(readonly=True)
    clears_owner_gate = fields.Boolean(readonly=True)
    approves_chart = fields.Boolean(readonly=True)
    approves_tax_mapping = fields.Boolean(readonly=True)
    imports_files = fields.Boolean(readonly=True)
    publishes_reports = fields.Boolean(readonly=True)
    posts_journals = fields.Boolean(readonly=True)
    files_tax_returns = fields.Boolean(readonly=True)
    signs_or_submits_einvoices = fields.Boolean(readonly=True)
    calls_taxservice = fields.Boolean(readonly=True)
    calls_external_services = fields.Boolean(readonly=True)
    crawls_sources = fields.Boolean(readonly=True)
    indexes_sources = fields.Boolean(readonly=True)
    calls_ai_models = fields.Boolean(readonly=True)

    @api.constrains(
        "label",
        "objective_text",
        "completion_standard",
        "completion_status",
        "proof_gate_count",
        "proof_gate_pass_count",
        "production_blocker_gate_count",
        "active_production_blocker_count",
        "safe_evidence_statuses",
        "development_complete",
        "production_blocked",
        "production_ready",
        "stores_private_evidence",
        "stores_private_receipt_values",
        "stores_source_rows",
        "stores_amounts",
        "stores_credentials",
        "stores_certificates",
        "stores_private_keys",
        "creates_odoo_record",
        "clears_owner_gate",
        "approves_chart",
        "approves_tax_mapping",
        "imports_files",
        "publishes_reports",
        "posts_journals",
        "files_tax_returns",
        "signs_or_submits_einvoices",
        "calls_taxservice",
        "calls_external_services",
        "crawls_sources",
        "indexes_sources",
        "calls_ai_models",
    )
    def _check_objective_completion_gap_safety(self):
        for row in self:
            if not (row.label or "").strip():
                raise ValidationError(_("Objective completion rows must have a label."))
            if not (row.objective_text or "").strip():
                raise ValidationError(_("Objective completion rows must have objective text."))
            if not (row.completion_standard or "").strip():
                raise ValidationError(_("Objective completion rows must have a completion standard."))
            if row.proof_gate_count < 0 or row.proof_gate_pass_count < 0:
                raise ValidationError(_("Objective proof counters cannot be negative."))
            if row.production_blocker_gate_count < 0 or row.active_production_blocker_count < 0:
                raise ValidationError(_("Objective blocker counters cannot be negative."))
            if row.proof_gate_pass_count > row.proof_gate_count:
                raise ValidationError(_("Objective proof passes cannot exceed proof gates."))
            if row.active_production_blocker_count > row.production_blocker_gate_count:
                raise ValidationError(_("Active blockers cannot exceed declared blocker gates."))
            if row.safe_evidence_statuses and row.proof_gate_pass_count != row.proof_gate_count:
                raise ValidationError(_("Safe objective evidence requires all proof gates to pass."))
            if row.completion_status == "complete_for_development":
                if not row.development_complete or row.production_blocked or row.active_production_blocker_count:
                    raise ValidationError(_("Development-complete objective rows cannot carry active production blockers."))
            if row.completion_status == "development_ready_production_blocked":
                if not row.development_complete or not row.production_blocked or not row.active_production_blocker_count:
                    raise ValidationError(_("Production-blocked objective rows must remain development-complete and blocked."))
            if row.completion_status == "incomplete" and row.development_complete:
                raise ValidationError(_("Incomplete objective rows cannot be marked development-complete."))
            if row.production_ready:
                raise ValidationError(_("Objective completion rows are not production-ready gate clearances."))
            if (
                row.stores_private_evidence
                or row.stores_private_receipt_values
                or row.stores_source_rows
                or row.stores_amounts
                or row.stores_credentials
                or row.stores_certificates
                or row.stores_private_keys
                or row.creates_odoo_record
                or row.clears_owner_gate
                or row.approves_chart
                or row.approves_tax_mapping
                or row.imports_files
                or row.publishes_reports
                or row.posts_journals
                or row.files_tax_returns
                or row.signs_or_submits_einvoices
                or row.calls_taxservice
                or row.calls_external_services
                or row.crawls_sources
                or row.indexes_sources
                or row.calls_ai_models
            ):
                raise ValidationError(
                    _("Objective completion rows cannot enable private, external, or production actions.")
                )

    def _production_blocker_gates(self):
        self.ensure_one()
        gates = []
        for part in (self.production_blocker_gate_text or "").split(","):
            gate = part.strip().split("=", 1)[0].strip()
            if gate:
                gates.append(gate)
        return gates

    def _private_review_bundle_ids(self):
        self.ensure_one()
        bundle_ids = []
        for gate in self._production_blocker_gates():
            if gate == "chart_accountant_approval_gate":
                bundle_ids.append("accountant_chart_approval_bundle")
            elif gate == "tax_report_cpa_approval_gate":
                bundle_ids.append("cpa_src_tax_and_e_invoice_approval_bundle")
            elif gate.startswith("external_finance_"):
                bundle_ids.append("armosphera_current_tb_gl_bundle")
        return list(dict.fromkeys(bundle_ids))

    def _goal_answer_keys(self):
        self.ensure_one()
        return {
            "latest_odoo_community_and_addable_modules": [
                "odoo_base_and_latest_channel",
                "addable_module_scope",
            ],
            "separate_updateable_localization_modules": [
                "separate_updateable_localization",
            ],
            "development_installation": [
                "odoo_base_and_latest_channel",
                "separate_updateable_localization",
            ],
            "armenian_numbered_chart_replacement": [
                "armenian_numbered_chart",
            ],
            "tax_einvoice_hayhashvapah_taxservice": [
                "hayhashvapah_taxservice_connector",
            ],
            "community_rag_ai_copilot": [
                "ai_copilot_path",
            ],
            "armenian_rag_source_plan": [
                "rag_source_policy",
            ],
            "external_tb_gl_source_of_record": [
                "external_finance_substitute_accounting",
                "armosphera_first_dataset",
            ],
            "reference_localization_and_product_research": [
                "samstep74_armosphera_product_research",
                "addable_module_scope",
            ],
            "recommended_questions_and_answers": [
                "private_evidence_and_answer_storage",
                "production_go_no_go",
            ],
            "completion_handoff_and_blocker_evidence": [
                "production_go_no_go",
                "private_evidence_and_answer_storage",
            ],
        }.get(self.key, [])

    def _github_product_research_keys(self):
        self.ensure_one()
        return {
            "armenian_numbered_chart_replacement": [
                "chart_validator_parity",
            ],
            "tax_einvoice_hayhashvapah_taxservice": [
                "einvoice_schema_and_line_consistency",
                "hayhashvapah_mcp_exact_contract_pin",
                "connector_config_vault_safety_alignment",
            ],
            "external_tb_gl_source_of_record": [
                "external_finance_opening_balance_and_statement_cases",
                "connector_config_vault_safety_alignment",
            ],
            "reference_localization_and_product_research": [
                "erp_hy_product_surface_backlog",
                "frappe_app_separation_to_odoo_addons",
                "uae_and_ru_sibling_comparative_patterns",
                "cross_repo_sync_and_artifact_sweeps",
            ],
        }.get(self.key, [])

    def action_open_goal_answers(self):
        self.ensure_one()
        keys = self._goal_answer_keys()
        return {
            "type": "ir.actions.act_window",
            "name": _("Goal Recommended Answers"),
            "res_model": "l10n_am_oc.goal.recommended.answer",
            "view_mode": "list,form",
            "target": "current",
            "domain": [("key", "in", keys)] if keys else [],
        }

    def action_open_remaining_blockers(self):
        self.ensure_one()
        gates = self._production_blocker_gates()
        return {
            "type": "ir.actions.act_window",
            "name": _("Remaining Blocker Resolution"),
            "res_model": "l10n_am_oc.remaining.blocker.resolution",
            "view_mode": "list,form",
            "target": "current",
            "domain": [("gate_name", "in", gates)] if gates else [],
        }

    def action_open_private_review_runbook(self):
        self.ensure_one()
        bundle_ids = self._private_review_bundle_ids()
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Review Runbook"),
            "res_model": "l10n_am_oc.private.review.runbook",
            "view_mode": "list,form",
            "target": "current",
            "domain": [("bundle_id", "in", bundle_ids)] if bundle_ids else [],
        }

    def action_open_private_evidence_placement(self):
        self.ensure_one()
        bundle_ids = self._private_review_bundle_ids()
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Evidence Placement"),
            "res_model": "l10n_am_oc.private.evidence.placement",
            "view_mode": "list,form",
            "target": "current",
            "domain": [("bundle_id", "in", bundle_ids)] if bundle_ids else [],
        }

    def action_open_cutover_phase(self):
        self.ensure_one()
        bundle_ids = self._private_review_bundle_ids()
        domain = [("bundle_id", "in", bundle_ids)] if bundle_ids else []
        if self.key == "completion_handoff_and_blocker_evidence":
            domain = [("phase_key", "=", "final_completion_audit")]
        return {
            "type": "ir.actions.act_window",
            "name": _("Production Cutover Phase"),
            "res_model": "l10n_am_oc.production.cutover.rehearsal.queue",
            "view_mode": "list,form",
            "target": "current",
            "domain": domain,
        }

    def action_open_github_product_research(self):
        self.ensure_one()
        keys = self._github_product_research_keys()
        return {
            "type": "ir.actions.act_window",
            "name": _("GitHub Product Research Backlog"),
            "res_model": "l10n_am_oc.github.product.research.backlog",
            "view_mode": "list,form",
            "target": "current",
            "domain": [("key", "in", keys)] if keys else [],
        }


class ArmeniaRemainingBlockerResolution(models.Model):
    _name = "l10n_am_oc.remaining.blocker.resolution"
    _description = "Armenia Remaining Blocker Resolution"
    _order = "sequence, gate_name, id"

    sequence = fields.Integer(default=10, readonly=True)
    gate_name = fields.Char(required=True, readonly=True)
    category = fields.Selection(
        [
            ("accountant_chart_approval", "Accountant chart approval"),
            ("cpa_tax_einvoice_approval", "CPA/SRC tax and e-invoice approval"),
            ("private_external_tb_gl_data", "Private external TB/GL data"),
        ],
        required=True,
        readonly=True,
    )
    category_label = fields.Char(required=True, readonly=True)
    current_status = fields.Selection(
        [
            ("blocked", "Blocked"),
            ("resolved", "Resolved"),
        ],
        required=True,
        readonly=True,
    )
    current_detail = fields.Text(readonly=True)
    owner_question = fields.Text(required=True, readonly=True)
    recommended_answer = fields.Text(required=True, readonly=True)
    required_private_evidence_text = fields.Text(readonly=True)
    required_private_evidence_count = fields.Integer(readonly=True)
    public_artifacts_to_refresh_text = fields.Text(readonly=True)
    public_artifact_count = fields.Integer(readonly=True)
    odoo_actions_or_views_text = fields.Text(readonly=True)
    odoo_action_count = fields.Integer(readonly=True)
    verification_gate_to_clear = fields.Char(required=True, readonly=True)
    forbidden_until_cleared_text = fields.Text(readonly=True)
    forbidden_action_count = fields.Integer(readonly=True)
    ready_for_operator_handoff = fields.Boolean(readonly=True)
    regulated_approval_required = fields.Boolean(readonly=True)
    private_data_required = fields.Boolean(readonly=True)
    can_be_answered_by_sam_delegated_recommendation = fields.Boolean(readonly=True)
    can_clear_without_private_or_regulated_approval = fields.Boolean(readonly=True)
    production_ready = fields.Boolean(readonly=True)
    packet_path = fields.Char(readonly=True)
    sync_path = fields.Char(readonly=True)
    safety_message = fields.Text(readonly=True)
    external_consumer_proof_required = fields.Boolean(
        compute="_compute_external_consumer_proof",
        readonly=True,
    )
    external_consumer_proof_row_count = fields.Integer(
        compute="_compute_external_consumer_proof",
        readonly=True,
    )
    external_consumer_proof_expected_row_count = fields.Integer(
        compute="_compute_external_consumer_proof",
        readonly=True,
    )
    external_consumer_proof_current_row_count = fields.Integer(
        compute="_compute_external_consumer_proof",
        readonly=True,
    )
    external_consumer_proof_missing_row_count = fields.Integer(
        compute="_compute_external_consumer_proof",
        readonly=True,
    )
    external_consumer_proof_available_count = fields.Integer(
        compute="_compute_external_consumer_proof",
        readonly=True,
    )
    external_consumer_proof_status_text = fields.Text(
        compute="_compute_external_consumer_proof",
        readonly=True,
    )
    external_consumer_proof_safe = fields.Boolean(
        compute="_compute_external_consumer_proof",
        readonly=True,
    )
    stores_private_evidence = fields.Boolean(readonly=True)
    stores_private_receipt_values = fields.Boolean(readonly=True)
    stores_source_rows = fields.Boolean(readonly=True)
    stores_amounts = fields.Boolean(readonly=True)
    stores_credentials = fields.Boolean(readonly=True)
    stores_certificates = fields.Boolean(readonly=True)
    stores_private_keys = fields.Boolean(readonly=True)
    creates_odoo_record = fields.Boolean(readonly=True)
    clears_owner_gate = fields.Boolean(readonly=True)
    approves_chart = fields.Boolean(readonly=True)
    approves_tax_mapping = fields.Boolean(readonly=True)
    imports_files = fields.Boolean(readonly=True)
    publishes_reports = fields.Boolean(readonly=True)
    posts_journals = fields.Boolean(readonly=True)
    files_tax_returns = fields.Boolean(readonly=True)
    signs_or_submits_einvoices = fields.Boolean(readonly=True)
    calls_taxservice = fields.Boolean(readonly=True)
    calls_external_services = fields.Boolean(readonly=True)
    crawls_sources = fields.Boolean(readonly=True)
    indexes_sources = fields.Boolean(readonly=True)
    calls_ai_models = fields.Boolean(readonly=True)

    def _compute_external_consumer_proof(self):
        proof_model = self.env["l10n_am.external.reporting.consumer.proof.line"]
        if getattr(self.env.registry, "ready", False):
            _ensure_sql_view(self.env, "l10n_am.external.reporting.consumer.proof.line")

        external_rows = self.filtered(lambda row: row.category == "private_external_tb_gl_data")
        grouped = {}
        if external_rows:
            proof_rows = proof_model.search([("gate_name", "in", external_rows.mapped("gate_name"))])
            for proof in proof_rows:
                grouped.setdefault(proof.gate_name, []).append(proof)

        for row in self:
            proofs = grouped.get(row.gate_name, [])
            row.external_consumer_proof_required = row.category == "private_external_tb_gl_data"
            row.external_consumer_proof_row_count = len(proofs)
            row.external_consumer_proof_expected_row_count = sum(
                proof.expected_row_count for proof in proofs
            )
            row.external_consumer_proof_current_row_count = sum(
                proof.current_row_count for proof in proofs
            )
            row.external_consumer_proof_missing_row_count = sum(
                proof.missing_row_count for proof in proofs
            )
            row.external_consumer_proof_available_count = sum(
                1 for proof in proofs if proof.proof_available
            )
            row.external_consumer_proof_status_text = "\n".join(
                "%s: %s (%s/%s, missing %s)"
                % (
                    proof.proof_key,
                    proof.proof_status,
                    proof.current_row_count,
                    proof.expected_row_count,
                    proof.missing_row_count,
                )
                for proof in proofs
            )
            row.external_consumer_proof_safe = not any(
                proof.can_clear_gate_from_proof
                or proof.production_ready
                or proof.stores_private_file_paths
                or proof.stores_private_file_names
                or proof.stores_private_hashes
                or proof.stores_source_rows
                or proof.stores_amounts_or_totals
                or proof.stores_credentials
                or proof.stores_certificates
                or proof.stores_private_keys
                or proof.imports_files
                or proof.confirms_batches
                or proof.publishes_reports
                or proof.posts_journals
                or proof.creates_odoo_accounting_records
                or proof.calls_external_services
                or proof.calls_ai_models
                or proof.clears_owner_gates
                for proof in proofs
            )

    @api.constrains(
        "gate_name",
        "category",
        "category_label",
        "current_status",
        "owner_question",
        "recommended_answer",
        "required_private_evidence_count",
        "public_artifact_count",
        "odoo_action_count",
        "verification_gate_to_clear",
        "forbidden_action_count",
        "ready_for_operator_handoff",
        "regulated_approval_required",
        "private_data_required",
        "can_be_answered_by_sam_delegated_recommendation",
        "can_clear_without_private_or_regulated_approval",
        "production_ready",
        "stores_private_evidence",
        "stores_private_receipt_values",
        "stores_source_rows",
        "stores_amounts",
        "stores_credentials",
        "stores_certificates",
        "stores_private_keys",
        "creates_odoo_record",
        "clears_owner_gate",
        "approves_chart",
        "approves_tax_mapping",
        "imports_files",
        "publishes_reports",
        "posts_journals",
        "files_tax_returns",
        "signs_or_submits_einvoices",
        "calls_taxservice",
        "calls_external_services",
        "crawls_sources",
        "indexes_sources",
        "calls_ai_models",
    )
    def _check_remaining_blocker_resolution_safety(self):
        for row in self:
            if not (row.gate_name or "").strip():
                raise ValidationError(_("Remaining blocker rows must have a gate name."))
            if not (row.category_label or "").strip():
                raise ValidationError(_("Remaining blocker rows must have a category label."))
            if not (row.owner_question or "").strip():
                raise ValidationError(_("Remaining blocker rows must have an owner question."))
            if not (row.recommended_answer or "").strip():
                raise ValidationError(_("Remaining blocker rows must have a recommended answer."))
            if row.gate_name != row.verification_gate_to_clear:
                raise ValidationError(_("Remaining blocker rows must target their own verification gate."))
            if (
                row.required_private_evidence_count < 1
                or row.public_artifact_count < 1
                or row.odoo_action_count < 1
                or row.forbidden_action_count < 1
            ):
                raise ValidationError(
                    _("Remaining blocker rows must keep evidence, artifact, action, and forbidden-action counts.")
                )
            if row.current_status == "blocked" and not row.ready_for_operator_handoff:
                raise ValidationError(_("Blocked remaining rows must be ready for operator handoff."))
            if row.category == "private_external_tb_gl_data":
                if not row.private_data_required or row.regulated_approval_required:
                    raise ValidationError(_("Private TB/GL rows must require private data only."))
            else:
                if not row.regulated_approval_required or row.private_data_required:
                    raise ValidationError(_("Chart and tax rows must require regulated approval only."))
            if row.can_be_answered_by_sam_delegated_recommendation:
                raise ValidationError(_("Remaining blockers cannot be cleared by delegated recommendations."))
            if row.can_clear_without_private_or_regulated_approval:
                raise ValidationError(_("Remaining blockers cannot clear without private or regulated approval."))
            if row.production_ready:
                raise ValidationError(_("Remaining blocker rows are not production-ready gate clearances."))
            if (
                row.stores_private_evidence
                or row.stores_private_receipt_values
                or row.stores_source_rows
                or row.stores_amounts
                or row.stores_credentials
                or row.stores_certificates
                or row.stores_private_keys
                or row.creates_odoo_record
                or row.clears_owner_gate
                or row.approves_chart
                or row.approves_tax_mapping
                or row.imports_files
                or row.publishes_reports
                or row.posts_journals
                or row.files_tax_returns
                or row.signs_or_submits_einvoices
                or row.calls_taxservice
                or row.calls_external_services
                or row.crawls_sources
                or row.indexes_sources
                or row.calls_ai_models
            ):
                raise ValidationError(
                    _("Remaining blocker rows cannot enable private, external, or production actions.")
                )

    def action_open_external_consumer_proofs(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("External Reporting Consumer Proofs"),
            "res_model": "l10n_am.external.reporting.consumer.proof.line",
            "view_mode": "list,form",
            "target": "current",
            "domain": [("gate_name", "=", self.gate_name)],
            "context": {"search_default_group_status": 1},
        }

    def _private_evidence_bundle_id(self):
        self.ensure_one()
        return {
            "accountant_chart_approval": "accountant_chart_approval_bundle",
            "cpa_tax_einvoice_approval": "cpa_src_tax_and_e_invoice_approval_bundle",
            "private_external_tb_gl_data": "armosphera_current_tb_gl_bundle",
        }[self.category]

    def action_open_required_review_surface(self):
        self.ensure_one()
        if self.category == "accountant_chart_approval":
            return {
                "type": "ir.actions.act_window",
                "name": _("Chart Approval Packets"),
                "res_model": "l10n_am.chart.approval.packet",
                "view_mode": "list,form",
                "target": "current",
            }
        if self.category == "cpa_tax_einvoice_approval":
            return {
                "type": "ir.actions.act_window",
                "name": _("Tax Report Mappings"),
                "res_model": "l10n_am.tax.report.mapping",
                "view_mode": "list,form",
                "target": "current",
                "domain": [("review_status", "=", "needs_cpa_review")],
            }
        return {
            "type": "ir.actions.act_window",
            "name": _("Current Data Action Plan"),
            "res_model": "l10n_am.external.reporting.current.data.action.line",
            "view_mode": "list,form",
            "target": "current",
            "domain": [("private_evidence_bundle_id", "=", self._private_evidence_bundle_id())],
        }

    def action_open_private_evidence_placement(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Evidence Placement"),
            "res_model": "l10n_am_oc.private.evidence.placement",
            "view_mode": "list,form",
            "target": "current",
            "domain": [("bundle_id", "=", self._private_evidence_bundle_id())],
        }

    def action_open_taxservice_contract_reviews(self):
        self.ensure_one()
        if self.category != "cpa_tax_einvoice_approval":
            raise UserError(_("TaxService contract reviews are only linked to CPA/SRC tax and e-invoice blockers."))
        return {
            "type": "ir.actions.act_window",
            "name": _("TaxService Contract Reviews"),
            "res_model": "l10n_am.einvoice.api.adapter.contract.review",
            "view_mode": "list,form",
            "target": "current",
        }


class ArmeniaRecommendedAnswerReviewQueue(models.Model):
    _name = "l10n_am_oc.recommended.answer.review.queue"
    _description = "Armenia Recommended Answer Review Queue"
    _auto = False
    _order = "sequence, id"

    sequence = fields.Integer(readonly=True)
    key = fields.Char(readonly=True)
    question = fields.Text(readonly=True)
    recommended_answer = fields.Text(readonly=True)
    answer_status = fields.Char(readonly=True)
    review_status = fields.Selection(
        [
            ("ready_for_development_review", "Ready for development review"),
            ("waiting_regulated_approval", "Waiting regulated approval"),
            ("waiting_private_tb_gl_evidence", "Waiting private TB/GL evidence"),
            ("waiting_contract_security_review", "Waiting contract/security review"),
            ("not_complete_production_blocked", "Not complete, production blocked"),
        ],
        readonly=True,
    )
    residual_gate = fields.Char(readonly=True)
    decision_key = fields.Char(readonly=True)
    goal_recommended_answer_id = fields.Many2one(
        "l10n_am_oc.goal.recommended.answer",
        readonly=True,
    )
    decision_board_id = fields.Many2one(
        "l10n_am_oc.decision.board",
        readonly=True,
    )
    recommended_answer_evidence_id = fields.Many2one(
        "l10n_am_oc.recommended.answer.evidence",
        readonly=True,
    )
    remaining_blocker_id = fields.Many2one(
        "l10n_am_oc.remaining.blocker.resolution",
        readonly=True,
    )
    private_receipt_status_id = fields.Many2one(
        "l10n_am_oc.private.review.receipt.status",
        readonly=True,
    )
    decision_board_status = fields.Char(readonly=True)
    decision_board_evidence_ready = fields.Boolean(readonly=True)
    decision_board_recommended_ready = fields.Boolean(readonly=True)
    recommended_answer_validation_path = fields.Char(readonly=True)
    blocker_status = fields.Char(readonly=True)
    required_private_evidence_count = fields.Integer(readonly=True)
    public_artifact_count = fields.Integer(readonly=True)
    odoo_action_count = fields.Integer(readonly=True)
    receipt_status = fields.Char(readonly=True)
    receipt_ready = fields.Boolean(readonly=True)
    missing_public_receipt_field_value_count = fields.Integer(readonly=True)
    selected_source_profile_id = fields.Many2one(
        "l10n_am.external.source.profile",
        readonly=True,
    )
    selected_canonical_export_request_id = fields.Many2one(
        "l10n_am.external.canonical.export.request",
        readonly=True,
    )
    selected_private_export_receipt_id = fields.Many2one(
        "l10n_am.external.private.export.receipt",
        readonly=True,
    )
    current_dataset_owner = fields.Char(readonly=True)
    current_dataset_receipt_status = fields.Char(readonly=True)
    current_dataset_next_action_code = fields.Char(readonly=True)
    current_dataset_required_file_count = fields.Integer(readonly=True)
    current_dataset_supplied_file_count = fields.Integer(readonly=True)
    current_dataset_missing_file_count = fields.Integer(readonly=True)
    current_dataset_request_line_count = fields.Integer(readonly=True)
    current_dataset_trial_balance_line_count = fields.Integer(readonly=True)
    current_dataset_general_ledger_line_count = fields.Integer(readonly=True)
    current_dataset_pending_file_line_count = fields.Integer(readonly=True)
    current_dataset_unsafe_line_count = fields.Integer(readonly=True)
    current_dataset_private_evidence_location = fields.Char(readonly=True)
    current_dataset_ready_for_guarded_import_review = fields.Boolean(readonly=True)
    current_dataset_can_clear_freshness_gate = fields.Boolean(readonly=True)
    current_dataset_can_post_journals = fields.Boolean(readonly=True)
    selected_current_dataset_bridge_ready = fields.Boolean(readonly=True)
    unsafe_selected_current_dataset_bridge = fields.Boolean(readonly=True)
    current_dataset_safety_message = fields.Text(readonly=True)
    evidence_gate_count = fields.Integer(readonly=True)
    evidence_pass_count = fields.Integer(readonly=True)
    evidence_blocked_count = fields.Integer(readonly=True)
    evidence_missing_count = fields.Integer(readonly=True)
    production_blocker_count = fields.Integer(readonly=True)
    safe_evidence_statuses = fields.Boolean(readonly=True)
    recommended_answer_filled = fields.Boolean(readonly=True)
    recommended_review_ready = fields.Boolean(readonly=True)
    requires_regulated_approval = fields.Boolean(readonly=True)
    requires_private_tb_gl_evidence = fields.Boolean(readonly=True)
    requires_contract_review = fields.Boolean(readonly=True)
    metadata_only = fields.Boolean(readonly=True)
    packet_path = fields.Char(readonly=True)
    sync_path = fields.Char(readonly=True)
    next_action = fields.Text(readonly=True)
    stores_answer_body = fields.Boolean(readonly=True)
    stores_private_evidence = fields.Boolean(readonly=True)
    stores_private_receipt_values = fields.Boolean(readonly=True)
    stores_source_rows = fields.Boolean(readonly=True)
    stores_amounts = fields.Boolean(readonly=True)
    stores_credentials = fields.Boolean(readonly=True)
    stores_certificates = fields.Boolean(readonly=True)
    stores_private_keys = fields.Boolean(readonly=True)
    creates_odoo_record = fields.Boolean(readonly=True)
    clears_owner_gate = fields.Boolean(readonly=True)
    approves_chart = fields.Boolean(readonly=True)
    approves_tax_mapping = fields.Boolean(readonly=True)
    imports_files = fields.Boolean(readonly=True)
    publishes_reports = fields.Boolean(readonly=True)
    posts_journals = fields.Boolean(readonly=True)
    files_tax_returns = fields.Boolean(readonly=True)
    signs_or_submits_einvoices = fields.Boolean(readonly=True)
    calls_taxservice = fields.Boolean(readonly=True)
    calls_external_services = fields.Boolean(readonly=True)
    crawls_sources = fields.Boolean(readonly=True)
    indexes_sources = fields.Boolean(readonly=True)
    calls_ai_models = fields.Boolean(readonly=True)
    can_clear_gate_from_queue = fields.Boolean(readonly=True)
    production_ready = fields.Boolean(readonly=True)
    snapshot_at = fields.Datetime(readonly=True)

    @api.constrains(
        "recommended_answer",
        "recommended_answer_filled",
        "evidence_gate_count",
        "evidence_pass_count",
        "evidence_blocked_count",
        "evidence_missing_count",
        "required_private_evidence_count",
        "public_artifact_count",
        "odoo_action_count",
        "safe_evidence_statuses",
        "recommended_review_ready",
        "can_clear_gate_from_queue",
        "production_ready",
        "selected_current_dataset_bridge_ready",
        "unsafe_selected_current_dataset_bridge",
        "current_dataset_required_file_count",
        "current_dataset_supplied_file_count",
        "current_dataset_missing_file_count",
        "current_dataset_request_line_count",
        "current_dataset_trial_balance_line_count",
        "current_dataset_general_ledger_line_count",
        "current_dataset_pending_file_line_count",
        "current_dataset_unsafe_line_count",
        "current_dataset_can_clear_freshness_gate",
        "current_dataset_can_post_journals",
        "stores_answer_body",
        "stores_private_evidence",
        "stores_private_receipt_values",
        "stores_source_rows",
        "stores_amounts",
        "stores_credentials",
        "stores_certificates",
        "stores_private_keys",
        "creates_odoo_record",
        "clears_owner_gate",
        "approves_chart",
        "approves_tax_mapping",
        "imports_files",
        "publishes_reports",
        "posts_journals",
        "files_tax_returns",
        "signs_or_submits_einvoices",
        "calls_taxservice",
        "calls_external_services",
        "crawls_sources",
        "indexes_sources",
        "calls_ai_models",
    )
    def _check_recommended_answer_review_queue_safety(self):
        for row in self:
            if not (row.recommended_answer or "").strip():
                raise ValidationError(_("Recommended answer review rows cannot be blank."))
            if not row.recommended_answer_filled:
                raise ValidationError(_("Recommended answer review rows must be filled."))
            if (
                row.evidence_gate_count < 0
                or row.evidence_pass_count < 0
                or row.evidence_blocked_count < 0
                or row.evidence_missing_count < 0
                or row.required_private_evidence_count < 0
                or row.public_artifact_count < 0
                or row.odoo_action_count < 0
                or row.current_dataset_required_file_count < 0
                or row.current_dataset_supplied_file_count < 0
                or row.current_dataset_missing_file_count < 0
                or row.current_dataset_request_line_count < 0
                or row.current_dataset_trial_balance_line_count < 0
                or row.current_dataset_general_ledger_line_count < 0
                or row.current_dataset_pending_file_line_count < 0
                or row.current_dataset_unsafe_line_count < 0
            ):
                raise ValidationError(_("Recommended answer review counters cannot be negative."))
            if row.evidence_pass_count + row.evidence_blocked_count + row.evidence_missing_count > row.evidence_gate_count:
                raise ValidationError(_("Recommended answer review evidence counters exceed gate count."))
            if row.selected_source_profile_id and (
                row.current_dataset_supplied_file_count + row.current_dataset_missing_file_count
                > row.current_dataset_required_file_count
            ):
                raise ValidationError(_("Selected dataset file counters exceed the required file count."))
            if row.safe_evidence_statuses and row.evidence_missing_count:
                raise ValidationError(_("Safe recommended review evidence cannot have missing gates."))
            if row.production_ready or row.can_clear_gate_from_queue:
                raise ValidationError(_("Recommended answer review rows cannot clear gates or mark production-ready."))
            if (
                row.unsafe_selected_current_dataset_bridge
                or row.current_dataset_can_clear_freshness_gate
                or row.current_dataset_can_post_journals
            ):
                raise ValidationError(_("Selected current dataset bridge cannot enable posting or gate clearing."))
            if (
                row.stores_answer_body
                or row.stores_private_evidence
                or row.stores_private_receipt_values
                or row.stores_source_rows
                or row.stores_amounts
                or row.stores_credentials
                or row.stores_certificates
                or row.stores_private_keys
                or row.creates_odoo_record
                or row.clears_owner_gate
                or row.approves_chart
                or row.approves_tax_mapping
                or row.imports_files
                or row.publishes_reports
                or row.posts_journals
                or row.files_tax_returns
                or row.signs_or_submits_einvoices
                or row.calls_taxservice
                or row.calls_external_services
                or row.crawls_sources
                or row.indexes_sources
                or row.calls_ai_models
            ):
                raise ValidationError(
                    _("Recommended answer review rows cannot store private data or enable runtime actions.")
                )

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        _ensure_sql_view(self.env, "l10n_am_oc.private.review.receipt.status")
        _ensure_sql_view(self.env, "l10n_am_oc.decision.board")
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_oc_recommended_answer_review_queue AS (
                WITH mapped AS (
                    SELECT
                        answer.*,
                        CASE answer.key
                            WHEN 'armenian_numbered_chart' THEN 'chart_approval'
                            WHEN 'ai_copilot_path' THEN 'enterprise_ai_path'
                            WHEN 'rag_source_policy' THEN 'rag_source_policy'
                            WHEN 'hayhashvapah_taxservice_connector' THEN 'hayhashvapah_mcp_connector_contract'
                            WHEN 'external_finance_substitute_accounting' THEN 'first_external_source'
                            WHEN 'armosphera_first_dataset' THEN 'first_external_source'
                            WHEN 'private_evidence_and_answer_storage' THEN 'answer_body_storage'
                            ELSE ''
                        END::varchar AS decision_key,
                        CASE answer.key
                            WHEN 'armenian_numbered_chart' THEN 'accountant_chart_approval_bundle'
                            WHEN 'hayhashvapah_taxservice_connector' THEN 'cpa_src_tax_and_e_invoice_approval_bundle'
                            WHEN 'external_finance_substitute_accounting' THEN 'armosphera_current_tb_gl_bundle'
                            WHEN 'armosphera_first_dataset' THEN 'armosphera_current_tb_gl_bundle'
                            ELSE ''
                        END::varchar AS private_bundle_id,
                        CASE
                            WHEN answer.key = 'production_go_no_go' THEN 'not_complete_production_blocked'
                            WHEN answer.key = 'hayhashvapah_taxservice_connector' THEN 'waiting_contract_security_review'
                            WHEN answer.answer_status = 'review_ready_regulated_approval_blocked' THEN 'waiting_regulated_approval'
                            WHEN answer.answer_status IN (
                                'development_answer_accepted_private_data_blocked',
                                'selected_dataset_private_evidence_blocked'
                            ) THEN 'waiting_private_tb_gl_evidence'
                            ELSE 'ready_for_development_review'
                        END::varchar AS review_status,
                        (
                            answer.answer_status = 'review_ready_regulated_approval_blocked'
                            OR answer.key = 'hayhashvapah_taxservice_connector'
                        ) AS requires_regulated_approval,
                        (
                            answer.answer_status IN (
                                'development_answer_accepted_private_data_blocked',
                                'selected_dataset_private_evidence_blocked'
                            )
                        ) AS requires_private_tb_gl_evidence,
                        (
                            answer.key IN (
                                'hayhashvapah_taxservice_connector',
                                'samstep74_armosphera_product_research'
                            )
                        ) AS requires_contract_review,
                        (
                            answer.answer_status IN (
                                'metadata_only_answer_accepted',
                                'metadata_only_answer_accepted_crawl_blocked'
                            )
                        ) AS metadata_only
                    FROM l10n_am_oc_goal_recommended_answer answer
                ),
                selected_profile AS (
                    SELECT profile.*
                    FROM l10n_am_external_source_profile profile
                    WHERE profile.active
                      AND profile.name = 'Armosphera LLC TB/GL export (source software pending)'
                      AND profile.current_dataset_owner = 'Armosphera LLC'
                      AND profile.source_family = 'armenian_software'
                      AND profile.import_mode = 'both'
                      AND profile.source_of_record_role = 'primary_external'
                ),
                selected_receipt AS (
                    SELECT *
                    FROM (
                        SELECT
                            receipt.*,
                            row_number() OVER (
                                PARTITION BY receipt.profile_id
                                ORDER BY receipt.id DESC
                            ) AS rank
                        FROM l10n_am_external_private_export_receipt receipt
                        JOIN selected_profile profile
                          ON profile.id = receipt.profile_id
                        WHERE receipt.active
                          AND receipt.dataset_owner = 'Armosphera LLC'
                          AND receipt.source_family = 'armenian_software'
                          AND receipt.import_mode = 'both'
                    ) ranked
                    WHERE rank = 1
                ),
                request_line_counts AS (
                    SELECT
                        line.receipt_id,
                        count(*)::integer AS request_line_count,
                        count(*) FILTER (WHERE line.import_kind = 'trial_balance')::integer AS trial_balance_line_count,
                        count(*) FILTER (WHERE line.import_kind = 'general_ledger')::integer AS general_ledger_line_count,
                        count(*) FILTER (WHERE line.slot_status = 'pending_private_export')::integer AS pending_file_line_count,
                        count(*) FILTER (
                            WHERE coalesce(line.reads_private_files, false)
                               OR coalesce(line.stores_full_private_paths, false)
                               OR coalesce(line.stores_private_file_names, false)
                               OR coalesce(line.stores_private_file_hashes, false)
                               OR coalesce(line.stores_source_rows, false)
                               OR coalesce(line.stores_row_values, false)
                               OR coalesce(line.stores_numeric_totals, false)
                               OR coalesce(line.stores_partner_names, false)
                               OR coalesce(line.creates_import_runs, false)
                               OR coalesce(line.creates_import_batches, false)
                               OR coalesce(line.creates_import_lines, false)
                               OR coalesce(line.can_import_now, false)
                               OR coalesce(line.can_clear_freshness_gate, false)
                               OR coalesce(line.can_publish_reports, false)
                               OR coalesce(line.can_post_journals, false)
                               OR coalesce(line.automatic_fetch_enabled, false)
                        )::integer AS unsafe_line_count
                    FROM l10n_am_external_private_export_request_line line
                    GROUP BY line.receipt_id
                ),
                selected_current_dataset AS (
                    SELECT
                        profile.id AS source_profile_id,
                        receipt.canonical_export_request_id,
                        receipt.id AS private_export_receipt_id,
                        profile.current_dataset_owner,
                        profile.current_dataset_receipt_status,
                        profile.current_dataset_next_action_code,
                        coalesce(profile.current_dataset_required_file_count, 0)::integer AS required_file_count,
                        coalesce(profile.current_dataset_supplied_file_count, 0)::integer AS supplied_file_count,
                        coalesce(profile.current_dataset_missing_file_count, 0)::integer AS missing_file_count,
                        coalesce(lines.request_line_count, 0)::integer AS request_line_count,
                        coalesce(lines.trial_balance_line_count, 0)::integer AS trial_balance_line_count,
                        coalesce(lines.general_ledger_line_count, 0)::integer AS general_ledger_line_count,
                        coalesce(lines.pending_file_line_count, 0)::integer AS pending_file_line_count,
                        coalesce(lines.unsafe_line_count, 0)::integer AS unsafe_line_count,
                        profile.current_dataset_private_evidence_location,
                        coalesce(profile.current_dataset_ready_for_guarded_import_review, false) AS ready_for_guarded_import_review,
                        coalesce(profile.current_dataset_can_clear_freshness_gate, false) AS can_clear_freshness_gate,
                        coalesce(profile.current_dataset_can_post_journals, false) AS can_post_journals,
                        (
                            profile.id IS NOT NULL
                            AND receipt.id IS NOT NULL
                            AND receipt.canonical_export_request_id IS NOT NULL
                            AND coalesce(profile.current_dataset_required_file_count, 0) >= 2
                            AND coalesce(lines.request_line_count, 0) >= 2
                            AND coalesce(lines.trial_balance_line_count, 0) >= 1
                            AND coalesce(lines.general_ledger_line_count, 0) >= 1
                            AND NOT coalesce(profile.allow_odoo_journal_posting, false)
                            AND NOT coalesce(profile.current_dataset_can_clear_freshness_gate, false)
                            AND NOT coalesce(profile.current_dataset_can_post_journals, false)
                            AND coalesce(lines.unsafe_line_count, 0) = 0
                        ) AS bridge_ready,
                        (
                            coalesce(profile.allow_odoo_journal_posting, false)
                            OR coalesce(profile.current_dataset_can_clear_freshness_gate, false)
                            OR coalesce(profile.current_dataset_can_post_journals, false)
                            OR coalesce(receipt.can_import_now, false)
                            OR coalesce(receipt.can_publish_reports, false)
                            OR coalesce(receipt.can_post_journals, false)
                            OR coalesce(receipt.reads_private_files, false)
                            OR coalesce(receipt.stores_full_private_paths, false)
                            OR coalesce(receipt.stores_private_file_names, false)
                            OR coalesce(receipt.stores_private_file_hashes, false)
                            OR coalesce(receipt.stores_source_rows, false)
                            OR coalesce(receipt.stores_row_values, false)
                            OR coalesce(receipt.stores_numeric_totals, false)
                            OR coalesce(receipt.stores_partner_names, false)
                            OR coalesce(lines.unsafe_line_count, 0) > 0
                        ) AS unsafe_bridge,
                        profile.current_dataset_safety_message
                    FROM selected_profile profile
                    LEFT JOIN selected_receipt receipt
                      ON receipt.profile_id = profile.id
                    LEFT JOIN request_line_counts lines
                      ON lines.receipt_id = receipt.id
                )
                SELECT
                    mapped.id,
                    mapped.sequence,
                    mapped.key,
                    mapped.question,
                    mapped.recommended_answer,
                    mapped.answer_status::varchar,
                    mapped.review_status,
                    mapped.residual_gate,
                    mapped.decision_key,
                    mapped.id AS goal_recommended_answer_id,
                    board.id AS decision_board_id,
                    board.recommended_answer_evidence_id,
                    blocker.id AS remaining_blocker_id,
                    receipt.id AS private_receipt_status_id,
                    coalesce(board.status, '')::varchar AS decision_board_status,
                    coalesce(board.evidence_ready, false) AS decision_board_evidence_ready,
                    coalesce(board.recommended_answer_ready, false) AS decision_board_recommended_ready,
                    coalesce(board.recommended_answer_validation_path, '')::varchar AS recommended_answer_validation_path,
                    coalesce(blocker.current_status, '')::varchar AS blocker_status,
                    coalesce(blocker.required_private_evidence_count, 0)::integer AS required_private_evidence_count,
                    coalesce(blocker.public_artifact_count, 0)::integer AS public_artifact_count,
                    coalesce(blocker.odoo_action_count, 0)::integer AS odoo_action_count,
                    coalesce(receipt.receipt_status, '')::varchar AS receipt_status,
                    coalesce(receipt.receipt_ready, false) AS receipt_ready,
                    coalesce(receipt.missing_public_receipt_field_value_count, 0)::integer AS missing_public_receipt_field_value_count,
                    dataset.source_profile_id AS selected_source_profile_id,
                    dataset.canonical_export_request_id AS selected_canonical_export_request_id,
                    dataset.private_export_receipt_id AS selected_private_export_receipt_id,
                    dataset.current_dataset_owner::varchar,
                    dataset.current_dataset_receipt_status::varchar,
                    dataset.current_dataset_next_action_code::varchar,
                    coalesce(dataset.required_file_count, 0)::integer AS current_dataset_required_file_count,
                    coalesce(dataset.supplied_file_count, 0)::integer AS current_dataset_supplied_file_count,
                    coalesce(dataset.missing_file_count, 0)::integer AS current_dataset_missing_file_count,
                    coalesce(dataset.request_line_count, 0)::integer AS current_dataset_request_line_count,
                    coalesce(dataset.trial_balance_line_count, 0)::integer AS current_dataset_trial_balance_line_count,
                    coalesce(dataset.general_ledger_line_count, 0)::integer AS current_dataset_general_ledger_line_count,
                    coalesce(dataset.pending_file_line_count, 0)::integer AS current_dataset_pending_file_line_count,
                    coalesce(dataset.unsafe_line_count, 0)::integer AS current_dataset_unsafe_line_count,
                    dataset.current_dataset_private_evidence_location::varchar,
                    coalesce(dataset.ready_for_guarded_import_review, false) AS current_dataset_ready_for_guarded_import_review,
                    coalesce(dataset.can_clear_freshness_gate, false) AS current_dataset_can_clear_freshness_gate,
                    coalesce(dataset.can_post_journals, false) AS current_dataset_can_post_journals,
                    coalesce(dataset.bridge_ready, false) AS selected_current_dataset_bridge_ready,
                    coalesce(dataset.unsafe_bridge, false) AS unsafe_selected_current_dataset_bridge,
                    dataset.current_dataset_safety_message,
                    coalesce(mapped.evidence_gate_count, 0)::integer AS evidence_gate_count,
                    coalesce(mapped.evidence_pass_count, 0)::integer AS evidence_pass_count,
                    coalesce(mapped.evidence_blocked_count, 0)::integer AS evidence_blocked_count,
                    coalesce(mapped.evidence_missing_count, 0)::integer AS evidence_missing_count,
                    coalesce(mapped.production_blocker_count, 0)::integer AS production_blocker_count,
                    coalesce(mapped.safe_evidence_statuses, false) AS safe_evidence_statuses,
                    coalesce(mapped.recommended_answer_filled, false) AS recommended_answer_filled,
                    (
                        coalesce(mapped.recommended_answer_filled, false)
                        AND coalesce(mapped.safe_evidence_statuses, false)
                        AND coalesce(mapped.evidence_missing_count, 0) = 0
                        AND (
                            mapped.decision_key = ''
                            OR coalesce(board.recommended_answer_ready, false)
                        )
                    ) AS recommended_review_ready,
                    mapped.requires_regulated_approval,
                    mapped.requires_private_tb_gl_evidence,
                    mapped.requires_contract_review,
                    mapped.metadata_only,
                    mapped.packet_path,
                    mapped.sync_path,
                    CASE
                        WHEN mapped.key = 'production_go_no_go' THEN
                            'Do not mark the project complete; clear the nine regulated/private evidence gates first.'
                        WHEN mapped.key = 'hayhashvapah_taxservice_connector' THEN
                            'Review the HayHashvapah MCP/API contract and keep MCP, Tax Service, credentials, certificates, signing, and live submission disabled.'
                        WHEN mapped.private_bundle_id != '' AND NOT coalesce(receipt.receipt_ready, false) THEN
                            concat('Review recommended answer, then complete private receipt bundle ', mapped.private_bundle_id, ' before any gate can clear.')
                        WHEN mapped.decision_key != '' AND coalesce(board.recommended_answer_ready, false) THEN
                            coalesce(board.recommended_answer_next_action, 'Review recommended answer with the owner.')
                        WHEN mapped.residual_gate IS NOT NULL AND mapped.residual_gate NOT IN ('', 'none') THEN
                            concat('Review recommended answer; residual gate remains ', mapped.residual_gate, '.')
                        ELSE
                            'Review recommended answer as development policy evidence.'
                    END AS next_action,
                    false AS stores_answer_body,
                    false AS stores_private_evidence,
                    false AS stores_private_receipt_values,
                    false AS stores_source_rows,
                    false AS stores_amounts,
                    false AS stores_credentials,
                    false AS stores_certificates,
                    false AS stores_private_keys,
                    false AS creates_odoo_record,
                    false AS clears_owner_gate,
                    false AS approves_chart,
                    false AS approves_tax_mapping,
                    false AS imports_files,
                    false AS publishes_reports,
                    false AS posts_journals,
                    false AS files_tax_returns,
                    false AS signs_or_submits_einvoices,
                    false AS calls_taxservice,
                    false AS calls_external_services,
                    false AS crawls_sources,
                    false AS indexes_sources,
                    false AS calls_ai_models,
                    false AS can_clear_gate_from_queue,
                    false AS production_ready,
                    now()::timestamp AS snapshot_at
                FROM mapped
                LEFT JOIN l10n_am_oc_decision_board board
                  ON board.decision_key = mapped.decision_key
                LEFT JOIN l10n_am_oc_remaining_blocker_resolution blocker
                  ON blocker.gate_name = mapped.residual_gate
                LEFT JOIN l10n_am_oc_private_review_receipt_status receipt
                  ON receipt.bundle_id = mapped.private_bundle_id
                LEFT JOIN selected_current_dataset dataset
                  ON mapped.key = 'armosphera_first_dataset'
            )
        """)

    def action_open_goal_answer(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Goal Recommended Answer"),
            "res_model": "l10n_am_oc.goal.recommended.answer",
            "res_id": self.goal_recommended_answer_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_decision_board(self):
        self.ensure_one()
        if self.decision_board_id:
            return {
                "type": "ir.actions.act_window",
                "name": _("Owner Decision Board"),
                "res_model": "l10n_am_oc.decision.board",
                "res_id": self.decision_board_id.id,
                "view_mode": "form",
                "target": "current",
            }
        return {
            "type": "ir.actions.act_window",
            "name": _("Owner Decision Board"),
            "res_model": "l10n_am_oc.decision.board",
            "view_mode": "list,form",
            "target": "current",
        }

    def action_open_remaining_blocker(self):
        self.ensure_one()
        if self.remaining_blocker_id:
            return {
                "type": "ir.actions.act_window",
                "name": _("Remaining Blocker Resolution"),
                "res_model": "l10n_am_oc.remaining.blocker.resolution",
                "res_id": self.remaining_blocker_id.id,
                "view_mode": "form",
                "target": "current",
            }
        return {
            "type": "ir.actions.act_window",
            "name": _("Remaining Blocker Resolution"),
            "res_model": "l10n_am_oc.remaining.blocker.resolution",
            "view_mode": "list,form",
            "target": "current",
        }

    def action_open_receipt_status(self):
        self.ensure_one()
        if self.private_receipt_status_id:
            return {
                "type": "ir.actions.act_window",
                "name": _("Private Review Receipt Status"),
                "res_model": "l10n_am_oc.private.review.receipt.status",
                "res_id": self.private_receipt_status_id.id,
                "view_mode": "form",
                "target": "current",
            }
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Review Receipt Status"),
            "res_model": "l10n_am_oc.private.review.receipt.status",
            "view_mode": "list,form",
            "target": "current",
        }

    def _private_review_bundle_id(self):
        self.ensure_one()
        if self.private_receipt_status_id:
            return self.private_receipt_status_id.bundle_id
        return {
            "armenian_numbered_chart": "accountant_chart_approval_bundle",
            "hayhashvapah_taxservice_connector": "cpa_src_tax_and_e_invoice_approval_bundle",
            "external_finance_substitute_accounting": "armosphera_current_tb_gl_bundle",
            "armosphera_first_dataset": "armosphera_current_tb_gl_bundle",
        }.get(self.key, "")

    def action_open_private_review_runbook(self):
        self.ensure_one()
        bundle_id = self._private_review_bundle_id()
        domain = [("bundle_id", "=", bundle_id)] if bundle_id else []
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Review Runbook"),
            "res_model": "l10n_am_oc.private.review.runbook",
            "view_mode": "list,form",
            "target": "current",
            "domain": domain,
        }

    def action_open_evidence_placement(self):
        self.ensure_one()
        bundle_id = self._private_review_bundle_id()
        domain = [("bundle_id", "=", bundle_id)] if bundle_id else []
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Evidence Placement"),
            "res_model": "l10n_am_oc.private.evidence.placement",
            "view_mode": "list,form",
            "target": "current",
            "domain": domain,
        }

    def action_open_cutover_phase(self):
        self.ensure_one()
        bundle_id = self._private_review_bundle_id()
        domain = []
        if bundle_id:
            domain = [("bundle_id", "=", bundle_id)]
        elif self.key == "production_go_no_go":
            domain = [("phase_key", "=", "final_completion_audit")]
        elif self.residual_gate and self.residual_gate != "none":
            domain = [("blocker_gate_name", "=", self.residual_gate)]
        return {
            "type": "ir.actions.act_window",
            "name": _("Production Cutover Phase"),
            "res_model": "l10n_am_oc.production.cutover.rehearsal.queue",
            "view_mode": "list,form",
            "target": "current",
            "domain": domain,
        }

    def action_open_selected_source_profile(self):
        self.ensure_one()
        if self.selected_source_profile_id:
            return {
                "type": "ir.actions.act_window",
                "name": _("Selected Source Profile"),
                "res_model": "l10n_am.external.source.profile",
                "res_id": self.selected_source_profile_id.id,
                "view_mode": "form",
                "target": "current",
            }
        return {
            "type": "ir.actions.act_window",
            "name": _("Selected Source Profiles"),
            "res_model": "l10n_am.external.source.profile",
            "view_mode": "list,form",
            "target": "current",
        }

    def action_open_selected_canonical_export_request(self):
        self.ensure_one()
        if self.selected_canonical_export_request_id:
            return {
                "type": "ir.actions.act_window",
                "name": _("Selected Canonical Export Request"),
                "res_model": "l10n_am.external.canonical.export.request",
                "res_id": self.selected_canonical_export_request_id.id,
                "view_mode": "form",
                "target": "current",
            }
        return {
            "type": "ir.actions.act_window",
            "name": _("Canonical Export Requests"),
            "res_model": "l10n_am.external.canonical.export.request",
            "view_mode": "list,form",
            "target": "current",
        }

    def action_open_selected_private_export_receipt(self):
        self.ensure_one()
        if self.selected_private_export_receipt_id:
            return {
                "type": "ir.actions.act_window",
                "name": _("Selected Private Export Receipt"),
                "res_model": "l10n_am.external.private.export.receipt",
                "res_id": self.selected_private_export_receipt_id.id,
                "view_mode": "form",
                "target": "current",
            }
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Export Receipts"),
            "res_model": "l10n_am.external.private.export.receipt",
            "view_mode": "list,form",
            "target": "current",
        }


class ArmeniaProductionCutoverRehearsalQueue(models.Model):
    _name = "l10n_am_oc.production.cutover.rehearsal.queue"
    _description = "Armenia Production Cutover Rehearsal Queue"
    _auto = False
    _order = "sequence, id"

    sequence = fields.Integer(readonly=True)
    phase_key = fields.Char(readonly=True)
    phase_name = fields.Char(readonly=True)
    phase_kind = fields.Selection(
        [
            ("public_refresh", "Public refresh"),
            ("regulated_chart", "Regulated chart approval"),
            ("regulated_tax_einvoice", "Regulated tax/e-invoice approval"),
            ("private_tb_gl", "Private TB/GL evidence"),
            ("community_rag_policy", "Community RAG policy"),
            ("final_completion_audit", "Final completion audit"),
        ],
        readonly=True,
    )
    rehearsal_status = fields.Selection(
        [
            ("safe_now_public_refresh", "Safe now: public refresh"),
            ("blocked_until_regulated_approval", "Blocked until regulated approval"),
            ("blocked_until_private_evidence", "Blocked until private evidence"),
            ("blocked_until_final_audit", "Blocked until final audit"),
        ],
        readonly=True,
    )
    production_status = fields.Selection(
        [
            (
                "development_ready_blocked_by_owner_gates",
                "Development ready, blocked by owner gates",
            ),
            ("ready_after_owner_gate_receipts", "Ready after owner gate receipts"),
        ],
        readonly=True,
    )
    bundle_id = fields.Char(readonly=True)
    blocker_gate_name = fields.Char(readonly=True)
    private_review_runbook_id = fields.Many2one(
        "l10n_am_oc.private.review.runbook",
        readonly=True,
    )
    remaining_blocker_id = fields.Many2one(
        "l10n_am_oc.remaining.blocker.resolution",
        readonly=True,
    )
    command_template_count = fields.Integer(readonly=True)
    safe_now_command_count = fields.Integer(readonly=True)
    post_approval_action_count = fields.Integer(readonly=True)
    negative_control_count = fields.Integer(readonly=True)
    public_refresh_commands_text = fields.Text(readonly=True)
    post_approval_actions_text = fields.Text(readonly=True)
    negative_controls_text = fields.Text(readonly=True)
    next_action = fields.Text(readonly=True)
    requires_regulated_approval = fields.Boolean(readonly=True)
    requires_private_tb_gl_evidence = fields.Boolean(readonly=True)
    can_execute_now = fields.Boolean(readonly=True)
    can_clear_gates = fields.Boolean(readonly=True)
    requirement_count = fields.Integer(readonly=True)
    complete_requirement_count = fields.Integer(readonly=True)
    production_blocked_requirement_count = fields.Integer(readonly=True)
    remaining_blocker_count = fields.Integer(readonly=True)
    chart_blocker_count = fields.Integer(readonly=True)
    tax_blocker_count = fields.Integer(readonly=True)
    external_data_blocker_count = fields.Integer(readonly=True)
    evidence_bundle_count = fields.Integer(readonly=True)
    ready_private_receipt_bundle_count = fields.Integer(readonly=True)
    missing_evidence_slot_count = fields.Integer(readonly=True)
    public_refresh_command_count = fields.Integer(readonly=True)
    odoo_surface_count = fields.Integer(readonly=True)
    expected_public_output_count = fields.Integer(readonly=True)
    packet_path = fields.Char(readonly=True)
    sync_path = fields.Char(readonly=True)
    safety_message = fields.Text(readonly=True)
    stores_private_evidence = fields.Boolean(readonly=True)
    stores_private_receipt_values = fields.Boolean(readonly=True)
    stores_source_rows = fields.Boolean(readonly=True)
    stores_amounts = fields.Boolean(readonly=True)
    stores_credentials = fields.Boolean(readonly=True)
    stores_certificates = fields.Boolean(readonly=True)
    stores_private_keys = fields.Boolean(readonly=True)
    runs_commands = fields.Boolean(readonly=True)
    inspects_private_directories = fields.Boolean(readonly=True)
    creates_odoo_records = fields.Boolean(readonly=True)
    clears_owner_gates = fields.Boolean(readonly=True)
    approves_chart = fields.Boolean(readonly=True)
    approves_tax_mapping = fields.Boolean(readonly=True)
    imports_files = fields.Boolean(readonly=True)
    publishes_reports = fields.Boolean(readonly=True)
    posts_journals = fields.Boolean(readonly=True)
    files_tax_returns = fields.Boolean(readonly=True)
    signs_or_submits_einvoices = fields.Boolean(readonly=True)
    calls_taxservice = fields.Boolean(readonly=True)
    calls_external_services = fields.Boolean(readonly=True)
    crawls_sources = fields.Boolean(readonly=True)
    indexes_sources = fields.Boolean(readonly=True)
    calls_ai_models = fields.Boolean(readonly=True)
    production_ready = fields.Boolean(readonly=True)
    snapshot_at = fields.Datetime(readonly=True)

    @api.constrains(
        "phase_key",
        "phase_name",
        "command_template_count",
        "safe_now_command_count",
        "post_approval_action_count",
        "negative_control_count",
        "requires_regulated_approval",
        "requires_private_tb_gl_evidence",
        "can_execute_now",
        "can_clear_gates",
        "production_ready",
        "stores_private_evidence",
        "stores_private_receipt_values",
        "stores_source_rows",
        "stores_amounts",
        "stores_credentials",
        "stores_certificates",
        "stores_private_keys",
        "runs_commands",
        "inspects_private_directories",
        "creates_odoo_records",
        "clears_owner_gates",
        "approves_chart",
        "approves_tax_mapping",
        "imports_files",
        "publishes_reports",
        "posts_journals",
        "files_tax_returns",
        "signs_or_submits_einvoices",
        "calls_taxservice",
        "calls_external_services",
        "crawls_sources",
        "indexes_sources",
        "calls_ai_models",
    )
    def _check_production_cutover_rehearsal_queue_safety(self):
        for row in self:
            if not (row.phase_key or "").strip():
                raise ValidationError(_("Cutover rehearsal rows must have a phase key."))
            if not (row.phase_name or "").strip():
                raise ValidationError(_("Cutover rehearsal rows must have a phase name."))
            if (
                row.command_template_count < 0
                or row.safe_now_command_count < 0
                or row.post_approval_action_count < 0
                or row.negative_control_count < 0
            ):
                raise ValidationError(_("Cutover rehearsal counters cannot be negative."))
            if row.safe_now_command_count + row.post_approval_action_count > row.command_template_count:
                raise ValidationError(_("Cutover rehearsal action counters exceed command templates."))
            if row.can_execute_now and row.phase_key != "public_evidence_freeze":
                raise ValidationError(_("Only the public evidence freeze phase can be marked safe-now."))
            if row.phase_kind in ("regulated_chart", "regulated_tax_einvoice") and not row.requires_regulated_approval:
                raise ValidationError(_("Regulated cutover phases must require regulated approval."))
            if row.phase_kind == "private_tb_gl" and not row.requires_private_tb_gl_evidence:
                raise ValidationError(_("Private TB/GL cutover phases must require private evidence."))
            if row.can_clear_gates or row.production_ready:
                raise ValidationError(_("Cutover rehearsal rows cannot clear gates or mark production ready."))
            if (
                row.stores_private_evidence
                or row.stores_private_receipt_values
                or row.stores_source_rows
                or row.stores_amounts
                or row.stores_credentials
                or row.stores_certificates
                or row.stores_private_keys
                or row.runs_commands
                or row.inspects_private_directories
                or row.creates_odoo_records
                or row.clears_owner_gates
                or row.approves_chart
                or row.approves_tax_mapping
                or row.imports_files
                or row.publishes_reports
                or row.posts_journals
                or row.files_tax_returns
                or row.signs_or_submits_einvoices
                or row.calls_taxservice
                or row.calls_external_services
                or row.crawls_sources
                or row.indexes_sources
                or row.calls_ai_models
            ):
                raise ValidationError(
                    _("Cutover rehearsal rows cannot execute commands or enable private, external, or production actions.")
                )

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        _ensure_sql_view(self.env, "l10n_am_oc.private.review.runbook")
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_oc_production_cutover_rehearsal_queue AS (
                WITH phases AS (
                    SELECT *
                    FROM (
                        VALUES
                        (
                            1, 10, 'public_evidence_freeze',
                            'Public evidence freeze',
                            'public_refresh',
                            'safe_now_public_refresh',
                            '', '',
                            14, 14, 0, 0,
                            false, false,
                            $txt$./tools/odoo_armenia_sync_check.py --root "$ODOO_ARMENIA_ROOT" --json-out docs/odoo-armenia-sync-check-latest.json --markdown-out docs/odoo-armenia-sync-check-latest.md
./tools/odoo_goal_readiness_audit_packet.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-goal-readiness-audit-packet-latest.json --markdown-out docs/odoo-armenia-goal-readiness-audit-packet-latest.md
./tools/odoo_objective_completion_gap_audit.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-objective-completion-gap-audit-latest.json --markdown-out docs/odoo-armenia-objective-completion-gap-audit-latest.md
./tools/odoo_goal_recommended_answer_synthesis.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-goal-recommended-answer-synthesis-latest.json --markdown-out docs/odoo-armenia-goal-recommended-answer-synthesis-latest.md$txt$,
                            $txt$$txt$,
                            $txt$$txt$,
                            'Refresh public development evidence only; do not clear owner gates.'
                        ),
                        (
                            2, 20, 'accountant_chart_activation_review',
                            'Accountant chart activation review',
                            'regulated_chart',
                            'blocked_until_regulated_approval',
                            'accountant_chart_approval_bundle',
                            'chart_accountant_approval_gate',
                            2, 0, 2, 2,
                            true, false,
                            $txt$$txt$,
                            $txt$Import the approved Armenian chart source in review mode.
Run the non-production chart load proof and refresh the chart review package.$txt$,
                            $txt$Do not create production accounts from an unapproved chart.
Do not post journals against the draft chart as production evidence.$txt$,
                            'Wait for accountant approval receipt, then rerun chart review proof in review mode.'
                        ),
                        (
                            3, 30, 'cpa_src_tax_einvoice_review',
                            'CPA/SRC tax and e-invoice review',
                            'regulated_tax_einvoice',
                            'blocked_until_regulated_approval',
                            'cpa_src_tax_and_e_invoice_approval_bundle',
                            'tax_report_cpa_approval_gate',
                            2, 0, 2, 2,
                            true, false,
                            $txt$$txt$,
                            $txt$Review tax mappings, TaxService/HayHashvapah adapter contract, and e-invoice no-call dry-run evidence.
Refresh tax/e-invoice review outputs after CPA/SRC approval receipt.$txt$,
                            $txt$Do not sign or submit e-invoices.
Do not call TaxService, HayHashvapah MCP, or external tax endpoints.$txt$,
                            'Wait for CPA/SRC approval receipt and contract/security review before any live tax or e-invoice action.'
                        ),
                        (
                            4, 40, 'private_armosphera_tb_gl_preflight',
                            'Private Armosphera TB/GL preflight',
                            'private_tb_gl',
                            'blocked_until_private_evidence',
                            'armosphera_current_tb_gl_bundle',
                            'external_finance_reporting_readiness_gate',
                            4, 0, 4, 3,
                            false, true,
                            $txt$$txt$,
                            $txt$Place the current Armosphera LLC TB and GL in the private drop-zone.
Run private export receipt validation.
Run paired TB/GL import-for-review against approved source intake.
Refresh external-finance reporting evidence after reviewer approval.$txt$,
                            $txt$Do not import files without owner-approved source intake and reviewer receipt.
Do not publish financial statements from stale or missing source data.
Do not post journals from the external-source review lane.$txt$,
                            'Wait for private Armosphera TB/GL receipt evidence before import-for-review.'
                        ),
                        (
                            5, 50, 'community_rag_policy_review',
                            'Community RAG policy review',
                            'community_rag_policy',
                            'blocked_until_final_audit',
                            '', '',
                            1, 0, 1, 1,
                            false, false,
                            $txt$$txt$,
                            $txt$Review Community RAG source-policy evidence and metadata-only source approvals before enabling retrieval jobs.$txt$,
                            $txt$Do not crawl, index, or call AI models from the cutover queue.$txt$,
                            'Keep Community RAG as the primary AI path; enable ingestion only after source-policy review.'
                        ),
                        (
                            6, 60, 'final_completion_audit',
                            'Final completion audit',
                            'final_completion_audit',
                            'blocked_until_final_audit',
                            '', '',
                            2, 0, 2, 2,
                            true, true,
                            $txt$$txt$,
                            $txt$Rerun full Odoo upgrade/tests and sync after every regulated/private receipt is public-safe.
Review objective completion and remaining blocker surfaces before production go/no-go.$txt$,
                            $txt$Do not mark the project complete while any of the nine blocker gates remain blocked.
Do not treat delegated recommended answers as production approval.$txt$,
                            'Clear the nine accountant/CPA/private-data blockers first, then run final completion audit.'
                        )
                    ) AS phase(
                        id,
                        sequence,
                        phase_key,
                        phase_name,
                        phase_kind,
                        rehearsal_status,
                        bundle_id,
                        blocker_gate_name,
                        command_template_count,
                        safe_now_command_count,
                        post_approval_action_count,
                        negative_control_count,
                        requires_regulated_approval,
                        requires_private_tb_gl_evidence,
                        public_refresh_commands_text,
                        post_approval_actions_text,
                        negative_controls_text,
                        next_action
                    )
                ),
                objective AS (
                    SELECT
                        count(*)::integer AS requirement_count,
                        count(*) FILTER (
                            WHERE completion_status = 'complete_for_development'
                        )::integer AS complete_requirement_count,
                        count(*) FILTER (
                            WHERE completion_status = 'development_ready_production_blocked'
                        )::integer AS production_blocked_requirement_count
                    FROM l10n_am_oc_objective_completion_gap
                ),
                remaining AS (
                    SELECT
                        count(*) FILTER (WHERE current_status = 'blocked')::integer AS remaining_blocker_count,
                        count(*) FILTER (
                            WHERE current_status = 'blocked'
                              AND category = 'accountant_chart_approval'
                        )::integer AS chart_blocker_count,
                        count(*) FILTER (
                            WHERE current_status = 'blocked'
                              AND category = 'cpa_tax_einvoice_approval'
                        )::integer AS tax_blocker_count,
                        count(*) FILTER (
                            WHERE current_status = 'blocked'
                              AND category = 'private_external_tb_gl_data'
                        )::integer AS external_data_blocker_count
                    FROM l10n_am_oc_remaining_blocker_resolution
                ),
                runbook_totals AS (
                    SELECT
                        count(*)::integer AS evidence_bundle_count,
                        coalesce(sum(missing_evidence_slot_count), 0)::integer AS missing_evidence_slot_count,
                        coalesce(sum(odoo_surface_count), 0)::integer AS odoo_surface_count,
                        coalesce(sum(expected_public_output_count), 0)::integer AS expected_public_output_count
                    FROM l10n_am_oc_private_review_runbook
                ),
                receipt_totals AS (
                    SELECT
                        count(*) FILTER (WHERE receipt_ready)::integer AS ready_private_receipt_bundle_count
                    FROM l10n_am_oc_private_review_receipt_status
                )
                SELECT
                    phase.id,
                    phase.sequence,
                    phase.phase_key::varchar,
                    phase.phase_name::varchar,
                    phase.phase_kind::varchar,
                    phase.rehearsal_status::varchar,
                    CASE
                        WHEN remaining.remaining_blocker_count = 0
                         AND receipt_totals.ready_private_receipt_bundle_count = runbook_totals.evidence_bundle_count
                        THEN 'ready_after_owner_gate_receipts'
                        ELSE 'development_ready_blocked_by_owner_gates'
                    END::varchar AS production_status,
                    phase.bundle_id::varchar,
                    phase.blocker_gate_name::varchar,
                    runbook.id AS private_review_runbook_id,
                    blocker.id AS remaining_blocker_id,
                    phase.command_template_count::integer,
                    phase.safe_now_command_count::integer,
                    phase.post_approval_action_count::integer,
                    phase.negative_control_count::integer,
                    phase.public_refresh_commands_text::text,
                    phase.post_approval_actions_text::text,
                    phase.negative_controls_text::text,
                    phase.next_action::text,
                    phase.requires_regulated_approval,
                    phase.requires_private_tb_gl_evidence,
                    (phase.phase_key = 'public_evidence_freeze') AS can_execute_now,
                    false AS can_clear_gates,
                    objective.requirement_count,
                    objective.complete_requirement_count,
                    objective.production_blocked_requirement_count,
                    remaining.remaining_blocker_count,
                    remaining.chart_blocker_count,
                    remaining.tax_blocker_count,
                    remaining.external_data_blocker_count,
                    CASE
                        WHEN phase.bundle_id != '' THEN 1
                        WHEN phase.phase_key = 'final_completion_audit' THEN runbook_totals.evidence_bundle_count
                        ELSE 0
                    END::integer AS evidence_bundle_count,
                    receipt_totals.ready_private_receipt_bundle_count,
                    CASE
                        WHEN runbook.id IS NOT NULL THEN coalesce(runbook.missing_evidence_slot_count, 0)
                        WHEN phase.phase_key = 'final_completion_audit' THEN runbook_totals.missing_evidence_slot_count
                        ELSE 0
                    END::integer AS missing_evidence_slot_count,
                    phase.safe_now_command_count::integer AS public_refresh_command_count,
                    CASE
                        WHEN runbook.id IS NOT NULL THEN coalesce(runbook.odoo_surface_count, 0)
                        WHEN phase.phase_key = 'final_completion_audit' THEN runbook_totals.odoo_surface_count
                        ELSE 0
                    END::integer AS odoo_surface_count,
                    CASE
                        WHEN runbook.id IS NOT NULL THEN coalesce(runbook.expected_public_output_count, 0)
                        WHEN phase.phase_key = 'final_completion_audit' THEN runbook_totals.expected_public_output_count
                        ELSE 0
                    END::integer AS expected_public_output_count,
                    'docs/odoo-armenia-production-cutover-rehearsal-latest.json'::varchar AS packet_path,
                    'docs/odoo-armenia-sync-check-latest.json'::varchar AS sync_path,
                    'Read-only rehearsal metadata only: no commands, approvals, imports, records, journals, TaxService calls, external calls, crawling, indexing, or AI calls are performed by this queue.'::text AS safety_message,
                    false AS stores_private_evidence,
                    false AS stores_private_receipt_values,
                    false AS stores_source_rows,
                    false AS stores_amounts,
                    false AS stores_credentials,
                    false AS stores_certificates,
                    false AS stores_private_keys,
                    false AS runs_commands,
                    false AS inspects_private_directories,
                    false AS creates_odoo_records,
                    false AS clears_owner_gates,
                    false AS approves_chart,
                    false AS approves_tax_mapping,
                    false AS imports_files,
                    false AS publishes_reports,
                    false AS posts_journals,
                    false AS files_tax_returns,
                    false AS signs_or_submits_einvoices,
                    false AS calls_taxservice,
                    false AS calls_external_services,
                    false AS crawls_sources,
                    false AS indexes_sources,
                    false AS calls_ai_models,
                    false AS production_ready,
                    now()::timestamp AS snapshot_at
                FROM phases phase
                CROSS JOIN objective
                CROSS JOIN remaining
                CROSS JOIN runbook_totals
                CROSS JOIN receipt_totals
                LEFT JOIN l10n_am_oc_private_review_runbook runbook
                  ON runbook.bundle_id = phase.bundle_id
                LEFT JOIN l10n_am_oc_remaining_blocker_resolution blocker
                  ON blocker.gate_name = phase.blocker_gate_name
            )
        """)

    def action_open_private_review_runbook(self):
        self.ensure_one()
        if self.private_review_runbook_id:
            return {
                "type": "ir.actions.act_window",
                "name": _("Private Review Runbook"),
                "res_model": "l10n_am_oc.private.review.runbook",
                "res_id": self.private_review_runbook_id.id,
                "view_mode": "form",
                "target": "current",
            }
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Review Runbook"),
            "res_model": "l10n_am_oc.private.review.runbook",
            "view_mode": "list,form",
            "target": "current",
        }

    def action_open_remaining_blockers(self):
        self.ensure_one()
        domain = [("current_status", "=", "blocked")]
        if self.remaining_blocker_id:
            domain = [("id", "=", self.remaining_blocker_id.id)]
        elif self.phase_kind == "private_tb_gl":
            domain = [
                ("current_status", "=", "blocked"),
                ("category", "=", "private_external_tb_gl_data"),
            ]
        return {
            "type": "ir.actions.act_window",
            "name": _("Remaining Blocker Resolution"),
            "res_model": "l10n_am_oc.remaining.blocker.resolution",
            "view_mode": "list,form",
            "domain": domain,
            "target": "current",
        }

    def action_open_objective_gaps(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("Objective Completion Gap"),
            "res_model": "l10n_am_oc.objective.completion.gap",
            "view_mode": "list,form",
            "target": "current",
        }

    def action_open_recommended_answer_review_queue(self):
        return {
            "type": "ir.actions.act_window",
            "name": _("Recommended Answer Review Queue"),
            "res_model": "l10n_am_oc.recommended.answer.review.queue",
            "view_mode": "list,form",
            "target": "current",
        }

    def action_open_public_evidence_freeze_commands(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Safe-Now Public Refresh Commands"),
            "res_model": "l10n_am_oc.public.evidence.freeze.command",
            "view_mode": "list,form",
            "domain": [("phase_key", "=", self.phase_key)],
            "target": "current",
        }

    def action_open_post_approval_actions(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Post-Approval Cutover Actions"),
            "res_model": "l10n_am_oc.post.approval.cutover.action",
            "view_mode": "list,form",
            "domain": [("phase_key", "=", self.phase_key)],
            "target": "current",
        }


class ArmeniaPublicEvidenceFreezeCommand(models.Model):
    _name = "l10n_am_oc.public.evidence.freeze.command"
    _description = "Armenia Public Evidence Freeze Command"
    _auto = False
    _order = "sequence, id"

    sequence = fields.Integer(readonly=True)
    command_key = fields.Char(readonly=True)
    phase_key = fields.Char(readonly=True)
    phase_id = fields.Many2one(
        "l10n_am_oc.production.cutover.rehearsal.queue",
        readonly=True,
    )
    command_kind = fields.Selection(
        [("safe_command", "Safe command")],
        readonly=True,
    )
    command_text = fields.Text(readonly=True)
    expected_json_path = fields.Char(readonly=True)
    expected_markdown_path = fields.Char(readonly=True)
    execution_status = fields.Selection(
        [("safe_now_template", "Safe now template")],
        readonly=True,
    )
    can_execute_now = fields.Boolean(readonly=True)
    requires_private_or_regulated_evidence = fields.Boolean(readonly=True)
    requires_private_evidence = fields.Boolean(readonly=True)
    requires_regulated_approval = fields.Boolean(readonly=True)
    can_clear_gates = fields.Boolean(readonly=True)
    production_ready = fields.Boolean(readonly=True)
    packet_path = fields.Char(readonly=True)
    sync_path = fields.Char(readonly=True)
    safety_message = fields.Text(readonly=True)
    stores_private_evidence = fields.Boolean(readonly=True)
    stores_private_receipt_values = fields.Boolean(readonly=True)
    stores_source_rows = fields.Boolean(readonly=True)
    stores_amounts = fields.Boolean(readonly=True)
    stores_credentials = fields.Boolean(readonly=True)
    stores_certificates = fields.Boolean(readonly=True)
    stores_private_keys = fields.Boolean(readonly=True)
    runs_commands = fields.Boolean(readonly=True)
    inspects_private_directories = fields.Boolean(readonly=True)
    creates_odoo_records = fields.Boolean(readonly=True)
    clears_owner_gates = fields.Boolean(readonly=True)
    approves_chart = fields.Boolean(readonly=True)
    approves_tax_mapping = fields.Boolean(readonly=True)
    imports_files = fields.Boolean(readonly=True)
    publishes_reports = fields.Boolean(readonly=True)
    posts_journals = fields.Boolean(readonly=True)
    files_tax_returns = fields.Boolean(readonly=True)
    signs_or_submits_einvoices = fields.Boolean(readonly=True)
    calls_taxservice = fields.Boolean(readonly=True)
    calls_external_services = fields.Boolean(readonly=True)
    crawls_sources = fields.Boolean(readonly=True)
    indexes_sources = fields.Boolean(readonly=True)
    calls_ai_models = fields.Boolean(readonly=True)
    snapshot_at = fields.Datetime(readonly=True)

    @api.constrains(
        "command_key",
        "phase_key",
        "command_text",
        "expected_json_path",
        "expected_markdown_path",
        "can_execute_now",
        "requires_private_or_regulated_evidence",
        "requires_private_evidence",
        "requires_regulated_approval",
        "can_clear_gates",
        "production_ready",
        "stores_private_evidence",
        "stores_private_receipt_values",
        "stores_source_rows",
        "stores_amounts",
        "stores_credentials",
        "stores_certificates",
        "stores_private_keys",
        "runs_commands",
        "inspects_private_directories",
        "creates_odoo_records",
        "clears_owner_gates",
        "approves_chart",
        "approves_tax_mapping",
        "imports_files",
        "publishes_reports",
        "posts_journals",
        "files_tax_returns",
        "signs_or_submits_einvoices",
        "calls_taxservice",
        "calls_external_services",
        "crawls_sources",
        "indexes_sources",
        "calls_ai_models",
    )
    def _check_public_evidence_freeze_command_safety(self):
        for row in self:
            if not (row.command_key or "").strip():
                raise ValidationError(_("Public evidence command rows must have a command key."))
            if row.phase_key != "public_evidence_freeze":
                raise ValidationError(_("Public evidence command rows must stay in the public evidence phase."))
            if not (row.command_text or "").strip():
                raise ValidationError(_("Public evidence command rows must include command text."))
            if not (row.expected_json_path or "").endswith(".json"):
                raise ValidationError(_("Public evidence command rows must include a JSON output path."))
            if not (row.expected_markdown_path or "").endswith(".md"):
                raise ValidationError(_("Public evidence command rows must include a Markdown output path."))
            if not row.can_execute_now:
                raise ValidationError(_("Public evidence command rows are the safe-now command templates."))
            if (
                row.requires_private_or_regulated_evidence
                or row.requires_private_evidence
                or row.requires_regulated_approval
                or row.can_clear_gates
                or row.production_ready
            ):
                raise ValidationError(_("Public evidence command rows cannot require approvals or clear gates."))
            if (
                row.stores_private_evidence
                or row.stores_private_receipt_values
                or row.stores_source_rows
                or row.stores_amounts
                or row.stores_credentials
                or row.stores_certificates
                or row.stores_private_keys
                or row.runs_commands
                or row.inspects_private_directories
                or row.creates_odoo_records
                or row.clears_owner_gates
                or row.approves_chart
                or row.approves_tax_mapping
                or row.imports_files
                or row.publishes_reports
                or row.posts_journals
                or row.files_tax_returns
                or row.signs_or_submits_einvoices
                or row.calls_taxservice
                or row.calls_external_services
                or row.crawls_sources
                or row.indexes_sources
                or row.calls_ai_models
            ):
                raise ValidationError(
                    _("Public evidence command rows cannot execute commands or enable private, external, or production actions.")
                )

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        _ensure_sql_view(self.env, "l10n_am_oc.production.cutover.rehearsal.queue")
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_oc_public_evidence_freeze_command AS (
                WITH commands AS (
                    SELECT *
                    FROM (
                        VALUES
                        (101, 10, 'refresh_sync_check', 'public_evidence_freeze', 'safe_command', $txt$./tools/odoo_armenia_sync_check.py --json-out docs/odoo-armenia-sync-check-latest.json --markdown-out docs/odoo-armenia-sync-check-latest.md$txt$, 'docs/odoo-armenia-sync-check-latest.json', 'docs/odoo-armenia-sync-check-latest.md'),
                        (102, 20, 'refresh_goal_readiness_audit', 'public_evidence_freeze', 'safe_command', $txt$./tools/odoo_goal_readiness_audit_packet.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-goal-readiness-audit-packet-latest.json --markdown-out docs/odoo-armenia-goal-readiness-audit-packet-latest.md$txt$, 'docs/odoo-armenia-goal-readiness-audit-packet-latest.json', 'docs/odoo-armenia-goal-readiness-audit-packet-latest.md'),
                        (103, 30, 'refresh_objective_completion_gap_audit', 'public_evidence_freeze', 'safe_command', $txt$./tools/odoo_objective_completion_gap_audit.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-objective-completion-gap-audit-latest.json --markdown-out docs/odoo-armenia-objective-completion-gap-audit-latest.md$txt$, 'docs/odoo-armenia-objective-completion-gap-audit-latest.json', 'docs/odoo-armenia-objective-completion-gap-audit-latest.md'),
                        (104, 40, 'refresh_remaining_blocker_resolution_packet', 'public_evidence_freeze', 'safe_command', $txt$./tools/odoo_remaining_blocker_resolution_packet.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-remaining-blocker-resolution-packet-latest.json --markdown-out docs/odoo-armenia-remaining-blocker-resolution-packet-latest.md$txt$, 'docs/odoo-armenia-remaining-blocker-resolution-packet-latest.json', 'docs/odoo-armenia-remaining-blocker-resolution-packet-latest.md'),
                        (105, 50, 'refresh_remaining_blocker_intake_template', 'public_evidence_freeze', 'safe_command', $txt$./tools/odoo_remaining_blocker_evidence_intake_template.py --packet-json docs/odoo-armenia-remaining-blocker-resolution-packet-latest.json --json-out docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.json --markdown-out docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.md$txt$, 'docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.json', 'docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.md'),
                        (106, 60, 'refresh_remaining_blocker_intake_validation', 'public_evidence_freeze', 'safe_command', $txt$./tools/odoo_remaining_blocker_evidence_intake_validate.py --intake-json docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.json --json-out docs/odoo-armenia-remaining-blocker-evidence-intake-validation-latest.json --markdown-out docs/odoo-armenia-remaining-blocker-evidence-intake-validation-latest.md$txt$, 'docs/odoo-armenia-remaining-blocker-evidence-intake-validation-latest.json', 'docs/odoo-armenia-remaining-blocker-evidence-intake-validation-latest.md'),
                        (107, 70, 'refresh_remaining_blocker_private_review_runbook', 'public_evidence_freeze', 'safe_command', $txt$./tools/odoo_remaining_blocker_private_review_runbook.py --packet-json docs/odoo-armenia-remaining-blocker-resolution-packet-latest.json --intake-json docs/odoo-armenia-remaining-blocker-evidence-intake-template-latest.json --validation-json docs/odoo-armenia-remaining-blocker-evidence-intake-validation-latest.json --json-out docs/odoo-armenia-remaining-blocker-private-review-runbook-latest.json --markdown-out docs/odoo-armenia-remaining-blocker-private-review-runbook-latest.md$txt$, 'docs/odoo-armenia-remaining-blocker-private-review-runbook-latest.json', 'docs/odoo-armenia-remaining-blocker-private-review-runbook-latest.md'),
                        (108, 80, 'refresh_private_evidence_workspace_manifest', 'public_evidence_freeze', 'safe_command', $txt$./tools/odoo_private_evidence_workspace_manifest.py --json-out docs/odoo-armenia-private-evidence-workspace-manifest-latest.json --markdown-out docs/odoo-armenia-private-evidence-workspace-manifest-latest.md$txt$, 'docs/odoo-armenia-private-evidence-workspace-manifest-latest.json', 'docs/odoo-armenia-private-evidence-workspace-manifest-latest.md'),
                        (109, 90, 'refresh_private_evidence_workspace_bootstrap', 'public_evidence_freeze', 'safe_command', $txt$./tools/odoo_private_evidence_workspace_bootstrap.py --json-out docs/odoo-armenia-private-evidence-workspace-bootstrap-latest.json --markdown-out docs/odoo-armenia-private-evidence-workspace-bootstrap-latest.md$txt$, 'docs/odoo-armenia-private-evidence-workspace-bootstrap-latest.json', 'docs/odoo-armenia-private-evidence-workspace-bootstrap-latest.md'),
                        (110, 100, 'refresh_private_evidence_placement_packet', 'public_evidence_freeze', 'safe_command', $txt$./tools/odoo_private_evidence_placement_packet.py --json-out docs/odoo-armenia-private-evidence-placement-packet-latest.json --markdown-out docs/odoo-armenia-private-evidence-placement-packet-latest.md$txt$, 'docs/odoo-armenia-private-evidence-placement-packet-latest.json', 'docs/odoo-armenia-private-evidence-placement-packet-latest.md'),
                        (111, 110, 'refresh_private_review_receipt_contract', 'public_evidence_freeze', 'safe_command', $txt$./tools/odoo_private_review_receipt_contract.py --json-out docs/odoo-armenia-private-review-receipt-contract-latest.json --markdown-out docs/odoo-armenia-private-review-receipt-contract-latest.md$txt$, 'docs/odoo-armenia-private-review-receipt-contract-latest.json', 'docs/odoo-armenia-private-review-receipt-contract-latest.md'),
                        (112, 120, 'refresh_private_review_receipt_template', 'public_evidence_freeze', 'safe_command', $txt$./tools/odoo_private_review_receipt_template.py --json-out docs/odoo-armenia-private-review-receipt-template-latest.json --markdown-out docs/odoo-armenia-private-review-receipt-template-latest.md$txt$, 'docs/odoo-armenia-private-review-receipt-template-latest.json', 'docs/odoo-armenia-private-review-receipt-template-latest.md'),
                        (113, 130, 'refresh_private_review_receipt_validation', 'public_evidence_freeze', 'safe_command', $txt$./tools/odoo_private_review_receipt_validate.py --json-out docs/odoo-armenia-private-review-receipt-validation-latest.json --markdown-out docs/odoo-armenia-private-review-receipt-validation-latest.md$txt$, 'docs/odoo-armenia-private-review-receipt-validation-latest.json', 'docs/odoo-armenia-private-review-receipt-validation-latest.md'),
                        (114, 140, 'refresh_production_cutover_rehearsal', 'public_evidence_freeze', 'safe_command', $txt$./tools/odoo_production_cutover_rehearsal_packet.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-production-cutover-rehearsal-latest.json --markdown-out docs/odoo-armenia-production-cutover-rehearsal-latest.md$txt$, 'docs/odoo-armenia-production-cutover-rehearsal-latest.json', 'docs/odoo-armenia-production-cutover-rehearsal-latest.md')
                    ) AS command(
                        id,
                        sequence,
                        command_key,
                        phase_key,
                        command_kind,
                        command_text,
                        expected_json_path,
                        expected_markdown_path
                    )
                )
                SELECT
                    command.id,
                    command.sequence,
                    command.command_key::varchar,
                    command.phase_key::varchar,
                    phase.id AS phase_id,
                    command.command_kind::varchar,
                    command.command_text::text,
                    command.expected_json_path::varchar,
                    command.expected_markdown_path::varchar,
                    'safe_now_template'::varchar AS execution_status,
                    true AS can_execute_now,
                    false AS requires_private_or_regulated_evidence,
                    false AS requires_private_evidence,
                    false AS requires_regulated_approval,
                    false AS can_clear_gates,
                    false AS production_ready,
                    'docs/odoo-armenia-production-cutover-rehearsal-latest.json'::varchar AS packet_path,
                    'docs/odoo-armenia-sync-check-latest.json'::varchar AS sync_path,
                    'Read-only command template only: Odoo does not execute this command, inspect private directories, clear gates, import data, call services, crawl sources, or call AI models.'::text AS safety_message,
                    false AS stores_private_evidence,
                    false AS stores_private_receipt_values,
                    false AS stores_source_rows,
                    false AS stores_amounts,
                    false AS stores_credentials,
                    false AS stores_certificates,
                    false AS stores_private_keys,
                    false AS runs_commands,
                    false AS inspects_private_directories,
                    false AS creates_odoo_records,
                    false AS clears_owner_gates,
                    false AS approves_chart,
                    false AS approves_tax_mapping,
                    false AS imports_files,
                    false AS publishes_reports,
                    false AS posts_journals,
                    false AS files_tax_returns,
                    false AS signs_or_submits_einvoices,
                    false AS calls_taxservice,
                    false AS calls_external_services,
                    false AS crawls_sources,
                    false AS indexes_sources,
                    false AS calls_ai_models,
                    now()::timestamp AS snapshot_at
                FROM commands command
                LEFT JOIN l10n_am_oc_production_cutover_rehearsal_queue phase
                  ON phase.phase_key = command.phase_key
            )
        """)

    def action_open_cutover_phase(self):
        self.ensure_one()
        if self.phase_id:
            return {
                "type": "ir.actions.act_window",
                "name": _("Production Cutover Rehearsal Queue"),
                "res_model": "l10n_am_oc.production.cutover.rehearsal.queue",
                "res_id": self.phase_id.id,
                "view_mode": "form",
                "target": "current",
            }
        return {
            "type": "ir.actions.act_window",
            "name": _("Production Cutover Rehearsal Queue"),
            "res_model": "l10n_am_oc.production.cutover.rehearsal.queue",
            "view_mode": "list,form",
            "domain": [("phase_key", "=", "public_evidence_freeze")],
            "target": "current",
        }


class ArmeniaPostApprovalCutoverAction(models.Model):
    _name = "l10n_am_oc.post.approval.cutover.action"
    _description = "Armenia Post-Approval Cutover Action"
    _auto = False
    _order = "sequence, id"

    sequence = fields.Integer(readonly=True)
    action_key = fields.Char(readonly=True)
    phase_key = fields.Char(readonly=True)
    phase_id = fields.Many2one(
        "l10n_am_oc.production.cutover.rehearsal.queue",
        readonly=True,
    )
    action_kind = fields.Selection(
        [
            ("odoo_action", "Odoo review action"),
            ("operator_action", "Operator review action"),
            ("private_command_template", "Private command template"),
            ("safe_command_after_evidence", "Safe command after evidence"),
        ],
        readonly=True,
    )
    action_text = fields.Text(readonly=True)
    action_status = fields.Selection(
        [("blocked_until_evidence", "Blocked until evidence")],
        readonly=True,
    )
    requires_private_or_regulated_evidence = fields.Boolean(readonly=True)
    requires_private_evidence = fields.Boolean(readonly=True)
    requires_regulated_approval = fields.Boolean(readonly=True)
    requires_final_audit = fields.Boolean(readonly=True)
    private_review_runbook_id = fields.Many2one(
        "l10n_am_oc.private.review.runbook",
        readonly=True,
    )
    remaining_blocker_id = fields.Many2one(
        "l10n_am_oc.remaining.blocker.resolution",
        readonly=True,
    )
    blocker_gate_name = fields.Char(readonly=True)
    can_execute_now = fields.Boolean(readonly=True)
    can_clear_gates = fields.Boolean(readonly=True)
    production_ready = fields.Boolean(readonly=True)
    packet_path = fields.Char(readonly=True)
    sync_path = fields.Char(readonly=True)
    safety_message = fields.Text(readonly=True)
    stores_private_evidence = fields.Boolean(readonly=True)
    stores_private_receipt_values = fields.Boolean(readonly=True)
    stores_source_rows = fields.Boolean(readonly=True)
    stores_amounts = fields.Boolean(readonly=True)
    stores_credentials = fields.Boolean(readonly=True)
    stores_certificates = fields.Boolean(readonly=True)
    stores_private_keys = fields.Boolean(readonly=True)
    runs_commands = fields.Boolean(readonly=True)
    inspects_private_directories = fields.Boolean(readonly=True)
    creates_odoo_records = fields.Boolean(readonly=True)
    clears_owner_gates = fields.Boolean(readonly=True)
    approves_chart = fields.Boolean(readonly=True)
    approves_tax_mapping = fields.Boolean(readonly=True)
    imports_files = fields.Boolean(readonly=True)
    publishes_reports = fields.Boolean(readonly=True)
    posts_journals = fields.Boolean(readonly=True)
    files_tax_returns = fields.Boolean(readonly=True)
    signs_or_submits_einvoices = fields.Boolean(readonly=True)
    calls_taxservice = fields.Boolean(readonly=True)
    calls_external_services = fields.Boolean(readonly=True)
    crawls_sources = fields.Boolean(readonly=True)
    indexes_sources = fields.Boolean(readonly=True)
    calls_ai_models = fields.Boolean(readonly=True)
    snapshot_at = fields.Datetime(readonly=True)

    @api.constrains(
        "action_key",
        "phase_key",
        "action_text",
        "action_status",
        "requires_private_or_regulated_evidence",
        "requires_private_evidence",
        "requires_regulated_approval",
        "requires_final_audit",
        "can_execute_now",
        "can_clear_gates",
        "production_ready",
        "stores_private_evidence",
        "stores_private_receipt_values",
        "stores_source_rows",
        "stores_amounts",
        "stores_credentials",
        "stores_certificates",
        "stores_private_keys",
        "runs_commands",
        "inspects_private_directories",
        "creates_odoo_records",
        "clears_owner_gates",
        "approves_chart",
        "approves_tax_mapping",
        "imports_files",
        "publishes_reports",
        "posts_journals",
        "files_tax_returns",
        "signs_or_submits_einvoices",
        "calls_taxservice",
        "calls_external_services",
        "crawls_sources",
        "indexes_sources",
        "calls_ai_models",
    )
    def _check_post_approval_cutover_action_safety(self):
        for row in self:
            if not (row.action_key or "").strip():
                raise ValidationError(_("Post-approval cutover rows must have an action key."))
            if not (row.phase_key or "").strip():
                raise ValidationError(_("Post-approval cutover rows must have a phase key."))
            if row.phase_key == "public_evidence_freeze":
                raise ValidationError(_("Post-approval cutover rows cannot stay in the safe-now public phase."))
            if not (row.action_text or "").strip():
                raise ValidationError(_("Post-approval cutover rows must include action text."))
            if row.action_status != "blocked_until_evidence":
                raise ValidationError(_("Post-approval cutover rows must remain blocked until evidence."))
            if not row.requires_private_or_regulated_evidence:
                raise ValidationError(_("Post-approval cutover rows must require private, regulated, or final evidence."))
            if row.can_execute_now or row.can_clear_gates or row.production_ready:
                raise ValidationError(_("Post-approval cutover rows cannot execute, clear gates, or mark production ready."))
            if (
                row.stores_private_evidence
                or row.stores_private_receipt_values
                or row.stores_source_rows
                or row.stores_amounts
                or row.stores_credentials
                or row.stores_certificates
                or row.stores_private_keys
                or row.runs_commands
                or row.inspects_private_directories
                or row.creates_odoo_records
                or row.clears_owner_gates
                or row.approves_chart
                or row.approves_tax_mapping
                or row.imports_files
                or row.publishes_reports
                or row.posts_journals
                or row.files_tax_returns
                or row.signs_or_submits_einvoices
                or row.calls_taxservice
                or row.calls_external_services
                or row.crawls_sources
                or row.indexes_sources
                or row.calls_ai_models
            ):
                raise ValidationError(
                    _("Post-approval cutover rows cannot execute commands or enable private, external, or production actions.")
                )

    def init(self):
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
        _ensure_sql_view(self.env, "l10n_am_oc.production.cutover.rehearsal.queue")
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(r"""
            CREATE OR REPLACE VIEW l10n_am_oc_post_approval_cutover_action AS (
                WITH actions AS (
                    SELECT *
                    FROM (
                        VALUES
                        (
                            201, 10, 'chart_source_import_review',
                            'accountant_chart_activation_review',
                            'odoo_action',
                            $txt$Odoo UI: Armenia Chart Review > Import Chart Source, then Run Chart Load Proof in a non-production review database.$txt$,
                            false, true, false
                        ),
                        (
                            202, 20, 'chart_replacement_apply_review',
                            'accountant_chart_activation_review',
                            'operator_action',
                            $txt$Replace the draft chart source only after signed accountant/CPA approval, source checksum capture, and a passing chart-load proof.$txt$,
                            false, true, false
                        ),
                        (
                            203, 30, 'tax_einvoice_mapping_review',
                            'cpa_src_tax_einvoice_review',
                            'odoo_action',
                            $txt$Odoo UI: Armenia Chart Review > Tax Report Mappings and Armenia E-Invoice review menus; approve mappings only after CPA/SRC evidence is attached outside public docs.$txt$,
                            false, true, false
                        ),
                        (
                            204, 40, 'taxservice_hayhashvapah_sandbox_review',
                            'cpa_src_tax_einvoice_review',
                            'operator_action',
                            $txt$Review exact HayHashvapah MCP or HTTP/API adapter contract, sandbox scope, credential custody, certificate custody, and live-submission approval before enabling any runtime connector.$txt$,
                            false, true, false
                        ),
                        (
                            205, 50, 'armosphera_private_preflight_after_exports',
                            'private_armosphera_tb_gl_preflight',
                            'private_command_template',
                            $txt$Explicit paths: ./tools/odoo_armosphera_private_export_preflight.py --trial-balance-file "$PRIVATE_TB_CSV" --general-ledger-file "$PRIVATE_GL_CSV" --period-start "$PERIOD_START" --period-end "$PERIOD_END" --json-out private/armosphera-llc-tb-gl/private-preflight-latest.json --markdown-out private/armosphera-llc-tb-gl/private-preflight-latest.md; auto-detect when exactly one canonical TB and GL file are in the private drop zone: ./tools/odoo_armosphera_private_export_preflight.py --auto-detect-private-pair --period-start "$PERIOD_START" --period-end "$PERIOD_END" --json-out private/armosphera-llc-tb-gl/private-preflight-latest.json --markdown-out private/armosphera-llc-tb-gl/private-preflight-latest.md$txt$,
                            true, false, false
                        ),
                        (
                            206, 60, 'odoo_pair_preflight_receipt_review',
                            'private_armosphera_tb_gl_preflight',
                            'odoo_action',
                            $txt$Odoo UI: External Finance > Private Export Receipts > Preflight TB/GL Pair; store only aggregate count/status receipt fields.$txt$,
                            true, false, false
                        ),
                        (
                            207, 70, 'guarded_pair_import_review',
                            'private_armosphera_tb_gl_preflight',
                            'odoo_action',
                            $txt$Odoo UI: External Finance > Private Export Receipts > Import TB/GL Pair for Review; create draft review batches only, with no confirmed publication and no journal posting.$txt$,
                            true, false, false
                        ),
                        (
                            208, 80, 'publish_external_source_summaries',
                            'private_armosphera_tb_gl_preflight',
                            'odoo_action',
                            $txt$After private review approval, publish source-of-record summaries for statements, analysis, ratios, trends, and dashboard consumers without creating Odoo accounting moves.$txt$,
                            true, false, false
                        ),
                        (
                            209, 90, 'rag_ai_policy_activation_review',
                            'community_rag_policy_review',
                            'operator_action',
                            $txt$Before any Community RAG activation, approve source terms, robots/crawl scope, storage policy, provider/model policy, and no-private-data guardrails.$txt$,
                            false, false, true
                        ),
                        (
                            210, 100, 'final_sync_after_private_review',
                            'final_completion_audit',
                            'safe_command_after_evidence',
                            $txt$./tools/odoo_armenia_sync_check.py --json-out docs/odoo-armenia-sync-check-latest.json --markdown-out docs/odoo-armenia-sync-check-latest.md$txt$,
                            true, true, true
                        ),
                        (
                            211, 110, 'final_objective_completion_audit',
                            'final_completion_audit',
                            'safe_command_after_evidence',
                            $txt$./tools/odoo_objective_completion_gap_audit.py --sync-json docs/odoo-armenia-sync-check-latest.json --json-out docs/odoo-armenia-objective-completion-gap-audit-latest.json --markdown-out docs/odoo-armenia-objective-completion-gap-audit-latest.md$txt$,
                            true, true, true
                        )
                    ) AS action(
                        id,
                        sequence,
                        action_key,
                        phase_key,
                        action_kind,
                        action_text,
                        requires_private_evidence,
                        requires_regulated_approval,
                        requires_final_audit
                    )
                )
                SELECT
                    action.id,
                    action.sequence,
                    action.action_key::varchar,
                    action.phase_key::varchar,
                    phase.id AS phase_id,
                    action.action_kind::varchar,
                    action.action_text::text,
                    'blocked_until_evidence'::varchar AS action_status,
                    true AS requires_private_or_regulated_evidence,
                    action.requires_private_evidence,
                    action.requires_regulated_approval,
                    action.requires_final_audit,
                    phase.private_review_runbook_id,
                    phase.remaining_blocker_id,
                    phase.blocker_gate_name::varchar,
                    false AS can_execute_now,
                    false AS can_clear_gates,
                    false AS production_ready,
                    'docs/odoo-armenia-production-cutover-rehearsal-latest.json'::varchar AS packet_path,
                    'docs/odoo-armenia-sync-check-latest.json'::varchar AS sync_path,
                    'Read-only post-approval action template only: Odoo does not execute this action, inspect private directories, clear gates, import data, call services, crawl sources, or call AI models.'::text AS safety_message,
                    false AS stores_private_evidence,
                    false AS stores_private_receipt_values,
                    false AS stores_source_rows,
                    false AS stores_amounts,
                    false AS stores_credentials,
                    false AS stores_certificates,
                    false AS stores_private_keys,
                    false AS runs_commands,
                    false AS inspects_private_directories,
                    false AS creates_odoo_records,
                    false AS clears_owner_gates,
                    false AS approves_chart,
                    false AS approves_tax_mapping,
                    false AS imports_files,
                    false AS publishes_reports,
                    false AS posts_journals,
                    false AS files_tax_returns,
                    false AS signs_or_submits_einvoices,
                    false AS calls_taxservice,
                    false AS calls_external_services,
                    false AS crawls_sources,
                    false AS indexes_sources,
                    false AS calls_ai_models,
                    now()::timestamp AS snapshot_at
                FROM actions action
                LEFT JOIN l10n_am_oc_production_cutover_rehearsal_queue phase
                  ON phase.phase_key = action.phase_key
            )
        """)

    def action_open_cutover_phase(self):
        self.ensure_one()
        if self.phase_id:
            return {
                "type": "ir.actions.act_window",
                "name": _("Production Cutover Rehearsal Queue"),
                "res_model": "l10n_am_oc.production.cutover.rehearsal.queue",
                "res_id": self.phase_id.id,
                "view_mode": "form",
                "target": "current",
            }
        return {
            "type": "ir.actions.act_window",
            "name": _("Production Cutover Rehearsal Queue"),
            "res_model": "l10n_am_oc.production.cutover.rehearsal.queue",
            "view_mode": "list,form",
            "domain": [("phase_key", "=", self.phase_key)],
            "target": "current",
        }

    def action_open_private_review_runbook(self):
        self.ensure_one()
        if self.private_review_runbook_id:
            return {
                "type": "ir.actions.act_window",
                "name": _("Private Review Runbook"),
                "res_model": "l10n_am_oc.private.review.runbook",
                "res_id": self.private_review_runbook_id.id,
                "view_mode": "form",
                "target": "current",
            }
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Review Runbook"),
            "res_model": "l10n_am_oc.private.review.runbook",
            "view_mode": "list,form",
            "target": "current",
        }

    def action_open_remaining_blocker(self):
        self.ensure_one()
        if self.remaining_blocker_id:
            return {
                "type": "ir.actions.act_window",
                "name": _("Remaining Blocker Resolution"),
                "res_model": "l10n_am_oc.remaining.blocker.resolution",
                "res_id": self.remaining_blocker_id.id,
                "view_mode": "form",
                "target": "current",
            }
        return {
            "type": "ir.actions.act_window",
            "name": _("Remaining Blocker Resolution"),
            "res_model": "l10n_am_oc.remaining.blocker.resolution",
            "view_mode": "list,form",
            "domain": [("current_status", "=", "blocked")],
            "target": "current",
        }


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
        # --- odoo-arm view-init-order patch (begin) ---
        # Odoo Armenia init-order safety: ensure every sibling model in this
        # module (real tables AND views) is initialized before this view
        # issues CREATE OR REPLACE VIEW. Several l10n_am_* modules define
        # views whose JOIN/SELECT references tables and OTHER VIEWS
        # registered LATER in the same source file; Odoo's default per-model
        # init_models ordering runs the view's `init()` before its tables and
        # dependent views exist, producing UndefinedTable errors.
        #
        # Fix: a per-cursor two-phase build with a fixpoint loop. Phase A
        # pre-builds every sibling real-table model (`_auto_init()`,
        # idempotent). Phase B pre-builds every sibling view (`init()`,
        # idempotent — CREATE OR REPLACE VIEW rebuilds in place). Both phases
        # iterate until either everything is built or no progress is
        # possible.
        #
        # CRITICAL: phase A MUST NOT roll back the cursor on failure,
        # because the rollback would undo table creations from prior
        # iterations and from prior views. Phase B's view init failures do
        # roll back (the view is rebuilt in the next iteration anyway).
        import logging
        _logger = logging.getLogger("odoo.addons." + (self._module or "_"))


        def _sql_table_exists(cr, tablename):
            from odoo.tools.sql import table_exists
            return table_exists(cr, tablename)

        _registry = self.env.registry
        _module = getattr(self, "_module", None)
        if _module:
            _progress_set = getattr(_registry, "_odoo_arm_view_init_progress", None)
            if _progress_set is None:
                _progress_set = set()
                setattr(_registry, "_odoo_arm_view_init_progress", _progress_set)
            _built_set = getattr(_registry, "_odoo_arm_view_init_built", None)
            if _built_set is None:
                _built_set = set()
                setattr(_registry, "_odoo_arm_view_init_built", _built_set)
            _cr_id = id(self.env.cr)
            _phase_key = (_cr_id, _module, self._name)
            if _phase_key not in _progress_set and _phase_key not in _built_set:
                _progress_set.add(_phase_key)
                try:
                    # Phase A: pre-build all sibling real-table models.
                    # Do NOT rollback on failure — we want partial progress
                    # to stick so subsequent iterations / phases can build on
                    # it. Phase A's only "failure" mode is FK references to
                    # other (later-built) sibling tables, which resolve on
                    # the next iteration once those tables exist.
                    _table_todo = [
                        _n for _n, _m in _registry.models.items()
                        if _m._module == _module and _m._auto and _n != self._name
                    ]
                    _logger.debug(
                        "odoo-arm view-init: %s phase A: %d tables to create",
                        self._name, len(_table_todo),
                    )
                    for _iter in range(40):
                        _created = False
                        # Re-run _auto_init on EVERY sibling table every
                        # iteration. _auto_init is idempotent (no-op if the
                        # table already exists), so this is safe. The reason
                        # we re-run on every iteration: phase B below rolls
                        # back the transaction when a view build fails, which
                        # also undoes phase A's prior table creations. We
                        # need to re-create those tables so the next phase B
                        # iteration has the dependencies it needs.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                                _created = True
                            except Exception as _exc:
                                _logger.debug(
                                    "odoo-arm view-init: %s _auto_init(%s) failed: %s",
                                    self._name, _n, _exc,
                                )
                        if not _created:
                            break
                    # Verify tables actually exist after Phase A.
                    _missing = [
                        _n for _n in _table_todo
                        if not _sql_table_exists(self.env.cr, self.env[_n]._table)
                    ]
                    if _missing:
                        _logger.warning(
                            "odoo-arm view-init: %s phase A: %d/%d tables MISSING after _auto_init: %s",
                            self._name, len(_missing), len(_table_todo), _missing,
                        )

                    # Phase B: pre-build sibling view models in the same module
                    # until no further progress is possible. Each sibling
                    # view's init() is wrapped in a SAVEPOINT so that a failed
                    # CREATE VIEW only rolls back to that savepoint — the
                    # surrounding transaction (including Phase A's table
                    # creations) is preserved for subsequent iterations and
                    # for the current view's own SQL at the end.
                    for _phase_iter in range(50):
                        # Re-run Phase A — idempotent, no-op for tables that
                        # already exist. Necessary in case a previous phase
                        # B iteration aborted and rolled back the transaction.
                        for _n in _table_todo:
                            try:
                                self.env[_n]._auto_init()
                            except Exception:
                                pass

                        _built_any = False
                        for _n, _m in _registry.models.items():
                            if _m._module != _module or _m._auto or _n == self._name:
                                continue
                            _child_key = (_cr_id, _module, _n)
                            if _child_key in _progress_set or _child_key in _built_set:
                                continue
                            _progress_set.add(_child_key)
                            _sp_name = "odoo_arm_sp_%d" % (_phase_iter * 10000 + len(_progress_set))
                            try:
                                self.env.cr.execute("SAVEPOINT %s" % _sp_name)
                                self.env[_n].init()
                                self.env.cr.execute("RELEASE SAVEPOINT %s" % _sp_name)
                                _built_set.add(_child_key)
                                _built_any = True
                            except Exception:
                                try:
                                    self.env.cr.execute("ROLLBACK TO SAVEPOINT %s" % _sp_name)
                                except Exception:
                                    pass
                            finally:
                                _progress_set.discard(_child_key)
                        if not _built_any:
                            break
                    _built_set.add(_phase_key)
                finally:
                    _progress_set.discard(_phase_key)
        # --- odoo-arm view-init-order patch (end) ---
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


class ArmeniaPrivateReviewReceiptIntakeWizard(models.TransientModel):
    _name = "l10n_am_oc.private.review.receipt.intake.wizard"
    _description = "Armenia Private Review Receipt Intake Preview Wizard"

    validation_payload = fields.Text(
        required=True,
        help="Paste the JSON output from tools/odoo_private_review_receipt_validate.py. Do not paste private receipt values or evidence files.",
    )
    source_kind = fields.Selection(
        _PRIVATE_REVIEW_RECEIPT_SOURCE_KIND,
        default="operator_supplied",
        required=True,
        help="Use public generated for checked validation packets generated by project tools; it still does not count as private operator evidence.",
    )

    def action_create_preview(self):
        self.ensure_one()
        preview = self.env["l10n_am_oc.private.review.receipt.intake"].create(
            self._prepare_preview_values()
        )
        return {
            "type": "ir.actions.act_window",
            "name": _("Private Receipt Intake Preview"),
            "res_model": "l10n_am_oc.private.review.receipt.intake",
            "res_id": preview.id,
            "view_mode": "form",
            "target": "current",
        }

    def _prepare_preview_values(self):
        self.ensure_one()
        payload_text = self.validation_payload or ""
        payload_hash = hashlib.sha256(payload_text.encode("utf-8")).hexdigest()
        base_values = {
            "name": _("Private review receipt validation preview"),
            "source_kind": self.source_kind or "operator_supplied",
            "validation_status": "invalid_json",
            "payload_hash": payload_hash,
            "source_template_schema": "",
            "source_contract_schema": "",
            "source_contract_status": "",
            "source_placement_status": "",
            "receipt_count": 0,
            "matched_receipt_count": 0,
            "unknown_receipt_count": 0,
            "blocked_gate_count": 0,
            "expected_public_receipt_field_count": 0,
            "provided_public_receipt_field_count": 0,
            "filled_public_receipt_field_count": 0,
            "missing_public_receipt_field_value_count": 0,
            "unknown_public_receipt_field_count": 0,
            "unsafe_key_count": 0,
            "receipt_ready_count": 0,
            "can_clear_gate_from_validation_count": 0,
            "production_ready": False,
            "unknown_receipt_ids": "",
            "unknown_public_receipt_field_keys": "",
            "unsafe_key_paths": "",
            "payload_stored": False,
            "receipt_value_body_stored": False,
            "stores_private_file_paths": False,
            "stores_private_file_names": False,
            "stores_private_hashes": False,
            "stores_source_headers": False,
            "stores_source_rows": False,
            "stores_amounts_or_totals": False,
            "stores_partner_names": False,
            "stores_taxpayer_identifiers": False,
            "stores_credentials": False,
            "stores_certificates": False,
            "stores_private_keys": False,
            "imports_files": False,
            "clears_owner_gates": False,
            "approves_chart": False,
            "approves_tax_mapping": False,
            "files_tax_returns": False,
            "signs_or_submits_einvoices": False,
            "publishes_reports": False,
            "posts_journals": False,
            "calls_taxservice": False,
            "calls_external_services": False,
            "calls_ai_models": False,
            "line_ids": [],
        }
        try:
            payload = json.loads(payload_text)
        except (TypeError, ValueError):
            return {
                **base_values,
                "unknown_receipt_ids": "valid_json",
            }
        if not isinstance(payload, dict):
            return {
                **base_values,
                "validation_status": "invalid_shape",
                "unknown_receipt_ids": "json_object",
            }

        schema = str(payload.get("schema") or "").strip()
        summary = payload.get("summary") if isinstance(payload.get("summary"), dict) else {}
        validation_status = self._validation_status(payload.get("validation_status"))
        if schema != "odoo_armenia_private_review_receipt_validation.v1":
            validation_status = "schema_mismatch"

        line_commands = []
        if schema == "odoo_armenia_private_review_receipt_validation.v1":
            for sequence, receipt in enumerate(payload.get("receipts") or [], start=1):
                if not isinstance(receipt, dict):
                    continue
                bundle_id = str(receipt.get("bundle_id") or "").strip()
                if not bundle_id:
                    continue
                line_commands.append((0, 0, {
                    "sequence": sequence * 10,
                    "bundle_id": bundle_id,
                    "bundle_name": str(receipt.get("bundle_name") or "").strip(),
                    "public_receipt_schema_id": str(
                        receipt.get("public_receipt_schema_id") or ""
                    ).strip(),
                    "blocked_gate_count": self._int(receipt.get("blocked_gate_count")),
                    "expected_public_receipt_field_count": self._int(
                        receipt.get("expected_public_receipt_field_count")
                    ),
                    "provided_public_receipt_field_count": self._int(
                        receipt.get("provided_public_receipt_field_count")
                    ),
                    "filled_public_receipt_field_count": self._int(
                        receipt.get("filled_public_receipt_field_count")
                    ),
                    "missing_public_receipt_field_value_count": self._int(
                        receipt.get("missing_public_receipt_field_value_count")
                    ),
                    "unknown_public_receipt_field_count": self._int(
                        receipt.get("unknown_public_receipt_field_count")
                    ),
                    "missing_public_receipt_field_keys": "\n".join(
                        self._list(receipt.get("missing_public_receipt_field_keys"))
                    ),
                    "receipt_status": self._receipt_status(receipt.get("receipt_status")),
                    "receipt_ready": bool(receipt.get("receipt_ready")),
                    "can_clear_gate_from_validation": False,
                }))

        return {
            **base_values,
            "name": _("Private review receipt validation %s") % fields.Date.context_today(self),
            "validation_status": validation_status,
            "source_template_schema": str(payload.get("source_template_schema") or "").strip(),
            "source_contract_schema": str(payload.get("source_contract_schema") or "").strip(),
            "source_contract_status": str(payload.get("source_contract_status") or "").strip(),
            "source_placement_status": str(payload.get("source_placement_status") or "").strip(),
            "receipt_count": self._int(summary.get("receipt_count")),
            "matched_receipt_count": self._int(summary.get("matched_receipt_count")),
            "unknown_receipt_count": self._int(summary.get("unknown_receipt_count")),
            "blocked_gate_count": self._int(summary.get("blocked_gate_count")),
            "expected_public_receipt_field_count": self._int(
                summary.get("expected_public_receipt_field_count")
            ),
            "provided_public_receipt_field_count": self._int(
                summary.get("provided_public_receipt_field_count")
            ),
            "filled_public_receipt_field_count": self._int(
                summary.get("filled_public_receipt_field_count")
            ),
            "missing_public_receipt_field_value_count": self._int(
                summary.get("missing_public_receipt_field_value_count")
            ),
            "unknown_public_receipt_field_count": self._int(
                summary.get("unknown_public_receipt_field_count")
            ),
            "unsafe_key_count": self._int(summary.get("unsafe_key_count")),
            "receipt_ready_count": self._int(summary.get("receipt_ready_count")),
            "can_clear_gate_from_validation_count": 0,
            "production_ready": False,
            "unknown_receipt_ids": "\n".join(self._list(payload.get("unknown_receipt_ids"))),
            "unknown_public_receipt_field_keys": "\n".join(
                self._list(payload.get("unknown_public_receipt_field_keys"))
            ),
            "unsafe_key_paths": "\n".join(self._list(payload.get("unsafe_key_paths"))),
            "line_ids": line_commands,
        }

    @staticmethod
    def _int(value):
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def _list(value):
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        if isinstance(value, str) and value.strip():
            return [value.strip()]
        return []

    @staticmethod
    def _validation_status(value):
        value = str(value or "").strip()
        known = {status for status, _label in _PRIVATE_REVIEW_RECEIPT_VALIDATION_STATUS}
        return value if value in known else "unsafe_or_invalid_receipt_shape"

    @staticmethod
    def _receipt_status(value):
        value = str(value or "").strip()
        known = {status for status, _label in _PRIVATE_REVIEW_RECEIPT_STATUS}
        return value if value in known else "unknown"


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
