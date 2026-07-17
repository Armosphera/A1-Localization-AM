from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "addons_a1" / "a1_security_lockdown"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_password_blocklist_lock_matches_bundled_source_and_license():
    lock = json.loads(
        (MODULE / "data" / "password_blocklist.lock.json").read_text(
            encoding="utf-8"
        )
    )
    blocklist = MODULE / "data" / lock["file"]
    license_path = MODULE / "data" / lock["license_file"]

    assert lock["commit"] == "b474262f819af1ddc6ddd7a4c8ba9d0bb9d8151a"
    assert lock["license"] == "MIT"
    assert _sha256(blocklist) == lock["sha256"]
    assert _sha256(license_path) == lock["license_sha256"]
    assert len(blocklist.read_text(encoding="utf-8").splitlines()) == lock["lines"]


def test_nginx_limits_authentication_endpoints_without_exposing_odoo():
    nginx = (ROOT / "packaging" / "nginx" / "a1-suite.conf").read_text(
        encoding="utf-8"
    )

    assert "limit_req_zone $binary_remote_addr zone=a1_auth_per_ip" in nginx
    assert "session/authenticate" in nginx
    assert "reset_password" in nginx
    assert "limit_req_status 429" in nginx
    assert "server 127.0.0.1:8069" in nginx
