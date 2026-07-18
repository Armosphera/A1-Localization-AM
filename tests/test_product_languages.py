import ast
from pathlib import Path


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
