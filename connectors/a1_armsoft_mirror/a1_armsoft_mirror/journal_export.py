"""Fail-closed export of a reconciled Armsoft mirror journal for A1 staging."""

from __future__ import annotations

import csv
import io
import os
import re
import shutil
import stat
import tempfile
from collections import Counter
from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from .canonical import canonical_json, digest, sha256_text, text
from .errors import ContractError, ReconciliationError, SourceError
from .repository import MirrorRepository

SAFE_CODE = re.compile(r"[A-Z0-9][A-Z0-9_.-]{0,31}\Z")
CSV_COLUMNS = (
    "source_row_no",
    "source_entry_id",
    "source_fbase",
    "source_ftrans",
    "source_fdbcr_sides",
    "source_content_sha256",
    "source_lineage_sha256",
    "journal_code",
    "document_no",
    "document_type",
    "document_date",
    "account_debit",
    "account_credit",
    "debit_amount",
    "credit_amount",
    "currency",
    "fx_rate",
    "source_debit_currency",
    "source_credit_currency",
    "source_debit_currency_amount",
    "source_credit_currency_amount",
    "partner_code",
    "partner_name",
    "partner_tin",
    "cost_center",
    "department",
    "project",
    "memo",
    "reversal_of_source_entry_id",
)
MAPPING_COLUMNS = (
    "source_account_code",
    "source_account_name",
    "off_balance",
    "debit_usage_count",
    "credit_usage_count",
    "total_usage_count",
)


def _decimal(value: Any, *, field: str, positive: bool = False) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise SourceError(f"{field} must be a decimal")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise SourceError(f"{field} must be a decimal") from exc
    if not result.is_finite() or (positive and result <= 0):
        raise SourceError(f"{field} is outside the export contract")
    return result


def _single_dimension(payload: Mapping[str, Any], left: str, right: str, *, field: str) -> str:
    values = {
        text(payload.get(name), field=f"journal.{name}", maximum=12)
        for name in (left, right)
    } - {""}
    if len(values) > 1:
        raise ReconciliationError(f"Armsoft journal has ambiguous {field} dimensions")
    return next(iter(values), "")


def _spreadsheet_safe(value: Any, *, field: str, maximum: int) -> tuple[str, bool]:
    result = text(value, field=field, maximum=maximum)
    if result.startswith(("=", "+", "-", "@")):
        return f"'{result}", True
    return result, False


def _csv_bytes(columns: Sequence[str], rows: Sequence[Mapping[str, Any]]) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=columns, delimiter=",", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def build_canonical_journal(
    snapshot: Mapping[str, Any],
    *,
    profile_id: str,
    company_currency: str,
    journal_code: str = "ARMSOFT-MIRROR",
) -> dict[str, Any]:
    """Build deterministic journal, mapping, and private receipt payloads."""

    currency = company_currency.strip().upper()
    code = journal_code.strip().upper()
    if not re.fullmatch(r"[A-Z]{3}", currency):
        raise ContractError("Company currency must be an ISO 4217 alpha-3 code")
    if not SAFE_CODE.fullmatch(code):
        raise ContractError("Journal code is outside the bounded export contract")
    entities = snapshot.get("entities")
    run = snapshot.get("run")
    reconciliations = snapshot.get("reconciliations")
    if not isinstance(entities, list) or not isinstance(run, Mapping) or not isinstance(reconciliations, list):
        raise ContractError("Armsoft published snapshot is malformed")
    if run.get("profile_id") != profile_id or run.get("state") != "published":
        raise ContractError("Armsoft published snapshot does not match the requested profile")
    if not reconciliations or any(not bool(item.get("passed")) for item in reconciliations):
        raise ReconciliationError("Armsoft published snapshot reconciliation is not fully passing")

    partners = {
        item["entity_key"]: item["payload"]
        for item in entities
        if item.get("entity_type") == "partner"
    }
    documents = {
        item["entity_key"]: item["payload"]
        for item in entities
        if item.get("entity_type") == "document"
    }
    accounts = {
        item["payload"]["source_account"]: item["payload"]
        for item in entities
        if item.get("entity_type") == "source_account"
    }
    journals = sorted(
        (item for item in entities if item.get("entity_type") == "journal"),
        key=lambda item: (
            str(item["payload"].get("date", "")),
            str(item["payload"].get("source_base", "")),
            int(item["payload"].get("source_trans", -1)),
        ),
    )
    eligible = [item for item in journals if item["payload"].get("financial_reporting_eligible") is True]
    if not eligible:
        raise ReconciliationError("Armsoft publication has no reporting-eligible journal rows")

    debit_usage: Counter[str] = Counter()
    credit_usage: Counter[str] = Counter()
    csv_rows: list[dict[str, Any]] = []
    escaped_cells = 0
    debit_total = Decimal("0")
    credit_total = Decimal("0")
    seen_identities: set[tuple[str, int]] = set()
    for row_number, entity in enumerate(eligible, start=1):
        payload = entity["payload"]
        source_base = text(payload.get("source_base"), field="journal.source_base", required=True, maximum=36)
        source_trans = payload.get("source_trans")
        if isinstance(source_trans, bool) or not isinstance(source_trans, int) or source_trans < 0:
            raise SourceError("journal.source_trans must be a non-negative integer")
        identity = (source_base, source_trans)
        if identity in seen_identities or payload.get("source_sides") != [0, 1]:
            raise ReconciliationError("Armsoft journal exact fBASE/fTRANS/fDBCR identity is ambiguous")
        seen_identities.add(identity)
        amount = _decimal(payload.get("amount"), field="journal.amount", positive=True)
        debit_account = text(
            payload.get("debit_account"), field="journal.debit_account", required=True, maximum=12
        )
        credit_account = text(
            payload.get("credit_account"), field="journal.credit_account", required=True, maximum=12
        )
        if debit_account not in accounts or credit_account not in accounts:
            raise ReconciliationError("Armsoft journal references an account missing from the published account graph")
        document = documents.get(payload.get("document_key"))
        if document is None or document.get("source_isn") != source_base:
            raise ReconciliationError("Armsoft journal document linkage is not exact")
        partner_key = payload.get("partner_key")
        partner: Mapping[str, Any] = {}
        if partner_key is not None:
            partner = partners.get(partner_key, {})
            if not partner:
                raise ReconciliationError("Armsoft journal partner linkage is not exact")
        positive_partner_ids = {
            value
            for value in (payload.get("debit_partner_id"), payload.get("credit_partner_id"))
            if isinstance(value, int) and value >= 0
        }
        partner_source_id = partner.get("source_partner_id") if partner else None
        if (
            len(positive_partner_ids) > 1
            or (positive_partner_ids and partner_key is None)
            or (partner_key is not None and positive_partner_ids != {partner_source_id})
        ):
            raise ReconciliationError("Armsoft journal has no unambiguous single-partner projection")
        cost_center = _single_dimension(
            payload, "debit_analytic1", "credit_analytic1", field="cost-center"
        )
        department = _single_dimension(
            payload, "debit_analytic2", "credit_analytic2", field="department"
        )
        partner_code, escaped = _spreadsheet_safe(
            partner.get("code", ""), field="partner.code", maximum=20
        )
        escaped_cells += int(escaped)
        partner_name, escaped = _spreadsheet_safe(
            partner.get("full_name") or partner.get("name", ""), field="partner.name", maximum=255
        )
        escaped_cells += int(escaped)
        partner_tin, escaped = _spreadsheet_safe(
            partner.get("tax_code", ""), field="partner.tax_code", maximum=20
        )
        escaped_cells += int(escaped)
        document_number, escaped = _spreadsheet_safe(
            document.get("document_number", ""), field="document.number", maximum=128
        )
        escaped_cells += int(escaped)
        memo = f"Armsoft {source_base} / transaction {source_trans}"
        lineage = entity.get("lineage")
        if not isinstance(lineage, list) or len(lineage) != 2:
            raise ReconciliationError("Armsoft journal does not retain both raw fDBCR lineage records")
        debit_usage[debit_account] += 1
        credit_usage[credit_account] += 1
        debit_total += amount
        credit_total += amount
        csv_rows.append(
            {
                "source_row_no": row_number,
                "source_entry_id": entity["entity_key"],
                "source_fbase": source_base,
                "source_ftrans": source_trans,
                "source_fdbcr_sides": "0,1",
                "source_content_sha256": entity["content_sha256"],
                "source_lineage_sha256": digest(lineage),
                "journal_code": code,
                "document_no": document_number,
                "document_type": document.get("document_type", ""),
                "document_date": payload.get("date", ""),
                "account_debit": debit_account,
                "account_credit": credit_account,
                "debit_amount": format(amount, "f"),
                "credit_amount": format(amount, "f"),
                "currency": currency,
                "fx_rate": "1",
                "source_debit_currency": payload.get("debit_currency", ""),
                "source_credit_currency": payload.get("credit_currency", ""),
                "source_debit_currency_amount": payload.get("debit_currency_amount", ""),
                "source_credit_currency_amount": payload.get("credit_currency_amount", ""),
                "partner_code": partner_code,
                "partner_name": partner_name,
                "partner_tin": partner_tin,
                "cost_center": cost_center,
                "department": department,
                "project": "",
                "memo": memo,
                "reversal_of_source_entry_id": "",
            }
        )
    if debit_total != credit_total:
        raise ReconciliationError("Canonical journal debit and credit totals do not reconcile")

    mapping_rows = []
    for account in sorted(set(debit_usage) | set(credit_usage)):
        source = accounts[account]
        caption, escaped = _spreadsheet_safe(
            source.get("caption", ""), field="source_account.caption", maximum=255
        )
        escaped_cells += int(escaped)
        debit_count = debit_usage[account]
        credit_count = credit_usage[account]
        mapping_rows.append(
            {
                "source_account_code": account,
                "source_account_name": caption,
                "off_balance": "1" if source.get("off_balance") is True else "0",
                "debit_usage_count": debit_count,
                "credit_usage_count": credit_count,
                "total_usage_count": debit_count + credit_count,
            }
        )
    journal_bytes = _csv_bytes(CSV_COLUMNS, csv_rows)
    mapping_bytes = _csv_bytes(MAPPING_COLUMNS, mapping_rows)
    receipt = {
        "schema_version": 1,
        "status": "PASS_CANONICAL_JOURNAL_EXPORT",
        "profile_id": profile_id,
        "publication_run_id": run.get("run_id"),
        "publication_snapshot_sha256": run.get("snapshot_sha256"),
        "published_at": run.get("published_at"),
        "source_product": run.get("source_product"),
        "source_version": run.get("source_version"),
        "source_database_identity_sha256": run.get("source_database_identity_sha256"),
        "journal_sha256": sha256_text(journal_bytes.decode("utf-8")),
        "account_mapping_sha256": sha256_text(mapping_bytes.decode("utf-8")),
        "journal_row_count": len(csv_rows),
        "excluded_non_reporting_journal_count": len(journals) - len(eligible),
        "source_account_count": len(mapping_rows),
        "debit_total": format(debit_total, "f"),
        "credit_total": format(credit_total, "f"),
        "company_currency": currency,
        "csv_delimiter": ",",
        "reconciliation_gate_count": len(reconciliations),
        "exact_source_identity_fields": ["fBASE", "fTRANS", "fDBCR"],
        "amount_only_link_used": False,
        "spreadsheet_formula_escaped_cell_count": escaped_cells,
        "native_odoo_accounting_records_created": False,
        "private_output": True,
    }
    return {
        "journal": journal_bytes,
        "mappings": mapping_bytes,
        "receipt": (canonical_json(receipt) + "\n").encode("utf-8"),
        "summary": receipt,
    }


def _owner_only_parent(path: Path) -> Path:
    parent = path.parent
    if (
        not path.is_absolute()
        or path != path.resolve(strict=False)
        or path.is_symlink()
        or parent.is_symlink()
    ):
        raise ContractError("Canonical journal output path must be absolute and may not use symbolic links")
    info = os.lstat(parent)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise ContractError("Canonical journal output parent must be an owner-only directory")
    if path.exists():
        raise ContractError("Canonical journal output directory already exists")
    return parent


def _write_private(path: Path, payload: bytes) -> None:
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags, 0o600)
    try:
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def export_canonical_journal(
    *,
    database: Path,
    profile_id: str,
    output_dir: Path,
    company_currency: str,
    journal_code: str = "ARMSOFT-MIRROR",
) -> dict[str, Any]:
    """Atomically publish a private canonical journal from a passing mirror."""

    output = Path(output_dir).expanduser()
    parent = _owner_only_parent(output)
    repository = MirrorRepository(Path(database), create=False)
    snapshot = repository.published_snapshot(profile_id)
    built = build_canonical_journal(
        snapshot,
        profile_id=profile_id,
        company_currency=company_currency,
        journal_code=journal_code,
    )
    temporary = Path(tempfile.mkdtemp(prefix=f".{output.name}-", dir=parent))
    os.chmod(temporary, 0o700)
    try:
        _write_private(temporary / "canonical_journal.csv", built["journal"])
        _write_private(temporary / "account_mapping_candidates.csv", built["mappings"])
        _write_private(temporary / "receipt.json", built["receipt"])
        os.rename(temporary, output)
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    directory = os.open(parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
    return dict(built["summary"])


__all__ = ["CSV_COLUMNS", "MAPPING_COLUMNS", "build_canonical_journal", "export_canonical_journal"]
