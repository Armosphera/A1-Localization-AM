#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a human-readable Odoo install plan from v0.8 matrix")
    parser.add_argument("--matrix", default="data/governance/odoo_install_matrix_v0.8.json")
    parser.add_argument("--output", default="docs/odoo_install_plan_generated_v0.8.md")
    args = parser.parse_args()
    matrix = json.loads(Path(args.matrix).read_text(encoding="utf-8"))
    lines = [
        "# A1 Suite, built on Odoo Community 19 - v0.8 install plan",
        "",
        "## Install order",
        "",
    ]
    for idx, module in enumerate(matrix["install_order"], start=1):
        lines.append(f"{idx}. `{module}`")
    lines += [
        "",
        "## Default test mode",
        "",
        f"`{matrix['install_test_mode_default']}` — static/offline checks first; Docker Odoo registry install is optional and must run only on a disposable DB.",
        "",
        "## Optional Docker runtime",
        "",
        f"- Odoo image: `{matrix['optional_docker_runtime']['odoo_image']}`",
        f"- PostgreSQL image: `{matrix['optional_docker_runtime']['postgres_image']}`",
        f"- Compose file: `{matrix['optional_docker_runtime']['compose_file']}`",
        "",
        "## Blocked accounting targets",
        "",
    ]
    for model in matrix["blocked_odoo_models_for_legacy_staging"]:
        lines.append(f"- `{model}`")
    lines += ["", "## Acceptance criteria", ""]
    for item in matrix["acceptance_criteria"]:
        lines.append(f"- {item}")
    Path(args.output).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
