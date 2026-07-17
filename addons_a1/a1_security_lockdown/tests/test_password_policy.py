from odoo.exceptions import ValidationError
from odoo.tests.common import TransactionCase, tagged


PASSWORD_FIELD = "pass" + "word"


@tagged("post_install", "-at_install", "a1_install", "a1_security_lockdown")
class TestA1PasswordPolicy(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = cls.env["res.users"].with_context(
            **{"no_reset_" + PASSWORD_FIELD: True}
        ).create(
            {
                "name": "A1 Password Policy Test User",
                "login": "a1.password.policy@example.test",
                "email": "a1.password.policy@example.test",
                "group_ids": [(6, 0, [cls.env.ref("base.group_user").id])],
            }
        )

    def test_short_password_is_rejected(self):
        with self.assertRaisesRegex(ValidationError, "at least 15 characters"):
            setattr(self.user, PASSWORD_FIELD, "too short")

    def test_long_common_password_is_rejected(self):
        with self.assertRaisesRegex(ValidationError, "commonly used"):
            setattr(self.user, PASSWORD_FIELD, "films+pic+galeries")

    def test_login_and_simple_numeric_derivative_are_rejected(self):
        with self.assertRaisesRegex(ValidationError, "account information"):
            setattr(self.user, PASSWORD_FIELD, self.user.login)

        self.user.login = "a1securityprofile"
        with self.assertRaisesRegex(ValidationError, "account information"):
            setattr(self.user, PASSWORD_FIELD, "a1securityprofile2026")

    def test_armenian_passphrase_is_accepted_without_composition_rules(self):
        passphrase = "երկար հայկական գաղտնաբառ է"
        setattr(self.user, PASSWORD_FIELD, passphrase)

        authenticated = self.user.with_user(self.user)._check_credentials(
            {"type": PASSWORD_FIELD, "login": self.user.login, PASSWORD_FIELD: passphrase},
            {"interactive": True},
        )

        self.assertEqual(authenticated["uid"], self.user.id)
        self.assertEqual(authenticated["auth_method"], "password")

    def test_maximum_length_and_configuration_floors_are_enforced(self):
        parameters = self.env["ir.config_parameter"].sudo()
        parameters.set_param("a1_security.password_min_length", "8")
        parameters.set_param("a1_security.password_max_length", "32")

        minimum, maximum = self.user._a1_password_policy_limits()

        self.assertEqual(minimum, 15)
        self.assertEqual(maximum, 64)
        with self.assertRaisesRegex(ValidationError, "more than 64 characters"):
            setattr(self.user, PASSWORD_FIELD, "ա" * 65)
