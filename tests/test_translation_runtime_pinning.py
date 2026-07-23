from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
VARIABLE_DEFAULT = re.compile(r"^\$\{[A-Z0-9_]+:-(.+)\}$")


def _default_image(value: str) -> str:
    match = VARIABLE_DEFAULT.fullmatch(value)
    assert match is not None, f"translation runtime image is not an overridable exact default: {value}"
    return match.group(1)


def test_translation_runtime_defaults_match_release_tuple_images() -> None:
    matrix = json.loads((ROOT / "data/governance/odoo_install_matrix_v0.8.json").read_text(encoding="utf-8"))
    compose = yaml.safe_load(
        (ROOT / "packaging/odoo_runtime_uat/docker-compose.translation-runtime.yml").read_text(encoding="utf-8")
    )
    runtime = matrix["optional_docker_runtime"]

    assert _default_image(compose["services"]["db"]["image"]) == runtime["postgres_image"]
    assert _default_image(compose["services"]["odoo-seed-lockdown"]["image"]) == runtime["odoo_image"]
    assert (
        _default_image(compose["services"]["odoo-runtime-uat"]["build"]["args"]["ODOO_BASE_IMAGE"])
        == runtime["odoo_image"]
    )

    export_compose = yaml.safe_load(
        (ROOT / "packaging/odoo_runtime_uat/docker-compose.translation-export.yml").read_text(encoding="utf-8")
    )
    assert _default_image(export_compose["services"]["db"]["image"]) == runtime["postgres_image"]
    assert _default_image(export_compose["services"]["odoo-runtime-uat"]["image"]) == runtime["odoo_image"]


def test_translation_export_inspects_the_exact_configured_odoo_image() -> None:
    script = (ROOT / "scripts/update_translations.sh").read_text(encoding="utf-8")

    assert 'docker image inspect "${ODOO_IMAGE}"' in script
    assert "docker image inspect odoo:19" not in script


def test_translation_update_refreshes_the_release_report_after_runtime_certification() -> None:
    script = (ROOT / "scripts/update_translations.sh").read_text(encoding="utf-8")

    runtime_index = script.index('bash "${ROOT_DIR}/scripts/certify_translation_runtime.sh"')
    report_index = script.index('scripts/generate_translation_coverage_report.py')

    assert report_index > runtime_index
    assert '--output "${ROOT_DIR}/docs/translation_coverage_exact_graph_generated.md"' in script
