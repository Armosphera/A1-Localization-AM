import re

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class ArmeniaIdentityValidationRule(models.Model):
    _name = "l10n_am.identity.validation.rule"
    _description = "Armenia Identity and Phone Validation Candidate"
    _order = "sequence, key"

    sequence = fields.Integer(default=100, required=True)
    active = fields.Boolean(default=True)
    key = fields.Char(required=True, index=True)
    name = fields.Char(required=True)
    validator_kind = fields.Selection(
        [
            ("taxpayer_id", "Taxpayer identifier"),
            ("phone_e164", "Phone E.164"),
            ("phone_fixed_region", "Fixed phone region"),
            ("phone_mobile", "Mobile phone"),
            ("other", "Other"),
        ],
        required=True,
        default="other",
    )
    target_module_text = fields.Char(required=True, default="l10n_am")
    regex_pattern = fields.Char(required=True)
    normalisation_note = fields.Text()
    valid_example = fields.Char(required=True)
    invalid_example = fields.Char(required=True)
    source_domain = fields.Selection(
        [
            ("arlis.am", "arlis.am"),
            ("hartak.am", "hartak.am"),
            ("itu.int", "itu.int"),
            ("owner_supplied", "Owner supplied"),
            ("secondary_reference", "Secondary reference"),
        ],
        required=True,
        default="owner_supplied",
    )
    source_reference = fields.Char(required=True)
    secondary_source_reference = fields.Char()
    source_status = fields.Selection(
        [
            ("official_reference", "Official reference"),
            ("mixed_official_secondary", "Mixed official and secondary"),
            ("secondary_reference", "Secondary reference"),
            ("owner_review_required", "Owner review required"),
        ],
        required=True,
        default="owner_review_required",
    )
    review_status = fields.Selection(
        [
            ("candidate_needs_owner_review", "Candidate needs owner review"),
            ("approved_for_enforcement", "Approved for enforcement"),
            ("rejected", "Rejected"),
        ],
        required=True,
        default="candidate_needs_owner_review",
    )
    implementation_state = fields.Selection(
        [
            ("metadata_only", "Metadata only"),
            ("ready_to_enforce", "Ready to enforce"),
            ("enforced", "Enforced"),
        ],
        required=True,
        default="metadata_only",
    )
    metadata_only = fields.Boolean(default=True, readonly=True)
    review_only = fields.Boolean(default=True, readonly=True)
    enforcement_blocked = fields.Boolean(default=True, readonly=True)
    enforce_on_partner = fields.Boolean(default=False, readonly=True)
    enforce_on_import = fields.Boolean(default=False, readonly=True)
    stores_identifier_values = fields.Boolean(default=False, readonly=True)
    stores_phone_values = fields.Boolean(default=False, readonly=True)
    stores_private_data = fields.Boolean(default=False, readonly=True)
    production_ready = fields.Boolean(default=False, readonly=True)
    valid_example_matches = fields.Boolean(compute="_compute_sample_validation", readonly=True)
    invalid_example_rejected = fields.Boolean(compute="_compute_sample_validation", readonly=True)
    sample_validation_status = fields.Char(compute="_compute_sample_validation", readonly=True)
    safety_message = fields.Text(
        default=lambda self: _(
            "Candidate metadata only. Do not enforce on partners, imports, e-invoices, "
            "external finance files, or source-of-record datasets until owner and legal review approves the policy."
        )
    )

    _key_unique = models.Constraint(
        "UNIQUE(key)",
        "Only one Armenia identity validation rule is allowed per key.",
    )

    @api.depends("regex_pattern", "valid_example", "invalid_example")
    def _compute_sample_validation(self):
        for rule in self:
            valid_matches = rule._matches_candidate(rule.valid_example)
            invalid_rejected = not rule._matches_candidate(rule.invalid_example)
            rule.valid_example_matches = valid_matches
            rule.invalid_example_rejected = invalid_rejected
            if valid_matches and invalid_rejected:
                rule.sample_validation_status = "sample_pass"
            else:
                rule.sample_validation_status = "sample_failed"

    @api.constrains(
        "regex_pattern",
        "valid_example",
        "invalid_example",
        "metadata_only",
        "review_only",
        "enforcement_blocked",
        "enforce_on_partner",
        "enforce_on_import",
        "stores_identifier_values",
        "stores_phone_values",
        "stores_private_data",
        "production_ready",
        "implementation_state",
    )
    def _check_candidate_rule_safety(self):
        for rule in self:
            try:
                re.compile(rule.regex_pattern or "")
            except re.error as error:
                raise ValidationError(_("Invalid regular expression on %(key)s: %(error)s", key=rule.key, error=error))
            if not rule._matches_candidate(rule.valid_example):
                raise ValidationError(_("Valid example does not match candidate rule %(key)s.", key=rule.key))
            if rule._matches_candidate(rule.invalid_example):
                raise ValidationError(_("Invalid example unexpectedly matches candidate rule %(key)s.", key=rule.key))
            if not rule.metadata_only or not rule.review_only or not rule.enforcement_blocked:
                raise ValidationError(_("Armenia identity validation candidates must stay metadata-only and review-only."))
            if rule.implementation_state != "metadata_only":
                raise ValidationError(_("Armenia identity validation candidates cannot be enforced before owner approval."))
            if (
                rule.enforce_on_partner
                or rule.enforce_on_import
                or rule.stores_identifier_values
                or rule.stores_phone_values
                or rule.stores_private_data
                or rule.production_ready
            ):
                raise ValidationError(_("Armenia identity validation candidate contains unsafe enforcement or storage flags."))

    def _normalise_candidate(self, value):
        self.ensure_one()
        return re.sub(r"[\s\-\(\)]", "", (value or "").strip())

    def _matches_candidate(self, value):
        self.ensure_one()
        if not self.regex_pattern or not value:
            return False
        return bool(re.fullmatch(self.regex_pattern, self._normalise_candidate(value)))
