# Part of l10n_am_einvoice. See LICENSE for copyright/license details.
#
# UBL 2.1 XML utilities — operator-side helpers for signed e-invoices.
#
# The UBL generator produces unsigned XML. The operator's
# commercial e-invoice service provider (or in-house PKI
# infrastructure) wraps the UBL in a digital signature
# (typically `<ds:Signature xmlns:ds="...">` per XML-DSig 1.1 / XAdES).
# This module provides helpers to:
#
#   * Strip the digital signature from a signed UBL document so the
#     remaining XML can be re-parsed and validated against the
#     generator's output (round-trip test).
#   * Validate that a UBL document (signed or unsigned) carries the
#     expected Armenian namespace declarations.
#
# The helpers are deliberately vendor-agnostic. They don't perform
# signature verification (that requires a trust chain and live
# PKI); they only manipulate XML structure.
#
# This module is the consumer-side complement to l10n_am_einvoice
# (which is the producer-side).

import re
import logging

_logger = logging.getLogger(__name__)


# Whitelist of acceptable namespace declarations on a UBL 2.1 invoice.
# The list intentionally matches l10n_am_einvoice.models.ubl_generator.
_EXPECTED_NAMESPACES = frozenset({
    "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2",
    "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
})


_DS_SIGNATURE_RE = re.compile(
    # XML-Signature 1.1: <ds:Signature>...</ds:Signature>
    # (with optional namespace prefix variations: Signature, x:Signature,
    # ds:Signature, etc.)
    r"<\s*[\w:.-]*Signature(?:\s+[^>]*)?\s*>.*?<\s*/\s*[\w:.-]*Signature\s*>",
    re.DOTALL,
)


def strip_signature(ubl_xml):
    """Return the unsigned UBL body by removing the `<ds:Signature>`
    element from a signed UBL invoice.

    The function is intentionally conservative: it only removes a
    well-formed signature element and leaves any other XML structure
    intact. If no signature element is present, the input is
    returned unchanged.
    """
    if not ubl_xml:
        return ubl_xml
    out = _DS_SIGNATURE_RE.sub("", ubl_xml, count=1)
    if out == ubl_xml:
        _logger.debug("strip_signature: no <ds:Signature> element found")
    else:
        _logger.debug("strip_signature: removed <ds:Signature> wrapper")
    return out


def has_expected_namespaces(ubl_xml):
    """Return True iff the document declares all 3 expected namespaces.

    Performs a string-level check (no XML parse) so that we can
    validate documents that may not be parseable due to a
    malformed signature wrapper.
    """
    if not ubl_xml:
        return False
    return all(ns in ubl_xml for ns in _EXPECTED_NAMESPACES)
