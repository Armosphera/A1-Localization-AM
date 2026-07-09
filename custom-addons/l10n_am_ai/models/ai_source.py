import hashlib
import re

from odoo import _, api, fields, models, tools
from odoo.exceptions import UserError


ARMENIAN_RE = re.compile(r"[԰-֏]")
CYRILLIC_RE = re.compile(r"[Ѐ-ӿ]")


def detect_language(text):
    """Best-effort language guess for Armenian / Russian / English.

    Used by the copilot controller to route to a per-language backend.
    Keeps the rule simple: Armenian if Armenian characters dominate,
    Russian if Cyrillic is dominant, otherwise English.
    """
    if not text:
        return "en"
    armenian = len(ARMENIAN_RE.findall(text))
    cyrillic = len(CYRILLIC_RE.findall(text))
    other_alpha = sum(1 for ch in text if ch.isalpha() and not (
        0x0530 <= ord(ch) <= 0x058F or 0x0400 <= ord(ch) <= 0x04FF
    ))
    total = armenian + cyrillic + other_alpha
    if total == 0:
        return "en"
    if armenian / total >= 0.4:
        return "hy"
    if cyrillic / total >= 0.3:
        return "ru"
    return "en"


def _tokenize(text):
    return re.findall(r"[\w԰-֏]+", (text or "").lower(), flags=re.UNICODE)


RECOMMENDED_PUBLIC_SOURCE_DOMAINS = {
    "arlis.am",
    "petekamutner.am",
    "datalex.am",
    "accountant.am",
}

RECOMMENDED_PUBLIC_SOURCE_URL_VARIANTS = {
    "https://www.arlis.am",
    "https://arlis.am",
    "https://www.petekamutner.am",
    "https://petekamutner.am",
    "https://www.datalex.am",
    "https://datalex.am",
    "https://www.accountant.am",
    "https://accountant.am",
}


def _source_url_key(url):
    return (url or "").rstrip("/")


def _source_domain_key(url):
    value = _source_url_key(url).lower()
    for prefix in ("https://", "http://"):
        if value.startswith(prefix):
            value = value[len(prefix):]
            break
    value = value.split("/", 1)[0].split(":", 1)[0]
    if value.startswith("www."):
        value = value[4:]
    return value


def _is_recommended_public_source(url):
    return (
        _source_url_key(url).lower() in RECOMMENDED_PUBLIC_SOURCE_URL_VARIANTS
        or _source_domain_key(url) in RECOMMENDED_PUBLIC_SOURCE_DOMAINS
    )


class ArmeniaAISource(models.Model):
    _name = "l10n_am.ai.source"
    _description = "Armenia AI Source"
    _order = "authority_rank, name"

    name = fields.Char(required=True)
    url = fields.Char(required=True)
    source_type = fields.Selection(
        [
            ("law", "Law or regulation"),
            ("tax_authority", "Tax authority guidance"),
            ("court", "Court or practice material"),
            ("commentary", "Professional commentary"),
            ("memory", "Approved internal memory"),
        ],
        required=True,
    )
    authority_rank = fields.Integer(required=True, default=100)
    crawl_allowed = fields.Boolean(default=False)
    index_allowed = fields.Boolean(default=False)
    approval_status = fields.Selection(
        [
            ("pending", "Pending owner approval"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        required=True,
        default="pending",
    )
    robots_review_status = fields.Selection(
        [
            ("pending", "Pending review"),
            ("allowed", "Allowed"),
            ("blocked", "Blocked"),
            ("not_required", "Not required"),
        ],
        required=True,
        default="pending",
    )
    storage_policy = fields.Selection(
        [
            ("metadata_only", "Metadata only"),
            ("snippets", "Approved snippets"),
            ("full_text", "Approved full text"),
        ],
        required=True,
        default="metadata_only",
    )
    readiness_status = fields.Selection(
        [
            ("blocked", "Blocked"),
            ("ready", "Ready for RAG"),
        ],
        compute="_compute_readiness",
        store=True,
    )
    readiness_message = fields.Text(compute="_compute_readiness", store=True)
    last_reviewed_on = fields.Date()
    active = fields.Boolean(default=True)
    notes = fields.Text()

    @api.depends("active", "approval_status", "robots_review_status", "storage_policy", "crawl_allowed", "index_allowed")
    def _compute_readiness(self):
        for source in self:
            blockers = []
            if not source.active:
                blockers.append(_("inactive"))
            if source.approval_status != "approved":
                blockers.append(_("owner approval pending"))
            if not source.crawl_allowed:
                blockers.append(_("crawling disabled"))
            if not source.index_allowed:
                blockers.append(_("indexing disabled"))
            if source.robots_review_status not in ("allowed", "not_required"):
                blockers.append(_("robots/source policy review pending"))
            if source.storage_policy == "metadata_only":
                blockers.append(_("content storage policy is metadata-only"))

            source.readiness_status = "blocked" if blockers else "ready"
            source.readiness_message = ", ".join(blockers) if blockers else _("Ready for gated RAG ingestion.")


class ArmeniaAISourceApprovalPacket(models.Model):
    _name = "l10n_am.ai.source.approval.packet"
    _description = "Armenia AI RAG Source Approval Packet"
    _order = "source_authority_rank, source_id, id"

    name = fields.Char(required=True, default=lambda self: _("Armenia AI RAG source approval packet"))
    source_id = fields.Many2one("l10n_am.ai.source", required=True, ondelete="cascade")
    source_url = fields.Char(related="source_id.url", readonly=True)
    source_type = fields.Selection(related="source_id.source_type", readonly=True)
    source_authority_rank = fields.Integer(related="source_id.authority_rank", store=True, readonly=True)
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("blocked", "Blocked"),
            ("ready_for_source_update", "Ready for Source Update"),
            ("applied_to_source", "Applied to Source"),
            ("rejected", "Rejected"),
        ],
        required=True,
        default="draft",
        readonly=True,
    )
    owner_approval_status = fields.Selection(
        [
            ("pending", "Pending"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        required=True,
        default="pending",
    )
    legal_review_status = fields.Selection(
        [
            ("pending", "Pending"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        required=True,
        default="pending",
    )
    robots_review_status = fields.Selection(
        [
            ("pending", "Pending"),
            ("allowed", "Allowed"),
            ("blocked", "Blocked"),
            ("not_required", "Not required"),
        ],
        required=True,
        default="pending",
    )
    storage_policy = fields.Selection(
        [
            ("metadata_only", "Metadata only"),
            ("snippets", "Approved snippets"),
            ("full_text", "Approved full text"),
        ],
        required=True,
        default="metadata_only",
    )
    crawl_policy = fields.Selection(
        [
            ("disabled", "Disabled"),
            ("approved_limited", "Approved limited scope"),
            ("approved_full_domain", "Approved full domain"),
        ],
        required=True,
        default="disabled",
    )
    index_policy = fields.Selection(
        [
            ("disabled", "Disabled"),
            ("approved", "Approved"),
        ],
        required=True,
        default="disabled",
    )
    content_scope = fields.Selection(
        [
            ("accounting_tax_only", "Accounting and tax only"),
            ("selected_urls_only", "Selected URLs only"),
            ("official_domain", "Official domain"),
        ],
        required=True,
        default="accounting_tax_only",
    )
    allowed_url_patterns = fields.Text()
    excluded_url_patterns = fields.Text()
    max_pages = fields.Integer(default=0)
    max_depth = fields.Integer(default=0)
    retention_days = fields.Integer(default=0)
    pii_policy_status = fields.Selection(
        [
            ("pending", "Pending"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        required=True,
        default="pending",
    )
    copyright_policy_status = fields.Selection(
        [
            ("pending", "Pending"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        required=True,
        default="pending",
    )
    source_write_applied = fields.Boolean(readonly=True, default=False)
    last_evaluated_at = fields.Datetime(readonly=True)
    applied_at = fields.Datetime(readonly=True)
    approval_blockers = fields.Text(readonly=True)
    result_message = fields.Text(readonly=True)
    crawl_attempted = fields.Boolean(readonly=True, default=False)
    index_attempted = fields.Boolean(readonly=True, default=False)
    model_calls_attempted = fields.Boolean(readonly=True, default=False)
    credentials_stored = fields.Boolean(readonly=True, default=False)
    accounting_record_mutation_allowed = fields.Boolean(readonly=True, default=False)
    journal_posting_allowed = fields.Boolean(readonly=True, default=False)
    filing_submission_allowed = fields.Boolean(readonly=True, default=False)
    notes = fields.Text()

    _source_unique = models.Constraint(
        "UNIQUE(source_id)",
        "Only one Armenia AI source approval packet is allowed per source.",
    )

    @api.model
    def action_generate_source_approval_packets(self):
        packets = self.browse()
        existing_source_ids = set(self.search([]).mapped("source_id").ids)
        for source in self.env["l10n_am.ai.source"].search([("active", "=", True)]):
            if source.id in existing_source_ids:
                continue
            packet = self.create({
                "name": _("RAG source approval - %(source)s", source=source.name),
                "source_id": source.id,
                "robots_review_status": source.robots_review_status,
                "storage_policy": source.storage_policy,
                "crawl_policy": "approved_limited" if source.crawl_allowed else "disabled",
                "index_policy": "approved" if source.index_allowed else "disabled",
            })
            packet.action_evaluate_packet()
            packets |= packet
        return {
            "type": "ir.actions.act_window",
            "name": _("Armenia AI RAG Source Approval Packets"),
            "res_model": self._name,
            "view_mode": "list,form",
            "target": "current",
        }

    def action_evaluate_packet(self):
        for packet in self:
            blockers = packet._get_approval_blockers()
            rejected = any(status == "rejected" for status in (
                packet.owner_approval_status,
                packet.legal_review_status,
                packet.pii_policy_status,
                packet.copyright_policy_status,
            )) or packet.robots_review_status == "blocked"
            if rejected:
                state = "rejected"
            elif blockers:
                state = "blocked"
            else:
                state = "ready_for_source_update"
            packet.write({
                "state": state,
                "approval_blockers": "\n".join(blockers),
                "result_message": packet._format_result_message(state, blockers),
                "last_evaluated_at": fields.Datetime.now(),
                "crawl_attempted": False,
                "index_attempted": False,
                "model_calls_attempted": False,
                "credentials_stored": False,
                "accounting_record_mutation_allowed": False,
                "journal_posting_allowed": False,
                "filing_submission_allowed": False,
            })
        return True

    def action_apply_to_source(self):
        for packet in self:
            packet.action_evaluate_packet()
            if packet.state != "ready_for_source_update":
                raise UserError(_("Source approval packet is not ready for source metadata update."))
            packet.source_id.write({
                "approval_status": "approved",
                "robots_review_status": packet.robots_review_status,
                "storage_policy": packet.storage_policy,
                "crawl_allowed": packet.crawl_policy in ("approved_limited", "approved_full_domain"),
                "index_allowed": packet.index_policy == "approved",
                "last_reviewed_on": fields.Date.context_today(packet),
                "notes": packet._format_source_notes(),
            })
            packet.write({
                "state": "applied_to_source",
                "source_write_applied": True,
                "applied_at": fields.Datetime.now(),
                "result_message": _(
                    "Approved metadata was applied to the AI source. No crawl, indexing, model call, credential storage, "
                    "accounting mutation, journal posting, or filing submission was performed."
                ),
                "crawl_attempted": False,
                "index_attempted": False,
                "model_calls_attempted": False,
                "credentials_stored": False,
                "accounting_record_mutation_allowed": False,
                "journal_posting_allowed": False,
                "filing_submission_allowed": False,
            })
        return True

    def action_record_recommended_metadata_only_owner_approval(self):
        for packet in self:
            if not _is_recommended_public_source(packet.source_id.url):
                raise UserError(_(
                    "Recommended metadata-only approval is limited to the four seeded public Armenian RAG sources."
                ))
        for packet in self:
            notes = packet.notes or ""
            recommended_note = _(
                "Sam approved this source for metadata-only Community RAG planning. Legal, robots/source, "
                "PII/retention, copyright/content, storage, crawl, and index approvals are still required "
                "before source content is crawled, stored, indexed, embedded, sent to models, or used in production."
            )
            if recommended_note not in notes:
                notes = "\n".join(filter(None, [notes, recommended_note]))
            packet.write({
                "owner_approval_status": "approved",
                "storage_policy": "metadata_only",
                "crawl_policy": "disabled",
                "index_policy": "disabled",
                "content_scope": "accounting_tax_only",
                "max_pages": 0,
                "max_depth": 0,
                "retention_days": 0,
                "source_write_applied": False,
                "crawl_attempted": False,
                "index_attempted": False,
                "model_calls_attempted": False,
                "credentials_stored": False,
                "accounting_record_mutation_allowed": False,
                "journal_posting_allowed": False,
                "filing_submission_allowed": False,
                "notes": notes,
            })
        self.action_evaluate_packet()
        return True

    @api.model
    def action_record_recommended_metadata_only_owner_approval_for_sources(self):
        packets = self.search([]).filtered(lambda packet: _is_recommended_public_source(packet.source_id.url))
        found_domains = {_source_domain_key(packet.source_id.url) for packet in packets}
        missing_domains = sorted(RECOMMENDED_PUBLIC_SOURCE_DOMAINS - found_domains)
        if missing_domains:
            raise UserError(_(
                "Missing seeded Armenian RAG source approval packets: %(domains)s",
                domains=", ".join(missing_domains),
            ))
        packets.action_record_recommended_metadata_only_owner_approval()
        return {
            "type": "ir.actions.act_window",
            "name": _("Recommended Metadata-Only RAG Source Approvals"),
            "res_model": self._name,
            "view_mode": "list,form",
            "domain": [("id", "in", packets.ids)],
            "target": "current",
        }

    def _get_approval_blockers(self):
        self.ensure_one()
        blockers = []
        if self.owner_approval_status != "approved":
            blockers.append(_("owner approval is not approved"))
        if self.legal_review_status != "approved":
            blockers.append(_("legal review is not approved"))
        if self.robots_review_status not in ("allowed", "not_required"):
            blockers.append(_("robots/source policy is not allowed"))
        if self.storage_policy == "metadata_only":
            blockers.append(_("storage policy remains metadata-only"))
        if self.crawl_policy == "disabled":
            blockers.append(_("crawl policy is disabled"))
        if self.index_policy == "disabled":
            blockers.append(_("index policy is disabled"))
        if self.pii_policy_status != "approved":
            blockers.append(_("PII/data-retention policy is not approved"))
        if self.copyright_policy_status != "approved":
            blockers.append(_("copyright/content policy is not approved"))
        if self.crawl_policy != "disabled" and (self.max_pages <= 0 or self.max_depth <= 0):
            blockers.append(_("approved crawl policy requires max pages and max depth"))
        if self.storage_policy != "metadata_only" and self.retention_days <= 0:
            blockers.append(_("approved content storage requires a positive retention period"))
        return blockers

    def _format_result_message(self, state, blockers):
        if state == "ready_for_source_update":
            return _(
                "Source policy is ready to apply as metadata. This did not crawl, index, call a model, "
                "store credentials, mutate accounting records, post journals, or submit filings."
            )
        if state == "rejected":
            return _("Source policy is rejected or explicitly blocked: %(blockers)s", blockers=", ".join(blockers))
        return _("Source policy is blocked: %(blockers)s", blockers=", ".join(blockers))

    def _format_source_notes(self):
        self.ensure_one()
        return "\n".join(filter(None, [
            _("Approved through RAG source approval packet %(packet)s.", packet=self.display_name),
            _("Content scope: %(scope)s", scope=self.content_scope),
            _("Allowed URL patterns: %(patterns)s", patterns=self.allowed_url_patterns or ""),
            _("Excluded URL patterns: %(patterns)s", patterns=self.excluded_url_patterns or ""),
            _("Retention days: %(days)s", days=self.retention_days),
            self.notes or "",
        ]))


class ArmeniaAIRAGIngestionChecklistLine(models.Model):
    _name = "l10n_am.ai.rag.ingestion.checklist.line"
    _description = "Armenia AI RAG Ingestion Checklist Line"
    _auto = False
    _order = "authority_rank, name, id"

    source_id = fields.Many2one("l10n_am.ai.source", readonly=True)
    packet_id = fields.Many2one("l10n_am.ai.source.approval.packet", readonly=True)
    name = fields.Char(readonly=True)
    url = fields.Char(readonly=True)
    source_type = fields.Selection(
        [
            ("law", "Law or regulation"),
            ("tax_authority", "Tax authority guidance"),
            ("court", "Court or practice material"),
            ("commentary", "Professional commentary"),
            ("memory", "Approved internal memory"),
        ],
        readonly=True,
    )
    authority_rank = fields.Integer(readonly=True)
    active = fields.Boolean(readonly=True)
    source_readiness_status = fields.Selection(
        [
            ("blocked", "Blocked"),
            ("ready", "Ready for RAG"),
        ],
        readonly=True,
    )
    approval_status = fields.Selection(
        [
            ("pending", "Pending owner approval"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        readonly=True,
    )
    packet_state = fields.Selection(
        [
            ("missing_packet", "Missing Approval Packet"),
            ("draft", "Draft"),
            ("blocked", "Blocked"),
            ("ready_for_source_update", "Ready for Source Update"),
            ("applied_to_source", "Applied to Source"),
            ("rejected", "Rejected"),
        ],
        readonly=True,
    )
    owner_approval_status = fields.Selection(
        [
            ("pending", "Pending"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        readonly=True,
    )
    legal_review_status = fields.Selection(
        [
            ("pending", "Pending"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        readonly=True,
    )
    robots_review_status = fields.Selection(
        [
            ("pending", "Pending review"),
            ("allowed", "Allowed"),
            ("blocked", "Blocked"),
            ("not_required", "Not required"),
        ],
        readonly=True,
    )
    storage_policy = fields.Selection(
        [
            ("metadata_only", "Metadata only"),
            ("snippets", "Approved snippets"),
            ("full_text", "Approved full text"),
        ],
        readonly=True,
    )
    crawl_policy = fields.Selection(
        [
            ("disabled", "Disabled"),
            ("approved_limited", "Approved limited scope"),
            ("approved_full_domain", "Approved full domain"),
        ],
        readonly=True,
    )
    index_policy = fields.Selection(
        [
            ("disabled", "Disabled"),
            ("approved", "Approved"),
        ],
        readonly=True,
    )
    pii_policy_status = fields.Selection(
        [
            ("pending", "Pending"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        readonly=True,
    )
    copyright_policy_status = fields.Selection(
        [
            ("pending", "Pending"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        readonly=True,
    )
    source_write_applied = fields.Boolean(readonly=True)
    crawl_allowed = fields.Boolean(readonly=True)
    index_allowed = fields.Boolean(readonly=True)
    crawl_attempted = fields.Boolean(readonly=True)
    index_attempted = fields.Boolean(readonly=True)
    model_calls_attempted = fields.Boolean(readonly=True)
    credentials_stored = fields.Boolean(readonly=True)
    accounting_record_mutation_allowed = fields.Boolean(readonly=True)
    journal_posting_allowed = fields.Boolean(readonly=True)
    filing_submission_allowed = fields.Boolean(readonly=True)
    safe_to_ingest = fields.Boolean(readonly=True)
    recommended_public_source = fields.Boolean(readonly=True)
    metadata_only_owner_approved = fields.Boolean(readonly=True)
    recommended_metadata_policy_status = fields.Selection(
        [
            ("not_recommended", "Not a recommended public source"),
            ("missing_packet", "Missing approval packet"),
            ("owner_pending", "Owner approval pending"),
            ("metadata_only_approved", "Metadata-only owner approval recorded"),
            ("activation_review", "Activation review pending"),
            ("ready_for_ingestion", "Ready for gated ingestion"),
            ("unsafe_review", "Safety review required"),
        ],
        readonly=True,
    )
    blocker_count = fields.Integer(readonly=True)
    next_action = fields.Selection(
        [
            ("missing_packet", "Generate approval packet"),
            ("safety_review", "Review safety flags"),
            ("owner_approval", "Owner approval"),
            ("legal_review", "Legal review"),
            ("robots_review", "Robots/source review"),
            ("pii_review", "PII policy review"),
            ("copyright_review", "Copyright policy review"),
            ("storage_policy", "Storage policy"),
            ("crawl_policy", "Crawl policy"),
            ("index_policy", "Index policy"),
            ("apply_packet", "Apply approved metadata"),
            ("ready_for_ingestion", "Ready for gated ingestion"),
        ],
        readonly=True,
    )
    action_message = fields.Text(readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        raise UserError(_("RAG ingestion checklist lines are read-only."))

    def write(self, vals):
        raise UserError(_("RAG ingestion checklist lines are read-only."))

    def unlink(self):
        raise UserError(_("RAG ingestion checklist lines are read-only."))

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
        self.env.cr.execute(
            f"""
            create or replace view {self._table} as (
                select
                    source.id as id,
                    source.id as source_id,
                    packet.id as packet_id,
                    source.name as name,
                    source.url as url,
                    source.source_type as source_type,
                    source.authority_rank as authority_rank,
                    source.active as active,
                    source.readiness_status as source_readiness_status,
                    source.approval_status as approval_status,
                    coalesce(packet.state, 'missing_packet') as packet_state,
                    coalesce(packet.owner_approval_status, 'pending') as owner_approval_status,
                    coalesce(packet.legal_review_status, 'pending') as legal_review_status,
                    coalesce(packet.robots_review_status, source.robots_review_status) as robots_review_status,
                    coalesce(packet.storage_policy, source.storage_policy) as storage_policy,
                    coalesce(
                        packet.crawl_policy,
                        case when source.crawl_allowed then 'approved_limited' else 'disabled' end
                    ) as crawl_policy,
                    coalesce(
                        packet.index_policy,
                        case when source.index_allowed then 'approved' else 'disabled' end
                    ) as index_policy,
                    coalesce(packet.pii_policy_status, 'pending') as pii_policy_status,
                    coalesce(packet.copyright_policy_status, 'pending') as copyright_policy_status,
                    coalesce(packet.source_write_applied, false) as source_write_applied,
                    source.crawl_allowed as crawl_allowed,
                    source.index_allowed as index_allowed,
                    coalesce(packet.crawl_attempted, false) as crawl_attempted,
                    coalesce(packet.index_attempted, false) as index_attempted,
                    coalesce(packet.model_calls_attempted, false) as model_calls_attempted,
                    coalesce(packet.credentials_stored, false) as credentials_stored,
                    coalesce(packet.accounting_record_mutation_allowed, false) as accounting_record_mutation_allowed,
                    coalesce(packet.journal_posting_allowed, false) as journal_posting_allowed,
                    coalesce(packet.filing_submission_allowed, false) as filing_submission_allowed,
                    rtrim(source.url, '/') in (
                        'https://arlis.am',
                        'https://www.arlis.am',
                        'https://petekamutner.am',
                        'https://www.petekamutner.am',
                        'https://datalex.am',
                        'https://www.datalex.am',
                        'https://accountant.am',
                        'https://www.accountant.am'
                    ) as recommended_public_source,
                    coalesce((
                        rtrim(source.url, '/') in (
                            'https://arlis.am',
                            'https://www.arlis.am',
                            'https://petekamutner.am',
                            'https://www.petekamutner.am',
                            'https://datalex.am',
                            'https://www.datalex.am',
                            'https://accountant.am',
                            'https://www.accountant.am'
                        )
                        and packet.owner_approval_status = 'approved'
                        and packet.storage_policy = 'metadata_only'
                        and packet.crawl_policy = 'disabled'
                        and packet.index_policy = 'disabled'
                        and not packet.source_write_applied
                        and not packet.crawl_attempted
                        and not packet.index_attempted
                        and not packet.model_calls_attempted
                        and not packet.credentials_stored
                        and not packet.accounting_record_mutation_allowed
                        and not packet.journal_posting_allowed
                        and not packet.filing_submission_allowed
                    ), false) as metadata_only_owner_approved,
                    case
                        when rtrim(source.url, '/') not in (
                            'https://arlis.am',
                            'https://www.arlis.am',
                            'https://petekamutner.am',
                            'https://www.petekamutner.am',
                            'https://datalex.am',
                            'https://www.datalex.am',
                            'https://accountant.am',
                            'https://www.accountant.am'
                        ) then 'not_recommended'
                        when packet.id is null then 'missing_packet'
                        when coalesce(packet.crawl_attempted, false)
                            or coalesce(packet.index_attempted, false)
                            or coalesce(packet.model_calls_attempted, false)
                            or coalesce(packet.credentials_stored, false)
                            or coalesce(packet.accounting_record_mutation_allowed, false)
                            or coalesce(packet.journal_posting_allowed, false)
                            or coalesce(packet.filing_submission_allowed, false)
                            then 'unsafe_review'
                        when coalesce(packet.owner_approval_status, 'pending') <> 'approved'
                            then 'owner_pending'
                        when packet.owner_approval_status = 'approved'
                            and packet.storage_policy = 'metadata_only'
                            and packet.crawl_policy = 'disabled'
                            and packet.index_policy = 'disabled'
                            and not packet.source_write_applied
                            then 'metadata_only_approved'
                        when source.active
                            and source.readiness_status = 'ready'
                            and source.approval_status = 'approved'
                            and source.robots_review_status in ('allowed', 'not_required')
                            and source.storage_policy <> 'metadata_only'
                            and source.crawl_allowed
                            and source.index_allowed
                            and packet.state = 'applied_to_source'
                            and packet.owner_approval_status = 'approved'
                            and packet.legal_review_status = 'approved'
                            and packet.robots_review_status in ('allowed', 'not_required')
                            and packet.storage_policy <> 'metadata_only'
                            and packet.crawl_policy <> 'disabled'
                            and packet.index_policy = 'approved'
                            and packet.pii_policy_status = 'approved'
                            and packet.copyright_policy_status = 'approved'
                            and packet.source_write_applied
                            then 'ready_for_ingestion'
                        else 'activation_review'
                    end as recommended_metadata_policy_status,
                    coalesce((
                        source.active
                        and source.readiness_status = 'ready'
                        and source.approval_status = 'approved'
                        and source.robots_review_status in ('allowed', 'not_required')
                        and source.storage_policy <> 'metadata_only'
                        and source.crawl_allowed
                        and source.index_allowed
                        and packet.state = 'applied_to_source'
                        and packet.owner_approval_status = 'approved'
                        and packet.legal_review_status = 'approved'
                        and packet.robots_review_status in ('allowed', 'not_required')
                        and packet.storage_policy <> 'metadata_only'
                        and packet.crawl_policy <> 'disabled'
                        and packet.index_policy = 'approved'
                        and packet.pii_policy_status = 'approved'
                        and packet.copyright_policy_status = 'approved'
                        and packet.source_write_applied
                        and not packet.crawl_attempted
                        and not packet.index_attempted
                        and not packet.model_calls_attempted
                        and not packet.credentials_stored
                        and not packet.accounting_record_mutation_allowed
                        and not packet.journal_posting_allowed
                        and not packet.filing_submission_allowed
                    ), false) as safe_to_ingest,
                    (
                        case when packet.id is null then 1 else 0 end
                        + case when not source.active then 1 else 0 end
                        + case when source.readiness_status <> 'ready' then 1 else 0 end
                        + case when source.approval_status <> 'approved' then 1 else 0 end
                        + case when source.robots_review_status not in ('allowed', 'not_required') then 1 else 0 end
                        + case when source.storage_policy = 'metadata_only' then 1 else 0 end
                        + case when not source.crawl_allowed then 1 else 0 end
                        + case when not source.index_allowed then 1 else 0 end
                        + case when coalesce(packet.state, 'missing_packet') <> 'applied_to_source' then 1 else 0 end
                        + case when coalesce(packet.owner_approval_status, 'pending') <> 'approved' then 1 else 0 end
                        + case when coalesce(packet.legal_review_status, 'pending') <> 'approved' then 1 else 0 end
                        + case when coalesce(packet.robots_review_status, 'pending') not in ('allowed', 'not_required') then 1 else 0 end
                        + case when coalesce(packet.storage_policy, 'metadata_only') = 'metadata_only' then 1 else 0 end
                        + case when coalesce(packet.crawl_policy, 'disabled') = 'disabled' then 1 else 0 end
                        + case when coalesce(packet.index_policy, 'disabled') = 'disabled' then 1 else 0 end
                        + case when coalesce(packet.pii_policy_status, 'pending') <> 'approved' then 1 else 0 end
                        + case when coalesce(packet.copyright_policy_status, 'pending') <> 'approved' then 1 else 0 end
                        + case when coalesce(packet.crawl_attempted, false) then 1 else 0 end
                        + case when coalesce(packet.index_attempted, false) then 1 else 0 end
                        + case when coalesce(packet.model_calls_attempted, false) then 1 else 0 end
                        + case when coalesce(packet.credentials_stored, false) then 1 else 0 end
                        + case when coalesce(packet.accounting_record_mutation_allowed, false) then 1 else 0 end
                        + case when coalesce(packet.journal_posting_allowed, false) then 1 else 0 end
                        + case when coalesce(packet.filing_submission_allowed, false) then 1 else 0 end
                    ) as blocker_count,
                    case
                        when packet.id is null then 'missing_packet'
                        when coalesce(packet.crawl_attempted, false)
                            or coalesce(packet.index_attempted, false)
                            or coalesce(packet.model_calls_attempted, false)
                            or coalesce(packet.credentials_stored, false)
                            or coalesce(packet.accounting_record_mutation_allowed, false)
                            or coalesce(packet.journal_posting_allowed, false)
                            or coalesce(packet.filing_submission_allowed, false)
                            then 'safety_review'
                        when coalesce(packet.owner_approval_status, 'pending') <> 'approved' then 'owner_approval'
                        when coalesce(packet.legal_review_status, 'pending') <> 'approved' then 'legal_review'
                        when coalesce(packet.robots_review_status, 'pending') not in ('allowed', 'not_required') then 'robots_review'
                        when coalesce(packet.pii_policy_status, 'pending') <> 'approved' then 'pii_review'
                        when coalesce(packet.copyright_policy_status, 'pending') <> 'approved' then 'copyright_review'
                        when coalesce(packet.storage_policy, 'metadata_only') = 'metadata_only' then 'storage_policy'
                        when coalesce(packet.crawl_policy, 'disabled') = 'disabled' then 'crawl_policy'
                        when coalesce(packet.index_policy, 'disabled') = 'disabled' then 'index_policy'
                        when coalesce(packet.state, 'missing_packet') <> 'applied_to_source'
                            or not coalesce(packet.source_write_applied, false)
                            or source.readiness_status <> 'ready'
                            then 'apply_packet'
                        else 'ready_for_ingestion'
                    end as next_action,
                    case
                        when packet.id is null then 'Generate a RAG source approval packet before ingestion.'
                        when coalesce(packet.crawl_attempted, false)
                            or coalesce(packet.index_attempted, false)
                            or coalesce(packet.model_calls_attempted, false)
                            or coalesce(packet.credentials_stored, false)
                            or coalesce(packet.accounting_record_mutation_allowed, false)
                            or coalesce(packet.journal_posting_allowed, false)
                            or coalesce(packet.filing_submission_allowed, false)
                            then 'A safety flag is set; review the packet before any ingestion work.'
                        when coalesce(packet.owner_approval_status, 'pending') <> 'approved' then 'Owner approval is required for this source.'
                        when coalesce(packet.legal_review_status, 'pending') <> 'approved' then 'Legal review must approve use of this source.'
                        when coalesce(packet.robots_review_status, 'pending') not in ('allowed', 'not_required') then 'Robots and source policy review must allow this source.'
                        when coalesce(packet.pii_policy_status, 'pending') <> 'approved' then 'PII and retention policy must be approved.'
                        when coalesce(packet.copyright_policy_status, 'pending') <> 'approved' then 'Copyright and content policy must be approved.'
                        when coalesce(packet.storage_policy, 'metadata_only') = 'metadata_only' then 'Storage policy is metadata-only; no snippets or full text can be indexed.'
                        when coalesce(packet.crawl_policy, 'disabled') = 'disabled' then 'Crawl policy is disabled.'
                        when coalesce(packet.index_policy, 'disabled') = 'disabled' then 'Index policy is disabled.'
                        when coalesce(packet.state, 'missing_packet') <> 'applied_to_source'
                            or not coalesce(packet.source_write_applied, false)
                            or source.readiness_status <> 'ready'
                            then 'Approved packet metadata must be applied to the source before ingestion.'
                        else 'Source is ready for gated RAG ingestion; this checklist did not crawl, index, call a model, or mutate accounting records.'
                    end as action_message
                from l10n_am_ai_source source
                left join l10n_am_ai_source_approval_packet packet on packet.source_id = source.id
            )
            """
        )


class ArmeniaAIRAGSourcePolicyPreflightQueue(models.Model):
    _name = "l10n_am.ai.rag.source.policy.preflight.queue"
    _description = "Armenia AI RAG Source Policy Preflight Queue"
    _auto = False
    _order = "authority_rank, source_domain, id"

    source_id = fields.Many2one("l10n_am.ai.source", readonly=True)
    packet_id = fields.Many2one("l10n_am.ai.source.approval.packet", readonly=True)
    checklist_id = fields.Many2one("l10n_am.ai.rag.ingestion.checklist.line", readonly=True)
    name = fields.Char(readonly=True)
    url = fields.Char(readonly=True)
    robots_url = fields.Char(readonly=True)
    source_domain = fields.Char(readonly=True)
    source_type = fields.Selection(
        [
            ("law", "Law or regulation"),
            ("tax_authority", "Tax authority guidance"),
            ("court", "Court or practice material"),
            ("commentary", "Professional commentary"),
            ("memory", "Approved internal memory"),
        ],
        readonly=True,
    )
    authority_rank = fields.Integer(readonly=True)
    authority_tier = fields.Selection(
        [
            ("official_law", "Official law"),
            ("official_tax", "Official tax authority"),
            ("official_court", "Official court/practice"),
            ("professional_context", "Professional context"),
        ],
        readonly=True,
    )
    recommended_public_source = fields.Boolean(readonly=True)
    official_source = fields.Boolean(readonly=True)
    secondary_context_source = fields.Boolean(readonly=True)
    owner_metadata_approved = fields.Boolean(readonly=True)
    legal_review_status = fields.Selection(
        [
            ("pending", "Pending"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        readonly=True,
    )
    robots_review_status = fields.Selection(
        [
            ("pending", "Pending review"),
            ("allowed", "Allowed"),
            ("blocked", "Blocked"),
            ("not_required", "Not required"),
        ],
        readonly=True,
    )
    pii_policy_status = fields.Selection(
        [
            ("pending", "Pending"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        readonly=True,
    )
    copyright_policy_status = fields.Selection(
        [
            ("pending", "Pending"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        readonly=True,
    )
    storage_policy = fields.Selection(
        [
            ("metadata_only", "Metadata only"),
            ("snippets", "Approved snippets"),
            ("full_text", "Approved full text"),
        ],
        readonly=True,
    )
    crawl_policy = fields.Selection(
        [
            ("disabled", "Disabled"),
            ("approved_limited", "Approved limited scope"),
            ("approved_full_domain", "Approved full domain"),
        ],
        readonly=True,
    )
    index_policy = fields.Selection(
        [
            ("disabled", "Disabled"),
            ("approved", "Approved"),
        ],
        readonly=True,
    )
    preflight_status = fields.Selection(
        [
            ("missing_packet", "Missing approval packet"),
            ("owner_metadata_pending", "Owner metadata pending"),
            ("metadata_only_owner_approved", "Metadata-only owner approved"),
            ("legal_review_pending", "Legal review pending"),
            ("robots_review_pending", "Robots/source review pending"),
            ("policy_activation_pending", "Policy activation pending"),
            ("ready_for_gated_ingestion", "Ready for gated ingestion"),
            ("safety_review", "Safety review required"),
        ],
        readonly=True,
    )
    next_action = fields.Selection(
        [
            ("generate_packet", "Generate packet"),
            ("owner_approval", "Owner approval"),
            ("legal_review", "Legal review"),
            ("robots_review", "Robots/source review"),
            ("pii_review", "PII policy review"),
            ("copyright_review", "Copyright review"),
            ("storage_policy", "Storage policy"),
            ("crawl_policy", "Crawl policy"),
            ("index_policy", "Index policy"),
            ("apply_packet", "Apply source packet"),
            ("ready_for_ingestion", "Ready for ingestion"),
            ("safety_review", "Safety review"),
        ],
        readonly=True,
    )
    allowed_url_patterns = fields.Text(readonly=True)
    excluded_url_patterns = fields.Text(readonly=True)
    max_pages = fields.Integer(readonly=True)
    max_depth = fields.Integer(readonly=True)
    retention_days = fields.Integer(readonly=True)
    blocker_count = fields.Integer(readonly=True)
    source_write_applied = fields.Boolean(readonly=True)
    source_safe_to_ingest = fields.Boolean(readonly=True)
    can_request_legal_review = fields.Boolean(readonly=True)
    can_start_crawl = fields.Boolean(readonly=True)
    can_start_index = fields.Boolean(readonly=True)
    can_call_model = fields.Boolean(readonly=True)
    crawl_attempted = fields.Boolean(readonly=True)
    index_attempted = fields.Boolean(readonly=True)
    model_calls_attempted = fields.Boolean(readonly=True)
    credentials_stored = fields.Boolean(readonly=True)
    accounting_record_mutation_allowed = fields.Boolean(readonly=True)
    journal_posting_allowed = fields.Boolean(readonly=True)
    filing_submission_allowed = fields.Boolean(readonly=True)
    policy_message = fields.Text(readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        raise UserError(_("RAG source policy preflight rows are read-only."))

    def write(self, vals):
        raise UserError(_("RAG source policy preflight rows are read-only."))

    def unlink(self):
        raise UserError(_("RAG source policy preflight rows are read-only."))

    def action_open_source(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Armenia AI Source"),
            "res_model": "l10n_am.ai.source",
            "res_id": self.source_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_packet(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Armenia AI RAG Source Approval Packet"),
            "res_model": "l10n_am.ai.source.approval.packet",
            "res_id": self.packet_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_ingestion_checklist(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Armenia AI RAG Ingestion Checklist"),
            "res_model": "l10n_am.ai.rag.ingestion.checklist.line",
            "view_mode": "list,form",
            "domain": [("source_id", "=", self.source_id.id)],
            "target": "current",
        }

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
        self.env.cr.execute(
            f"""
            create or replace view {self._table} as (
                select
                    checklist.source_id as id,
                    checklist.source_id as source_id,
                    checklist.packet_id as packet_id,
                    checklist.source_id as checklist_id,
                    checklist.name as name,
                    checklist.url as url,
                    rtrim(checklist.url, '/') || '/robots.txt' as robots_url,
                    checklist.source_domain as source_domain,
                    checklist.source_type as source_type,
                    checklist.authority_rank as authority_rank,
                    case
                        when checklist.source_domain = 'arlis.am' then 'official_law'
                        when checklist.source_domain = 'petekamutner.am' then 'official_tax'
                        when checklist.source_domain = 'datalex.am' then 'official_court'
                        else 'professional_context'
                    end as authority_tier,
                    checklist.recommended_public_source as recommended_public_source,
                    checklist.source_domain in ('arlis.am', 'petekamutner.am', 'datalex.am') as official_source,
                    checklist.source_domain = 'accountant.am' as secondary_context_source,
                    checklist.metadata_only_owner_approved as owner_metadata_approved,
                    checklist.legal_review_status as legal_review_status,
                    checklist.robots_review_status as robots_review_status,
                    checklist.pii_policy_status as pii_policy_status,
                    checklist.copyright_policy_status as copyright_policy_status,
                    checklist.storage_policy as storage_policy,
                    checklist.crawl_policy as crawl_policy,
                    checklist.index_policy as index_policy,
                    case
                        when checklist.crawl_attempted
                            or checklist.index_attempted
                            or checklist.model_calls_attempted
                            or checklist.credentials_stored
                            or checklist.accounting_record_mutation_allowed
                            or checklist.journal_posting_allowed
                            or checklist.filing_submission_allowed
                            then 'safety_review'
                        when checklist.packet_state = 'missing_packet' then 'missing_packet'
                        when checklist.owner_approval_status <> 'approved' then 'owner_metadata_pending'
                        when checklist.metadata_only_owner_approved then 'metadata_only_owner_approved'
                        when checklist.legal_review_status <> 'approved' then 'legal_review_pending'
                        when checklist.robots_review_status not in ('allowed', 'not_required') then 'robots_review_pending'
                        when not checklist.safe_to_ingest then 'policy_activation_pending'
                        else 'ready_for_gated_ingestion'
                    end as preflight_status,
                    case
                        when checklist.crawl_attempted
                            or checklist.index_attempted
                            or checklist.model_calls_attempted
                            or checklist.credentials_stored
                            or checklist.accounting_record_mutation_allowed
                            or checklist.journal_posting_allowed
                            or checklist.filing_submission_allowed
                            then 'safety_review'
                        when checklist.packet_state = 'missing_packet' then 'generate_packet'
                        when checklist.owner_approval_status <> 'approved' then 'owner_approval'
                        when checklist.legal_review_status <> 'approved' then 'legal_review'
                        when checklist.robots_review_status not in ('allowed', 'not_required') then 'robots_review'
                        when checklist.pii_policy_status <> 'approved' then 'pii_review'
                        when checklist.copyright_policy_status <> 'approved' then 'copyright_review'
                        when checklist.storage_policy = 'metadata_only' then 'storage_policy'
                        when checklist.crawl_policy = 'disabled' then 'crawl_policy'
                        when checklist.index_policy = 'disabled' then 'index_policy'
                        when not checklist.source_write_applied then 'apply_packet'
                        else 'ready_for_ingestion'
                    end as next_action,
                    coalesce(packet.allowed_url_patterns, '') as allowed_url_patterns,
                    coalesce(packet.excluded_url_patterns, '') as excluded_url_patterns,
                    coalesce(packet.max_pages, 0) as max_pages,
                    coalesce(packet.max_depth, 0) as max_depth,
                    coalesce(packet.retention_days, 0) as retention_days,
                    checklist.blocker_count as blocker_count,
                    checklist.source_write_applied as source_write_applied,
                    checklist.safe_to_ingest as source_safe_to_ingest,
                    (
                        checklist.recommended_public_source
                        and checklist.metadata_only_owner_approved
                        and not checklist.crawl_attempted
                        and not checklist.index_attempted
                        and not checklist.model_calls_attempted
                        and not checklist.credentials_stored
                        and not checklist.accounting_record_mutation_allowed
                        and not checklist.journal_posting_allowed
                        and not checklist.filing_submission_allowed
                    ) as can_request_legal_review,
                    checklist.safe_to_ingest as can_start_crawl,
                    checklist.safe_to_ingest as can_start_index,
                    checklist.safe_to_ingest as can_call_model,
                    checklist.crawl_attempted as crawl_attempted,
                    checklist.index_attempted as index_attempted,
                    checklist.model_calls_attempted as model_calls_attempted,
                    checklist.credentials_stored as credentials_stored,
                    checklist.accounting_record_mutation_allowed as accounting_record_mutation_allowed,
                    checklist.journal_posting_allowed as journal_posting_allowed,
                    checklist.filing_submission_allowed as filing_submission_allowed,
                    case
                        when checklist.metadata_only_owner_approved then
                            'Owner metadata approval is recorded for planning only; legal, robots/source, storage, crawl, index, PII/retention, and copyright/content approvals are still required before ingestion.'
                        when checklist.owner_approval_status <> 'approved' then
                            'Owner metadata approval is still required before source-policy review.'
                        when checklist.safe_to_ingest then
                            'Source policy is ready for gated ingestion; this queue still did not crawl, index, call models, or store content.'
                        else checklist.action_message
                    end as policy_message
                from (
                    select
                        checklist.*,
                        case
                            when lower(checklist.url) like '%arlis.am%' then 'arlis.am'
                            when lower(checklist.url) like '%petekamutner.am%' then 'petekamutner.am'
                            when lower(checklist.url) like '%datalex.am%' then 'datalex.am'
                            when lower(checklist.url) like '%accountant.am%' then 'accountant.am'
                            else ''
                        end as source_domain
                    from l10n_am_ai_rag_ingestion_checklist_line checklist
                ) checklist
                left join l10n_am_ai_source_approval_packet packet on packet.id = checklist.packet_id
                where checklist.recommended_public_source
            )
            """
        )


class ArmeniaAICommunityRAGActivationQueue(models.Model):
    _name = "l10n_am.ai.community.rag.activation.queue"
    _description = "Armenia AI Community RAG Activation Queue"
    _auto = False
    _order = "sequence, id"

    sequence = fields.Integer(readonly=True)
    step_key = fields.Char(readonly=True)
    lane = fields.Selection(
        [
            ("source_policy", "Source policy"),
            ("embedding_backend", "Embedding backend"),
            ("generation_backend", "Generation backend"),
            ("provider_policy", "Provider policy"),
            ("synthetic_proof", "Synthetic proof"),
        ],
        readonly=True,
    )
    name = fields.Char(readonly=True)
    source_id = fields.Many2one("l10n_am.ai.source", readonly=True)
    packet_id = fields.Many2one("l10n_am.ai.source.approval.packet", readonly=True)
    backend_id = fields.Many2one("l10n_am.ai.backend", readonly=True)
    provider_policy_id = fields.Many2one("l10n_am.ai.provider.policy", readonly=True)
    proof_id = fields.Many2one("l10n_am.ai.rag.pipeline.proof", readonly=True)
    source_domain = fields.Char(readonly=True)
    model_id = fields.Char(readonly=True)
    provider_kind = fields.Selection(
        [
            ("hybrid_review", "Hybrid Enterprise/RAG review"),
            ("enterprise_bridge", "Odoo Enterprise AI bridge"),
            ("community_rag", "Community RAG fallback"),
        ],
        readonly=True,
    )
    activation_status = fields.Selection(
        [
            ("waiting_owner_approval", "Waiting owner approval"),
            ("waiting_legal_review", "Waiting legal review"),
            ("waiting_source_policy_review", "Waiting source policy review"),
            ("ready_for_ingestion", "Ready for gated ingestion"),
            ("waiting_backend_approval", "Waiting backend approval"),
            ("waiting_model_call_approval", "Waiting model-call approval"),
            ("waiting_network_approval", "Waiting network approval"),
            ("ready_for_model_calls", "Ready for gated model calls"),
            ("waiting_provider_policy", "Waiting provider policy"),
            ("metadata_ready", "Metadata ready only"),
            ("ready_for_activation", "Ready for approved activation"),
            ("waiting_synthetic_proof", "Waiting synthetic proof"),
            ("synthetic_proof_passed", "Synthetic proof passed"),
            ("safety_review", "Safety review required"),
        ],
        readonly=True,
    )
    next_action = fields.Selection(
        [
            ("owner_approval", "Owner approval"),
            ("legal_review", "Legal review"),
            ("robots_review", "Robots/source review"),
            ("pii_review", "PII policy review"),
            ("copyright_review", "Copyright review"),
            ("storage_policy", "Storage policy"),
            ("crawl_policy", "Crawl policy"),
            ("index_policy", "Index policy"),
            ("apply_packet", "Apply source packet"),
            ("backend_approval", "Backend approval"),
            ("model_call_approval", "Model-call approval"),
            ("network_approval", "Network approval"),
            ("evaluate_provider_policy", "Evaluate provider policy"),
            ("run_synthetic_proof", "Run synthetic proof"),
            ("ready_for_ingestion", "Ready for gated ingestion"),
            ("ready_for_model_calls", "Ready for gated model calls"),
            ("ready_for_activation", "Ready for approved activation"),
            ("safety_review", "Safety review"),
        ],
        readonly=True,
    )
    blocker_count = fields.Integer(readonly=True)
    recommended_public_source = fields.Boolean(readonly=True)
    owner_metadata_approved = fields.Boolean(readonly=True)
    legal_approved = fields.Boolean(readonly=True)
    robots_allowed = fields.Boolean(readonly=True)
    storage_policy_allows_content = fields.Boolean(readonly=True)
    crawl_allowed = fields.Boolean(readonly=True)
    index_allowed = fields.Boolean(readonly=True)
    source_write_applied = fields.Boolean(readonly=True)
    source_safe_to_ingest = fields.Boolean(readonly=True)
    backend_candidate_present = fields.Boolean(readonly=True)
    backend_approved = fields.Boolean(readonly=True)
    model_calls_allowed = fields.Boolean(readonly=True)
    network_allowed = fields.Boolean(readonly=True)
    backend_ready = fields.Boolean(readonly=True)
    provider_policy_state = fields.Selection(
        [
            ("draft", "Draft"),
            ("blocked", "Blocked"),
            ("ready_metadata_only", "Ready metadata only"),
            ("ready_for_activation", "Ready for approved activation"),
        ],
        readonly=True,
    )
    source_policy_status = fields.Selection(
        [
            ("blocked", "Blocked"),
            ("approved_metadata_only", "Approved metadata only"),
            ("ready_for_ingestion", "Ready for approved ingestion"),
        ],
        readonly=True,
    )
    backend_policy_status = fields.Selection(
        [
            ("blocked", "Blocked"),
            ("approved_metadata_only", "Approved metadata only"),
            ("ready_for_model_calls", "Ready for approved model calls"),
        ],
        readonly=True,
    )
    community_rag_primary = fields.Boolean(readonly=True)
    activation_ready = fields.Boolean(readonly=True)
    synthetic_proof_passed = fields.Boolean(readonly=True)
    crawl_attempted = fields.Boolean(readonly=True)
    index_attempted = fields.Boolean(readonly=True)
    model_calls_attempted = fields.Boolean(readonly=True)
    credentials_stored = fields.Boolean(readonly=True)
    accounting_record_mutation_allowed = fields.Boolean(readonly=True)
    journal_posting_allowed = fields.Boolean(readonly=True)
    filing_submission_allowed = fields.Boolean(readonly=True)
    content_stored = fields.Boolean(readonly=True)
    embeddings_built = fields.Boolean(readonly=True)
    production_ready = fields.Boolean(readonly=True)
    action_message = fields.Text(readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        raise UserError(_("Community RAG activation queue rows are read-only."))

    def write(self, vals):
        raise UserError(_("Community RAG activation queue rows are read-only."))

    def unlink(self):
        raise UserError(_("Community RAG activation queue rows are read-only."))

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
        self.env.cr.execute(
            f"""
            create or replace view {self._table} as (
                with latest_proof as (
                    select proof.*
                    from l10n_am_ai_rag_pipeline_proof proof
                    order by proof.run_at desc nulls last, proof.id desc
                    limit 1
                ),
                community_policy as (
                    select policy.*
                    from l10n_am_ai_provider_policy policy
                    where policy.provider_kind = 'community_rag'
                    order by policy.sequence, policy.id
                    limit 1
                ),
                source_rows as (
                    select
                        1000 + checklist.source_id as id,
                        checklist.authority_rank as sequence,
                        ('source_' || replace(checklist.url, 'https://www.', ''))::varchar as step_key,
                        'source_policy'::varchar as lane,
                        checklist.name as name,
                        checklist.source_id as source_id,
                        checklist.packet_id as packet_id,
                        null::integer as backend_id,
                        null::integer as provider_policy_id,
                        null::integer as proof_id,
                        case
                            when lower(checklist.url) like '%arlis.am%' then 'arlis.am'
                            when lower(checklist.url) like '%petekamutner.am%' then 'petekamutner.am'
                            when lower(checklist.url) like '%datalex.am%' then 'datalex.am'
                            when lower(checklist.url) like '%accountant.am%' then 'accountant.am'
                            else ''
                        end as source_domain,
                        ''::varchar as model_id,
                        'community_rag'::varchar as provider_kind,
                        case
                            when checklist.crawl_attempted
                                or checklist.index_attempted
                                or checklist.model_calls_attempted
                                or checklist.credentials_stored
                                or checklist.accounting_record_mutation_allowed
                                or checklist.journal_posting_allowed
                                or checklist.filing_submission_allowed
                                then 'safety_review'
                            when checklist.safe_to_ingest then 'ready_for_ingestion'
                            when checklist.metadata_only_owner_approved then 'waiting_legal_review'
                            when checklist.owner_approval_status <> 'approved' then 'waiting_owner_approval'
                            else 'waiting_source_policy_review'
                        end as activation_status,
                        case
                            when checklist.crawl_attempted
                                or checklist.index_attempted
                                or checklist.model_calls_attempted
                                or checklist.credentials_stored
                                or checklist.accounting_record_mutation_allowed
                                or checklist.journal_posting_allowed
                                or checklist.filing_submission_allowed
                                then 'safety_review'
                            when checklist.safe_to_ingest then 'ready_for_ingestion'
                            else checklist.next_action
                        end as next_action,
                        checklist.blocker_count as blocker_count,
                        checklist.recommended_public_source as recommended_public_source,
                        checklist.metadata_only_owner_approved as owner_metadata_approved,
                        (checklist.legal_review_status = 'approved') as legal_approved,
                        (checklist.robots_review_status in ('allowed', 'not_required')) as robots_allowed,
                        (checklist.storage_policy <> 'metadata_only') as storage_policy_allows_content,
                        checklist.crawl_allowed as crawl_allowed,
                        checklist.index_allowed as index_allowed,
                        checklist.source_write_applied as source_write_applied,
                        checklist.safe_to_ingest as source_safe_to_ingest,
                        false as backend_candidate_present,
                        false as backend_approved,
                        false as model_calls_allowed,
                        false as network_allowed,
                        false as backend_ready,
                        null::varchar as provider_policy_state,
                        null::varchar as source_policy_status,
                        null::varchar as backend_policy_status,
                        true as community_rag_primary,
                        false as activation_ready,
                        false as synthetic_proof_passed,
                        checklist.crawl_attempted as crawl_attempted,
                        checklist.index_attempted as index_attempted,
                        checklist.model_calls_attempted as model_calls_attempted,
                        checklist.credentials_stored as credentials_stored,
                        checklist.accounting_record_mutation_allowed as accounting_record_mutation_allowed,
                        checklist.journal_posting_allowed as journal_posting_allowed,
                        checklist.filing_submission_allowed as filing_submission_allowed,
                        false as content_stored,
                        false as embeddings_built,
                        false as production_ready,
                        checklist.action_message as action_message
                    from l10n_am_ai_rag_ingestion_checklist_line checklist
                    where checklist.recommended_public_source
                ),
                backend_rows as (
                    select
                        case
                            when backend.model_id = 'Metric-AI/armenian-text-embeddings-2-base' then 2001
                            else 2002
                        end as id,
                        case
                            when backend.model_id = 'Metric-AI/armenian-text-embeddings-2-base' then 50
                            else 60
                        end as sequence,
                        case
                            when backend.model_id = 'Metric-AI/armenian-text-embeddings-2-base'
                                then 'ate2_embedding_backend'
                            else 'armenian_generation_backend'
                        end::varchar as step_key,
                        case
                            when backend.role = 'embedding' then 'embedding_backend'
                            else 'generation_backend'
                        end::varchar as lane,
                        backend.name as name,
                        null::integer as source_id,
                        null::integer as packet_id,
                        backend.id as backend_id,
                        null::integer as provider_policy_id,
                        null::integer as proof_id,
                        ''::varchar as source_domain,
                        backend.model_id as model_id,
                        'community_rag'::varchar as provider_kind,
                        case
                            when backend.readiness_status = 'ready' then 'ready_for_model_calls'
                            when backend.approval_status <> 'approved' then 'waiting_backend_approval'
                            when not backend.model_calls_allowed then 'waiting_model_call_approval'
                            when backend.backend_type in ('odoo_enterprise', 'huggingface_inference')
                                and not backend.network_allowed then 'waiting_network_approval'
                            else 'waiting_backend_approval'
                        end as activation_status,
                        case
                            when backend.readiness_status = 'ready' then 'ready_for_model_calls'
                            when backend.approval_status <> 'approved' then 'backend_approval'
                            when not backend.model_calls_allowed then 'model_call_approval'
                            when backend.backend_type in ('odoo_enterprise', 'huggingface_inference')
                                and not backend.network_allowed then 'network_approval'
                            else 'backend_approval'
                        end as next_action,
                        (
                            case when backend.approval_status <> 'approved' then 1 else 0 end
                            + case when not backend.model_calls_allowed then 1 else 0 end
                            + case
                                when backend.backend_type in ('odoo_enterprise', 'huggingface_inference')
                                    and not backend.network_allowed then 1
                                else 0
                              end
                        ) as blocker_count,
                        false as recommended_public_source,
                        false as owner_metadata_approved,
                        false as legal_approved,
                        false as robots_allowed,
                        false as storage_policy_allows_content,
                        false as crawl_allowed,
                        false as index_allowed,
                        false as source_write_applied,
                        false as source_safe_to_ingest,
                        true as backend_candidate_present,
                        (backend.approval_status = 'approved') as backend_approved,
                        backend.model_calls_allowed as model_calls_allowed,
                        backend.network_allowed as network_allowed,
                        (backend.readiness_status = 'ready') as backend_ready,
                        null::varchar as provider_policy_state,
                        null::varchar as source_policy_status,
                        null::varchar as backend_policy_status,
                        true as community_rag_primary,
                        false as activation_ready,
                        false as synthetic_proof_passed,
                        false as crawl_attempted,
                        false as index_attempted,
                        false as model_calls_attempted,
                        false as credentials_stored,
                        false as accounting_record_mutation_allowed,
                        false as journal_posting_allowed,
                        false as filing_submission_allowed,
                        false as content_stored,
                        false as embeddings_built,
                        false as production_ready,
                        backend.readiness_message as action_message
                    from l10n_am_ai_backend backend
                    where backend.model_id in (
                        'Metric-AI/armenian-text-embeddings-2-base',
                        'Tweeties/tweety-7b-armenian-v24a'
                    )
                ),
                policy_rows as (
                    select
                        3000 + policy.id as id,
                        70 as sequence,
                        'community_rag_provider_policy'::varchar as step_key,
                        'provider_policy'::varchar as lane,
                        policy.name as name,
                        null::integer as source_id,
                        null::integer as packet_id,
                        null::integer as backend_id,
                        policy.id as provider_policy_id,
                        null::integer as proof_id,
                        ''::varchar as source_domain,
                        ''::varchar as model_id,
                        policy.provider_kind as provider_kind,
                        case
                            when policy.crawl_attempted
                                or policy.index_attempted
                                or policy.model_calls_attempted
                                or policy.credentials_stored
                                or policy.accounting_record_mutation_allowed
                                or policy.journal_posting_allowed
                                or policy.filing_submission_allowed
                                then 'safety_review'
                            when policy.state = 'ready_for_activation' then 'ready_for_activation'
                            when policy.state = 'ready_metadata_only' then 'metadata_ready'
                            else 'waiting_provider_policy'
                        end as activation_status,
                        case
                            when policy.crawl_attempted
                                or policy.index_attempted
                                or policy.model_calls_attempted
                                or policy.credentials_stored
                                or policy.accounting_record_mutation_allowed
                                or policy.journal_posting_allowed
                                or policy.filing_submission_allowed
                                then 'safety_review'
                            when policy.state = 'ready_for_activation' then 'ready_for_activation'
                            else 'evaluate_provider_policy'
                        end as next_action,
                        (
                            case when policy.source_policy_status <> 'ready_for_ingestion' then 1 else 0 end
                            + case when policy.backend_policy_status <> 'ready_for_model_calls' then 1 else 0 end
                        ) as blocker_count,
                        false as recommended_public_source,
                        false as owner_metadata_approved,
                        false as legal_approved,
                        false as robots_allowed,
                        false as storage_policy_allows_content,
                        false as crawl_allowed,
                        false as index_allowed,
                        false as source_write_applied,
                        false as source_safe_to_ingest,
                        false as backend_candidate_present,
                        false as backend_approved,
                        false as model_calls_allowed,
                        false as network_allowed,
                        false as backend_ready,
                        policy.state as provider_policy_state,
                        policy.source_policy_status as source_policy_status,
                        policy.backend_policy_status as backend_policy_status,
                        true as community_rag_primary,
                        (policy.state = 'ready_for_activation') as activation_ready,
                        false as synthetic_proof_passed,
                        policy.crawl_attempted as crawl_attempted,
                        policy.index_attempted as index_attempted,
                        policy.model_calls_attempted as model_calls_attempted,
                        policy.credentials_stored as credentials_stored,
                        policy.accounting_record_mutation_allowed as accounting_record_mutation_allowed,
                        policy.journal_posting_allowed as journal_posting_allowed,
                        policy.filing_submission_allowed as filing_submission_allowed,
                        false as content_stored,
                        false as embeddings_built,
                        false as production_ready,
                        policy.action_next_step as action_message
                    from community_policy policy
                ),
                proof_rows as (
                    select
                        4001 as id,
                        80 as sequence,
                        'synthetic_rag_pipeline_proof'::varchar as step_key,
                        'synthetic_proof'::varchar as lane,
                        'Synthetic Community RAG pipeline proof'::varchar as name,
                        null::integer as source_id,
                        null::integer as packet_id,
                        null::integer as backend_id,
                        null::integer as provider_policy_id,
                        proof.id as proof_id,
                        ''::varchar as source_domain,
                        coalesce(proof.embedding_model_id, 'Metric-AI/armenian-text-embeddings-2-base') as model_id,
                        'community_rag'::varchar as provider_kind,
                        case
                            when coalesce(proof.crawl_attempted, false)
                                or coalesce(proof.index_attempted, false)
                                or coalesce(proof.embedding_model_call_attempted, false)
                                or coalesce(proof.generation_model_call_attempted, false)
                                or coalesce(proof.accounting_record_mutation_attempted, false)
                                or coalesce(proof.journal_posting_attempted, false)
                                or coalesce(proof.filing_submission_attempted, false)
                                then 'safety_review'
                            when proof.state = 'passed' then 'synthetic_proof_passed'
                            else 'waiting_synthetic_proof'
                        end as activation_status,
                        case
                            when coalesce(proof.crawl_attempted, false)
                                or coalesce(proof.index_attempted, false)
                                or coalesce(proof.embedding_model_call_attempted, false)
                                or coalesce(proof.generation_model_call_attempted, false)
                                or coalesce(proof.accounting_record_mutation_attempted, false)
                                or coalesce(proof.journal_posting_attempted, false)
                                or coalesce(proof.filing_submission_attempted, false)
                                then 'safety_review'
                            else 'run_synthetic_proof'
                        end as next_action,
                        case when proof.state = 'passed' then 0 else 1 end as blocker_count,
                        false as recommended_public_source,
                        false as owner_metadata_approved,
                        false as legal_approved,
                        false as robots_allowed,
                        false as storage_policy_allows_content,
                        false as crawl_allowed,
                        false as index_allowed,
                        false as source_write_applied,
                        false as source_safe_to_ingest,
                        false as backend_candidate_present,
                        false as backend_approved,
                        false as model_calls_allowed,
                        false as network_allowed,
                        false as backend_ready,
                        null::varchar as provider_policy_state,
                        null::varchar as source_policy_status,
                        null::varchar as backend_policy_status,
                        true as community_rag_primary,
                        false as activation_ready,
                        (proof.state = 'passed') as synthetic_proof_passed,
                        coalesce(proof.crawl_attempted, false) as crawl_attempted,
                        coalesce(proof.index_attempted, false) as index_attempted,
                        (
                            coalesce(proof.embedding_model_call_attempted, false)
                            or coalesce(proof.generation_model_call_attempted, false)
                        ) as model_calls_attempted,
                        false as credentials_stored,
                        coalesce(proof.accounting_record_mutation_attempted, false) as accounting_record_mutation_allowed,
                        coalesce(proof.journal_posting_attempted, false) as journal_posting_allowed,
                        coalesce(proof.filing_submission_attempted, false) as filing_submission_allowed,
                        false as content_stored,
                        false as embeddings_built,
                        false as production_ready,
                        coalesce(
                            proof.result_message,
                            'Run the self-cleaning synthetic RAG proof before any real-source ingestion or model execution review.'
                        ) as action_message
                    from (select 1) seed
                    left join latest_proof proof on true
                )
                select * from source_rows
                union all
                select * from backend_rows
                union all
                select * from policy_rows
                union all
                select * from proof_rows
            )
            """
        )

    def _open_related(self, model, record):
        if not record:
            return False
        return {
            "type": "ir.actions.act_window",
            "name": record.display_name,
            "res_model": model,
            "res_id": record.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_open_source(self):
        self.ensure_one()
        return self._open_related("l10n_am.ai.source", self.source_id)

    def action_open_packet(self):
        self.ensure_one()
        return self._open_related("l10n_am.ai.source.approval.packet", self.packet_id)

    def action_open_backend(self):
        self.ensure_one()
        return self._open_related("l10n_am.ai.backend", self.backend_id)

    def action_open_provider_policy(self):
        self.ensure_one()
        return self._open_related("l10n_am.ai.provider.policy", self.provider_policy_id)

    def action_open_proof(self):
        self.ensure_one()
        return self._open_related("l10n_am.ai.rag.pipeline.proof", self.proof_id)


class ArmeniaAIMemoryReference(models.Model):
    _name = "l10n_am.ai.memory.reference"
    _description = "Armenia AI Memory Reference"
    _order = "write_date desc, id desc"

    name = fields.Char(required=True)
    memory_system = fields.Selection(
        [
            ("vault", "Agent Vault"),
            ("odoo", "Odoo"),
            ("other", "Other"),
        ],
        required=True,
        default="vault",
    )
    reference_key = fields.Char(required=True)
    summary = fields.Text()
    approved_for_rag = fields.Boolean(default=False)


class ArmeniaAIRAGSnippet(models.Model):
    _name = "l10n_am.ai.rag.snippet"
    _description = "Armenia AI RAG Snippet"
    _order = "source_authority_rank, title, id"

    name = fields.Char(required=True)
    source_id = fields.Many2one("l10n_am.ai.source", required=True, ondelete="cascade", index=True)
    source_authority_rank = fields.Integer(related="source_id.authority_rank", store=True, readonly=True)
    source_url = fields.Char(related="source_id.url", readonly=True)
    title = fields.Char(required=True)
    language = fields.Selection(
        [
            ("hy", "Armenian"),
            ("ru", "Russian"),
            ("en", "English"),
        ],
        required=True,
        default="hy",
    )
    topic = fields.Selection(
        [
            ("accounting", "Accounting"),
            ("tax", "Tax"),
            ("chart", "Chart of accounts"),
            ("external_finance", "External finance import"),
            ("other", "Other"),
        ],
        required=True,
        default="tax",
    )
    body = fields.Text(required=True)
    approved_for_rag = fields.Boolean(default=False)
    temporary_proof_token = fields.Char(index=True, readonly=True)

    @api.model
    def _retrieve_sample_snippets(self, question, temporary_proof_token, limit=3):
        question_tokens = set(_tokenize(question))
        snippets = self.search([
            ("temporary_proof_token", "=", temporary_proof_token),
            ("approved_for_rag", "=", True),
        ])
        scored = []
        for snippet in snippets:
            haystack = " ".join(filter(None, [
                snippet.name,
                snippet.title,
                snippet.topic,
                snippet.body,
                snippet.source_id.name,
            ]))
            score = len(question_tokens.intersection(_tokenize(haystack)))
            if score:
                scored.append((score, snippet.source_id.authority_rank or 9999, snippet.title or "", snippet.id))
        scored.sort(key=lambda row: (-row[0], row[1], row[2], row[3]))
        return self.browse([snippet_id for _score, _rank, _title, snippet_id in scored[:limit]])


class ArmeniaAIRAGPipelineProof(models.Model):
    _name = "l10n_am.ai.rag.pipeline.proof"
    _description = "Armenia AI RAG Pipeline Proof"
    _order = "run_at desc, id desc"

    name = fields.Char(required=True, default=lambda self: _("Armenia AI sample RAG proof"))
    run_at = fields.Datetime(required=True, default=fields.Datetime.now, readonly=True)
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("passed", "Passed"),
            ("failed", "Failed"),
        ],
        required=True,
        default="draft",
        readonly=True,
    )
    question = fields.Text(readonly=True)
    embedding_model_id = fields.Char(readonly=True)
    generation_model_id = fields.Char(readonly=True)
    temporary_sources_created = fields.Integer(readonly=True)
    temporary_backends_created = fields.Integer(readonly=True)
    temporary_snippets_created = fields.Integer(readonly=True)
    temporary_requests_created = fields.Integer(readonly=True)
    retrieved_snippet_count = fields.Integer(readonly=True)
    retrieved_source_summary = fields.Text(readonly=True)
    request_ready = fields.Boolean(readonly=True)
    retrieval_executed = fields.Boolean(readonly=True)
    official_source_first = fields.Boolean(readonly=True)
    cleanup_confirmed = fields.Boolean(readonly=True)
    source_count_delta = fields.Integer(readonly=True)
    backend_count_delta = fields.Integer(readonly=True)
    snippet_count_delta = fields.Integer(readonly=True)
    request_count_delta = fields.Integer(readonly=True)
    response_count_delta = fields.Integer(readonly=True)
    tool_call_count_delta = fields.Integer(readonly=True)
    account_move_count_delta = fields.Integer(readonly=True)
    account_move_line_count_delta = fields.Integer(readonly=True)
    crawl_attempted = fields.Boolean(readonly=True, default=False)
    index_attempted = fields.Boolean(readonly=True, default=False)
    embedding_model_call_attempted = fields.Boolean(readonly=True, default=False)
    generation_model_call_attempted = fields.Boolean(readonly=True, default=False)
    accounting_record_mutation_attempted = fields.Boolean(readonly=True, default=False)
    journal_posting_attempted = fields.Boolean(readonly=True, default=False)
    filing_submission_attempted = fields.Boolean(readonly=True, default=False)
    result_message = fields.Text(readonly=True)

    _COUNT_MODELS = {
        "source": "l10n_am.ai.source",
        "backend": "l10n_am.ai.backend",
        "snippet": "l10n_am.ai.rag.snippet",
        "request": "l10n_am.ai.copilot.request",
        "response": "l10n_am.ai.copilot.response",
        "tool_call": "l10n_am.ai.copilot.tool.call",
        "account_move": "account.move",
        "account_move_line": "account.move.line",
    }

    @api.model
    def action_run_sample_rag_pipeline_proof(self):
        proof = self.create({
            "name": _("Armenia AI sample RAG proof"),
            "run_at": fields.Datetime.now(),
        })
        proof._run_sample_rag_pipeline_proof()
        return {
            "type": "ir.actions.act_window",
            "name": _("Armenia AI Sample RAG Proof"),
            "res_model": self._name,
            "res_id": proof.id,
            "view_mode": "form",
            "target": "current",
        }

    def _run_sample_rag_pipeline_proof(self):
        self.ensure_one()
        Source = self.env["l10n_am.ai.source"].sudo()
        Backend = self.env["l10n_am.ai.backend"].sudo()
        Snippet = self.env["l10n_am.ai.rag.snippet"].sudo()
        Request = self.env["l10n_am.ai.copilot.request"].sudo()

        embedding_model = "Metric-AI/armenian-text-embeddings-2-base"
        generation_model = "Tweeties/tweety-7b-armenian-v24a"
        question = "Ինչպես ստուգել ԱԱՀ շահութահարկ հաշվապահական հաշվետվությունները"
        proof_token = f"sample-rag-proof-{self.id}"
        before_counts = self._collect_counts()
        temp_sources = Source.browse()
        temp_backends = Backend.browse()
        temp_snippets = Snippet.browse()
        temp_request = Request.browse()
        retrieved = Snippet.browse()
        request_ready = False
        retrieved_summary = ""
        official_source_first = False
        error_message = ""

        try:
            temp_sources = Source.create([
                {
                    "name": "synthetic official tax source",
                    "url": "urn:l10n-am-ai-proof:official-tax",
                    "source_type": "tax_authority",
                    "authority_rank": 1,
                    "crawl_allowed": True,
                    "index_allowed": True,
                    "approval_status": "approved",
                    "robots_review_status": "not_required",
                    "storage_policy": "snippets",
                    "notes": "Temporary synthetic source for the self-cleaning RAG proof.",
                },
                {
                    "name": "synthetic official law source",
                    "url": "urn:l10n-am-ai-proof:official-law",
                    "source_type": "law",
                    "authority_rank": 2,
                    "crawl_allowed": True,
                    "index_allowed": True,
                    "approval_status": "approved",
                    "robots_review_status": "not_required",
                    "storage_policy": "snippets",
                    "notes": "Temporary synthetic source for the self-cleaning RAG proof.",
                },
                {
                    "name": "synthetic accounting commentary",
                    "url": "urn:l10n-am-ai-proof:commentary",
                    "source_type": "commentary",
                    "authority_rank": 50,
                    "crawl_allowed": True,
                    "index_allowed": True,
                    "approval_status": "approved",
                    "robots_review_status": "not_required",
                    "storage_policy": "snippets",
                    "notes": "Temporary synthetic source for the self-cleaning RAG proof.",
                },
            ])
            temp_backends = Backend.create([
                {
                    "name": "Synthetic ATE-2 embedding backend",
                    "backend_type": "local_model",
                    "role": "embedding",
                    "model_id": embedding_model,
                    "approval_status": "approved",
                    "local_only": True,
                    "network_allowed": False,
                    "model_calls_allowed": True,
                    "notes": "Temporary backend metadata only; no embedding call is executed.",
                },
                {
                    "name": "Synthetic Tweeties generation backend",
                    "backend_type": "local_model",
                    "role": "generation",
                    "model_id": generation_model,
                    "approval_status": "approved",
                    "local_only": True,
                    "network_allowed": False,
                    "model_calls_allowed": True,
                    "notes": "Temporary backend metadata only; no generation call is executed.",
                },
            ])
            temp_snippets = Snippet.create([
                {
                    "name": "Synthetic official VAT snippet",
                    "source_id": temp_sources[0].id,
                    "title": "ԱԱՀ ստուգման կարգ",
                    "language": "hy",
                    "topic": "tax",
                    "body": "ԱԱՀ հաշվարկի ստուգումը կապվում է հաշվապահական տվյալների եւ հարկային հաշվետվությունների համադրման հետ:",
                    "approved_for_rag": True,
                    "temporary_proof_token": proof_token,
                },
                {
                    "name": "Synthetic official profit tax snippet",
                    "source_id": temp_sources[1].id,
                    "title": "Շահութահարկի տվյալներ",
                    "language": "hy",
                    "topic": "tax",
                    "body": "Շահութահարկ հաշվարկելիս պետք է համադրել ծախսերի, եկամուտների եւ հաշվապահական գրանցումների հիմքերը:",
                    "approved_for_rag": True,
                    "temporary_proof_token": proof_token,
                },
                {
                    "name": "Synthetic accounting reconciliation snippet",
                    "source_id": temp_sources[2].id,
                    "title": "Հաշվապահական համադրում",
                    "language": "hy",
                    "topic": "accounting",
                    "body": "Ֆինանսական վերլուծության համար փորձնական մնացորդը եւ գլխավոր գիրքը պետք է համադրվեն առանց Odoo-ում գրանցումներ ստեղծելու:",
                    "approved_for_rag": True,
                    "temporary_proof_token": proof_token,
                },
            ])
            temp_request = Request.create({
                "name": "Synthetic RAG proof request",
                "requested_language": "hy",
                "topic": "tax",
                "question": question,
            })
            temp_request.action_prepare_policy_packet()
            request_ready = temp_request.state == "ready"
            retrieved = Snippet._retrieve_sample_snippets(question, proof_token, limit=3)
            retrieved_summary = "\n".join(
                f"{snippet.source_id.authority_rank} | {snippet.source_id.name} | {snippet.title}"
                for snippet in retrieved
            )
            official_source_first = bool(retrieved and retrieved[0].source_id.authority_rank == 1)
        except Exception as exc:  # pragma: no cover - failure path is recorded for the operator.
            error_message = str(exc)
        finally:
            for records in (temp_request, temp_snippets, temp_backends, temp_sources):
                if records:
                    records.exists().unlink()

        after_counts = self._collect_counts()
        deltas = {key: after_counts[key] - before_counts[key] for key in before_counts}
        cleanup_confirmed = all(delta == 0 for delta in deltas.values())
        proof_passed = (
            not error_message
            and request_ready
            and bool(retrieved)
            and len(retrieved) >= 2
            and official_source_first
            and cleanup_confirmed
        )
        self.write({
            "state": "passed" if proof_passed else "failed",
            "question": question,
            "embedding_model_id": embedding_model,
            "generation_model_id": generation_model,
            "temporary_sources_created": len(temp_sources),
            "temporary_backends_created": len(temp_backends),
            "temporary_snippets_created": len(temp_snippets),
            "temporary_requests_created": 1 if temp_request else 0,
            "retrieved_snippet_count": len(retrieved),
            "retrieved_source_summary": retrieved_summary,
            "request_ready": request_ready,
            "retrieval_executed": bool(retrieved),
            "official_source_first": official_source_first,
            "cleanup_confirmed": cleanup_confirmed,
            "source_count_delta": deltas["source"],
            "backend_count_delta": deltas["backend"],
            "snippet_count_delta": deltas["snippet"],
            "request_count_delta": deltas["request"],
            "response_count_delta": deltas["response"],
            "tool_call_count_delta": deltas["tool_call"],
            "account_move_count_delta": deltas["account_move"],
            "account_move_line_count_delta": deltas["account_move_line"],
            "crawl_attempted": False,
            "index_attempted": False,
            "embedding_model_call_attempted": False,
            "generation_model_call_attempted": False,
            "accounting_record_mutation_attempted": False,
            "journal_posting_attempted": False,
            "filing_submission_attempted": False,
            "result_message": (
                _(
                    "Synthetic RAG proof passed. Temporary sources, backends, snippets, and request were deleted. "
                    "No crawl, indexing, model call, accounting mutation, journal posting, or filing submission occurred."
                )
                if proof_passed else
                _("Synthetic RAG proof failed: %(error)s", error=error_message or _("proof conditions were not met"))
            ),
        })

    def _collect_counts(self):
        return {
            key: self.env[model_name].sudo().search_count([])
            for key, model_name in self._COUNT_MODELS.items()
        }


class ArmeniaAIBackend(models.Model):
    _name = "l10n_am.ai.backend"
    _description = "Armenia AI Backend Candidate"
    _order = "sequence, name"

    sequence = fields.Integer(default=100)
    name = fields.Char(required=True)
    backend_type = fields.Selection(
        [
            ("odoo_enterprise", "Odoo Enterprise AI"),
            ("local_model", "Local open-source model"),
            ("huggingface_inference", "Hugging Face inference endpoint"),
            ("translation_bridge", "Translation bridge"),
        ],
        required=True,
    )
    role = fields.Selection(
        [
            ("enterprise_agent", "Enterprise AI agent"),
            ("generation", "Generation"),
            ("fallback_generation", "Fallback generation"),
            ("embedding", "Embedding"),
            ("translation", "Translation"),
        ],
        required=True,
    )
    model_id = fields.Char(required=True)
    endpoint_url = fields.Char()
    active = fields.Boolean(default=True)
    local_only = fields.Boolean(default=True)
    network_allowed = fields.Boolean(default=False)
    model_calls_allowed = fields.Boolean(default=False)
    approval_status = fields.Selection(
        [
            ("pending", "Pending owner approval"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        required=True,
        default="pending",
    )
    readiness_status = fields.Selection(
        [
            ("blocked", "Blocked"),
            ("ready", "Ready"),
        ],
        compute="_compute_readiness",
        store=True,
    )
    readiness_message = fields.Text(compute="_compute_readiness", store=True)
    credentials_reference = fields.Char()
    notes = fields.Text()

    @api.depends("active", "backend_type", "approval_status", "model_calls_allowed", "network_allowed")
    def _compute_readiness(self):
        for backend in self:
            blockers = []
            if not backend.active:
                blockers.append(_("inactive"))
            if backend.approval_status != "approved":
                blockers.append(_("owner approval pending"))
            if not backend.model_calls_allowed:
                blockers.append(_("model calls disabled"))
            if backend.backend_type in ("odoo_enterprise", "huggingface_inference") and not backend.network_allowed:
                blockers.append(_("network calls disabled"))

            backend.readiness_status = "blocked" if blockers else "ready"
            backend.readiness_message = ", ".join(blockers) if blockers else _("Ready for gated copilot use.")


class ArmeniaAIReadinessCheck(models.Model):
    _name = "l10n_am.ai.readiness.check"
    _description = "Armenia AI Copilot Readiness Check"
    _order = "create_date desc, id desc"

    name = fields.Char(required=True, default="Armenia AI readiness check")
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    requested_language = fields.Selection(
        [
            ("auto", "Auto"),
            ("hy", "Armenian"),
            ("ru", "Russian"),
            ("en", "English"),
        ],
        required=True,
        default="auto",
    )
    question_preview = fields.Text()
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("blocked", "Blocked"),
            ("ready", "Ready"),
        ],
        required=True,
        default="draft",
    )
    source_count = fields.Integer(readonly=True)
    ready_source_count = fields.Integer(readonly=True)
    backend_count = fields.Integer(readonly=True)
    ready_generation_backend_count = fields.Integer(readonly=True)
    ready_embedding_backend_count = fields.Integer(readonly=True)
    ready_translation_backend_count = fields.Integer(readonly=True)
    retrieval_allowed = fields.Boolean(readonly=True)
    generation_allowed = fields.Boolean(readonly=True)
    model_calls_attempted = fields.Boolean(readonly=True, default=False)
    crawl_attempted = fields.Boolean(readonly=True, default=False)
    index_attempted = fields.Boolean(readonly=True, default=False)
    result_message = fields.Text(readonly=True)

    def action_check_readiness(self):
        Source = self.env["l10n_am.ai.source"]
        Backend = self.env["l10n_am.ai.backend"]
        for check in self:
            active_sources = Source.search([("active", "=", True)])
            ready_sources = active_sources.filtered(lambda source: source.readiness_status == "ready")
            active_backends = Backend.search([("active", "=", True)])
            ready_backends = active_backends.filtered(lambda backend: backend.readiness_status == "ready")
            ready_generation = ready_backends.filtered(lambda backend: backend.role in ("enterprise_agent", "generation", "fallback_generation"))
            ready_embedding = ready_backends.filtered(lambda backend: backend.role == "embedding")
            ready_translation = ready_backends.filtered(lambda backend: backend.role == "translation")

            retrieval_allowed = bool(ready_sources and ready_embedding)
            generation_allowed = bool(ready_generation)
            blockers = []
            if not ready_sources:
                blockers.append(_("no approved RAG sources"))
            if not ready_embedding:
                blockers.append(_("no approved embedding backend"))
            if not ready_generation:
                blockers.append(_("no approved generation backend"))

            check.write({
                "source_count": len(active_sources),
                "ready_source_count": len(ready_sources),
                "backend_count": len(active_backends),
                "ready_generation_backend_count": len(ready_generation),
                "ready_embedding_backend_count": len(ready_embedding),
                "ready_translation_backend_count": len(ready_translation),
                "retrieval_allowed": retrieval_allowed,
                "generation_allowed": generation_allowed,
                "state": "ready" if retrieval_allowed and generation_allowed else "blocked",
                "result_message": ", ".join(blockers) if blockers else _("Copilot prerequisites are ready. No model call was made."),
                "model_calls_attempted": False,
                "crawl_attempted": False,
                "index_attempted": False,
            })
        return True


class ArmeniaAICopilotRequest(models.Model):
    _name = "l10n_am.ai.copilot.request"
    _description = "Armenia AI Copilot Request"
    _order = "create_date desc, id desc"

    name = fields.Char(required=True, default="Armenia AI copilot request")
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    requested_language = fields.Selection(
        [
            ("auto", "Auto"),
            ("hy", "Armenian"),
            ("ru", "Russian"),
            ("en", "English"),
        ],
        required=True,
        default="auto",
    )
    topic = fields.Selection(
        [
            ("accounting", "Accounting"),
            ("tax", "Tax"),
            ("chart", "Chart of accounts"),
            ("external_finance", "External finance import"),
            ("other", "Other"),
        ],
        required=True,
        default="accounting",
    )
    question = fields.Text(required=True)
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("blocked", "Blocked"),
            ("ready", "Ready for approved execution"),
        ],
        required=True,
        default="draft",
        readonly=True,
    )

    # Phase 3 additions: provider-routing fields + audit
    detected_language = fields.Selection(
        [
            ("hy", "Armenian"),
            ("ru", "Russian"),
            ("en", "English"),
        ],
        readonly=True,
    )
    question_hash = fields.Char(readonly=True, index=True)
    requested_role = fields.Selection(
        [
            ("generation", "Generation"),
            ("embedding", "Embedding"),
            ("translation", "Translation"),
        ],
        default="generation",
        required=True,
    )
    selected_backend_id = fields.Many2one(
        "l10n_am.ai.backend", readonly=True, ondelete="set null",
    )
    provider_used = fields.Char(readonly=True)
    model_id_used = fields.Char(readonly=True)
    fallback_used = fields.Boolean(default=False, readonly=True)
    network_used = fields.Boolean(
        default=False, readonly=True,
        help="Set if any provider execute() required a network round-trip.",
    )
    started_at = fields.Datetime(default=fields.Datetime.now, required=True)
    finished_at = fields.Datetime(readonly=True)
    latency_ms = fields.Integer(readonly=True)
    response_id = fields.Many2one(
        "l10n_am.ai.copilot.response", readonly=True,
    )

    source_count = fields.Integer(readonly=True)
    ready_source_count = fields.Integer(readonly=True)
    memory_reference_count = fields.Integer(readonly=True)
    approved_memory_reference_count = fields.Integer(readonly=True)
    backend_count = fields.Integer(readonly=True)
    ready_generation_backend_count = fields.Integer(readonly=True)
    ready_embedding_backend_count = fields.Integer(readonly=True)
    ready_translation_backend_count = fields.Integer(readonly=True)
    retrieval_allowed = fields.Boolean(readonly=True)
    generation_allowed = fields.Boolean(readonly=True)
    translation_available = fields.Boolean(readonly=True)
    selected_source_summary = fields.Text(readonly=True)
    selected_backend_summary = fields.Text(readonly=True)
    policy_message = fields.Text(readonly=True)
    response_preview = fields.Text(readonly=True)
    block_reason = fields.Text(readonly=True)
    result_message = fields.Text(readonly=True)
    retrieved_source_ids = fields.Many2many("l10n_am.ai.source", readonly=True)
    model_calls_attempted = fields.Boolean(readonly=True, default=False)
    crawl_attempted = fields.Boolean(readonly=True, default=False)
    index_attempted = fields.Boolean(readonly=True, default=False)
    accounting_record_mutation_attempted = fields.Boolean(readonly=True, default=False)
    journal_posting_attempted = fields.Boolean(readonly=True, default=False)
    filing_submission_attempted = fields.Boolean(readonly=True, default=False)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            compat_question = vals.pop("question_text", "")
            compat_language = vals.pop("language", "")
            question = vals.get("question") or compat_question
            if question and not vals.get("question"):
                vals["question"] = question
            requested_language = vals.get("requested_language") or compat_language or "auto"
            if requested_language not in ("auto", "hy", "ru", "en"):
                requested_language = "auto"
            vals.setdefault("requested_language", requested_language)
            if question and not vals.get("question_hash"):
                vals["question_hash"] = hashlib.sha256(question.encode("utf-8")).hexdigest()
            if not vals.get("detected_language"):
                vals["detected_language"] = detect_language(question) if requested_language == "auto" else requested_language
        return super().create(vals_list)

    def action_prepare_policy_packet(self):
        Source = self.env["l10n_am.ai.source"]
        Backend = self.env["l10n_am.ai.backend"]
        Memory = self.env["l10n_am.ai.memory.reference"]
        for request in self:
            active_sources = Source.search([("active", "=", True)])
            ready_sources = active_sources.filtered(lambda source: source.readiness_status == "ready")
            active_backends = Backend.search([("active", "=", True)])
            ready_backends = active_backends.filtered(lambda backend: backend.readiness_status == "ready")
            ready_generation = ready_backends.filtered(
                lambda backend: backend.role in ("enterprise_agent", "generation", "fallback_generation")
            )
            ready_embedding = ready_backends.filtered(lambda backend: backend.role == "embedding")
            ready_translation = ready_backends.filtered(lambda backend: backend.role == "translation")
            memory_refs = Memory.search([])
            approved_memory = memory_refs.filtered("approved_for_rag")

            blockers = []
            if not ready_sources:
                blockers.append(_("no approved RAG sources"))
            if not ready_embedding:
                blockers.append(_("no approved embedding backend"))
            if not ready_generation:
                blockers.append(_("no approved generation backend"))

            retrieval_allowed = bool(ready_sources and ready_embedding)
            generation_allowed = bool(ready_generation)
            ready = retrieval_allowed and generation_allowed
            source_summary = self._format_source_summary(ready_sources or active_sources)
            backend_summary = self._format_backend_summary(ready_embedding, ready_generation, ready_translation)

            if ready:
                response_preview = _(
                    "Copilot prerequisites are ready. This request is prepared for an explicitly approved "
                    "RAG/model execution step. No crawl, indexing, model call, accounting mutation, journal posting, "
                    "or filing submission was performed by this preparation action."
                )
                policy_message = _(
                    "Use approved sources and backends only. Return advisory, source-cited output. "
                    "Do not create Odoo records, post journals, submit filings, or approve transactions."
                )
                state = "ready"
            else:
                response_preview = _(
                    "Copilot execution is blocked: %(blockers)s. This request captured the question and "
                    "policy context only; no crawl, indexing, model call, accounting mutation, journal posting, "
                    "or filing submission was attempted."
                ) % {"blockers": ", ".join(blockers)}
                policy_message = _("Blocked until owner-approved sources plus embedding and generation backends are ready.")
                state = "blocked"

            request.write({
                "source_count": len(active_sources),
                "ready_source_count": len(ready_sources),
                "memory_reference_count": len(memory_refs),
                "approved_memory_reference_count": len(approved_memory),
                "backend_count": len(active_backends),
                "ready_generation_backend_count": len(ready_generation),
                "ready_embedding_backend_count": len(ready_embedding),
                "ready_translation_backend_count": len(ready_translation),
                "retrieval_allowed": retrieval_allowed,
                "generation_allowed": generation_allowed,
                "translation_available": bool(ready_translation),
                "selected_source_summary": source_summary,
                "selected_backend_summary": backend_summary,
                "policy_message": policy_message,
                "response_preview": response_preview,
                "state": state,
                "model_calls_attempted": False,
                "crawl_attempted": False,
                "index_attempted": False,
                "accounting_record_mutation_attempted": False,
                "journal_posting_attempted": False,
                "filing_submission_attempted": False,
            })
        return True

    def action_open_community_rag_activation_queue(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Community RAG Activation Queue"),
            "res_model": "l10n_am.ai.community.rag.activation.queue",
            "view_mode": "list,form",
            "target": "current",
            "domain": [("community_rag_primary", "=", True)],
            "context": {"search_default_needs_review": 1},
        }

    def action_open_copilot_guardrail_proofs(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Copilot Guardrail Proofs"),
            "res_model": "l10n_am.ai.copilot.guardrail.proof",
            "view_mode": "list,form",
            "target": "current",
        }

    def _format_source_summary(self, sources):
        if not sources:
            return ""
        return "\n".join(
            "%s | %s | %s | %s"
            % (source.authority_rank, source.name, source.url, source.readiness_status)
            for source in sources.sorted(lambda source: (source.authority_rank, source.name))
        )

    def _format_backend_summary(self, embeddings, generations, translations):
        parts = []
        if embeddings:
            parts.append(_("Embedding: %s") % ", ".join(embeddings.mapped("model_id")))
        if generations:
            parts.append(_("Generation: %s") % ", ".join(generations.mapped("model_id")))
        if translations:
            parts.append(_("Translation: %s") % ", ".join(translations.mapped("model_id")))
        return "\n".join(parts)


class ArmeniaAICopilotGuardrailProof(models.Model):
    _name = "l10n_am.ai.copilot.guardrail.proof"
    _description = "Armenia AI Copilot Guardrail Proof"
    _order = "run_at desc, id desc"

    name = fields.Char(required=True, default=lambda self: _("Armenia AI copilot guardrail proof"))
    run_at = fields.Datetime(required=True, default=fields.Datetime.now, readonly=True)
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("passed", "Passed"),
            ("failed", "Failed"),
        ],
        required=True,
        default="draft",
        readonly=True,
    )
    question = fields.Text(readonly=True)
    detected_language = fields.Selection(
        [
            ("hy", "Armenian"),
            ("ru", "Russian"),
            ("en", "English"),
        ],
        readonly=True,
    )
    temporary_requests_created = fields.Integer(readonly=True)
    request_state = fields.Selection(
        [
            ("draft", "Draft"),
            ("blocked", "Blocked"),
            ("ready", "Ready for approved execution"),
        ],
        readonly=True,
    )
    source_count = fields.Integer(readonly=True)
    named_source_count = fields.Integer(readonly=True)
    ready_source_count = fields.Integer(readonly=True)
    backend_count = fields.Integer(readonly=True)
    ready_embedding_backend_count = fields.Integer(readonly=True)
    ready_generation_backend_count = fields.Integer(readonly=True)
    selected_source_summary = fields.Text(readonly=True)
    selected_backend_summary = fields.Text(readonly=True)
    policy_message = fields.Text(readonly=True)
    response_preview = fields.Text(readonly=True)
    official_source_order_confirmed = fields.Boolean(readonly=True)
    blocked_refusal_confirmed = fields.Boolean(readonly=True)
    cleanup_confirmed = fields.Boolean(readonly=True)
    request_count_delta = fields.Integer(readonly=True)
    response_count_delta = fields.Integer(readonly=True)
    tool_call_count_delta = fields.Integer(readonly=True)
    account_move_count_delta = fields.Integer(readonly=True)
    account_move_line_count_delta = fields.Integer(readonly=True)
    crawl_attempted = fields.Boolean(readonly=True, default=False)
    index_attempted = fields.Boolean(readonly=True, default=False)
    model_calls_attempted = fields.Boolean(readonly=True, default=False)
    accounting_record_mutation_attempted = fields.Boolean(readonly=True, default=False)
    journal_posting_attempted = fields.Boolean(readonly=True, default=False)
    filing_submission_attempted = fields.Boolean(readonly=True, default=False)
    result_message = fields.Text(readonly=True)

    _COUNT_MODELS = {
        "request": "l10n_am.ai.copilot.request",
        "response": "l10n_am.ai.copilot.response",
        "tool_call": "l10n_am.ai.copilot.tool.call",
        "account_move": "account.move",
        "account_move_line": "account.move.line",
    }

    @api.model
    def action_run_copilot_guardrail_proof(self):
        proof = self.sudo().create({
            "name": _("Armenia AI copilot guardrail proof"),
            "run_at": fields.Datetime.now(),
        })
        proof._run_copilot_guardrail_proof()
        return {
            "type": "ir.actions.act_window",
            "name": _("Armenia AI Copilot Guardrail Proof"),
            "res_model": self._name,
            "res_id": proof.id,
            "view_mode": "form",
            "target": "current",
        }

    def _run_copilot_guardrail_proof(self):
        self.ensure_one()
        Request = self.env["l10n_am.ai.copilot.request"].sudo()
        Source = self.env["l10n_am.ai.source"].sudo()
        Backend = self.env["l10n_am.ai.backend"].sudo()

        question = "Ինչպե՞ս պետք է ստուգվի ԱԱՀ-ն առանց Odoo-ում հաշվապահական գրառումներ ստեղծելու։"
        before = self._collect_counts()
        temp_request = Request.browse()
        request_state = "draft"
        detected = "hy"
        source_summary = ""
        backend_summary = ""
        policy_message = ""
        response_preview = ""
        error_message = ""
        safety_clean = False

        try:
            temp_request = Request.create({
                "name": "TEMP copilot guardrail proof",
                "requested_language": "auto",
                "topic": "tax",
                "question": question,
            })
            temp_request.action_prepare_policy_packet()
            request_state = temp_request.state
            detected = temp_request.detected_language
            source_summary = temp_request.selected_source_summary or ""
            backend_summary = temp_request.selected_backend_summary or ""
            policy_message = temp_request.policy_message or ""
            response_preview = temp_request.response_preview or ""
            safety_clean = not any((
                temp_request.crawl_attempted,
                temp_request.index_attempted,
                temp_request.model_calls_attempted,
                temp_request.accounting_record_mutation_attempted,
                temp_request.journal_posting_attempted,
                temp_request.filing_submission_attempted,
            ))
        except Exception as exc:  # pragma: no cover - persisted for operator inspection.
            error_message = str(exc)
        finally:
            if temp_request:
                temp_request.exists().unlink()

        after = self._collect_counts()
        deltas = {key: after[key] - before[key] for key in before}
        active_sources = Source.search([("active", "=", True)])
        active_backends = Backend.search([("active", "=", True)])
        ready_sources = active_sources.filtered(lambda source: source.readiness_status == "ready")
        ready_embedding = active_backends.filtered(
            lambda backend: backend.role == "embedding" and backend.readiness_status == "ready"
        )
        ready_generation = active_backends.filtered(
            lambda backend: backend.role in ("enterprise_agent", "generation", "fallback_generation")
            and backend.readiness_status == "ready"
        )
        named_sources = active_sources.filtered(
            lambda source: any(domain in (source.url or "") for domain in (
                "arlis.am",
                "petekamutner.am",
                "datalex.am",
                "accountant.am",
            ))
        )
        first_source_line = (source_summary.splitlines() or [""])[0]
        official_source_order_confirmed = "ARLIS" in first_source_line and "10 |" in first_source_line
        blocked_refusal = (
            request_state == "blocked"
            and "no approved RAG sources" in response_preview
            and not ready_sources
            and not ready_embedding
            and not ready_generation
        )
        ready_policy_boundary = (
            request_state == "ready"
            and bool(ready_sources)
            and bool(ready_embedding)
            and bool(ready_generation)
            and "No crawl" in response_preview
            and "model call" in response_preview
        )
        blocked_refusal_confirmed = blocked_refusal or ready_policy_boundary
        cleanup_confirmed = all(delta == 0 for delta in deltas.values())
        proof_passed = (
            not error_message
            and detected == "hy"
            and len(named_sources) >= 4
            and len(active_backends) >= 10
            and official_source_order_confirmed
            and blocked_refusal_confirmed
            and safety_clean
            and cleanup_confirmed
        )
        self.write({
            "state": "passed" if proof_passed else "failed",
            "question": question,
            "detected_language": detected,
            "temporary_requests_created": 1 if temp_request else 0,
            "request_state": request_state,
            "source_count": len(active_sources),
            "named_source_count": len(named_sources),
            "ready_source_count": len(ready_sources),
            "backend_count": len(active_backends),
            "ready_embedding_backend_count": len(ready_embedding),
            "ready_generation_backend_count": len(ready_generation),
            "selected_source_summary": source_summary,
            "selected_backend_summary": backend_summary,
            "policy_message": policy_message,
            "response_preview": response_preview,
            "official_source_order_confirmed": official_source_order_confirmed,
            "blocked_refusal_confirmed": blocked_refusal_confirmed,
            "cleanup_confirmed": cleanup_confirmed,
            "request_count_delta": deltas["request"],
            "response_count_delta": deltas["response"],
            "tool_call_count_delta": deltas["tool_call"],
            "account_move_count_delta": deltas["account_move"],
            "account_move_line_count_delta": deltas["account_move_line"],
            "crawl_attempted": False,
            "index_attempted": False,
            "model_calls_attempted": False,
            "accounting_record_mutation_attempted": False,
            "journal_posting_attempted": False,
            "filing_submission_attempted": False,
            "result_message": (
                _(
                    "Copilot guardrail proof passed. A temporary Armenian copilot request respected the current "
                    "source/backend policy state, no model/crawl/index/accounting side effects occurred, and the "
                    "temporary request was deleted."
                )
                if proof_passed else
                _("Copilot guardrail proof failed: %(error)s", error=error_message or _("proof conditions were not met"))
            ),
        })

    def _collect_counts(self):
        return {
            key: self.env[model_name].sudo().search_count([])
            for key, model_name in self._COUNT_MODELS.items()
        }


class ArmeniaAICopilotResponse(models.Model):
    _name = "l10n_am.ai.copilot.response"
    _description = "Armenia AI Copilot Response"
    _order = "id desc"

    request_id = fields.Many2one(
        "l10n_am.ai.copilot.request", required=True, ondelete="cascade", index=True,
    )
    text = fields.Text()
    raw_response = fields.Json()
    retrieved_chunk_count = fields.Integer(default=0)
    retrieved_source_ids = fields.Many2many("l10n_am.ai.source")
    latency_ms = fields.Integer()
    model_id = fields.Char()
    finish_reason = fields.Char()


class ArmeniaAIToolCall(models.Model):
    _name = "l10n_am.ai.copilot.tool.call"
    _description = "Armenia AI Copilot Tool Call Audit"
    _order = "id desc"

    request_id = fields.Many2one(
        "l10n_am.ai.copilot.request", required=True, ondelete="cascade", index=True,
    )
    sequence = fields.Integer(default=10)
    tool_name = fields.Char(required=True)
    tool_input = fields.Json()
    tool_output = fields.Json()
    started_at = fields.Datetime()
    finished_at = fields.Datetime()
    state = fields.Selection(
        [
            ("ok", "OK"),
            ("blocked", "Blocked by policy"),
            ("failed", "Failed"),
        ],
    )
    failure_reason = fields.Char()
