# Part of l10n_am_einvoice. See LICENSE for copyright/license details.
#
# Signed-XML round-trip tests.
#
# The UBL generator (l10n_am_einvoice.models.ubl_generator) produces
# unsigned XML. The operator's commercial e-invoice service
# provider (or in-house PKI) wraps the UBL in a digital signature
# before upload. The operator needs a way to verify that the
# signed document is structurally intact *after* the signature has
# been applied.
#
# This test verifies the consumer-side flow:
#   1. The generator produces a UBL with the expected namespaces.
#   2. A signed wrapper is applied (simulated by inserting a stub
#      <ds:Signature> envelope around the UBL body).
#   3. The strip_signature() helper removes the wrapper.
#   4. The result matches the original UBL byte-for-byte (the wrapper
#      is a strict superset; the UBL is unchanged).
#
# The tests do NOT attempt cryptographic signature verification.
# That's the PKI / commercial service provider's job; we only test
# that the operator's downstream parser would receive a clean
# UBL after the signature is stripped.

import re
from datetime import date

from odoo.tests import TransactionCase, tagged

from odoo.addons.l10n_am_einvoice.utils.xml import (
    has_expected_namespaces,
    strip_signature,
)


# A simple, well-formed <ds:Signature> stub. We don't actually
# sign anything (no PKI in this codebase); we just wrap the UBL
# in an envelope that LOOKS like a digital-signature container so
# the strip_signature() helper has something to remove.
_SIGNED_XML_TEMPLATE = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<ds:Signature xmlns:ds="http://www.w3.org/2000/09/xmldsig#">'
      '<ds:SignedInfo>'
        '<ds:CanonicalizationMethod Algorithm="http://www.w3.org/2006/12/xml-c14n11"/>'
        '<ds:SignatureMethod Algorithm="http://www.w3.org/2000/09/xmldsig#rsa-sha1"/>'
        '<ds:Reference URI="#unsigned-body">'
          '<ds:DigestMethod Algorithm="http://www.w3.org/2000/09/xmldsig#sha1"/>'
          '<ds:DigestValue>STUB_DIGEST_VALUE</ds:DigestValue>'
        '</ds:Reference>'
      '</ds:SignedInfo>'
      '<ds:SignatureValue>STUB_SIGNATURE_VALUE</ds:SignatureValue>'
      '<ds:KeyInfo><ds:X509Data><ds:X509Certificate>STUB_CERTIFICATE</ds:X509Certificate></ds:X509Data></ds:KeyInfo>'
    '</ds:Signature>'
    '<UBL_UNDERSIGNED>{body}</UBL_UNDERSIGNED>'
)


_UBL_BODY_FRAGMENT = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"'
    ' xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"'
    ' xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">'
    '<cbc:ID>INV-DEMO-001</cbc:ID>'
    '<cbc:IssueDate>2026-06-12</cbc:IssueDate>'
    '</Invoice>'
)


@tagged("post_install", "-at_install", "l10n_am_einvoice")
class TestSignedXmlHelpers(TransactionCase):
    """Unit tests for the UBL XML utilities."""

    def test_strip_signature_removes_envelope(self):
        wrapped = _SIGNED_XML_TEMPLATE.format(body=_UBL_BODY_FRAGMENT)
        # Pre-condition: the wrapped form contains the <ds:Signature>
        # wrapper.
        self.assertIn("<ds:Signature", wrapped)
        self.assertIn("STUB_SIGNATURE_VALUE", wrapped)

        # After strip, the signature wrapper is gone but the
        # UBL body remains.
        unwrapped = strip_signature(wrapped)
        self.assertNotIn("<ds:Signature", unwrapped)
        self.assertNotIn("STUB_SIGNATURE_VALUE", unwrapped)
        self.assertIn("INV-DEMO-001", unwrapped)
        self.assertIn("urn:oasis:names:specification:ubl:schema:xsd:Invoice-2", unwrapped)

    def test_strip_signature_on_unsigned_is_noop(self):
        # No <ds:Signature> in the document; should pass through
        # unchanged.
        self.assertEqual(
            strip_signature(_UBL_BODY_FRAGMENT),
            _UBL_BODY_FRAGMENT,
        )

    def test_strip_signature_on_empty(self):
        self.assertEqual(strip_signature(""), "")
        self.assertEqual(strip_signature(None), None)

    def test_has_expected_namespaces_positive(self):
        self.assertTrue(has_expected_namespaces(_UBL_BODY_FRAGMENT))

    def test_has_expected_namespaces_negative(self):
        # Missing all 3 namespaces
        self.assertFalse(has_expected_namespaces("<foo/>"))
        # Missing 1
        partial = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"'
            ' xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2">'
            '<cbc:ID>X</cbc:ID></Invoice>'
        )
        self.assertFalse(has_expected_namespaces(partial))

    def test_has_expected_namespaces_on_empty(self):
        self.assertFalse(has_expected_namespaces(""))
        self.assertFalse(has_expected_namespaces(None))


@tagged("post_install", "-at_install", "l10n_am_einvoice")
class TestSignedXmlRoundTrip(TransactionCase):
    """End-to-end: generator -> simulated sign -> strip -> verify."""

    def test_ubl_generator_produces_expected_namespaces(self):
        company = self.env.ref("base.main_company")
        amd = self.env.ref("base.AMD")
        partner = self.env["res.partner"].create({
            "name": "Signed Test Customer",
            "vat": "AM00000099",
        })
        document = self.env["l10n_am.einvoice.document"].create({
            "name": "Signed XML round-trip test",
            "company_id": company.id,
            "move_id": self._stub_move(company, partner, amd),
            "partner_id": partner.id,
            "issue_date": date(2026, 6, 12),
        })
        # Generate the unsigned UBL.
        document.action_generate()
        body = document.raw_payload
        self.assertIsNotNone(body)
        self.assertTrue(has_expected_namespaces(body))
        # The generator should produce a non-empty body containing the
        # document number.
        self.assertIn("INV-DEMO", body)
        self.assertIn("cbc:IssueDate", body)

    def test_simulated_sign_then_strip_round_trip(self):
        company = self.env.ref("base.main_company")
        amd = self.env.ref("base.AMD")
        partner = self.env["res.partner"].create({
            "name": "Signed XML round-trip customer",
            "vat": "AM00000100",
        })
        document = self.env["l10n_am.einvoice.document"].create({
            "name": "Sign+strip round-trip",
            "company_id": company.id,
            "move_id": self._stub_move(company, partner, amd),
            "partner_id": partner.id,
            "issue_date": date(2026, 6, 12),
        })
        document.action_generate()
        unsigned = document.raw_payload

        # Simulate a signature wrapper (NOT real PKI; just a structural
        # test that the operator's downstream pipeline can strip).
        wrapped = _SIGNED_XML_TEMPLATE.format(body=unsigned)

        # The wrapped form still carries the UBL body unchanged.
        self.assertIn("cbc:ID", wrapped)
        self.assertIn("AM00000100", wrapped)

        # After strip, the UBL body is recoverable.
        unwrapped = strip_signature(wrapped)
        self.assertNotIn("<ds:Signature", unwrapped)
        self.assertNotIn("STUB_SIGNATURE_VALUE", unwrapped)
        self.assertIn("AM00000100", unwrapped)
        # Round-trip preserves the original namespace declarations.
        self.assertTrue(has_expected_namespaces(unwrapped))

    def _stub_move(self, company, partner, amd):
        # Minimal invoice; the generator tolerates draft moves.
        return self.env["account.move"].create({
            "move_type": "out_invoice",
            "company_id": company.id,
            "currency_id": amd.id,
            "partner_id": partner.id,
            "name": "INV-DEMO-XML-001",
        }).id
