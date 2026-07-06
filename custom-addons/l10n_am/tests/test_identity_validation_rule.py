from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "l10n_am")
class TestArmeniaIdentityValidationRule(TransactionCase):
    """Verify Armenia identity/phone candidates stay review-only."""

    def test_identity_validation_rules_are_safe_candidates(self):
        Rule = self.env["l10n_am.identity.validation.rule"]
        rules = Rule.search([("active", "=", True)])

        self.assertGreaterEqual(len(rules), 5)
        self.assertGreaterEqual(len(rules.filtered(lambda row: row.validator_kind == "taxpayer_id")), 1)
        self.assertGreaterEqual(len(rules.filtered(lambda row: row.validator_kind == "phone_e164")), 1)
        self.assertGreaterEqual(len(rules.filtered(lambda row: row.validator_kind == "phone_fixed_region")), 2)
        self.assertGreaterEqual(len(rules.filtered(lambda row: row.validator_kind == "phone_mobile")), 1)
        self.assertTrue(all(row.metadata_only for row in rules))
        self.assertTrue(all(row.review_only for row in rules))
        self.assertTrue(all(row.enforcement_blocked for row in rules))
        self.assertTrue(all(row.implementation_state == "metadata_only" for row in rules))
        self.assertTrue(all(row.review_status == "candidate_needs_owner_review" for row in rules))
        self.assertFalse(any(row.enforce_on_partner for row in rules))
        self.assertFalse(any(row.enforce_on_import for row in rules))
        self.assertFalse(any(row.stores_identifier_values for row in rules))
        self.assertFalse(any(row.stores_phone_values for row in rules))
        self.assertFalse(any(row.stores_private_data for row in rules))
        self.assertFalse(any(row.production_ready for row in rules))
        self.assertTrue(all(row.valid_example_matches for row in rules))
        self.assertTrue(all(row.invalid_example_rejected for row in rules))

    def test_identity_validation_rule_candidate_matching(self):
        rules_by_key = {
            rule.key: rule
            for rule in self.env["l10n_am.identity.validation.rule"].search([])
        }

        self.assertTrue(rules_by_key["am_hvhh_8_digit_candidate"]._matches_candidate("01234567"))
        self.assertFalse(rules_by_key["am_hvhh_8_digit_candidate"]._matches_candidate("0123456A"))
        self.assertTrue(rules_by_key["am_phone_e164_country_code_candidate"]._matches_candidate("+374 (10) 123-456"))
        self.assertTrue(rules_by_key["am_yerevan_fixed_phone_candidate"]._matches_candidate("+374 15 123456"))
        self.assertTrue(rules_by_key["am_region_fixed_phone_candidate"]._matches_candidate("+374 312 12345"))
        self.assertTrue(rules_by_key["am_mobile_phone_candidate"]._matches_candidate("+374 93 123456"))
        self.assertFalse(rules_by_key["am_mobile_phone_candidate"]._matches_candidate("+374 90 123456"))

    def test_identity_validation_rule_rejects_enforcement_flags(self):
        with self.assertRaises(ValidationError):
            self.env["l10n_am.identity.validation.rule"].create({
                "key": "unsafe_partner_enforcement",
                "name": "Unsafe partner enforcement",
                "validator_kind": "taxpayer_id",
                "regex_pattern": "^[0-9]{8}$",
                "valid_example": "01234567",
                "invalid_example": "0123456A",
                "source_domain": "owner_supplied",
                "source_reference": "owner-review-required",
                "enforce_on_partner": True,
            })
