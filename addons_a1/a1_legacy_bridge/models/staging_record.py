import hashlib
import json

from odoo import api, fields, models
from odoo.exceptions import UserError


class A1LegacyStagingBatch(models.Model):
    _name = "a1.legacy.staging.batch"
    _description = "A1 Legacy ERP Staging Batch"
    _inherit = ["mail.thread"]
    _order = "create_date desc"

    name = fields.Char(required=True, default=lambda self: self.env._("Legacy ERP staging batch"))
    source_system = fields.Char(required=True, default="legacy_erp")
    source_fragment = fields.Char(index=True)
    status = fields.Selection([
        ("draft", "Draft"),
        ("staged", "Staged"),
        ("previewed", "Previewed"),
        ("applied", "Applied"),
        ("rejected", "Rejected"),
    ], default="draft", required=True, tracking=True)
    record_ids = fields.One2many("a1.legacy.staging.record", "batch_id")
    record_count = fields.Integer(compute="_compute_record_count", store=True)
    notes = fields.Text()

    @api.depends("record_ids")
    def _compute_record_count(self):
        for batch in self:
            batch.record_count = len(batch.record_ids)

    def action_preview(self):
        for batch in self:
            batch.status = "previewed"
            batch.record_ids.write({"status": "previewed"})
        return True

    def action_reject(self):
        for batch in self:
            batch.status = "rejected"
            batch.record_ids.write({"status": "rejected"})
        return True

    @api.model
    def json2_stage_records(self, entity, records, source_fragment=None, batch_name=None, notes=None):
        """JSON-2 entrypoint used by a1-legacy-erp-mcp to create non-accounting staging batches.

        JSON-2 only supports named arguments. The MCP client should call:
        /json/2/a1.legacy.staging.batch/json2_stage_records
        with JSON body: {"entity": "partner", "records": [{...}], ...}
        """
        if not isinstance(records, list):
            raise UserError(self.env._("Records must be a list."))
        if len(records) > 1000:
            raise UserError(self.env._("Refusing to stage more than 1,000 records in one batch."))
        batch = self.create({
            "name": batch_name or self.env._("Legacy ERP staging: %(entity)s", entity=entity),
            "source_system": "legacy_erp",
            "source_fragment": source_fragment or "",
            "status": "staged",
            "notes": notes or self.env._("Created through the A1 Legacy ERP MCP JSON-2 staging method."),
        })
        record_values = []
        for index, payload in enumerate(records, start=1):
            if not isinstance(payload, dict):
                raise UserError(self.env._("Each staged record must be a JSON object."))
            source_key = self._extract_source_key(payload, index)
            record_values.append({
                "batch_id": batch.id,
                "source_system": "legacy_erp",
                "source_model": entity,
                "source_record_key": source_key,
                "payload_json": json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str),
                "target_model": self._default_target_model(entity),
                "target_key": str(payload.get("target_key") or payload.get("code") or payload.get("id") or ""),
                "status": "staged",
            })
        if record_values:
            self.env["a1.legacy.staging.record"].create(record_values)
        return self._json2_batch_payload(batch)

    @api.model
    def json2_preview_batch(self, batch_id):
        batch = self.browse(int(batch_id)).exists()
        if not batch:
            raise UserError(self.env._("Staging batch not found."))
        batch.action_preview()
        return self._json2_batch_payload(batch)

    @api.model
    def json2_apply_batch(self, batch_id, approved=False):
        """Guarded placeholder for future non-accounting apply operations.

        v0.4 deliberately does not mutate business objects. It can mark the staging
        batch as applied only when approved=True and the caller has explicit access.
        Real entity-specific apply handlers must be added later with UAT coverage.
        """
        batch = self.browse(int(batch_id)).exists()
        if not batch:
            raise UserError(self.env._("Staging batch not found."))
        if not approved:
            return {
                **self._json2_batch_payload(batch),
                "status": "requires_approval",
                "message": self.env._(
                    "Pass approved=true after local operator approval. No business records were changed."
                ),
            }
        batch.status = "applied"
        batch.record_ids.write({"status": "applied"})
        return self._json2_batch_payload(batch)

    @api.model
    def json2_reject_batch(self, batch_id, reason=None):
        batch = self.browse(int(batch_id)).exists()
        if not batch:
            raise UserError(self.env._("Staging batch not found."))
        rejection_note = self.env._("Rejected through JSON-2. %(reason)s", reason=reason or "")
        batch.notes = (batch.notes or "") + "\n" + rejection_note
        batch.action_reject()
        return self._json2_batch_payload(batch)

    @staticmethod
    def _extract_source_key(payload, index):
        for key in ("id", "record_id", "key", "code", "number", "document_no"):
            value = payload.get(key)
            if value not in (None, ""):
                return str(value)
        digest = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]
        return "auto-%s-%s" % (index, digest)

    @staticmethod
    def _default_target_model(entity):
        return {
            "partner": "res.partner",
            "customer": "res.partner",
            "supplier": "res.partner",
            "product": "product.template",
            "stock": "stock.quant",
            "sale_order": "sale.order",
            "shipment": "stock.picking",
        }.get(entity, "")

    @staticmethod
    def _json2_batch_payload(batch):
        return {
            "batch_id": batch.id,
            "name": batch.name,
            "status": batch.status,
            "source_fragment": batch.source_fragment,
            "record_count": batch.record_count,
            "records": [
                {
                    "id": rec.id,
                    "source_model": rec.source_model,
                    "source_record_key": rec.source_record_key,
                    "target_model": rec.target_model,
                    "target_key": rec.target_key,
                    "status": rec.status,
                    "payload_hash": rec.payload_hash,
                }
                for rec in batch.record_ids
            ],
        }


class A1LegacyStagingRecord(models.Model):
    _name = "a1.legacy.staging.record"
    _description = "A1 Legacy ERP Staging Record"
    _order = "create_date desc"

    batch_id = fields.Many2one("a1.legacy.staging.batch", ondelete="cascade")
    source_system = fields.Char(required=True, default="legacy_erp")
    source_model = fields.Char(required=True)
    source_record_key = fields.Char(required=True, index=True)
    payload_json = fields.Text(required=True)
    payload_hash = fields.Char(index=True, readonly=True)
    target_model = fields.Char()
    target_key = fields.Char()
    status = fields.Selection([
        ("staged", "Staged"),
        ("previewed", "Previewed"),
        ("applied", "Applied"),
        ("rejected", "Rejected"),
    ], default="staged", required=True, index=True)
    notes = fields.Text()

    _source_key_model_unique = models.Constraint(
        "UNIQUE (source_system, source_model, source_record_key, payload_hash)",
        "This exact legacy payload is already staged.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            vals["payload_hash"] = self._hash_payload(vals.get("payload_json") or "")
        return super().create(vals_list)

    def write(self, vals):
        if any(rec.status == "applied" for rec in self) and set(vals) - {"notes", "status"}:
            raise UserError(self.env._(
                "Applied staging records are immutable except controlled status and notes changes."
            ))
        if "payload_json" in vals:
            vals["payload_hash"] = self._hash_payload(vals.get("payload_json") or "")
        return super().write(vals)

    @staticmethod
    def _hash_payload(payload_json):
        try:
            normalized = json.dumps(json.loads(payload_json), ensure_ascii=False, sort_keys=True)
        except Exception:
            normalized = payload_json
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()
