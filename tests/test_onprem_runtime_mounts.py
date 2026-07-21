from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _preflight():
    path = ROOT / "packaging/onprem/preflight_runtime_mounts.py"
    spec = importlib.util.spec_from_file_location("a1_onprem_runtime_mounts", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _readable_tree(path: Path, *, name: str = "payload") -> Path:
    path.mkdir(parents=True, exist_ok=True)
    (path / name).write_text("locked", encoding="ascii")
    return path


def test_runtime_mount_preflight_accepts_readable_regular_trees(tmp_path: Path) -> None:
    module = _preflight()
    roots = []
    for name in ("a1", "oca", "vendor"):
        roots.append(_readable_tree(tmp_path / name))

    assert module.validate_runtime_mounts(roots) == 3


def test_runtime_mount_preflight_counts_nested_entries(tmp_path: Path) -> None:
    module = _preflight()
    root = tmp_path / "runtime"
    nested = root / "pkg" / "mod"
    nested.mkdir(parents=True)
    (nested / "manifest.py").write_text("# a1", encoding="ascii")
    (root / "top.txt").write_text("ok", encoding="ascii")

    # directories: pkg, mod; files: top.txt, manifest.py
    assert module.validate_runtime_mounts([root]) == 4


def test_runtime_mount_preflight_rejects_symlinked_entry(tmp_path: Path) -> None:
    module = _preflight()
    root = tmp_path / "runtime"
    root.mkdir()
    target = tmp_path / "target"
    target.write_text("locked", encoding="ascii")
    (root / "linked").symlink_to(target)

    with pytest.raises(module.RuntimeMountError, match="unsafe or unreadable"):
        module.validate_runtime_mounts([root])


def test_runtime_mount_preflight_rejects_empty_tree(tmp_path: Path) -> None:
    module = _preflight()
    root = tmp_path / "runtime"
    root.mkdir()

    with pytest.raises(module.RuntimeMountError, match="empty"):
        module.validate_runtime_mounts([root])


def test_runtime_mount_preflight_rejects_missing_root(tmp_path: Path) -> None:
    module = _preflight()
    missing = tmp_path / "does-not-exist"

    with pytest.raises((module.RuntimeMountError, OSError)):
        module.validate_runtime_mounts([missing])


def test_runtime_mount_preflight_rejects_file_as_root(tmp_path: Path) -> None:
    module = _preflight()
    root = tmp_path / "not-a-dir"
    root.write_text("payload", encoding="ascii")

    with pytest.raises(module.RuntimeMountError, match="unsafe"):
        module.validate_runtime_mounts([root])


def test_runtime_mount_preflight_rejects_symlinked_root(tmp_path: Path) -> None:
    module = _preflight()
    real = _readable_tree(tmp_path / "real")
    linked = tmp_path / "linked-root"
    linked.symlink_to(real)

    with pytest.raises(module.RuntimeMountError, match="unsafe"):
        module.validate_runtime_mounts([linked])


def test_runtime_mount_preflight_rejects_nested_directory_symlink(tmp_path: Path) -> None:
    module = _preflight()
    root = tmp_path / "runtime"
    root.mkdir()
    (root / "payload").write_text("ok", encoding="ascii")
    target = tmp_path / "outside"
    target.mkdir()
    (root / "linked-dir").symlink_to(target)

    with pytest.raises(module.RuntimeMountError, match="unsafe or inaccessible"):
        module.validate_runtime_mounts([root])


def test_runtime_mount_preflight_rejects_unreadable_file(tmp_path: Path) -> None:
    if os.geteuid() == 0:
        pytest.skip("root bypasses file permission checks")

    module = _preflight()
    root = tmp_path / "runtime"
    root.mkdir()
    secret = root / "secret.bin"
    secret.write_text("locked", encoding="ascii")
    secret.chmod(0o000)

    try:
        with pytest.raises(module.RuntimeMountError, match="unsafe or unreadable"):
            module.validate_runtime_mounts([root])
    finally:
        secret.chmod(0o600)


def test_runtime_mount_preflight_rejects_non_regular_file(tmp_path: Path) -> None:
    module = _preflight()
    root = tmp_path / "runtime"
    root.mkdir()
    (root / "ok.txt").write_text("ok", encoding="ascii")
    fifo = root / "pipe"
    try:
        os.mkfifo(fifo)
    except (AttributeError, OSError) as exc:
        pytest.skip(f"mkfifo unavailable: {exc}")

    with pytest.raises(module.RuntimeMountError, match="unsafe or unreadable"):
        module.validate_runtime_mounts([root])


def test_runtime_mount_preflight_rejects_entry_bound_exceeded(tmp_path: Path, monkeypatch) -> None:
    module = _preflight()
    monkeypatch.setattr(module, "MAX_ENTRIES", 2)
    root = tmp_path / "runtime"
    nested = root / "a" / "b"
    nested.mkdir(parents=True)
    (nested / "c.txt").write_text("x", encoding="ascii")

    with pytest.raises(module.RuntimeMountError, match="entry bound exceeded"):
        module.validate_runtime_mounts([root])


def test_runtime_mount_preflight_fails_closed_when_any_root_is_bad(tmp_path: Path) -> None:
    module = _preflight()
    good = _readable_tree(tmp_path / "good")
    bad = tmp_path / "bad"
    bad.mkdir()

    with pytest.raises(module.RuntimeMountError, match="empty"):
        module.validate_runtime_mounts([good, bad])


def test_runtime_mount_preflight_main_reports_pass(tmp_path: Path, monkeypatch, capsys) -> None:
    module = _preflight()
    roots = [_readable_tree(tmp_path / name) for name in ("a1", "oca", "vendor")]
    monkeypatch.setattr(module, "RUNTIME_ROOTS", tuple(roots))

    assert module.main() == 0
    assert "PASS entries=3" in capsys.readouterr().out


def test_runtime_mount_preflight_main_reports_fail(tmp_path: Path, monkeypatch, capsys) -> None:
    module = _preflight()
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setattr(module, "RUNTIME_ROOTS", (empty,))

    assert module.main() == 1
    assert "FAIL" in capsys.readouterr().err


def test_runtime_mount_preflight_is_invoked_before_config_render() -> None:
    """Startup must fail closed on mounts before secrets/config are rendered."""
    script = ROOT / "packaging/onprem/preflight_runtime_mounts.py"
    assert script.is_file()
    assert "validate_runtime_mounts" in script.read_text(encoding="utf-8")

    startup = (ROOT / "packaging/onprem/start-odoo.sh").read_text(encoding="utf-8")
    assert "preflight-runtime-mounts.py" in startup
    assert startup.index("preflight-runtime-mounts.py") < startup.index("render-odoo-config.py")
