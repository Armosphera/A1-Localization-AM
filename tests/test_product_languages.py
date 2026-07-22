import ast
import hashlib
import json
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from scripts.exact_translation_graph import PoEntry
from scripts.product_language_baseline import (
    DEFAULT_OUTPUT,
    ProductLanguageError,
    _russian_translation_issues,
    build_evidence,
    canonical_json,
    validate_evidence,
    write_evidence,
)

ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / "addons_a1" / "a1_l10n_am"


def test_product_language_baseline_is_versioned_and_migrated():
    manifest = ast.literal_eval((ADDON / "__manifest__.py").read_text(encoding="utf-8"))
    source = (ADDON / "models" / "res_lang.py").read_text(encoding="utf-8")
    migration = ADDON / "migrations" / manifest["version"] / "post-migrate.py"

    assert manifest["version"] == "19.0.1.2.0"
    assert '("en_US", "ru_RU")' in source
    assert 'product_language.write({"active": True})' in source
    assert migration.is_file()
    assert "_a1_ensure_armenian_language" in migration.read_text(encoding="utf-8")


def _write(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(value, (dict, list)):
        path.write_bytes(canonical_json(value))
    else:
        path.write_text(str(value), encoding="utf-8")


def _po(module: str, source: str, translation: str = "") -> str:
    return (
        'msgid ""\n'
        'msgstr ""\n'
        '"Project-Id-Version: Odoo Server 19.0\\n"\n'
        '"Language: ru\\n"\n'
        '"Content-Type: text/plain; charset=UTF-8\\n"\n\n'
        f"#. module: {module}\n"
        f"msgid {json.dumps(source, ensure_ascii=False)}\n"
        f"msgstr {json.dumps(translation, ensure_ascii=False)}\n"
    )


def _fixture(tmp_path: Path) -> tuple[Path, Path]:
    root = tmp_path / "repo"
    contract = json.loads((ROOT / "data/governance/product_language_baseline_v1.json").read_text())
    _write(root / "data/governance/product_language_baseline_v1.json", contract)
    graph = "1" * 64
    installed = "2" * 64
    modules = {
        "a1_mod": {"origin": "a1"},
        "oca_mod": {"origin": "oca"},
        "odoo_mod": {"origin": "odoo"},
    }
    _write(
        root / "i18n/exact_pot/inventory.json",
        {
            "graph_sha256": graph,
            "installed_modules_sha256": installed,
            "modules": modules,
        },
    )
    for module, source in (("a1_mod", "A1 label"), ("oca_mod", "OCA label"), ("odoo_mod", "Odoo label")):
        _write(root / f"i18n/exact_pot/{module}.pot", _po(module, source))
    _write(root / "addons_a1/a1_mod/i18n/ru.po", _po("a1_mod", "A1 label", "Метка A1"))
    _write(root / "addons_oca/oca_mod/i18n/ru.po", _po("oca_mod", "OCA label", "Метка OCA"))
    _write(
        root / "i18n/coverage.json",
        {
            "graph_sha256": graph,
            "installed_modules_sha256": installed,
            "production_ready": True,
            "review_pending": 0,
            "totals": {"terms": 3, "translated": 3},
        },
    )
    _write(
        root / "data/review/translation_h2_completion.json",
        {
            "graph_sha256": graph,
            "production_translation_approved": True,
            "status": "PASS_H2_COMPLETE",
        },
    )
    _write(root / "addons_a1/a1_l10n_am/models/res_lang.py", "fixture\n")
    _write(root / "addons_a1/a1_l10n_am/tests/test_armenian_language.py", "fixture\n")
    archive = root / "vendor/source/odoo.tar.xz"
    source_catalog = tmp_path / "odoo_mod.ru.po"
    _write(source_catalog, _po("odoo_mod", "Odoo label", "Метка Odoo"))
    archive.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "w:xz") as handle:
        handle.add(source_catalog, arcname="src/addons/odoo_mod/i18n/ru.po")
    archive_sha256 = hashlib.sha256(archive.read_bytes()).hexdigest()
    _write(
        root / "vendor/source/odoo-community-19-source.lock.json",
        {"corresponding_source": {"path": "vendor/source/odoo.tar.xz", "sha256": archive_sha256}},
    )
    authorization = root / "private/release_evidence/translation-authorization.json"
    _write(
        authorization,
        {
            "authorization": "APPROVE_AI_PROCESSED_TRANSLATION_DECISIONS",
            "authorized_by": "Fixture owner",
            "evidence_type": "owner_chat_authorization",
            "statement": "Fixture approval does not waive engineering gates.",
            "waives_engineering_gates": False,
        },
    )
    authorization.chmod(0o600)
    return root, authorization


def _authorization_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_product_language_evidence_binds_exact_graph_and_owner_authorization(tmp_path):
    root, authorization = _fixture(tmp_path)
    payload = build_evidence(root, owner_authorization_sha256=_authorization_sha256(authorization))
    write_evidence(root / DEFAULT_OUTPUT, payload)

    assert validate_evidence(root) == payload
    assert payload["status"] == "PASS_PRODUCT_LANGUAGE_BASELINE"
    assert payload["languages"]["russian"]["valid"] == 3
    assert payload["languages"]["russian"]["fallback_terms"] == 0
    assert payload["approval"]["waives_engineering_gates"] is False


def test_product_language_evidence_fails_closed_on_malformed_or_missing_a1_russian(tmp_path):
    root, authorization = _fixture(tmp_path)
    catalog = root / "addons_a1/a1_mod/i18n/ru.po"
    catalog.write_text('msgid "broken\n', encoding="utf-8")

    payload = build_evidence(root, owner_authorization_sha256=_authorization_sha256(authorization))
    write_evidence(root / DEFAULT_OUTPUT, payload)

    assert payload["status"] == "HOLD_PRODUCT_LANGUAGE_BASELINE"
    assert payload["assertions"]["a1_owned_russian_complete"] is False
    assert payload["assertions"]["russian_catalogs_parse"] is False
    with pytest.raises(ProductLanguageError, match="product_language_baseline_not_ready"):
        validate_evidence(root)


def test_product_language_authorization_must_be_private_and_cannot_waive_gates(tmp_path):
    root, authorization = _fixture(tmp_path)
    authorization.chmod(0o644)
    mode = authorization.stat().st_mode & 0o777

    assert mode == 0o644
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/product_language_baseline.py"),
            "build",
            "--root",
            str(root),
            "--owner-authorization",
            str(authorization),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert "owner_authorization_permissions_not_private" in result.stderr


def test_product_language_authorization_rejects_a_symlink(tmp_path):
    root, authorization = _fixture(tmp_path)
    link = authorization.with_name("translation-authorization-link.json")
    link.symlink_to(authorization)

    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/product_language_baseline.py"),
            "build",
            "--root",
            str(root),
            "--owner-authorization",
            str(link),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert "owner_authorization_file_invalid" in result.stderr


def test_russian_baseline_rejects_multiword_english_ui_text():
    source = PoEntry(msgid="Approve budget request")
    candidate = PoEntry(msgid=source.msgid, msgstr="Approve budget request")

    assert "Russian translation lacks Russian script" in _russian_translation_issues(source, candidate)


def test_tracked_product_language_evidence_is_current():
    payload = validate_evidence(ROOT)

    assert payload["status"] == "PASS_PRODUCT_LANGUAGE_BASELINE"
    assert [item["code"] for item in payload["required_language_order"]] == ["hy_AM", "en_US", "ru_RU"]
    assert payload["languages"]["russian"]["origins"]["a1"]["coverage_percent"] == 100.0
