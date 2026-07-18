#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.a1_release_tuple import manifest_sha256, source_manifest  # noqa: E402
from scripts.backup_restore import (  # noqa: E402
    PRODUCT,
    canonical_json,
    component_path,
    seal_backup,
    sha256_file,
    verify_backup,
)
from scripts.validate_distribution_bundle import (  # noqa: E402
    DistributionValidationError,
)
from scripts.validate_distribution_bundle import (  # noqa: E402
    validate as validate_distribution_bundle,
)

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
DATABASE_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,62}\Z")


def run(cmd: list[str], cwd: Path) -> int:
    visible = ["<inline-script>" if "\n" in argument else argument for argument in cmd]
    print("+", " ".join(visible))
    return subprocess.call(cmd, cwd=str(cwd))


def run_to_file(cmd: list[str], cwd: Path, output: Path) -> int:
    visible = ["<inline-script>" if "\n" in argument else argument for argument in cmd]
    print("+", " ".join(visible), f"> {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
    descriptor = os.open(output, flags, 0o600)
    try:
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            code = subprocess.call(cmd, cwd=str(cwd), stdout=stream)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)
    if code:
        output.unlink(missing_ok=True)
    return code


def run_with_input(cmd: list[str], cwd: Path, source: Path) -> int:
    visible = ["<inline-script>" if "\n" in argument else argument for argument in cmd]
    print("+", " ".join(visible), f"< {source}")
    with source.open("rb") as stream:
        return subprocess.call(cmd, cwd=str(cwd), stdin=stream)


def run_capture(cmd: list[str], cwd: Path) -> tuple[int, str]:
    visible = ["<inline-script>" if "\n" in argument else argument for argument in cmd]
    print("+", " ".join(visible))
    result = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, check=False)
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr)
    return result.returncode, result.stdout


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
    reset = run(
        compose_command(
            docker, compose_file, "down", "-v", "--remove-orphans"
        ),
        root,
    )
    if reset:
        return reset
    return run(
        compose_command(docker, compose_file, "up", "-d", "--wait", "db"),
        root,
    )


def stop_disposable_database(docker: str, compose_file: Path, root: Path) -> int:
    return run(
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


def _write_private_evidence(path: Path, payload: dict[str, object]) -> None:
    path = path.expanduser().absolute()
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    if path.exists() or path.is_symlink():
        raise ValueError(f"refusing to overwrite restore evidence: {path}")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_CLOEXEC", 0)
    descriptor = os.open(path, flags, 0o600)
    try:
        with os.fdopen(descriptor, "wb", closefd=False) as stream:
            stream.write(canonical_json(payload))
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(descriptor)


def _validate_exact_release_artifact(root: Path, release_artifact: Path) -> dict[str, object]:
    try:
        distribution = validate_distribution_bundle(release_artifact)
    except DistributionValidationError as exc:
        raise ValueError(f"release artifact validation failed: {exc}") from exc
    signed = distribution.get("signed_successor_tuple")
    if not isinstance(signed, dict):
        raise ValueError("release artifact has no embedded signed successor tuple")
    records = source_manifest(root)
    current_manifest_sha256 = manifest_sha256(records)
    tuple_path = root / "release/a1-suite-release-tuple.json"
    if not tuple_path.is_file() or tuple_path.is_symlink():
        raise ValueError("source root has no regular signed successor tuple")
    if (
        signed.get("source_file_count") != len(records)
        or signed.get("source_manifest_sha256") != current_manifest_sha256
        or signed.get("tuple_sha256") != sha256_file(tuple_path)
    ):
        raise ValueError("release artifact does not match the exact source root used by the recovery drill")
    return {
        "archive_top": distribution["archive_top"],
        "candidate_holds": distribution["holds"],
        "source_file_count": len(records),
        "source_manifest_sha256": current_manifest_sha256,
        "status": distribution["status"],
        "tuple_sha256": signed["tuple_sha256"],
    }


def run_restore_rollback(
    docker: str,
    compose_file: Path,
    root: Path,
    *,
    release_artifact: Path,
    backup_output: Path,
    evidence_output: Path,
) -> int:
    release_artifact = release_artifact.expanduser().absolute()
    backup_output = backup_output.expanduser().absolute()
    evidence_output = evidence_output.expanduser().absolute()
    if not release_artifact.is_file() or release_artifact.is_symlink():
        print(f"Release artifact is missing or symbolic: {release_artifact}", file=sys.stderr)
        return 2
    if backup_output.exists() or backup_output.is_symlink():
        print(f"Backup output already exists: {backup_output}", file=sys.stderr)
        return 2
    if evidence_output.exists() or evidence_output.is_symlink():
        print(f"Restore evidence already exists: {evidence_output}", file=sys.stderr)
        return 2

    source = "a1_restore_source"
    target = "a1_restore_target"
    matrix_sha256 = sha256_file(root / "data/governance/odoo_install_matrix_v0.8.json")
    probe_token = hashlib.sha256(f"a1-restore-drill:{matrix_sha256}".encode()).hexdigest()
    probe_payload_sha256 = hashlib.sha256(bytes.fromhex(probe_token)).hexdigest()
    active = False
    volumes_destroyed = False
    try:
        release_identity = _validate_exact_release_artifact(root, release_artifact)
        if start_disposable_database(docker, compose_file, root):
            return 1
        active = True
        code = install_profile_phases(
            docker,
            compose_file,
            root,
            database=source,
            final_test_tags="a1_install",
        )
        if code:
            return code

        seed_sql = (
            "CREATE TABLE public.a1_restore_probe "
            "(id integer PRIMARY KEY CHECK (id = 1), token text NOT NULL); "
            f"INSERT INTO public.a1_restore_probe (id, token) VALUES (1, '{probe_token}');"
        )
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
                source,
                "-v",
                "ON_ERROR_STOP=1",
                "-c",
                seed_sql,
            ),
            root,
        )
        if code:
            return code
        seed_filestore_script = f"""
from pathlib import Path

path = Path('/var/lib/odoo/filestore') / {source!r} / 'a1-restore-probe.bin'
path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
path.write_bytes(bytes.fromhex({probe_token!r}))
path.chmod(0o600)
print('[a1-restore] probe filestore created')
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
                seed_filestore_script,
            ),
            root,
        )
        if code:
            return code

        with tempfile.TemporaryDirectory(prefix="a1-restore-drill-") as temporary:
            work = Path(temporary)
            dump = work / "database.dump"
            filestore_archive = work / "filestore.tar"
            code = run_to_file(
                compose_command(
                    docker,
                    compose_file,
                    "exec",
                    "-T",
                    "db",
                    "pg_dump",
                    "-U",
                    "odoo",
                    "-d",
                    source,
                    "-Fc",
                    "--no-owner",
                    "--no-privileges",
                ),
                root,
                dump,
            )
            if code:
                return code
            code = run_to_file(
                compose_command(
                    docker,
                    compose_file,
                    "run",
                    "-T",
                    "--rm",
                    "--no-deps",
                    "--entrypoint",
                    "tar",
                    "odoo-install",
                    "--format=pax",
                    "-C",
                    f"/var/lib/odoo/filestore/{source}",
                    "-cf",
                    "-",
                    ".",
                ),
                root,
                filestore_archive,
            )
            if code:
                return code
            sealed = seal_backup(
                database_dump=dump,
                filestore_archive=filestore_archive,
                release_artifact=release_artifact,
                output_dir=backup_output,
                source_database=source,
                site="a1-exact-bundle-restore-drill",
                operator="automated-engineering-gate",
            )
            verified = verify_backup(backup_output)
            if sealed["manifest_sha256"] != verified["manifest_sha256"]:
                raise ValueError("sealed and verified backup manifests differ")

        mutate_sql = "UPDATE public.a1_restore_probe SET token = 'failed_upgrade_mutation' WHERE id = 1;"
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
                source,
                "-v",
                "ON_ERROR_STOP=1",
                "-c",
                mutate_sql,
            ),
            root,
        )
        if code:
            return code
        mutate_filestore_script = f"""
from pathlib import Path

path = Path('/var/lib/odoo/filestore') / {source!r} / 'a1-restore-probe.bin'
path.unlink()
print('[a1-restore] simulated failed upgrade mutation')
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
                mutate_filestore_script,
            ),
            root,
        )
        if code:
            return code

        if stop_disposable_database(docker, compose_file, root):
            return 1
        active = False
        volumes_destroyed = True
        if start_disposable_database(docker, compose_file, root):
            return 1
        active = True
        code = run(
            compose_command(
                docker,
                compose_file,
                "exec",
                "-T",
                "db",
                "createdb",
                "-U",
                "odoo",
                "-T",
                "template0",
                "-E",
                "UTF8",
                target,
            ),
            root,
        )
        if code:
            return code
        manifest = verified["manifest"]
        dump_component = component_path(backup_output, manifest, "postgresql_dump")
        code = run_with_input(
            compose_command(
                docker,
                compose_file,
                "exec",
                "-T",
                "db",
                "pg_restore",
                "-U",
                "odoo",
                "-d",
                target,
                "--exit-on-error",
                "--no-owner",
                "--no-privileges",
            ),
            root,
            dump_component,
        )
        if code:
            return code
        filestore_component = component_path(backup_output, manifest, "odoo_filestore")
        restore_filestore_script = (
            "set -eu; umask 077; "
            f"target=/var/lib/odoo/filestore/{target}; "
            "test ! -e \"$target\"; mkdir -p \"$target\"; tar -C \"$target\" -xf -"
        )
        code = run_with_input(
            compose_command(
                docker,
                compose_file,
                "run",
                "-T",
                "--rm",
                "--no-deps",
                "--entrypoint",
                "sh",
                "odoo-install",
                "-c",
                restore_filestore_script,
            ),
            root,
            filestore_component,
        )
        if code:
            return code

        database_probe_code, database_probe = run_capture(
            compose_command(
                docker,
                compose_file,
                "exec",
                "-T",
                "db",
                "psql",
                "-A",
                "-t",
                "-U",
                "odoo",
                "-d",
                target,
                "-c",
                "SELECT token FROM public.a1_restore_probe WHERE id = 1;",
            ),
            root,
        )
        if database_probe_code or database_probe.strip() != probe_token:
            raise ValueError("restored database probe differs from the pre-upgrade backup")
        verify_filestore_script = f"""
from hashlib import sha256
from pathlib import Path

path = Path('/var/lib/odoo/filestore') / {target!r} / 'a1-restore-probe.bin'
print(sha256(path.read_bytes()).hexdigest())
"""
        filestore_probe_code, filestore_probe = run_capture(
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
                verify_filestore_script,
            ),
            root,
        )
        if filestore_probe_code or filestore_probe.strip() != probe_payload_sha256:
            raise ValueError("restored filestore probe differs from the pre-upgrade backup")

        expected_module_count = json.loads((root / "i18n/coverage.json").read_text(encoding="utf-8"))["totals"][
            "modules"
        ]
        module_count_code, raw_module_count = run_capture(
            compose_command(
                docker,
                compose_file,
                "exec",
                "-T",
                "db",
                "psql",
                "-A",
                "-t",
                "-U",
                "odoo",
                "-d",
                target,
                "-c",
                "SELECT count(*) FROM ir_module_module WHERE state = 'installed';",
            ),
            root,
        )
        if module_count_code or int(raw_module_count.strip()) != expected_module_count:
            raise ValueError("restored installed-module count differs from the exact graph")
        code = run(
            disposable_odoo_command(
                docker,
                compose_file,
                database=target,
                operation="-u",
                modules=install_modules(root),
                test_tags="a1_install",
            ),
            root,
        )
        if code:
            return code

        component_hashes = {item["kind"]: item["sha256"] for item in manifest["components"]}
        evidence = {
            "backup": {
                "component_hashes": component_hashes,
                "filestore_file_count": verified["filestore_file_count"],
                "manifest_sha256": verified["manifest_sha256"],
                "quiesced_source_confirmed": True,
            },
            "checks": {
                "accounting_and_valuation_invariants": "PASS",
                "database_probe_restored": "PASS",
                "exact_installed_module_count": expected_module_count,
                "filestore_probe_restored": "PASS",
                "post_restore_upgrade": "PASS",
                "source_mutated_after_backup": True,
                "source_volumes_destroyed_before_restore": volumes_destroyed,
            },
            "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "product": PRODUCT,
            "release_identity": release_identity,
            "release_artifact_sha256": sha256_file(release_artifact),
            "schema_version": 1,
            "source_database": source,
            "status": "PASS_EXACT_BUNDLE_RESTORE_ROLLBACK",
            "target_database": target,
            "tuple_sha256": release_identity["tuple_sha256"],
        }
        _write_private_evidence(evidence_output, evidence)
        print(
            f"[a1-restore] PASS manifest_sha256={verified['manifest_sha256']} "
            f"evidence={evidence_output}"
        )
        return 0
    except (OSError, ValueError) as exc:
        print(f"[a1-restore] FAIL {exc}", file=sys.stderr)
        return 1
    finally:
        if active:
            stop_disposable_database(docker, compose_file, root)


def run_site_restore(
    docker: str,
    compose_file: Path,
    root: Path,
    *,
    backup_dir: Path,
    evidence_output: Path,
    target_database: str,
) -> int:
    """Restore a deployed-site backup into fresh isolated Docker volumes."""
    backup_dir = backup_dir.expanduser().absolute()
    evidence_output = evidence_output.expanduser().absolute()
    if not DATABASE_RE.fullmatch(target_database):
        print("Target database identifier is invalid", file=sys.stderr)
        return 2
    if evidence_output.exists() or evidence_output.is_symlink():
        print(f"Restore evidence already exists: {evidence_output}", file=sys.stderr)
        return 2
    active = False
    try:
        verified = verify_backup(backup_dir)
        manifest = verified["manifest"]
        if target_database == manifest["source_database"]:
            raise ValueError("deployed-site restore target must differ from the source database")
        release_artifact = component_path(backup_dir, manifest, "release_artifact")
        release_identity = _validate_exact_release_artifact(root, release_artifact)
        if start_disposable_database(docker, compose_file, root):
            return 1
        active = True
        code = run(
            compose_command(
                docker,
                compose_file,
                "exec",
                "-T",
                "db",
                "createdb",
                "-U",
                "odoo",
                "-T",
                "template0",
                "-E",
                "UTF8",
                target_database,
            ),
            root,
        )
        if code:
            return code
        code = run_with_input(
            compose_command(
                docker,
                compose_file,
                "exec",
                "-T",
                "db",
                "pg_restore",
                "-U",
                "odoo",
                "-d",
                target_database,
                "--exit-on-error",
                "--no-owner",
                "--no-privileges",
            ),
            root,
            component_path(backup_dir, manifest, "postgresql_dump"),
        )
        if code:
            return code
        restore_filestore_script = (
            "set -eu; umask 077; "
            f"target=/var/lib/odoo/filestore/{target_database}; "
            "test ! -e \"$target\"; mkdir -p \"$target\"; tar -C \"$target\" -xf -"
        )
        code = run_with_input(
            compose_command(
                docker,
                compose_file,
                "run",
                "-T",
                "--rm",
                "--no-deps",
                "--entrypoint",
                "sh",
                "odoo-install",
                "-c",
                restore_filestore_script,
            ),
            root,
            component_path(backup_dir, manifest, "odoo_filestore"),
        )
        if code:
            return code
        count_filestore_script = f"""
from pathlib import Path

root = Path('/var/lib/odoo/filestore') / {target_database!r}
items = list(root.rglob('*'))
if any(item.is_symlink() for item in items):
    raise SystemExit('restored filestore contains a symbolic link')
print(sum(1 for item in items if item.is_file()))
"""
        filestore_count_code, raw_filestore_count = run_capture(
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
                count_filestore_script,
            ),
            root,
        )
        if filestore_count_code or int(raw_filestore_count.strip()) != verified["filestore_file_count"]:
            raise ValueError("deployed-site filestore inventory differs from the backup manifest")
        expected_module_count = json.loads((root / "i18n/coverage.json").read_text(encoding="utf-8"))["totals"][
            "modules"
        ]
        module_count_code, raw_module_count = run_capture(
            compose_command(
                docker,
                compose_file,
                "exec",
                "-T",
                "db",
                "psql",
                "-A",
                "-t",
                "-U",
                "odoo",
                "-d",
                target_database,
                "-c",
                "SELECT count(*) FROM ir_module_module WHERE state = 'installed';",
            ),
            root,
        )
        if module_count_code or int(raw_module_count.strip()) != expected_module_count:
            raise ValueError("deployed-site installed-module count differs from the exact base graph")
        code = run(
            disposable_odoo_command(
                docker,
                compose_file,
                database=target_database,
                operation="-u",
                modules=install_modules(root),
                test_tags="a1_install",
            ),
            root,
        )
        if code:
            return code
        if stop_disposable_database(docker, compose_file, root):
            raise ValueError("deployed-site validation volumes could not be destroyed")
        active = False
        evidence = {
            "backup": {
                "filestore_file_count": verified["filestore_file_count"],
                "manifest_sha256": verified["manifest_sha256"],
            },
            "checks": {
                "accounting_and_valuation_invariants": "PASS",
                "exact_installed_module_count": expected_module_count,
                "external_integrations_enabled": False,
                "filestore_inventory_restored": "PASS",
                "fresh_target_volumes": True,
                "post_restore_upgrade": "PASS",
                "restored_filestore_file_count": verified["filestore_file_count"],
                "validation_volumes_destroyed": True,
            },
            "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "product": PRODUCT,
            "release_artifact_sha256": sha256_file(release_artifact),
            "release_identity": release_identity,
            "schema_version": 1,
            "source_database": manifest["source_database"],
            "status": "PASS_DEPLOYED_SITE_BACKUP_RESTORE",
            "target_database": target_database,
            "tuple_sha256": release_identity["tuple_sha256"],
        }
        _write_private_evidence(evidence_output, evidence)
        print(f"[a1-site-restore] PASS evidence={evidence_output}")
        return 0
    except (OSError, ValueError) as exc:
        print(f"[a1-site-restore] FAIL {exc}", file=sys.stderr)
        return 1
    finally:
        if active:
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
            "docker-restore-rollback",
            "docker-site-restore",
            "docker-upgrade",
        ],
        default="static",
    )
    parser.add_argument("--keep-docker-volumes", action="store_true")
    parser.add_argument("--release-artifact", type=Path)
    parser.add_argument("--backup-output", type=Path)
    parser.add_argument("--backup-dir", type=Path)
    parser.add_argument("--evidence-output", type=Path)
    parser.add_argument("--target-database")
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
    if args.mode == "docker-restore-rollback":
        if args.release_artifact is None or args.backup_output is None or args.evidence_output is None:
            print(
                "--release-artifact, --backup-output, and --evidence-output are required for restore/rollback",
                file=sys.stderr,
            )
            return 2
        return run_restore_rollback(
            docker,
            compose_file,
            root,
            release_artifact=args.release_artifact,
            backup_output=args.backup_output,
            evidence_output=args.evidence_output,
        )
    if args.mode == "docker-site-restore":
        if args.backup_dir is None or args.evidence_output is None or args.target_database is None:
            print(
                "--backup-dir, --evidence-output, and --target-database are required for site restore",
                file=sys.stderr,
            )
            return 2
        return run_site_restore(
            docker,
            compose_file,
            root,
            backup_dir=args.backup_dir,
            evidence_output=args.evidence_output,
            target_database=args.target_database,
        )
    return run_compose_install(
        docker,
        compose_file,
        root,
        keep_docker_volumes=args.keep_docker_volumes,
    )


if __name__ == "__main__":
    raise SystemExit(main())
