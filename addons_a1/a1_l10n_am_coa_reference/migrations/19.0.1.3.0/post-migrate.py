"""Bind existing installations to the exact captured ARLIS N 39-N source."""

from odoo import SUPERUSER_ID, api

SOURCE_XMLID = "a1_l10n_am_coa_reference.a1_coa_source_arlis_39n_2026"
TARGET_DOCUMENT_HASH = "6cb38cdcf79b9f5f4a439ee2c1c41366e0e562148ba4f4e671768f67ea0ef2c3"
LEGACY_DOCUMENT_HASHES = {"", "pending_full_extraction_hash"}
TARGET_NOTES = (
    "The installed seed remains class-level only. The complete 961-row hash-bound candidate and 11 deterministic "
    "source-review items are retained under data/processed; promotion requires a clean finance review and exact H3 "
    "signature."
)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    source = env.ref(SOURCE_XMLID, raise_if_not_found=False)
    if not source:
        raise RuntimeError(f"COA source record {SOURCE_XMLID} is missing during upgrade from {version!r}")

    current_hash = (source.document_hash or "").strip()
    allowed_hashes = LEGACY_DOCUMENT_HASHES | {TARGET_DOCUMENT_HASH}
    if current_hash not in allowed_hashes:
        raise RuntimeError(
            "Refusing to replace an unknown ARLIS COA source hash during upgrade: "
            f"expected one of {sorted(allowed_hashes)!r}, found {current_hash!r}"
        )

    values = {}
    if current_hash != TARGET_DOCUMENT_HASH:
        values["document_hash"] = TARGET_DOCUMENT_HASH
    if source.notes != TARGET_NOTES:
        values["notes"] = TARGET_NOTES
    if values:
        source.with_context(a1_coa_source_migration=True).write(values)
