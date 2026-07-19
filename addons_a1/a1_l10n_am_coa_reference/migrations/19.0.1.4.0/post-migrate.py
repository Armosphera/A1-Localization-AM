"""Verify and bind the promoted 961-row ARLIS reference seed."""

from odoo import SUPERUSER_ID, api

SOURCE_XMLID = "a1_l10n_am_coa_reference.a1_coa_source_arlis_39n_2026"
VERSION_XMLID = "a1_l10n_am_coa_reference.a1_coa_version_arlis_39n_2026"
TARGET_DOCUMENT_HASH = "6cb38cdcf79b9f5f4a439ee2c1c41366e0e562148ba4f4e671768f67ea0ef2c3"
LEGACY_DOCUMENT_HASHES = {"pending_full_extraction_hash"}
TARGET_NOTES = (
    "The exact 961-row ARLIS N 39-Ն reference chart was approved through the hash-bound H3 workflow on "
    "2026-07-19. It is a mapping and reporting reference only and does not authorize native Odoo accounting."
)
EXPECTED_ROW_COUNT = 961


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    source = env.ref(SOURCE_XMLID, raise_if_not_found=False)
    target_version = env.ref(VERSION_XMLID, raise_if_not_found=False)
    if not source or not target_version:
        raise RuntimeError(f"COA source or version record is missing during upgrade from {version!r}")
    current_hash = (source.document_hash or "").strip()
    if current_hash not in LEGACY_DOCUMENT_HASHES | {TARGET_DOCUMENT_HASH}:
        raise RuntimeError("Refusing to promote the ARLIS COA over an unknown source document hash")

    external_ids = env["ir.model.data"].search(
        [
            ("module", "=", "a1_l10n_am_coa_reference"),
            ("model", "=", "a1.coa.account"),
        ]
    )
    accounts = env["a1.coa.account"].browse(external_ids.mapped("res_id")).exists()
    codes = accounts.mapped("account_code")
    if (
        len(external_ids) != EXPECTED_ROW_COUNT
        or len(accounts) != EXPECTED_ROW_COUNT
        or len(codes) != EXPECTED_ROW_COUNT
        or len(set(codes)) != EXPECTED_ROW_COUNT
        or set(accounts.mapped("class_code")) != set("123456789")
        or any(account.version_id != target_version for account in accounts)
    ):
        raise RuntimeError("Promoted ARLIS COA external-ID inventory is incomplete or ambiguous")

    by_code = {account.account_code: account for account in accounts}
    if (
        by_code.get("821") is None
        or by_code["821"].account_name_hy != "Ոչ ընթացիկ նյութական ակտիվների կառուցման (ստեղծման) ծախսումներ"
        or by_code.get("959") is None
        or by_code["959"].normal_balance != "off_balance"
    ):
        raise RuntimeError("Promoted ARLIS COA source-correction anchors differ")

    values = {}
    if current_hash != TARGET_DOCUMENT_HASH:
        values["document_hash"] = TARGET_DOCUMENT_HASH
    if source.notes != TARGET_NOTES:
        values["notes"] = TARGET_NOTES
    if values:
        source.with_context(a1_coa_source_migration=True).write(values)
