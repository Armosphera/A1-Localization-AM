import hashlib
import unicodedata
from functools import lru_cache
from pathlib import Path

from odoo import _, models
from odoo.exceptions import ValidationError


BLOCKLIST_PATH = Path(__file__).resolve().parents[1] / "data" / "password_blocklist_10k.txt"
BLOCKLIST_SHA256 = "4adb3f0afb4a10cf19ebe48d8c69a46f934bbc8d77c694c210564f9583e7f4ba"
BLOCKLIST_LINES = 10_000
MINIMUM_PASSWORD_LENGTH = 15
DEFAULT_MAXIMUM_PASSWORD_LENGTH = 1_024


def _canonical(value):
    return unicodedata.normalize("NFC", value).casefold()


def _compact(value):
    return "".join(character for character in _canonical(value) if character.isalnum())


@lru_cache(maxsize=1)
def _common_passwords():
    try:
        payload = BLOCKLIST_PATH.read_bytes()
    except OSError as exc:
        raise ValidationError(
            _("The local password blocklist is unavailable. Password changes are blocked.")
        ) from exc
    if hashlib.sha256(payload).hexdigest() != BLOCKLIST_SHA256:
        raise ValidationError(
            _("The local password blocklist failed its integrity check. Password changes are blocked.")
        )
    try:
        rows = payload.decode("utf-8").splitlines()
    except UnicodeDecodeError as exc:
        raise ValidationError(
            _("The local password blocklist has an invalid encoding. Password changes are blocked.")
        ) from exc
    if len(rows) != BLOCKLIST_LINES or any(not row for row in rows):
        raise ValidationError(
            _("The local password blocklist has an invalid row count. Password changes are blocked.")
        )
    return frozenset(_canonical(row) for row in rows)


class ResUsers(models.Model):
    _inherit = "res.users"

    def _a1_password_limit(self, key, default, minimum, maximum):
        raw_value = self.env["ir.config_parameter"].sudo().get_param(key, default)
        try:
            value = int(raw_value)
        except (TypeError, ValueError):
            value = default
        return min(max(value, minimum), maximum)

    def _a1_password_policy_limits(self):
        minimum = self._a1_password_limit(
            "a1_security.password_min_length",
            MINIMUM_PASSWORD_LENGTH,
            MINIMUM_PASSWORD_LENGTH,
            128,
        )
        maximum = self._a1_password_limit(
            "a1_security.password_max_length",
            DEFAULT_MAXIMUM_PASSWORD_LENGTH,
            64,
            4_096,
        )
        return minimum, max(minimum, maximum)

    def _a1_context_password_terms(self):
        self.ensure_one()
        return {
            value
            for value in (
                self.login,
                self.name,
                self.email,
                self.company_id.name,
                "A1 Suite",
                "Odoo",
                "Armenia",
                "Հայաստան",
            )
            if isinstance(value, str) and value.strip()
        }

    def _a1_is_context_specific_password(self, password):
        candidate = _canonical(password)
        candidate_compact = _compact(password)
        for term in self._a1_context_password_terms():
            canonical_term = _canonical(term)
            compact_term = _compact(term)
            if candidate == canonical_term or candidate_compact == compact_term:
                return True
            suffix = candidate_compact.removeprefix(compact_term)
            if (
                compact_term
                and candidate_compact.startswith(compact_term)
                and suffix
                and len(suffix) <= 8
                and suffix.isdigit()
            ):
                return True
        return False

    def _a1_validate_password(self, password):
        self.ensure_one()
        if not password:
            return
        minimum, maximum = self._a1_password_policy_limits()
        length = len(unicodedata.normalize("NFC", password))
        if length < minimum:
            raise ValidationError(
                _("Use a password or passphrase containing at least %(minimum)s characters.", minimum=minimum)
            )
        if length > maximum:
            raise ValidationError(
                _("The password cannot contain more than %(maximum)s characters.", maximum=maximum)
            )
        if _canonical(password) in _common_passwords() or self._a1_is_context_specific_password(password):
            raise ValidationError(
                _(
                    "This password is commonly used or based on account information. "
                    "Choose a longer, unrelated passphrase."
                )
            )

    def _set_password(self):
        for user in self:
            user._a1_validate_password(user.password)
        return super()._set_password()
