from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
import uuid
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

MAX_DOCUMENT_BYTES = 16 * 1024 * 1024
MAX_FILE_NAME_LENGTH = 255
MAX_TYPED_NAME_LENGTH = 160
MAX_DECLINE_REASON_LENGTH = 2000
CONTROL_CHARACTER_RE = re.compile(r"[\x00-\x1f\x7f]")
MAIL_WRITE_FIELDS = {
    "activity_ids",
    "activity_state",
    "message_attachment_count",
    "message_follower_ids",
    "message_ids",
    "message_main_attachment_id",
}
ALLOWED_MIMETYPE_SELECTION = (
    ("application/pdf", "PDF document"),
    (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "Excel spreadsheet (XLSX)",
    ),
    (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "Word document (DOCX)",
    ),
    ("image/jpeg", "JPEG image"),
    ("image/png", "PNG image"),
    ("text/csv", "CSV text file"),
    ("text/plain", "Plain text file"),
)
ALLOWED_MIMETYPES = frozenset(value for value, _label in ALLOWED_MIMETYPE_SELECTION)
CONSENT_POLICY = "a1-internal-document-signoff-v1"
_AUDIT_CREATE_SENTINEL = object()
_DOCUMENT_TRANSITION_SENTINEL = object()
_SIGNATURE_TRANSITION_SENTINEL = object()


def _json_hash(payload):
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _clean_text(value, *, env, field_name, maximum):
    cleaned = " ".join((value or "").split())
    if not cleaned:
        raise ValidationError(env._("%(field)s is required.", field=field_name))
    if len(cleaned) > maximum:
        raise ValidationError(
            env._(
                "%(field)s exceeds the maximum length of %(maximum)s characters.",
                field=field_name,
                maximum=maximum,
            )
        )
    if CONTROL_CHARACTER_RE.search(cleaned):
        raise ValidationError(env._("%(field)s contains a control character.", field=field_name))
    return cleaned


def _validate_file_name(value, env):
    cleaned = _clean_text(
        value,
        env=env,
        field_name=env._("File name"),
        maximum=MAX_FILE_NAME_LENGTH,
    )
    if cleaned in {".", ".."} or "/" in cleaned or "\\" in cleaned:
        raise ValidationError(env._("The file name must not contain a path."))
    return cleaned


def _decode_file(value, env):
    try:
        content = base64.b64decode(value or b"", validate=True)
    except (binascii.Error, TypeError, ValueError) as exc:
        raise ValidationError(env._("The document content is not valid base64 data.")) from exc
    if not content:
        raise ValidationError(env._("Document content is required."))
    if len(content) > MAX_DOCUMENT_BYTES:
        raise ValidationError(
            env._("Document content exceeds the 16 MiB controlled-document limit.")
        )
    return content


def _validate_content_signature(content, mimetype, env):
    if mimetype == "application/pdf" and not content.startswith(b"%PDF-"):
        raise ValidationError(env._("The PDF content signature is invalid."))
    if mimetype == "image/png" and not content.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValidationError(env._("The PNG content signature is invalid."))
    if mimetype == "image/jpeg" and not content.startswith(b"\xff\xd8\xff"):
        raise ValidationError(env._("The JPEG content signature is invalid."))
    if mimetype.startswith("application/vnd.openxmlformats") and not content.startswith(b"PK"):
        raise ValidationError(env._("The OpenXML content signature is invalid."))
    if mimetype in {"text/plain", "text/csv"}:
        try:
            content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValidationError(
                env._("Controlled text documents must use UTF-8 encoding.")
            ) from exc


class A1DocumentFolder(models.Model):
    _name = "a1.document.folder"
    _description = "A1 Controlled Document Folder"
    _order = "name, id"

    name = fields.Char(required=True, translate=True)
    parent_id = fields.Many2one(
        "a1.document.folder",
        ondelete="restrict",
        index=True,
    )
    child_ids = fields.One2many("a1.document.folder", "parent_id")
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    active = fields.Boolean(default=True)

    @api.constrains("parent_id", "company_id")
    def _check_parent(self):
        if self._has_cycle():
            raise ValidationError(self.env._("A document folder cannot contain itself."))
        for folder in self:
            if folder.parent_id and folder.parent_id.company_id != folder.company_id:
                raise ValidationError(self.env._("A document folder and its parent must use the same company."))


class A1DocumentCategory(models.Model):
    _name = "a1.document.category"
    _description = "A1 Controlled Document Category"
    _order = "sequence, code, id"

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True, index=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    requires_signoff = fields.Boolean(default=False)
    default_validity_days = fields.Integer(default=30)
    active = fields.Boolean(default=True)

    _code_company_unique = models.Constraint(
        "UNIQUE (company_id, code)",
        "The controlled-document category code must be unique for the company.",
    )
    _validity_nonnegative = models.Constraint(
        "CHECK (default_validity_days >= 0 AND default_validity_days <= 365)",
        "The sign-off validity must be between 0 and 365 days.",
    )


class A1Document(models.Model):
    _name = "a1.document"
    _description = "A1 Controlled Document"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "write_date desc, reference, id"

    name = fields.Char(required=True, tracking=True)
    reference = fields.Char(required=True, readonly=True, copy=False, index=True, default="New")
    description = fields.Text()
    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    folder_id = fields.Many2one("a1.document.folder", required=True, ondelete="restrict", tracking=True)
    category_id = fields.Many2one(
        "a1.document.category",
        required=True,
        ondelete="restrict",
        tracking=True,
    )
    owner_id = fields.Many2one(
        "res.users",
        required=True,
        default=lambda self: self.env.user,
        ondelete="restrict",
        tracking=True,
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("published", "Published"),
            ("archived", "Archived"),
        ],
        required=True,
        default="draft",
        readonly=True,
        tracking=True,
        index=True,
    )
    version_ids = fields.One2many("a1.document.version", "document_id", readonly=True)
    latest_version_id = fields.Many2one(
        "a1.document.version",
        readonly=True,
        copy=False,
        ondelete="restrict",
    )
    published_version_id = fields.Many2one(
        "a1.document.version",
        readonly=True,
        copy=False,
        ondelete="restrict",
        tracking=True,
    )
    published_content_sha256 = fields.Char(
        related="published_version_id.content_sha256",
        readonly=True,
    )
    signature_request_ids = fields.One2many(
        "a1.document.signature.request",
        "document_id",
        readonly=True,
    )
    audit_event_ids = fields.One2many("a1.document.audit.event", "document_id", readonly=True)

    _reference_company_unique = models.Constraint(
        "UNIQUE (company_id, reference)",
        "The controlled-document reference must be unique for the company.",
    )

    def _is_manager(self):
        return self.env.user.has_group("a1_suite_documents_sign.group_a1_document_manager")

    def _require_owner(self):
        if not self.env.user.has_group("a1_suite_documents_sign.group_a1_document_owner"):
            raise AccessError(self.env._("Document owner approval access is required."))

    def _validate_company_links(self):
        for document in self:
            if document.folder_id.company_id != document.company_id:
                raise ValidationError(self.env._("The document and folder must use the same company."))
            if document.category_id.company_id != document.company_id:
                raise ValidationError(self.env._("The document and category must use the same company."))
            if document.company_id not in document.owner_id.company_ids:
                raise ValidationError(self.env._("The document owner must have access to the document company."))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.user.has_group("a1_suite_documents_sign.group_a1_document_user"):
            raise AccessError(self.env._("Controlled document access is required."))
        for vals in vals_list:
            if (
                vals.get("owner_id")
                and vals["owner_id"] != self.env.uid
                and not self.env.user.has_group("a1_suite_documents_sign.group_a1_document_manager")
            ):
                raise AccessError(self.env._("Only a document manager may assign another document owner."))
            if vals.get("reference", "New") == "New":
                vals["reference"] = self.env["ir.sequence"].next_by_code("a1.document") or "New"
            vals.pop("state", None)
            vals.pop("latest_version_id", None)
            vals.pop("published_version_id", None)
        records = super().create(vals_list)
        records._validate_company_links()
        for record in records:
            record._append_audit("created")
        return records

    def write(self, vals):
        if self.env.context.get("a1_document_transition") is _DOCUMENT_TRANSITION_SENTINEL:
            return super().write(vals)
        protected = set(vals) - MAIL_WRITE_FIELDS
        if protected & {"company_id", "reference", "state", "latest_version_id", "published_version_id"}:
            raise AccessError(self.env._("Use the controlled document workflow for protected fields."))
        for document in self:
            if protected and document.state != "draft":
                raise AccessError(self.env._("Published and archived document metadata is immutable."))
            if protected and not document._is_manager() and document.owner_id != self.env.user:
                raise AccessError(self.env._("Only the document owner or a document manager may edit this draft."))
            if "owner_id" in vals and not document._is_manager():
                raise AccessError(self.env._("Only a document manager may reassign a document owner."))
        result = super().write(vals)
        if protected:
            self._validate_company_links()
        return result

    def unlink(self):
        raise AccessError(self.env._("Controlled documents are retained and cannot be deleted."))

    def _append_audit(self, event_type, *, version=None, request=None, decision_hash=""):
        audit_model = self.env["a1.document.audit.event"].sudo()
        for document in self:
            previous = audit_model.search(
                [("document_id", "=", document.id)],
                order="id desc",
                limit=1,
            )
            occurred_at = fields.Datetime.now()
            payload = {
                "actor_user_id": self.env.uid,
                "company_id": document.company_id.id,
                "decision_hash": decision_hash or "",
                "document_reference": document.reference,
                "event_type": event_type,
                "occurred_at": fields.Datetime.to_string(occurred_at),
                "previous_event_hash": previous.event_hash or "",
                "request_uuid": request.request_uuid if request else "",
                "version_evidence_hash": version.evidence_hash if version else "",
            }
            audit_model.with_context(a1_document_audit=_AUDIT_CREATE_SENTINEL).create(
                {
                    "document_id": document.id,
                    "version_id": version.id if version else False,
                    "signature_request_id": request.id if request else False,
                    "company_id": document.company_id.id,
                    "event_type": event_type,
                    "actor_user_id": self.env.uid,
                    "occurred_at": occurred_at,
                    "previous_event_hash": previous.event_hash or "",
                    "decision_hash": decision_hash or "",
                    "event_hash": _json_hash(payload),
                }
            )

    def action_publish(self):
        self._require_owner()
        for document in self:
            if document.state not in {"draft", "published"}:
                raise UserError(self.env._("Only a draft or published document may be published."))
            if not document.latest_version_id:
                raise ValidationError(self.env._("Add a controlled document version before publication."))
            pending = document.signature_request_ids.filtered(lambda request: request.state == "pending")
            pending._cancel_for_transition("superseded")
            document.with_context(a1_document_transition=_DOCUMENT_TRANSITION_SENTINEL).write(
                {
                    "state": "published",
                    "published_version_id": document.latest_version_id.id,
                }
            )
            document._append_audit("published", version=document.latest_version_id)
        return True

    def action_archive(self):
        self._require_owner()
        for document in self:
            if document.state != "published":
                raise UserError(self.env._("Only a published document may be archived."))
            document.signature_request_ids.filtered(
                lambda request: request.state == "pending"
            )._cancel_for_transition("archived")
            document.with_context(a1_document_transition=_DOCUMENT_TRANSITION_SENTINEL).write(
                {"state": "archived"}
            )
            document._append_audit("archived", version=document.published_version_id)
        return True

    def action_restore_draft(self):
        self._require_owner()
        for document in self:
            if document.state != "archived":
                raise UserError(self.env._("Only an archived document may return to draft."))
            document.with_context(a1_document_transition=_DOCUMENT_TRANSITION_SENTINEL).write(
                {"state": "draft"}
            )
            document._append_audit("restored_to_draft", version=document.latest_version_id)
        return True


class A1DocumentVersion(models.Model):
    _name = "a1.document.version"
    _description = "A1 Immutable Controlled Document Version"
    _order = "document_id, version_no desc, id desc"

    document_id = fields.Many2one("a1.document", required=True, ondelete="restrict", index=True)
    company_id = fields.Many2one(related="document_id.company_id", store=True, index=True)
    version_no = fields.Integer(required=True, readonly=True, copy=False)
    file_name = fields.Char(required=True, readonly=True)
    mimetype = fields.Selection(
        ALLOWED_MIMETYPE_SELECTION,
        required=True,
        readonly=True,
    )
    file_data = fields.Binary(required=True, readonly=True, attachment=False)
    size_bytes = fields.Integer(required=True, readonly=True)
    content_sha256 = fields.Char(required=True, readonly=True, copy=False, index=True)
    evidence_uuid = fields.Char(required=True, readonly=True, copy=False, index=True)
    evidence_hash = fields.Char(required=True, readonly=True, copy=False, index=True)
    created_by = fields.Many2one(
        "res.users",
        required=True,
        readonly=True,
        default=lambda self: self.env.user,
        ondelete="restrict",
    )
    created_at = fields.Datetime(required=True, readonly=True, default=fields.Datetime.now)

    _version_unique = models.Constraint(
        "UNIQUE (document_id, version_no)",
        "The controlled-document version number must be unique.",
    )
    _content_unique = models.Constraint(
        "UNIQUE (document_id, content_sha256)",
        "This exact document content is already registered for the document.",
    )
    _evidence_uuid_unique = models.Constraint(
        "UNIQUE (evidence_uuid)",
        "The controlled-document evidence identity must be unique.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        prepared = []
        documents = self.env["a1.document"]
        for incoming in vals_list:
            vals = dict(incoming)
            document = documents.browse(vals.get("document_id")).exists()
            if not document:
                raise ValidationError(self.env._("A controlled document is required."))
            if document.state == "archived":
                raise AccessError(self.env._("Archived documents cannot receive new versions."))
            if not document._is_manager() and document.owner_id != self.env.user:
                raise AccessError(self.env._("Only the document owner or a document manager may add a version."))
            content = _decode_file(vals.get("file_data"), self.env)
            mimetype = vals.get("mimetype") or ""
            if mimetype not in ALLOWED_MIMETYPES:
                raise ValidationError(self.env._("The document MIME type is not approved."))
            _validate_content_signature(content, mimetype, self.env)
            file_name = _validate_file_name(vals.get("file_name"), self.env)
            created_at = fields.Datetime.now()
            version_no = max(document.version_ids.mapped("version_no"), default=0) + 1
            evidence_uuid = str(uuid.uuid4())
            content_sha256 = hashlib.sha256(content).hexdigest()
            if self.sudo().search_count(
                [
                    ("document_id", "=", document.id),
                    ("content_sha256", "=", content_sha256),
                ]
            ):
                raise ValidationError(
                    self.env._("This exact document content is already registered for the document.")
                )
            payload = {
                "company_id": document.company_id.id,
                "content_sha256": content_sha256,
                "created_at": fields.Datetime.to_string(created_at),
                "created_by": self.env.uid,
                "document_reference": document.reference,
                "evidence_uuid": evidence_uuid,
                "file_name": file_name,
                "mimetype": mimetype,
                "size_bytes": len(content),
                "version_no": version_no,
            }
            vals.update(
                {
                    "version_no": version_no,
                    "file_name": file_name,
                    "size_bytes": len(content),
                    "content_sha256": content_sha256,
                    "evidence_uuid": evidence_uuid,
                    "evidence_hash": _json_hash(payload),
                    "created_by": self.env.uid,
                    "created_at": created_at,
                }
            )
            prepared.append(vals)
        records = super().create(prepared)
        for version in records:
            version.document_id.with_context(
                a1_document_transition=_DOCUMENT_TRANSITION_SENTINEL
            ).write(
                {"latest_version_id": version.id, "state": "draft"}
            )
            version.document_id._append_audit("version_added", version=version)
        return records

    def write(self, vals):
        raise AccessError(self.env._("Controlled document versions are immutable."))

    def unlink(self):
        raise AccessError(self.env._("Controlled document versions are retained and cannot be deleted."))


class A1DocumentSignatureRequest(models.Model):
    _name = "a1.document.signature.request"
    _description = "A1 Authenticated Internal Document Sign-Off"
    _order = "requested_at desc, id desc"

    document_id = fields.Many2one("a1.document", required=True, ondelete="restrict", index=True)
    version_id = fields.Many2one("a1.document.version", required=True, ondelete="restrict", index=True)
    company_id = fields.Many2one(related="document_id.company_id", store=True, index=True)
    request_uuid = fields.Char(required=True, readonly=True, copy=False, index=True)
    signer_user_id = fields.Many2one("res.users", required=True, ondelete="restrict", index=True)
    requested_by = fields.Many2one(
        "res.users",
        required=True,
        readonly=True,
        default=lambda self: self.env.user,
        ondelete="restrict",
    )
    requested_at = fields.Datetime(required=True, readonly=True, default=fields.Datetime.now)
    expires_at = fields.Datetime(required=True, readonly=True)
    state = fields.Selection(
        [
            ("pending", "Pending"),
            ("signed", "Signed"),
            ("declined", "Declined"),
            ("expired", "Expired"),
            ("cancelled", "Cancelled"),
        ],
        required=True,
        default="pending",
        readonly=True,
        index=True,
    )
    version_content_sha256 = fields.Char(required=True, readonly=True)
    version_evidence_hash = fields.Char(required=True, readonly=True)
    assurance_level = fields.Selection(
        [("internal_authenticated", "Authenticated internal acknowledgement")],
        required=True,
        default="internal_authenticated",
        readonly=True,
    )
    consent_policy = fields.Char(required=True, readonly=True, default=CONSENT_POLICY)
    signed_at = fields.Datetime(readonly=True)
    signed_by_user_id = fields.Many2one("res.users", readonly=True, ondelete="restrict")
    typed_name = fields.Char(readonly=True)
    decline_reason = fields.Text(readonly=True)
    cancellation_reason = fields.Char(readonly=True)
    decision_hash = fields.Char(readonly=True, copy=False, index=True)
    pending_key = fields.Char(readonly=True, copy=False, index=True)

    _request_uuid_unique = models.Constraint(
        "UNIQUE (request_uuid)",
        "The document sign-off request identity must be unique.",
    )
    _pending_key_unique = models.Constraint(
        "UNIQUE (pending_key)",
        "This user already has a pending sign-off for the version.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.user.has_group("a1_suite_documents_sign.group_a1_document_manager"):
            raise AccessError(self.env._("Document manager access is required to request sign-off."))
        prepared = []
        for incoming in vals_list:
            vals = dict(incoming)
            document = self.env["a1.document"].browse(vals.get("document_id")).exists()
            version = self.env["a1.document.version"].browse(vals.get("version_id")).exists()
            signer = self.env["res.users"].sudo().browse(vals.get("signer_user_id")).exists()
            if not document or not version or version.document_id != document:
                raise ValidationError(self.env._("The sign-off must bind an exact version of the document."))
            if document.state != "published" or document.published_version_id != version:
                raise ValidationError(self.env._("Only the current published document version may be signed."))
            if not signer or not signer.active or document.company_id not in signer.company_ids:
                raise ValidationError(self.env._("The signer must be an active user of the document company."))
            duplicate = self.search_count(
                [
                    ("version_id", "=", version.id),
                    ("signer_user_id", "=", signer.id),
                    ("state", "=", "pending"),
                ]
            )
            if duplicate:
                raise ValidationError(self.env._("This user already has a pending sign-off for the version."))
            requested_at = fields.Datetime.now()
            validity_days = document.category_id.default_validity_days
            expires_at = vals.get("expires_at") or requested_at + timedelta(days=validity_days)
            expires_at = fields.Datetime.to_datetime(expires_at)
            if expires_at <= requested_at or expires_at > requested_at + timedelta(days=365):
                raise ValidationError(self.env._("The sign-off expiry must be within the next 365 days."))
            vals.update(
                {
                    "request_uuid": str(uuid.uuid4()),
                    "requested_by": self.env.uid,
                    "requested_at": requested_at,
                    "expires_at": expires_at,
                    "state": "pending",
                    "version_content_sha256": version.content_sha256,
                    "version_evidence_hash": version.evidence_hash,
                    "assurance_level": "internal_authenticated",
                    "consent_policy": CONSENT_POLICY,
                    "pending_key": f"{version.id}:{signer.id}",
                }
            )
            prepared.append(vals)
        records = super().create(prepared)
        for request in records:
            request.document_id._append_audit("signoff_requested", version=request.version_id, request=request)
        return records

    def write(self, vals):
        if self.env.context.get("a1_signature_transition") is _SIGNATURE_TRANSITION_SENTINEL:
            return super().write(vals)
        raise AccessError(self.env._("Document sign-off requests are controlled and immutable."))

    def unlink(self):
        raise AccessError(self.env._("Document sign-off requests are retained and cannot be deleted."))

    def _validate_pending(self):
        self.ensure_one()
        if self.state != "pending":
            raise UserError(self.env._("Only a pending sign-off request may be decided."))
        if fields.Datetime.now() > self.expires_at:
            self._expire_for_transition()
            raise UserError(self.env._("This document sign-off request has expired."))
        if (
            self.version_id.content_sha256 != self.version_content_sha256
            or self.version_id.evidence_hash != self.version_evidence_hash
        ):
            raise ValidationError(self.env._("The bound document evidence no longer matches the request."))

    def _apply_signature(self, typed_name, consent):
        self.ensure_one()
        if self.env.user != self.signer_user_id:
            raise AccessError(self.env._("Only the assigned signer may complete this sign-off."))
        self._validate_pending()
        if not consent:
            raise ValidationError(self.env._("Explicit acknowledgement consent is required."))
        cleaned_name = _clean_text(
            typed_name,
            env=self.env,
            field_name=self.env._("Typed name"),
            maximum=MAX_TYPED_NAME_LENGTH,
        )
        signed_at = fields.Datetime.now()
        payload = {
            "assurance_level": self.assurance_level,
            "consent_policy": self.consent_policy,
            "request_uuid": self.request_uuid,
            "signed_at": fields.Datetime.to_string(signed_at),
            "signer_user_id": self.env.uid,
            "typed_name": cleaned_name,
            "version_content_sha256": self.version_content_sha256,
            "version_evidence_hash": self.version_evidence_hash,
        }
        decision_hash = _json_hash(payload)
        self.sudo().with_context(a1_signature_transition=_SIGNATURE_TRANSITION_SENTINEL).write(
            {
                "state": "signed",
                "signed_at": signed_at,
                "signed_by_user_id": self.env.uid,
                "typed_name": cleaned_name,
                "decision_hash": decision_hash,
                "pending_key": False,
            }
        )
        self.document_id._append_audit(
            "signed",
            version=self.version_id,
            request=self,
            decision_hash=decision_hash,
        )
        return True

    def _apply_decline(self, reason):
        self.ensure_one()
        if self.env.user != self.signer_user_id:
            raise AccessError(self.env._("Only the assigned signer may decline this sign-off."))
        self._validate_pending()
        cleaned_reason = _clean_text(
            reason,
            env=self.env,
            field_name=self.env._("Decline reason"),
            maximum=MAX_DECLINE_REASON_LENGTH,
        )
        occurred_at = fields.Datetime.now()
        decision_hash = _json_hash(
            {
                "decision": "declined",
                "occurred_at": fields.Datetime.to_string(occurred_at),
                "reason": cleaned_reason,
                "request_uuid": self.request_uuid,
                "signer_user_id": self.env.uid,
                "version_evidence_hash": self.version_evidence_hash,
            }
        )
        self.sudo().with_context(a1_signature_transition=_SIGNATURE_TRANSITION_SENTINEL).write(
            {
                "state": "declined",
                "decline_reason": cleaned_reason,
                "decision_hash": decision_hash,
                "pending_key": False,
            }
        )
        self.document_id._append_audit(
            "declined",
            version=self.version_id,
            request=self,
            decision_hash=decision_hash,
        )
        return True

    def _cancel_for_transition(self, reason):
        for request in self.filtered(lambda item: item.state == "pending"):
            request.sudo().with_context(
                a1_signature_transition=_SIGNATURE_TRANSITION_SENTINEL
            ).write(
                {
                    "state": "cancelled",
                    "cancellation_reason": reason,
                    "pending_key": False,
                }
            )
            request.document_id._append_audit(
                "signoff_cancelled",
                version=request.version_id,
                request=request,
            )
        return True

    def _expire_for_transition(self):
        for request in self.filtered(lambda item: item.state == "pending"):
            request.sudo().with_context(
                a1_signature_transition=_SIGNATURE_TRANSITION_SENTINEL
            ).write({"state": "expired", "pending_key": False})
            request.document_id._append_audit(
                "signoff_expired",
                version=request.version_id,
                request=request,
            )
        return True

    @api.model
    def cron_expire(self):
        expired = self.search(
            [
                ("state", "=", "pending"),
                ("expires_at", "<", fields.Datetime.now()),
            ]
        )
        expired._expire_for_transition()
        return True

    def action_open_sign_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Sign document"),
            "res_model": "a1.document.signature.decision.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_request_id": self.id, "default_decision": "sign"},
        }

    def action_open_decline_wizard(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Decline sign-off"),
            "res_model": "a1.document.signature.decision.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {"default_request_id": self.id, "default_decision": "decline"},
        }


class A1DocumentAuditEvent(models.Model):
    _name = "a1.document.audit.event"
    _description = "A1 Immutable Controlled Document Audit Event"
    _order = "id desc"

    document_id = fields.Many2one("a1.document", required=True, ondelete="restrict", index=True)
    version_id = fields.Many2one("a1.document.version", ondelete="restrict", index=True)
    signature_request_id = fields.Many2one(
        "a1.document.signature.request",
        ondelete="restrict",
        index=True,
    )
    company_id = fields.Many2one("res.company", required=True, readonly=True, index=True)
    event_type = fields.Selection(
        [
            ("created", "Created"),
            ("version_added", "Version added"),
            ("published", "Published"),
            ("archived", "Archived"),
            ("restored_to_draft", "Restored to draft"),
            ("signoff_requested", "Sign-off requested"),
            ("signed", "Signed"),
            ("declined", "Declined"),
            ("signoff_cancelled", "Sign-off cancelled"),
            ("signoff_expired", "Sign-off expired"),
        ],
        required=True,
        readonly=True,
        index=True,
    )
    actor_user_id = fields.Many2one("res.users", required=True, readonly=True, ondelete="restrict")
    occurred_at = fields.Datetime(required=True, readonly=True)
    previous_event_hash = fields.Char(readonly=True)
    decision_hash = fields.Char(readonly=True)
    event_hash = fields.Char(required=True, readonly=True, index=True)

    _event_hash_unique = models.Constraint(
        "UNIQUE (event_hash)",
        "The controlled-document audit event hash must be unique.",
    )
    _chain_link_unique = models.Constraint(
        "UNIQUE (document_id, previous_event_hash)",
        "A controlled-document audit chain cannot branch.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.context.get("a1_document_audit") is not _AUDIT_CREATE_SENTINEL:
            raise AccessError(self.env._("Document audit events are created only by the controlled workflow."))
        return super().create(vals_list)

    def write(self, vals):
        raise AccessError(self.env._("Document audit events are immutable."))

    def unlink(self):
        raise AccessError(self.env._("Document audit events are retained and cannot be deleted."))
