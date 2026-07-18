#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


OCA_DEFAULT_MODULES = (
    "auth_session_timeout",
    "base_exception",
    "base_location",
    "base_territory",
    "base_tier_validation",
    "fieldservice",
    "helpdesk_mgmt",
    "mrp_bom_tracking",
    "mrp_warehouse_calendar",
    "queue_job",
    "report_xlsx",
    "purchase_security",
    "stock_warehouse_calendar",
    "web_responsive",
)

OCA_OPTIONAL_SAFE_MODULES = (
    "barcodes_generator_abstract",
    "barcodes_generator_product",
    "fieldservice_calendar",
    "fieldservice_kanban_info",
    "helpdesk_product",
    "helpdesk_type",
    "quality_control_oca",
    "purchase_order_type",
    "purchase_tier_validation",
    "sale_delivery_state",
    "sale_exception",
    "stock_inventory",
    "stock_no_negative",
    "stock_picking_tier_validation",
    "stock_request",
    "project_key",
    "project_milestone_status",
    "project_pivot",
    "project_task_code",
    "project_task_description_template",
)

OCA_HELD_SECURITY_REVIEW_MODULES = ("sign_oca",)


def run(cmd: list[str], cwd: Path) -> int:
    visible = ["<inline-script>" if "\n" in argument else argument for argument in cmd]
    print("+", " ".join(visible))
    return subprocess.call(cmd, cwd=str(cwd))


def install_modules(root: Path) -> list[str]:
    matrix = json.loads(
        (root / "data/governance/odoo_install_matrix_v0.8.json").read_text(
            encoding="utf-8"
        )
    )
    modules = matrix.get("install_order")
    if not isinstance(modules, list) or not modules or not all(
        isinstance(module, str) and module for module in modules
    ):
        raise ValueError("Odoo install matrix has no valid install_order")
    return modules


def install_phases(root: Path) -> list[tuple[str, list[str]]]:
    matrix = json.loads(
        (root / "data/governance/odoo_install_matrix_v0.8.json").read_text(
            encoding="utf-8"
        )
    )
    raw_phases = matrix.get("install_phases")
    if not isinstance(raw_phases, list) or not raw_phases:
        raise ValueError("Odoo install matrix has no valid install_phases")

    phases: list[tuple[str, list[str]]] = []
    for phase in raw_phases:
        if not isinstance(phase, dict):
            raise ValueError("Odoo install phase is not a mapping")
        phase_id = phase.get("id")
        modules = phase.get("modules")
        if (
            not isinstance(phase_id, str)
            or not phase_id
            or not isinstance(modules, list)
            or not modules
            or not all(isinstance(module, str) and module for module in modules)
        ):
            raise ValueError("Odoo install matrix has an invalid install phase")
        phases.append((phase_id, modules))

    flattened = [module for _phase_id, modules in phases for module in modules]
    if flattened != install_modules(root):
        raise ValueError("install_phases must flatten exactly to install_order")
    if len(flattened) != len(set(flattened)):
        raise ValueError("install_phases contain duplicate modules")
    return phases


def optional_install_modules(root: Path) -> list[str]:
    matrix = json.loads(
        (root / "data/governance/odoo_install_matrix_v0.8.json").read_text(
            encoding="utf-8"
        )
    )
    modules = matrix.get("optional_install_order")
    if not isinstance(modules, list) or not modules or not all(
        isinstance(module, str) and module for module in modules
    ):
        raise ValueError("Odoo install matrix has no valid optional_install_order")
    return modules


def compose_command(docker: str, compose_file: Path, *arguments: str) -> list[str]:
    return [docker, "compose", "-f", str(compose_file), *arguments]


def disposable_odoo_command(
    docker: str,
    compose_file: Path,
    *,
    database: str,
    operation: str,
    modules: list[str] | tuple[str, ...],
    test_tags: str | None,
) -> list[str]:
    if operation not in {"-i", "-u"}:
        raise ValueError(f"unsupported Odoo module operation: {operation}")
    command = compose_command(
        docker,
        compose_file,
        "run",
        "--rm",
        "odoo-install",
        "odoo",
        "-c",
        "/etc/odoo/odoo.conf",
        "-d",
        database,
        operation,
        ",".join(modules),
        "--without-demo=true",
        "--stop-after-init",
        "--no-http",
        "--log-level=test",
    )
    if test_tags:
        command[-3:-3] = ["--test-enable", f"--test-tags={test_tags}"]
    return command


def start_disposable_database(docker: str, compose_file: Path, root: Path) -> int:
    run(
        compose_command(
            docker, compose_file, "down", "-v", "--remove-orphans"
        ),
        root,
    )
    return run(
        compose_command(docker, compose_file, "up", "-d", "--wait", "db"),
        root,
    )


def stop_disposable_database(docker: str, compose_file: Path, root: Path) -> None:
    run(
        compose_command(
            docker, compose_file, "down", "-v", "--remove-orphans"
        ),
        root,
    )


def run_compose_install(
    docker: str,
    compose_file: Path,
    root: Path,
    *,
    keep_docker_volumes: bool,
) -> int:
    reset = run(
        compose_command(
            docker,
            compose_file,
            "down",
            "-v",
            "--remove-orphans",
        ),
        root,
    )
    if reset:
        return reset
    code = run(
        compose_command(
            docker,
            compose_file,
            "up",
            "--abort-on-container-exit",
            "--exit-code-from",
            "odoo-install",
            "odoo-install",
        ),
        root,
    )
    if keep_docker_volumes:
        return code
    cleanup = run(
        compose_command(
            docker,
            compose_file,
            "down",
            "-v",
            "--remove-orphans",
        ),
        root,
    )
    return code or cleanup


def run_isolated_oca_tests(
    docker: str,
    compose_file: Path,
    root: Path,
    *,
    modules: tuple[str, ...],
    database: str,
) -> int:
    if start_disposable_database(docker, compose_file, root):
        return 1
    try:
        test_tags = ",".join(f"/{module}" for module in modules)
        return run(
            disposable_odoo_command(
                docker,
                compose_file,
                database=database,
                operation="-i",
                modules=modules,
                test_tags=test_tags,
            ),
            root,
        )
    finally:
        stop_disposable_database(docker, compose_file, root)


def install_profile_phases(
    docker: str,
    compose_file: Path,
    root: Path,
    *,
    database: str,
    final_test_tags: str | None,
) -> int:
    phases = install_phases(root)
    for index, (phase_id, modules) in enumerate(phases):
        is_final = index == len(phases) - 1
        print(f"[a1-install] phase={phase_id} modules={len(modules)}")
        code = run(
            disposable_odoo_command(
                docker,
                compose_file,
                database=database,
                operation="-i",
                modules=modules,
                test_tags=final_test_tags if is_final else None,
            ),
            root,
        )
        if code:
            return code
    return 0


def run_optional_profile_install(docker: str, compose_file: Path, root: Path) -> int:
    if start_disposable_database(docker, compose_file, root):
        return 1
    try:
        code = install_profile_phases(
            docker,
            compose_file,
            root,
            database="a1_optional_operations_test",
            final_test_tags=None,
        )
        if code:
            return code
        return run(
            disposable_odoo_command(
                docker,
                compose_file,
                database="a1_optional_operations_test",
                operation="-i",
                modules=optional_install_modules(root),
                test_tags="a1_install,a1_optional_install",
            ),
            root,
        )
    finally:
        stop_disposable_database(docker, compose_file, root)


def run_clone_upgrade(
    docker: str,
    compose_file: Path,
    root: Path,
    *,
    include_optional: bool = False,
) -> int:
    if start_disposable_database(docker, compose_file, root):
        return 1
    source = "a1_upgrade_source"
    target = "a1_upgrade_target"
    modules = install_modules(root)
    test_tags = "a1_install"
    if include_optional:
        modules = list(
            dict.fromkeys(
                [
                    *modules,
                    *optional_install_modules(root),
                    *OCA_DEFAULT_MODULES,
                    *OCA_OPTIONAL_SAFE_MODULES,
                ]
            )
        )
        test_tags = "a1_install,a1_optional_install"
    try:
        code = install_profile_phases(
            docker,
            compose_file,
            root,
            database=source,
            final_test_tags="a1_install",
        )
        if code:
            return code
        if include_optional:
            code = run(
                disposable_odoo_command(
                    docker,
                    compose_file,
                    database=source,
                    operation="-i",
                    modules=optional_install_modules(root),
                    test_tags=test_tags,
                ),
                root,
            )
            if code:
                return code
        code = run(
            compose_command(
                docker,
                compose_file,
                "exec",
                "-T",
                "db",
                "psql",
                "-U",
                "odoo",
                "-d",
                "postgres",
                "-v",
                "ON_ERROR_STOP=1",
                "-c",
                f'CREATE DATABASE "{target}" WITH TEMPLATE "{source}" OWNER odoo;',
            ),
            root,
        )
        if code:
            return code
        clone_script = f"""
from pathlib import Path
import shutil

root = Path('/var/lib/odoo/filestore')
source = root / {source!r}
target = root / {target!r}
if target.exists():
    raise RuntimeError(f'target filestore already exists: {{target}}')
if source.is_dir():
    shutil.copytree(source, target)
else:
    target.mkdir(parents=True, mode=0o700)
print('[a1-upgrade] filestore clone complete')
"""
        code = run(
            compose_command(
                docker,
                compose_file,
                "run",
                "--rm",
                "--no-deps",
                "--entrypoint",
                "python3",
                "odoo-install",
                "-c",
                clone_script,
            ),
            root,
        )
        if code:
            return code
        return run(
            disposable_odoo_command(
                docker,
                compose_file,
                database=target,
                operation="-u",
                modules=modules,
                test_tags=test_tags,
            ),
            root,
        )
    finally:
        stop_disposable_database(docker, compose_file, root)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="A1 Suite, built on Odoo Community 19 - v0.8 module install harness"
    )
    parser.add_argument("--root", default=".")
    parser.add_argument(
        "--mode",
        choices=[
            "static",
            "docker",
            "docker-oca",
            "docker-oca-optional",
            "docker-oca-sign-review",
            "docker-optional",
            "docker-optional-upgrade",
            "docker-upgrade",
        ],
        default="static",
    )
    parser.add_argument("--keep-docker-volumes", action="store_true")
    args = parser.parse_args()
    root = Path(args.root).resolve()

    if args.mode == "static":
        return run([sys.executable, "scripts/static_odoo_addon_lint.py", "--root", str(root)], root)

    # Docker mode is intentionally opt-in because it creates a disposable Odoo database.
    docker = shutil.which("docker")
    if not docker:
        print("Docker is not available. Run --mode static or install Docker on the local dev host.", file=sys.stderr)
        return 2
    compose_file = root / "packaging/odoo_install_test/docker-compose.install-test.yml"
    if not compose_file.exists():
        print(f"Missing compose file: {compose_file}", file=sys.stderr)
        return 2
    if args.mode == "docker-oca":
        return run_isolated_oca_tests(
            docker,
            compose_file,
            root,
            modules=OCA_DEFAULT_MODULES,
            database="a1_oca_default_test",
        )
    if args.mode == "docker-oca-optional":
        return run_isolated_oca_tests(
            docker,
            compose_file,
            root,
            modules=OCA_DEFAULT_MODULES + OCA_OPTIONAL_SAFE_MODULES,
            database="a1_oca_optional_test",
        )
    if args.mode == "docker-oca-sign-review":
        return run_isolated_oca_tests(
            docker,
            compose_file,
            root,
            modules=OCA_HELD_SECURITY_REVIEW_MODULES,
            database="a1_oca_sign_review",
        )
    if args.mode == "docker-optional":
        return run_optional_profile_install(docker, compose_file, root)
    if args.mode == "docker-upgrade":
        return run_clone_upgrade(docker, compose_file, root)
    if args.mode == "docker-optional-upgrade":
        return run_clone_upgrade(
            docker,
            compose_file,
            root,
            include_optional=True,
        )
    return run_compose_install(
        docker,
        compose_file,
        root,
        keep_docker_volumes=args.keep_docker_volumes,
    )


if __name__ == "__main__":
    raise SystemExit(main())
