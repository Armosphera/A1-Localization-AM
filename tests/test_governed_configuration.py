import ast
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / "addons_a1" / "a1_suite_configuration"
MODEL = ADDON / "models" / "configuration.py"


def _assignment(tree, name):
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == name:
                    return ast.literal_eval(node.value)
    raise AssertionError(f"missing assignment {name}")


def test_governed_configuration_manifest_and_security_files_exist():
    manifest = ast.literal_eval((ADDON / "__manifest__.py").read_text(encoding="utf-8"))
    assert manifest["version"] == "19.0.1.0.0"
    assert manifest["license"] == "LGPL-3"
    assert manifest["installable"] is True
    assert "a1_l10n_am" in manifest["depends"]
    assert "a1_suite_approvals" in manifest["depends"]
    for relative in manifest["data"]:
        assert (ADDON / relative).is_file()


def test_target_allowlist_excludes_finance_and_identity_models():
    tree = ast.parse(MODEL.read_text(encoding="utf-8"))
    targets = _assignment(tree, "TARGET_MODEL_SPECS")
    assert {"res.partner", "product.template", "sale.order", "purchase.order"} <= set(targets)
    assert all(
        not model.startswith(("account.", "payment.", "res.users", "ir."))
        for model in targets
    )
    selection = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "_target_model_selection"
    )
    selection_labels = {
        node.args[0].value
        for node in ast.walk(selection)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "_"
        and len(node.args) == 1
        and isinstance(node.args[0], ast.Constant)
    }
    assert len(selection_labels) == len(targets)
    assert "zip(TARGET_MODEL_SPECS, labels, strict=True)" in MODEL.read_text(encoding="utf-8")


def test_custom_field_contract_is_scalar_and_has_no_user_code_surface():
    source = MODEL.read_text(encoding="utf-8")
    tree = ast.parse(source)
    safe_types = _assignment(tree, "SAFE_FIELD_TYPES")
    assert safe_types == {
        "boolean",
        "char",
        "date",
        "datetime",
        "float",
        "integer",
        "selection",
        "text",
    }
    forbidden = ["safe_eval", "server.action", "compute =", "compute_code", "arch_input"]
    assert not any(term in source for term in forbidden)
    assert 'expr="//sheet"' in source
    assert "company_dependent" in source
    assert "VIEW_GROUP_LABELS" in source
    assert 'view._update_field_translations("arch_db", translations)' in source
    assert 'revision_id = fields.Many2one(\n        "a1.configuration.revision",\n        ondelete="set null"' in source


def test_generated_field_identity_is_bounded_and_namespaced():
    source = MODEL.read_text(encoding="utf-8")
    assert 'return f"x_a1_{self.revision_id.profile_id.code}_{self.code}"' in source
    assert re.search(r"\{0,23\}", source)
    assert "len(self._technical_name()) > 63" in source
