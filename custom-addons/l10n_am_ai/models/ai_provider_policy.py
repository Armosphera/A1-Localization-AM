from odoo import _, fields, models


class ArmeniaAIProviderPolicy(models.Model):
    _name = "l10n_am.ai.provider.policy"
    _description = "Armenia AI Provider Policy"
    _order = "sequence, name"

    sequence = fields.Integer(default=100)
    name = fields.Char(required=True)
    provider_kind = fields.Selection(
        [
            ("hybrid_review", "Hybrid Enterprise/RAG review"),
            ("enterprise_bridge", "Odoo Enterprise AI bridge"),
            ("community_rag", "Community RAG fallback"),
        ],
        required=True,
        default="hybrid_review",
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("blocked", "Blocked"),
            ("ready_metadata_only", "Ready metadata only"),
            ("ready_for_activation", "Ready for approved activation"),
        ],
        required=True,
        default="draft",
        readonly=True,
    )
    source_policy_status = fields.Selection(
        [
            ("blocked", "Blocked"),
            ("approved_metadata_only", "Approved metadata only"),
            ("ready_for_ingestion", "Ready for approved ingestion"),
        ],
        required=True,
        default="blocked",
        readonly=True,
    )
    backend_policy_status = fields.Selection(
        [
            ("blocked", "Blocked"),
            ("approved_metadata_only", "Approved metadata only"),
            ("ready_for_model_calls", "Ready for approved model calls"),
        ],
        required=True,
        default="blocked",
        readonly=True,
    )
    source_count = fields.Integer(readonly=True)
    approved_source_count = fields.Integer(readonly=True)
    ready_source_count = fields.Integer(readonly=True)
    crawl_allowed_count = fields.Integer(readonly=True)
    index_allowed_count = fields.Integer(readonly=True)
    backend_count = fields.Integer(readonly=True)
    approved_embedding_backend_count = fields.Integer(readonly=True)
    approved_generation_backend_count = fields.Integer(readonly=True)
    approved_enterprise_backend_count = fields.Integer(readonly=True)
    ready_embedding_backend_count = fields.Integer(readonly=True)
    ready_generation_backend_count = fields.Integer(readonly=True)
    ready_enterprise_backend_count = fields.Integer(readonly=True)
    model_calls_allowed_count = fields.Integer(readonly=True)
    network_allowed_count = fields.Integer(readonly=True)
    credentials_reference_count = fields.Integer(readonly=True)
    selected_embedding_backend_id = fields.Many2one("l10n_am.ai.backend", readonly=True)
    selected_generation_backend_id = fields.Many2one("l10n_am.ai.backend", readonly=True)
    selected_enterprise_backend_id = fields.Many2one("l10n_am.ai.backend", readonly=True)
    selected_source_summary = fields.Text(readonly=True)
    selected_backend_summary = fields.Text(readonly=True)
    readiness_message = fields.Text(readonly=True)
    action_next_step = fields.Text(readonly=True)
    last_evaluated_at = fields.Datetime(readonly=True)
    crawl_attempted = fields.Boolean(readonly=True, default=False)
    index_attempted = fields.Boolean(readonly=True, default=False)
    model_calls_attempted = fields.Boolean(readonly=True, default=False)
    credentials_stored = fields.Boolean(readonly=True, default=False)
    accounting_record_mutation_allowed = fields.Boolean(readonly=True, default=False)
    journal_posting_allowed = fields.Boolean(readonly=True, default=False)
    filing_submission_allowed = fields.Boolean(readonly=True, default=False)
    notes = fields.Text()

    def action_evaluate_policy(self):
        Source = self.env["l10n_am.ai.source"]
        Backend = self.env["l10n_am.ai.backend"]
        for policy in self:
            active_sources = Source.search([("active", "=", True)])
            approved_sources = active_sources.filtered(lambda source: source.approval_status == "approved")
            ready_sources = active_sources.filtered(lambda source: source.readiness_status == "ready")
            active_backends = Backend.search([("active", "=", True)])
            approved_embedding = active_backends.filtered(
                lambda backend: backend.role == "embedding" and backend.approval_status == "approved"
            )
            approved_generation = active_backends.filtered(
                lambda backend: backend.role in ("generation", "fallback_generation")
                and backend.approval_status == "approved"
            )
            approved_enterprise = active_backends.filtered(
                lambda backend: backend.role == "enterprise_agent" and backend.approval_status == "approved"
            )
            ready_embedding = active_backends.filtered(
                lambda backend: backend.role == "embedding" and backend.readiness_status == "ready"
            )
            ready_generation = active_backends.filtered(
                lambda backend: backend.role in ("generation", "fallback_generation")
                and backend.readiness_status == "ready"
            )
            ready_enterprise = active_backends.filtered(
                lambda backend: backend.role == "enterprise_agent" and backend.readiness_status == "ready"
            )

            source_policy_status = policy._get_source_policy_status(approved_sources, ready_sources)
            backend_policy_status = policy._get_backend_policy_status(
                approved_embedding,
                approved_generation,
                approved_enterprise,
                ready_embedding,
                ready_generation,
                ready_enterprise,
            )
            activation_ready = policy._is_activation_ready(
                ready_sources,
                ready_embedding,
                ready_generation,
                ready_enterprise,
            )
            metadata_ready = policy._is_metadata_ready(
                approved_sources,
                approved_embedding,
                approved_generation,
                approved_enterprise,
            )

            if activation_ready:
                state = "ready_for_activation"
                readiness_message = _(
                    "Policy prerequisites are ready for a separate, explicitly approved execution workflow. "
                    "This evaluation did not crawl, index, call a model, store credentials, or mutate accounting records."
                )
                action_next_step = _(
                    "Run only an approved execution adapter that returns advisory, source-cited output and keeps "
                    "journals, filings, approvals, and accounting records unchanged."
                )
            elif metadata_ready:
                state = "ready_metadata_only"
                readiness_message = _("Approved metadata exists, but ingestion or model-call activation is still disabled.")
                action_next_step = _(
                    "Complete source crawling/indexing policy review and backend model-call/network approvals before execution."
                )
            else:
                state = "blocked"
                readiness_message = policy._format_blockers(
                    approved_sources,
                    approved_embedding,
                    approved_generation,
                    approved_enterprise,
                )
                action_next_step = _(
                    "Approve at least one source policy and the required Enterprise or community RAG backend candidates."
                )

            selected_sources = ready_sources or approved_sources or active_sources
            policy.write({
                "state": state,
                "source_policy_status": source_policy_status,
                "backend_policy_status": backend_policy_status,
                "source_count": len(active_sources),
                "approved_source_count": len(approved_sources),
                "ready_source_count": len(ready_sources),
                "crawl_allowed_count": len(active_sources.filtered("crawl_allowed")),
                "index_allowed_count": len(active_sources.filtered("index_allowed")),
                "backend_count": len(active_backends),
                "approved_embedding_backend_count": len(approved_embedding),
                "approved_generation_backend_count": len(approved_generation),
                "approved_enterprise_backend_count": len(approved_enterprise),
                "ready_embedding_backend_count": len(ready_embedding),
                "ready_generation_backend_count": len(ready_generation),
                "ready_enterprise_backend_count": len(ready_enterprise),
                "model_calls_allowed_count": len(active_backends.filtered("model_calls_allowed")),
                "network_allowed_count": len(active_backends.filtered("network_allowed")),
                "credentials_reference_count": len(active_backends.filtered("credentials_reference")),
                "selected_embedding_backend_id": (ready_embedding or approved_embedding)[:1].id or False,
                "selected_generation_backend_id": (ready_generation or approved_generation)[:1].id or False,
                "selected_enterprise_backend_id": (ready_enterprise or approved_enterprise)[:1].id or False,
                "selected_source_summary": policy._format_source_summary(selected_sources),
                "selected_backend_summary": policy._format_backend_summary(
                    active_backends,
                    ready_embedding,
                    ready_generation,
                    ready_enterprise,
                ),
                "readiness_message": readiness_message,
                "action_next_step": action_next_step,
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

    def _get_source_policy_status(self, approved_sources, ready_sources):
        if ready_sources:
            return "ready_for_ingestion"
        if approved_sources:
            return "approved_metadata_only"
        return "blocked"

    def _get_backend_policy_status(
        self,
        approved_embedding,
        approved_generation,
        approved_enterprise,
        ready_embedding,
        ready_generation,
        ready_enterprise,
    ):
        if self.provider_kind == "enterprise_bridge":
            if ready_enterprise:
                return "ready_for_model_calls"
            if approved_enterprise:
                return "approved_metadata_only"
            return "blocked"
        if self.provider_kind == "community_rag":
            if ready_embedding and ready_generation:
                return "ready_for_model_calls"
            if approved_embedding and approved_generation:
                return "approved_metadata_only"
            return "blocked"
        if ready_enterprise or (ready_embedding and ready_generation):
            return "ready_for_model_calls"
        if approved_enterprise or (approved_embedding and approved_generation):
            return "approved_metadata_only"
        return "blocked"

    def _is_activation_ready(self, ready_sources, ready_embedding, ready_generation, ready_enterprise):
        if self.provider_kind == "enterprise_bridge":
            return bool(ready_sources and ready_enterprise)
        if self.provider_kind == "community_rag":
            return bool(ready_sources and ready_embedding and ready_generation)
        return bool(ready_sources and (ready_enterprise or (ready_embedding and ready_generation)))

    def _is_metadata_ready(self, approved_sources, approved_embedding, approved_generation, approved_enterprise):
        if not approved_sources:
            return False
        if self.provider_kind == "enterprise_bridge":
            return bool(approved_enterprise)
        if self.provider_kind == "community_rag":
            return bool(approved_embedding and approved_generation)
        return bool(approved_enterprise or (approved_embedding and approved_generation))

    def _format_blockers(self, approved_sources, approved_embedding, approved_generation, approved_enterprise):
        blockers = []
        if not approved_sources:
            blockers.append(_("no owner-approved source policy"))
        if self.provider_kind == "enterprise_bridge" and not approved_enterprise:
            blockers.append(_("no approved Odoo Enterprise AI backend"))
        elif self.provider_kind == "community_rag":
            if not approved_embedding:
                blockers.append(_("no approved embedding backend"))
            if not approved_generation:
                blockers.append(_("no approved generation backend"))
        elif self.provider_kind == "hybrid_review" and not approved_enterprise and not (approved_embedding and approved_generation):
            blockers.append(_("no approved Enterprise backend or complete community RAG backend pair"))
        return ", ".join(blockers) if blockers else _("approved metadata exists, but execution remains disabled")

    def _format_source_summary(self, sources):
        return "\n".join(
            "%s | %s | %s | %s"
            % (source.authority_rank, source.name, source.url, source.readiness_status)
            for source in sources.sorted(lambda source: (source.authority_rank, source.name))
        )

    def _format_backend_summary(self, active_backends, ready_embedding, ready_generation, ready_enterprise):
        parts = []
        if ready_enterprise:
            parts.append(_("Enterprise ready: %s") % ", ".join(ready_enterprise.mapped("model_id")))
        if ready_embedding:
            parts.append(_("Embedding ready: %s") % ", ".join(ready_embedding.mapped("model_id")))
        if ready_generation:
            parts.append(_("Generation ready: %s") % ", ".join(ready_generation.mapped("model_id")))
        if not parts:
            parts.append(
                _("Backend candidates: %s") % ", ".join(active_backends.sorted("sequence").mapped("model_id"))
                if active_backends
                else _("No backend candidates registered.")
            )
        return "\n".join(parts)
