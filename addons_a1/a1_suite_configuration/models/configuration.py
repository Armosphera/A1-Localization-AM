from __future__ import annotations

import hashlib
import json
import re

from lxml import etree

from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


MANAGER_GROUP = "a1_suite_configuration.group_a1_configuration_manager"
OWNER_GROUP = "a1_suite_configuration.group_a1_configuration_owner"
CODE_RE = re.compile(r"^[a-z][a-z0-9_]{0,23}$")
SAFE_FIELD_TYPES = {
    "boolean",
    "char",
    "date",
    "datetime",
    "float",
    "integer",
    "selection",
    "text",
}
TARGET_MODEL_SPECS = {
    "res.partner": ("Contacts", "base.view_partner_form"),
    "product.template": ("Products", "product.product_template_form_view"),
    "sale.order": ("Sales Orders", "sale.view_order_form"),
    "purchase.order": ("Purchase Orders", "purchase.purchase_order_form"),
    "stock.picking": ("Warehouse Transfers", "stock.view_picking_form"),
    "mrp.production": ("Manufacturing Orders", "mrp.mrp_production_form_view"),
    "project.task": ("Project Tasks", "project.view_task_form2"),
    "maintenance.request": ("Maintenance Requests", "maintenance.hr_equipment_request_view_form"),
    "helpdesk.ticket": ("Helpdesk Tickets", "helpdesk_mgmt.ticket_view_form"),
    "fsm.order": ("Field Service Orders", "fieldservice.fsm_order_form"),
}
VIEW_GROUP_LABELS = {
    "en_US": "Configured Fields",
    "hy_AM": "Կարգավորվող դաշտեր",
    "ru_RU": "Настраиваемые поля",
}


def _target_model_selection(recordset):
    labels = (
        recordset.env._("Contacts"),
        recordset.env._("Products"),
        recordset.env._("Sales Orders"),
        recordset.env._("Purchase Orders"),
        recordset.env._("Warehouse Transfers"),
        recordset.env._("Manufacturing Orders"),
        recordset.env._("Project Tasks"),
        recordset.env._("Maintenance Requests"),
        recordset.env._("Helpdesk Tickets"),
        recordset.env._("Field Service Orders"),
    )
    return list(zip(TARGET_MODEL_SPECS, labels, strict=True))


def _canonical_hash(payload):
    return hashlib.sha256(
        json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()


def _require_group(recordset, xmlid, message):
    if not recordset.env.user.has_group(xmlid):
        raise AccessError(recordset.env._(message))


def _available_translation_languages(recordset):
    return {
        language.code
        for language in recordset.env["res.lang"].sudo().with_context(active_test=False).search(
            [("code", "in", ["hy_AM", "ru_RU"])]
        )
    }


class A1ConfigurationProfile(models.Model):
    _name = "a1.configuration.profile"
    _description = "A1 Governed Configuration Profile"
    _order = "target_model, code, id"

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True, index=True)
    target_model = fields.Selection(
        selection=_target_model_selection,
        required=True,
        index=True,
    )
    active = fields.Boolean(default=True, readonly=True)
    revision_ids = fields.One2many("a1.configuration.revision", "profile_id", readonly=True)
    active_revision_id = fields.Many2one(
        "a1.configuration.revision",
        readonly=True,
        copy=False,
        ondelete="restrict",
    )
    generated_view_id = fields.Many2one(
        "ir.ui.view",
        readonly=True,
        copy=False,
        ondelete="set null",
    )
    audit_event_ids = fields.One2many(
        "a1.configuration.audit.event",
        "profile_id",
        readonly=True,
    )

    _code_unique = models.Constraint(
        "UNIQUE (code)",
        "The configuration profile code must be unique.",
    )

    @api.constrains("code", "target_model")
    def _check_contract(self):
        for profile in self:
            if not CODE_RE.fullmatch(profile.code or ""):
                raise ValidationError(
                    self.env._(
                        "Profile codes must start with a lowercase letter and contain at most 24 lowercase letters, digits, or underscores."
                    )
                )
            profile._target_spec()

    def _target_spec(self):
        self.ensure_one()
        spec = TARGET_MODEL_SPECS.get(self.target_model)
        if not spec:
            raise ValidationError(self.env._("This target model is not approved for governed configuration."))
        if self.target_model not in self.env:
            raise ValidationError(
                self.env._("The selected target model is not installed in this A1 Suite profile.")
            )
        parent_view = self.env.ref(spec[1], raise_if_not_found=False)
        parent_view = parent_view.sudo() if parent_view else parent_view
        if not parent_view or parent_view.model != self.target_model or parent_view.type != "form":
            raise ValidationError(
                self.env._("The approved target form view is missing or does not match the selected model.")
            )
        return spec, parent_view

    @api.model_create_multi
    def create(self, vals_list):
        _require_group(self, MANAGER_GROUP, "Configuration manager access is required.")
        protected = {
            "active",
            "active_revision_id",
            "generated_view_id",
            "revision_ids",
            "audit_event_ids",
        }
        if any(protected.intersection(values) for values in vals_list):
            raise AccessError(self.env._("Governed profile state cannot be supplied during creation."))
        records = super().create(vals_list)
        records._check_contract()
        for profile in records:
            profile._audit("profile_created", after_hash=_canonical_hash(profile._identity_payload()))
        return records

    def write(self, vals):
        if self.env.su and self.env.context.get("a1_configuration_apply"):
            return super().write(vals)
        _require_group(self, MANAGER_GROUP, "Configuration manager access is required.")
        for profile in self:
            if profile.revision_ids and {"name", "code", "target_model"}.intersection(vals):
                raise AccessError(
                    self.env._("The profile identity is immutable after the first revision.")
                )
            if "active" in vals or "active_revision_id" in vals or "generated_view_id" in vals:
                raise AccessError(self.env._("Only governed configuration actions may change activation state."))
        return super().write(vals)

    def unlink(self):
        _require_group(self, OWNER_GROUP, "Configuration owner approval is required.")
        if any(profile.revision_ids or profile.generated_view_id for profile in self):
            raise AccessError(self.env._("Profiles with revision or generated-view evidence cannot be deleted."))
        return super().unlink()

    def _identity_payload(self):
        self.ensure_one()
        return {
            "code": self.code,
            "name": self.name,
            "target_model": self.target_model,
        }

    def _audit(self, event_type, *, revision=None, before_hash="", after_hash=""):
        self.ensure_one()
        return self.env["a1.configuration.audit.event"].sudo().with_context(
            a1_configuration_audit=True
        ).create(
            {
                "profile_id": self.id,
                "revision_id": revision.id if revision else False,
                "event_type": event_type,
                "actor_id": self.env.user.id,
                "before_hash": before_hash or "",
                "after_hash": after_hash or "",
            }
        )

    def action_create_revision(self):
        self.ensure_one()
        _require_group(self, MANAGER_GROUP, "Configuration manager access is required.")
        self._target_spec()
        open_revision = self.revision_ids.filtered(lambda revision: revision.state in {"draft", "rejected"})
        if open_revision:
            revision = open_revision.sorted("revision_no")[-1]
        else:
            previous = self.active_revision_id
            next_number = max(self.revision_ids.mapped("revision_no"), default=0) + 1
            field_commands = []
            if previous:
                for definition in previous.field_ids.sorted("sequence"):
                    field_commands.append(
                        Command.create(
                            {
                                "sequence": definition.sequence,
                                "code": definition.code,
                                "label_en": definition.label_en,
                                "label_hy": definition.label_hy,
                                "label_ru": definition.label_ru,
                                "help_en": definition.help_en,
                                "help_hy": definition.help_hy,
                                "help_ru": definition.help_ru,
                                "field_type": definition.field_type,
                                "active": definition.active,
                                "manual_field_id": definition.manual_field_id.id,
                                "applied_field_name": definition.applied_field_name,
                                "option_ids": [
                                    Command.create(
                                        {
                                            "sequence": option.sequence,
                                            "code": option.code,
                                            "label_en": option.label_en,
                                            "label_hy": option.label_hy,
                                            "label_ru": option.label_ru,
                                        }
                                    )
                                    for option in definition.option_ids.sorted("sequence")
                                ],
                            }
                        )
                    )
            revision = self.env["a1.configuration.revision"].sudo().with_context(
                a1_configuration_revision_from_profile=True
            ).create(
                {
                    "profile_id": self.id,
                    "revision_no": next_number,
                    "supersedes_id": previous.id if previous else False,
                    "field_ids": field_commands,
                }
            )
            self._audit("revision_created", revision=revision)
        return {
            "type": "ir.actions.act_window",
            "res_model": "a1.configuration.revision",
            "res_id": revision.id,
            "view_mode": "form",
            "target": "current",
        }

    def action_retire(self):
        for profile in self:
            _require_group(profile, OWNER_GROUP, "Configuration owner approval is required.")
            before = profile.active_revision_id.content_hash or ""
            if profile.generated_view_id:
                profile.generated_view_id.sudo().write({"active": False})
            profile.sudo().with_context(a1_configuration_apply=True).write({"active": False})
            profile._audit("profile_retired", revision=profile.active_revision_id, before_hash=before)
        return True

    def action_reactivate(self):
        for profile in self:
            _require_group(profile, OWNER_GROUP, "Configuration owner approval is required.")
            if not profile.active_revision_id or profile.active_revision_id.state != "approved":
                raise UserError(self.env._("An approved revision is required before reactivation."))
            if profile.generated_view_id:
                profile.generated_view_id.sudo().write({"active": True})
            profile.sudo().with_context(a1_configuration_apply=True).write({"active": True})
            profile._audit(
                "profile_reactivated",
                revision=profile.active_revision_id,
                after_hash=profile.active_revision_id.content_hash,
            )
        return True


class A1ConfigurationRevision(models.Model):
    _name = "a1.configuration.revision"
    _description = "A1 Governed Configuration Revision"
    _order = "profile_id, revision_no desc, id desc"

    profile_id = fields.Many2one(
        "a1.configuration.profile",
        required=True,
        ondelete="restrict",
        index=True,
    )
    revision_no = fields.Integer(required=True, readonly=True)
    supersedes_id = fields.Many2one(
        "a1.configuration.revision",
        readonly=True,
        ondelete="restrict",
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("submitted", "Submitted"),
            ("rejected", "Rejected"),
            ("approved", "Approved"),
            ("superseded", "Superseded"),
        ],
        default="draft",
        required=True,
        readonly=True,
        index=True,
    )
    field_ids = fields.One2many(
        "a1.configuration.field",
        "revision_id",
        copy=True,
    )
    notes = fields.Text()
    content_hash = fields.Char(readonly=True, copy=False, index=True)
    submitted_by = fields.Many2one("res.users", readonly=True)
    submitted_at = fields.Datetime(readonly=True)
    approved_by = fields.Many2one("res.users", readonly=True)
    approved_at = fields.Datetime(readonly=True)
    rejected_by = fields.Many2one("res.users", readonly=True)
    rejected_at = fields.Datetime(readonly=True)

    _profile_revision_unique = models.Constraint(
        "UNIQUE (profile_id, revision_no)",
        "Revision numbers must be unique within a configuration profile.",
    )
    _revision_positive = models.Constraint(
        "CHECK (revision_no > 0)",
        "Revision numbers must be positive.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        _require_group(self, MANAGER_GROUP, "Configuration manager access is required.")
        if not (
            self.env.su
            and self.env.context.get("a1_configuration_revision_from_profile")
        ):
            raise AccessError(self.env._("Create revisions from the governed profile action."))
        return super().create(vals_list)

    def write(self, vals):
        if self.env.su and self.env.context.get("a1_configuration_apply"):
            return super().write(vals)
        _require_group(self, MANAGER_GROUP, "Configuration manager access is required.")
        immutable = {
            "profile_id",
            "revision_no",
            "supersedes_id",
            "state",
            "content_hash",
            "submitted_by",
            "submitted_at",
            "approved_by",
            "approved_at",
            "rejected_by",
            "rejected_at",
        }
        if immutable.intersection(vals):
            raise AccessError(self.env._("Revision state and evidence may change only through governed actions."))
        if any(revision.state != "draft" for revision in self):
            raise AccessError(self.env._("Only draft configuration revisions may be edited."))
        return super().write(vals)

    def unlink(self):
        _require_group(self, OWNER_GROUP, "Configuration owner approval is required.")
        if any(revision.state != "draft" for revision in self):
            raise AccessError(self.env._("Submitted configuration revisions cannot be deleted."))
        return super().unlink()

    def _payload(self):
        self.ensure_one()
        return {
            "notes": self.notes or "",
            "profile": self.profile_id._identity_payload(),
            "revision_no": self.revision_no,
            "supersedes_hash": self.supersedes_id.content_hash or "",
            "fields": [definition._payload() for definition in self.field_ids.sorted("sequence")],
        }

    def _validate_definition(self):
        self.ensure_one()
        self.profile_id._target_spec()
        active_fields = self.field_ids.filtered("active")
        if not active_fields:
            raise ValidationError(self.env._("A configuration revision requires at least one active field."))
        for definition in self.field_ids:
            definition._validate_contract()
            if definition.applied_field_name and definition.applied_field_name != definition._technical_name():
                raise ValidationError(
                    self.env._("The applied field identity no longer matches its definition.")
                )
            if definition.applied_field_name and not definition.manual_field_id:
                raise ValidationError(self.env._("The applied custom field metadata is missing."))
            if definition.manual_field_id:
                manual_field = definition.manual_field_id.sudo()
                if manual_field.model != self.profile_id.target_model:
                    raise ValidationError(self.env._("A managed field cannot move to another target model."))
                if manual_field.name != definition._technical_name():
                    raise ValidationError(self.env._("The managed field identity no longer matches its profile."))
                if manual_field.ttype != definition.field_type:
                    raise ValidationError(self.env._("Changing an applied custom field type is forbidden."))
        return True

    def action_submit(self):
        for revision in self:
            _require_group(revision, MANAGER_GROUP, "Configuration manager access is required.")
            if revision.state != "draft":
                raise UserError(self.env._("Only draft configuration revisions may be submitted."))
            revision._validate_definition()
            content_hash = _canonical_hash(revision._payload())
            revision.sudo().with_context(a1_configuration_apply=True).write(
                {
                    "state": "submitted",
                    "content_hash": content_hash,
                    "submitted_by": self.env.user.id,
                    "submitted_at": fields.Datetime.now(),
                    "rejected_by": False,
                    "rejected_at": False,
                }
            )
            revision.profile_id._audit(
                "revision_submitted",
                revision=revision,
                after_hash=content_hash,
            )
        return True

    def action_reject(self):
        for revision in self:
            _require_group(revision, OWNER_GROUP, "Configuration owner approval is required.")
            if revision.state != "submitted":
                raise UserError(self.env._("Only submitted configuration revisions may be rejected."))
            revision.sudo().with_context(a1_configuration_apply=True).write(
                {
                    "state": "rejected",
                    "rejected_by": self.env.user.id,
                    "rejected_at": fields.Datetime.now(),
                }
            )
            revision.profile_id._audit(
                "revision_rejected",
                revision=revision,
                before_hash=revision.content_hash,
            )
        return True

    def action_reopen(self):
        for revision in self:
            _require_group(revision, MANAGER_GROUP, "Configuration manager access is required.")
            if revision.state != "rejected":
                raise UserError(self.env._("Only rejected configuration revisions may be reopened."))
            before_hash = revision.content_hash
            revision.sudo().with_context(a1_configuration_apply=True).write(
                {
                    "state": "draft",
                    "content_hash": False,
                    "submitted_by": False,
                    "submitted_at": False,
                }
            )
            revision.profile_id._audit(
                "revision_reopened",
                revision=revision,
                before_hash=before_hash,
            )
        return True

    def action_approve(self):
        for revision in self:
            _require_group(revision, OWNER_GROUP, "Configuration owner approval is required.")
            if revision.state != "submitted":
                raise UserError(self.env._("Only submitted configuration revisions may be approved."))
            if revision.supersedes_id != revision.profile_id.active_revision_id:
                raise ValidationError(
                    self.env._(
                        "The revision predecessor is no longer active; create a new revision from the current profile."
                    )
                )
            revision._validate_definition()
            current_hash = _canonical_hash(revision._payload())
            if current_hash != revision.content_hash:
                raise ValidationError(self.env._("The submitted configuration content hash no longer matches."))
            revision._apply_schema()
            previous = revision.profile_id.active_revision_id
            if previous and previous != revision:
                previous.sudo().with_context(a1_configuration_apply=True).write({"state": "superseded"})
            revision.sudo().with_context(a1_configuration_apply=True).write(
                {
                    "state": "approved",
                    "approved_by": self.env.user.id,
                    "approved_at": fields.Datetime.now(),
                }
            )
            revision.profile_id.sudo().with_context(a1_configuration_apply=True).write(
                {
                    "active_revision_id": revision.id,
                    "active": True,
                }
            )
            revision.profile_id._audit(
                "revision_approved",
                revision=revision,
                before_hash=previous.content_hash if previous else "",
                after_hash=current_hash,
            )
        return True

    def _apply_schema(self):
        self.ensure_one()
        profile = self.profile_id
        (_label, _view_xmlid), parent_view = profile._target_spec()
        active_fields = self.field_ids.filtered("active").sorted("sequence")
        for definition in active_fields:
            definition._apply_manual_field()

        arch = self._view_arch(active_fields, VIEW_GROUP_LABELS["en_US"])
        view_values = {
            "name": f"a1.configuration.{profile.code}.{profile.target_model}.form",
            "model": profile.target_model,
            "type": "form",
            "mode": "extension",
            "inherit_id": parent_view.id,
            "priority": 95,
            "arch_db": arch,
            "active": True,
        }
        if profile.generated_view_id:
            view = profile.generated_view_id.sudo()
            if view.model != profile.target_model or view.inherit_id != parent_view:
                raise ValidationError(self.env._("The generated configuration view identity has drifted."))
            view.with_context(lang="en_US").write(view_values)
        else:
            view = self.env["ir.ui.view"].sudo().with_context(lang="en_US").create(view_values)
            profile.sudo().with_context(a1_configuration_apply=True).write({"generated_view_id": view.id})
        translations = {
            language: {VIEW_GROUP_LABELS["en_US"]: VIEW_GROUP_LABELS[language]}
            for language in sorted(_available_translation_languages(self))
        }
        view._update_field_translations("arch_db", translations)

    def _view_arch(self, active_fields, group_label):
        self.ensure_one()
        root = etree.Element("data")
        target = etree.SubElement(root, "xpath", expr="//sheet", position="inside")
        group = etree.SubElement(
            target,
            "group",
            name=f"a1_configuration_{self.profile_id.code}",
            string=group_label,
        )
        for definition in active_fields:
            etree.SubElement(group, "field", name=definition._technical_name())
        return etree.tostring(root, encoding="unicode")


class A1ConfigurationField(models.Model):
    _name = "a1.configuration.field"
    _description = "A1 Governed Configuration Field"
    _order = "sequence, code, id"

    revision_id = fields.Many2one(
        "a1.configuration.revision",
        required=True,
        ondelete="cascade",
        index=True,
    )
    sequence = fields.Integer(default=10)
    code = fields.Char(required=True)
    label_en = fields.Char(required=True, string="English label")
    label_hy = fields.Char(required=True, string="Armenian label")
    label_ru = fields.Char(required=True, string="Russian label")
    help_en = fields.Text(string="English help")
    help_hy = fields.Text(string="Armenian help")
    help_ru = fields.Text(string="Russian help")
    field_type = fields.Selection(
        [
            ("char", "Short Text"),
            ("text", "Long Text"),
            ("integer", "Integer"),
            ("float", "Decimal Number"),
            ("boolean", "Yes/No"),
            ("date", "Date"),
            ("datetime", "Date and Time"),
            ("selection", "Choice"),
        ],
        required=True,
        default="char",
    )
    active = fields.Boolean(default=True)
    option_ids = fields.One2many(
        "a1.configuration.option",
        "field_id",
        copy=True,
    )
    manual_field_id = fields.Many2one(
        "ir.model.fields",
        readonly=True,
        copy=True,
        ondelete="set null",
    )
    applied_field_name = fields.Char(readonly=True, copy=True)

    _revision_code_unique = models.Constraint(
        "UNIQUE (revision_id, code)",
        "Custom field codes must be unique within a revision.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        _require_group(self, MANAGER_GROUP, "Configuration manager access is required.")
        if any(
            {"manual_field_id", "applied_field_name"}.intersection(values)
            for values in vals_list
        ) and not (
            self.env.su
            and self.env.context.get("a1_configuration_revision_from_profile")
        ):
            raise AccessError(self.env._("Managed field identity is assigned only by governed activation."))
        records = super().create(vals_list)
        records._ensure_draft()
        return records

    def write(self, vals):
        if self.env.su and self.env.context.get("a1_configuration_apply"):
            return super().write(vals)
        _require_group(self, MANAGER_GROUP, "Configuration manager access is required.")
        self._ensure_draft()
        if {"manual_field_id", "applied_field_name"}.intersection(vals):
            raise AccessError(self.env._("Managed field identity may change only during owner-approved activation."))
        return super().write(vals)

    def unlink(self):
        _require_group(self, MANAGER_GROUP, "Configuration manager access is required.")
        self._ensure_draft()
        return super().unlink()

    def _ensure_draft(self):
        if any(definition.revision_id.state != "draft" for definition in self):
            raise AccessError(self.env._("Only draft configuration fields may be changed."))

    def _technical_name(self):
        self.ensure_one()
        return f"x_a1_{self.revision_id.profile_id.code}_{self.code}"

    def _validate_contract(self):
        self.ensure_one()
        if not CODE_RE.fullmatch(self.code or ""):
            raise ValidationError(
                self.env._(
                    "Field codes must start with a lowercase letter and contain at most 24 lowercase letters, digits, or underscores."
                )
            )
        if self.field_type not in SAFE_FIELD_TYPES:
            raise ValidationError(self.env._("This custom field type is not allowed."))
        if len(self._technical_name()) > 63:
            raise ValidationError(self.env._("The generated custom field name exceeds the database limit."))
        if self.field_type == "selection":
            if not self.option_ids:
                raise ValidationError(self.env._("Choice fields require at least one option."))
            for option in self.option_ids:
                option._validate_contract()
        elif self.option_ids:
            raise ValidationError(self.env._("Only choice fields may define options."))
        return True

    def _payload(self):
        self.ensure_one()
        return {
            "active": self.active,
            "code": self.code,
            "field_type": self.field_type,
            "help_en": self.help_en or "",
            "help_hy": self.help_hy or "",
            "help_ru": self.help_ru or "",
            "label_en": self.label_en,
            "label_hy": self.label_hy,
            "label_ru": self.label_ru,
            "options": [option._payload() for option in self.option_ids.sorted("sequence")],
            "sequence": self.sequence,
        }

    def _apply_manual_field(self):
        self.ensure_one()
        self._validate_contract()
        profile = self.revision_id.profile_id
        model_id = self.env["ir.model"]._get_id(profile.target_model)
        if not model_id:
            raise ValidationError(self.env._("The approved target model is not installed."))
        technical_name = self._technical_name()
        manual_fields = self.env["ir.model.fields"].sudo()
        manual_field = manual_fields.search(
            [("model", "=", profile.target_model), ("name", "=", technical_name)],
            limit=1,
        )
        if manual_field:
            claimed = self.search_count(
                [
                    ("revision_id.profile_id", "=", profile.id),
                    ("manual_field_id", "=", manual_field.id),
                ]
            )
            if not claimed and self.manual_field_id != manual_field:
                raise ValidationError(self.env._("The generated custom field name is already owned elsewhere."))
            if manual_field.state != "manual" or manual_field.ttype != self.field_type:
                raise ValidationError(self.env._("Changing or taking over an existing custom field is forbidden."))
            if not manual_field.company_dependent:
                raise ValidationError(self.env._("A1 governed custom fields must remain company-dependent."))
            manual_field.write(
                {
                    "field_description": self.label_en,
                    "help": self.help_en or False,
                    "copied": True,
                    "readonly": False,
                    "required": False,
                }
            )
        else:
            values = {
                "name": technical_name,
                "field_description": self.label_en,
                "help": self.help_en or False,
                "model_id": model_id,
                "ttype": self.field_type,
                "state": "manual",
                "store": True,
                "copied": True,
                "readonly": False,
                "required": False,
                "company_dependent": True,
            }
            if self.field_type == "selection":
                values["selection_ids"] = [
                    Command.create(
                        {
                            "value": option.code,
                            "name": option.label_en,
                            "sequence": option.sequence,
                        }
                    )
                    for option in self.option_ids.sorted("sequence")
                ]
            manual_field = manual_fields.create(values)

        if self.field_type == "selection":
            self._sync_selection_options(manual_field)
        self._write_translations(manual_field)
        self.sudo().with_context(a1_configuration_apply=True).write(
            {
                "manual_field_id": manual_field.id,
                "applied_field_name": technical_name,
            }
        )
        return manual_field

    def _sync_selection_options(self, manual_field):
        existing = {option.value: option for option in manual_field.selection_ids}
        requested = {option.code: option for option in self.option_ids}
        removed = set(existing) - set(requested)
        if removed:
            raise ValidationError(
                self.env._("Approved choice codes cannot be removed; retire the field from the generated view instead.")
            )
        selection_model = self.env["ir.model.fields.selection"].sudo()
        for code, definition in requested.items():
            option = existing.get(code)
            values = {"name": definition.label_en, "sequence": definition.sequence}
            if option:
                option.write(values)
            else:
                option = selection_model.create(
                    {
                        "field_id": manual_field.id,
                        "value": code,
                        **values,
                    }
                )
            definition._write_translations(option)

    def _write_translations(self, manual_field):
        languages = _available_translation_languages(self)
        if "hy_AM" in languages:
            manual_field.with_context(lang="hy_AM").write(
                {"field_description": self.label_hy, "help": self.help_hy or False}
            )
        if "ru_RU" in languages:
            manual_field.with_context(lang="ru_RU").write(
                {"field_description": self.label_ru, "help": self.help_ru or False}
            )


class A1ConfigurationOption(models.Model):
    _name = "a1.configuration.option"
    _description = "A1 Governed Configuration Choice"
    _order = "sequence, code, id"

    field_id = fields.Many2one(
        "a1.configuration.field",
        required=True,
        ondelete="cascade",
        index=True,
    )
    sequence = fields.Integer(default=10)
    code = fields.Char(required=True)
    label_en = fields.Char(required=True, string="English label")
    label_hy = fields.Char(required=True, string="Armenian label")
    label_ru = fields.Char(required=True, string="Russian label")

    _field_code_unique = models.Constraint(
        "UNIQUE (field_id, code)",
        "Choice codes must be unique within a custom field.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        _require_group(self, MANAGER_GROUP, "Configuration manager access is required.")
        records = super().create(vals_list)
        records._ensure_draft()
        return records

    def write(self, vals):
        _require_group(self, MANAGER_GROUP, "Configuration manager access is required.")
        self._ensure_draft()
        return super().write(vals)

    def unlink(self):
        _require_group(self, MANAGER_GROUP, "Configuration manager access is required.")
        self._ensure_draft()
        return super().unlink()

    def _ensure_draft(self):
        if any(option.field_id.revision_id.state != "draft" for option in self):
            raise AccessError(self.env._("Only draft configuration choices may be changed."))

    def _validate_contract(self):
        self.ensure_one()
        if not CODE_RE.fullmatch(self.code or ""):
            raise ValidationError(
                self.env._(
                    "Choice codes must start with a lowercase letter and contain at most 24 lowercase letters, digits, or underscores."
                )
            )
        return True

    def _payload(self):
        self.ensure_one()
        return {
            "code": self.code,
            "label_en": self.label_en,
            "label_hy": self.label_hy,
            "label_ru": self.label_ru,
            "sequence": self.sequence,
        }

    def _write_translations(self, selection_option):
        languages = _available_translation_languages(self)
        if "hy_AM" in languages:
            selection_option.with_context(lang="hy_AM").write({"name": self.label_hy})
        if "ru_RU" in languages:
            selection_option.with_context(lang="ru_RU").write({"name": self.label_ru})


class A1ConfigurationAuditEvent(models.Model):
    _name = "a1.configuration.audit.event"
    _description = "A1 Governed Configuration Audit Event"
    _order = "event_at desc, id desc"

    profile_id = fields.Many2one(
        "a1.configuration.profile",
        required=True,
        ondelete="restrict",
        index=True,
    )
    revision_id = fields.Many2one(
        "a1.configuration.revision",
        ondelete="set null",
        index=True,
    )
    event_type = fields.Selection(
        [
            ("profile_created", "Profile Created"),
            ("revision_created", "Revision Created"),
            ("revision_submitted", "Revision Submitted"),
            ("revision_rejected", "Revision Rejected"),
            ("revision_reopened", "Revision Reopened"),
            ("revision_approved", "Revision Approved"),
            ("profile_retired", "Profile Retired"),
            ("profile_reactivated", "Profile Reactivated"),
        ],
        required=True,
        index=True,
    )
    actor_id = fields.Many2one("res.users", required=True, ondelete="restrict")
    event_at = fields.Datetime(required=True, default=fields.Datetime.now, index=True)
    before_hash = fields.Char(readonly=True)
    after_hash = fields.Char(readonly=True)
    event_hash = fields.Char(required=True, readonly=True, index=True)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get("a1_configuration_audit"):
            raise AccessError(self.env._("Configuration audit events are system-generated."))
        prepared = []
        for values in vals_list:
            values = dict(values)
            values.setdefault("event_at", fields.Datetime.now())
            values["event_hash"] = _canonical_hash(
                {
                    "actor_id": values.get("actor_id"),
                    "after_hash": values.get("after_hash") or "",
                    "before_hash": values.get("before_hash") or "",
                    "event_at": str(values["event_at"]),
                    "event_type": values.get("event_type"),
                    "profile_id": values.get("profile_id"),
                    "revision_id": values.get("revision_id") or False,
                }
            )
            prepared.append(values)
        return super().create(prepared)

    def write(self, vals):
        raise AccessError(self.env._("Configuration audit events are immutable."))

    def unlink(self):
        raise AccessError(self.env._("Configuration audit events are immutable."))
