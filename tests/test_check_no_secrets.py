from __future__ import annotations

from scripts.check_no_secrets import scan


def test_secret_scan_detects_real_password_assignment(tmp_path):
    assignment = "pass" + "word = realSecret123\n"
    (tmp_path / "unsafe.txt").write_text(assignment, encoding="utf-8")
    assert scan(tmp_path) == ["unsafe.txt:1: suspicious secret-like content"]


def test_secret_scan_ignores_html_label_and_public_documentation_placeholder(tmp_path):
    (tmp_path / "catalog.po").write_text(
        "<strong>Enter your current password:</strong>\n"
        "http_auth_password = s3cr3t\n",
        encoding="utf-8",
    )
    assert scan(tmp_path) == []


def test_secret_scan_ignores_disposable_runtime_addon_copy(tmp_path):
    generated = tmp_path / ".runtime-addons/base"
    generated.mkdir(parents=True)
    assignment = "pass" + "word = unsafeValue\n"
    (generated / "example.py").write_text(assignment, encoding="utf-8")
    assert scan(tmp_path) == []


def test_secret_scan_ignores_disposable_translation_export_copy(tmp_path):
    generated = tmp_path / "i18n/.export/default-addons/oca/example"
    generated.mkdir(parents=True)
    assignment = "pass" + "word = upstreamTestFixture\n"
    (generated / "example.py").write_text(assignment, encoding="utf-8")
    assert scan(tmp_path) == []
