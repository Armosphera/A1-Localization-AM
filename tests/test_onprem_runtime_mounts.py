from __future__ import annotations

import importlib.util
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


def test_runtime_mount_preflight_accepts_readable_regular_trees(tmp_path: Path) -> None:
    module = _preflight()
    roots = []
    for name in ("a1", "oca", "vendor"):
        root = tmp_path / name
        root.mkdir()
        (root / "payload").write_text("locked", encoding="ascii")
        roots.append(root)

    assert module.validate_runtime_mounts(roots) == 3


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
