from __future__ import annotations

import argparse
import json
import tarfile
from io import BytesIO
from pathlib import Path

import pytest

import scripts.translate_graph_ollama as translation_tool
from scripts.exact_translation_graph import build
from scripts.translate_graph_ollama import (
    DraftError,
    SegmentTask,
    apply_drafts,
    exact_graph_source_rows,
    is_safe_invariant,
    load_review_overrides,
    make_tasks,
    marker_prompt_instruction,
    make_draft_row,
    protect_text,
    repair_issue_label,
    restore_text,
    run_drafts,
    translate_batch_resilient,
    translate_segmented,
    translate_task_list_resilient,
    translate_user_attributes,
    translation_quality_flags,
)


def _task(task_id: str, source: str = "Translate this") -> SegmentTask:
    return SegmentTask(
        task_id=task_id,
        identity_sha256=task_id,
        module="base",
        context="",
        form="singular",
        source=source,
        protected=protect_text(source),
    )


def test_task_generation_deduplicates_exact_cross_module_identities():
    rows = [
        {
            "identity_sha256": "same",
            "module": module,
            "msgctxt": "button",
            "msgid": "Save",
            "msgid_plural": "",
        }
        for module in ("base", "web")
    ]
    tasks = make_tasks(rows)
    assert len(tasks) == 1
    assert tasks[0].task_id == "same:singular"
    assert tasks[0].module == "base"


def test_task_generation_rejects_identity_collision():
    rows = [
        {
            "identity_sha256": "collision",
            "module": "base",
            "msgctxt": "",
            "msgid": source,
            "msgid_plural": "",
        }
        for source in ("Save", "Delete")
    ]
    with pytest.raises(DraftError, match="task identity collision"):
        make_tasks(rows)


def _catalog(msgid: str, msgstr: str = "") -> bytes:
    return (
        'msgid ""\n'
        'msgstr ""\n'
        '"Language: hy_AM\\n"\n\n'
        f'msgid "{msgid}"\n'
        f'msgstr "{msgstr}"\n'
    ).encode()


def _archive(path: Path, files: dict[str, bytes]) -> None:
    with tarfile.open(path, "w:gz") as archive:
        for name, payload in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(payload)
            archive.addfile(info, BytesIO(payload))


def test_protected_text_round_trip_and_marker_rejection():
    source = "  Send <strong>{count}</strong> items\nnow  "
    protected = protect_text(source)
    assert protected.masked == (
        "Send [[A1P0000]][[A1P0001]][[A1P0002]] items[[A1P0003]]now"
    )
    translated = (
        "Ուղարկել [[A1P0000]][[A1P0001]][[A1P0002]] տարր[[A1P0003]]հիմա"
    )
    assert restore_text(protected, translated) == (
        "  Ուղարկել <strong>{count}</strong> տարր\nհիմա  "
    )
    with pytest.raises(DraftError, match="protected marker mismatch"):
        restore_text(protected, "Ուղարկել")


def test_named_printf_is_protected_but_percent_prose_is_not():
    protected = protect_text(
        "Pay %(btn_start)sinstallments%(btn_end)s, which are a % of the total"
    )
    assert protected.masked == (
        "Pay [[A1P0000]]installments[[A1P0001]], which are a % of the total"
    )


def test_rst_controls_are_protected_while_visible_text_remains_translatable():
    source = (
        ".. |badge1| image:: https://example.am/badge.png\n"
        "    :target: https://example.am\n"
        "    :alt: Production Stable\n\n"
        "|badge1| **Configuration** `Guide <https://example.am/guide>`__"
    )
    protected = protect_text(source)
    assert "image::" not in protected.masked
    assert ":target:" not in protected.masked
    assert "|badge1|" not in protected.masked
    assert "**" not in protected.masked
    assert "Production Stable" in protected.masked
    assert "Configuration" in protected.masked
    assert "Guide" in protected.masked
    assert restore_text(protected, protected.masked) == source


def test_segmented_fallback_keeps_markers_outside_the_model():
    class FakeClient:
        def translate(self, tasks):
            assert all("[[A1P" not in task.protected.masked for task in tasks)
            return ["Միացրեք ձեր Gmail հաշիվը"]

    source = '<i class="icon"/> Connect your Gmail account'
    task = SegmentTask(
        task_id="test",
        identity_sha256="identity",
        module="google_gmail",
        context="",
        form="singular",
        source=source,
        protected=protect_text(source),
    )
    segmented = translate_segmented(FakeClient(), task)
    assert restore_text(task.protected, segmented) == (
        '<i class="icon"/> Միացրեք ձեր Gmail հաշիվը'
    )


def test_failed_model_batch_is_bisected_without_losing_valid_tasks():
    class FakeClient:
        def translate(self, tasks):
            if len(tasks) > 1:
                raise DraftError("malformed batch JSON")
            return [f"translated:{tasks[0].task_id}"]

    tasks = [_task("one"), _task("two")]
    translated, failures = translate_batch_resilient(FakeClient(), tasks)
    assert translated == [
        (tasks[0], "translated:one"),
        (tasks[1], "translated:two"),
    ]
    assert failures == []


def test_irreducible_model_failure_is_recorded_per_task():
    class FakeClient:
        def translate(self, tasks):
            if any(task.task_id == "bad" for task in tasks):
                raise DraftError("invalid singleton JSON")
            return [f"translated:{task.task_id}" for task in tasks]

    tasks = [_task("good"), _task("bad")]
    translated, failures = translate_batch_resilient(FakeClient(), tasks)
    assert translated == [(tasks[0], "translated:good")]
    assert failures == [(tasks[1], "invalid singleton JSON")]


def test_run_drafts_uses_segmented_fallback_after_transport_failure(
    tmp_path, monkeypatch
):
    class FakeClient:
        def __init__(self, **_kwargs):
            pass

        def verify_model(self):
            return None

        def translate(self, _tasks):
            raise DraftError("truncated model response")

    monkeypatch.setattr(translation_tool, "OllamaClient", FakeClient)
    monkeypatch.setattr(
        translation_tool,
        "translate_segmented",
        lambda _client, _task: "Երկար նկարագրության հայերեն թարգմանություն",
    )
    work_queue = tmp_path / "work_queue.jsonl"
    work_queue.write_text(
        json.dumps(
            {
                "identity_sha256": "identity",
                "module": "base",
                "msgctxt": "",
                "msgid": "Long module description",
                "msgid_plural": "",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    drafts = tmp_path / "drafts.jsonl"
    failures = tmp_path / "failures.jsonl"
    result = run_drafts(
        argparse.Namespace(
            root=tmp_path,
            model="test-model",
            model_digest="sha256:test",
            api="http://127.0.0.1:11434",
            timeout=1,
            retries=0,
            work_queue=work_queue,
            remaining_work_queue=tmp_path / "remaining.jsonl",
            drafts=drafts,
            failures=failures,
            batch_size=1,
            batch_chars=100,
            max_items=None,
            semantic_retries=0,
            retry_quality_flags=False,
        )
    )
    assert result == 0
    [draft] = [json.loads(line) for line in drafts.read_text().splitlines()]
    assert draft["translation"] == "Երկար նկարագրության հայերեն թարգմանություն"
    assert failures.read_text() == ""


def test_run_drafts_reclassifies_existing_terminology_quality(tmp_path, monkeypatch):
    class FakeClient:
        def __init__(self, **_kwargs):
            pass

        def verify_model(self):
            return None

    monkeypatch.setattr(translation_tool, "OllamaClient", FakeClient)
    source = "Versioned budgets and rolling forecasts"
    work_queue = tmp_path / "work_queue.jsonl"
    work_queue.write_text(
        json.dumps(
            {
                "identity_sha256": "identity",
                "module": "base",
                "msgctxt": "",
                "msgid": source,
                "msgid_plural": "",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    drafts = tmp_path / "drafts.jsonl"
    drafts.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "task_id": "identity:singular",
                "identity_sha256": "identity",
                "module": "base",
                "form": "singular",
                "source_sha256": translation_tool.sha256_bytes(source.encode()),
                "translation": "Տարբերակված բյուջեներ և շարժական կանխատեսումներ",
                "model": "test-model",
                "model_digest": "sha256:test",
                "review_state": "machine_draft",
                "quality_flags": [],
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    result = run_drafts(
        argparse.Namespace(
            root=tmp_path,
            model="test-model",
            model_digest="sha256:test",
            api="http://127.0.0.1:11434",
            timeout=1,
            retries=0,
            work_queue=work_queue,
            remaining_work_queue=tmp_path / "remaining.jsonl",
            drafts=drafts,
            failures=tmp_path / "failures.jsonl",
            batch_size=1,
            batch_chars=100,
            max_items=None,
            semantic_retries=0,
            retry_quality_flags=False,
        )
    )
    assert result == 0
    [draft] = [json.loads(line) for line in drafts.read_text().splitlines()]
    assert draft["quality_flags"] == [
        "use շարունակաբար թարմացվող կանխատեսում for rolling forecast"
    ]


def test_recursive_isolation_uses_single_attempt_client_method():
    class FakeClient:
        def __init__(self):
            self.full_calls = 0
            self.once_calls = 0

        def translate(self, tasks):
            self.full_calls += 1
            raise DraftError("batch failed after retries")

        def translate_once(self, tasks):
            self.once_calls += 1
            return [f"translated:{task.task_id}" for task in tasks]

    client = FakeClient()
    tasks = [_task("one"), _task("two")]
    translated, failures = translate_batch_resilient(client, tasks)
    assert translated == [
        (tasks[0], "translated:one"),
        (tasks[1], "translated:two"),
    ]
    assert failures == []
    assert client.full_calls == 1
    assert client.once_calls == 2


def test_segment_lists_are_bounded_before_model_translation():
    class FakeClient:
        def __init__(self):
            self.batch_sizes = []

        def translate(self, tasks):
            self.batch_sizes.append(len(tasks))
            return [f"translated:{task.task_id}" for task in tasks]

    client = FakeClient()
    tasks = [_task(f"task-{index}") for index in range(33)]
    values = translate_task_list_resilient(client, tasks)
    assert len(values) == 33
    assert client.batch_sizes == [16, 16, 1]


def test_segment_cross_contamination_is_retried_in_isolation():
    class FakeClient:
        def translate(self, tasks):
            return ["[[A1P9999]]" for _task in tasks]

        def translate_once(self, tasks):
            return ["Հայերեն թարգմանություն" for _task in tasks]

    tasks = [_task("one"), _task("two")]
    assert translate_task_list_resilient(FakeClient(), tasks) == [
        "Հայերեն թարգմանություն",
        "Հայերեն թարգմանություն",
    ]


def test_segment_marker_hallucination_uses_repair_prompt():
    class FakeClient:
        def translate(self, tasks):
            return ["[[A1P9999]]" for _task in tasks]

        def translate_once(self, tasks):
            return ["[[A1P9999]]" for _task in tasks]

        def translate_repair(self, task, issue):
            assert task.source == "Translate this"
            assert "protected marker mismatch" in issue
            return "Թարգմանել սա"

    assert translate_task_list_resilient(FakeClient(), [_task("one")]) == [
        "Թարգմանել սա"
    ]


def test_repair_diagnostic_never_echoes_reserved_marker():
    issue = "protected marker mismatch got [[A1P0000]]"
    label = repair_issue_label(issue)
    assert label == "a reserved-marker integrity check failed"
    assert "[[A1P" not in label


def test_marker_free_prompt_does_not_expose_reserved_syntax():
    instruction = marker_prompt_instruction([_task("one")])
    assert instruction == "Do not invent reserved protection markers. "
    assert "[[A1P" not in instruction


def test_prompt_payload_leak_is_blocking():
    task = SegmentTask(
        task_id="test",
        identity_sha256="identity",
        module="base_import",
        context="",
        form="singular",
        source="Import file",
        protected=protect_text("Import file"),
    )
    with pytest.raises(DraftError, match="prompt payload leakage"):
        make_draft_row(
            task,
            'module":"base_import',
            model="test",
            digest="sha256:test",
        )


def test_finance_terminology_quality_flags_are_deterministic():
    source = "Versioned budgets and rolling forecasts"
    assert translation_quality_flags(
        source, "Տարբերակված բյուջեներ և շարժական կանխատեսումներ"
    ) == ["use շարունակաբար թարմացվող կանխատեսում for rolling forecast"]
    assert translation_quality_flags(
        source, "Տարբերակված բյուջեներ և շարունակաբար թարմացվող կանխատեսումներ"
    ) == []


def test_only_non_user_facing_invariants_are_safe():
    assert is_safe_invariant("factur-x.xml", "factur-x.xml") is True
    assert is_safe_invariant("https://example.am/", "https://example.am/") is True
    assert is_safe_invariant('<i class="icon"/><b>X</b>', '<i class="icon"/><b>X</b>') is True
    assert (
        is_safe_invariant(
            '<i class="icon" title="Edit Settings"/>',
            '<i class="icon" title="Edit Settings"/>',
        )
        is False
    )
    assert is_safe_invariant("Mail Bot", "Mail Bot") is False


def test_user_facing_attribute_translation_preserves_tag_structure():
    class FakeClient:
        def translate(self, tasks):
            assert [task.source for task in tasks] == ["Edit Settings"]
            return ["Խմբագրել կարգավորումները"]

    source = '<i class="fa fa-cog" title="Edit Settings"/>'
    task = SegmentTask(
        task_id="test",
        identity_sha256="identity",
        module="microsoft_outlook",
        context="",
        form="singular",
        source=source,
        protected=protect_text(source),
    )
    assert translate_user_attributes(FakeClient(), task) == (
        '<i class="fa fa-cog" title="Խմբագրել կարգավորումները"/>'
    )


def test_apply_keeps_machine_draft_out_of_production_ready(tmp_path):
    root = tmp_path / "repo"
    matrix = root / "data/governance/odoo_install_matrix_v0.8.json"
    matrix.parent.mkdir(parents=True)
    matrix.write_text('{"install_order": ["base"]}\n', encoding="utf-8")
    modules = root / "installed.txt"
    modules.write_text("base\n", encoding="utf-8")
    pot = root / "pot.tgz"
    native = root / "native.tgz"
    _archive(pot, {"base/i18n/base.pot": _catalog("Create document")})
    _archive(native, {"base/i18n/hy_AM.po": _catalog("Create document")})
    build(
        argparse.Namespace(
            root=root,
            modules=modules,
            pot_archive=pot,
            native_archive=native,
            odoo_image_id="sha256:test",
            reference_root=None,
        )
    )
    [work] = [
        json.loads(line)
        for line in (root / "i18n/work_queue.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    drafts = root / "i18n/machine_drafts.jsonl"
    drafts.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "task_id": f"{work['identity_sha256']}:singular",
                "identity_sha256": work["identity_sha256"],
                "module": "base",
                "form": "singular",
                "source_sha256": "not-used-by-apply",
                "translation": "Ստեղծել փաստաթուղթ",
                "model": "test-model",
                "model_digest": "sha256:test",
                "review_state": "machine_draft",
                "quality_flags": [],
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    report = apply_drafts(
        argparse.Namespace(
            root=root,
            work_queue=root / "i18n/work_queue.jsonl",
            drafts=drafts,
            remaining_work_queue=root / "i18n/remaining_work_queue.jsonl",
            model="test-model",
            model_digest="sha256:test",
        )
    )
    assert report["applied_entries"] == 1
    assert report["remaining_entries"] == 0
    assert report["status"]["structurally_complete"] is True
    assert report["status"]["review_states"] == {"machine_draft": 1}
    assert report["status"]["production_ready"] is False
    assert (root / "i18n/work_queue.jsonl").read_text(encoding="utf-8").strip()
    assert not (root / "i18n/remaining_work_queue.jsonl").read_text(
        encoding="utf-8"
    ).strip()


def test_apply_records_hash_bound_automated_review_without_human_approval(tmp_path):
    root = tmp_path / "repo"
    matrix = root / "data/governance/odoo_install_matrix_v0.8.json"
    matrix.parent.mkdir(parents=True)
    matrix.write_text('{"install_order": ["base"]}\n', encoding="utf-8")
    modules = root / "installed.txt"
    modules.write_text("base\n", encoding="utf-8")
    pot = root / "pot.tgz"
    native = root / "native.tgz"
    _archive(pot, {"base/i18n/base.pot": _catalog("Create document")})
    _archive(native, {"base/i18n/hy_AM.po": _catalog("Create document")})
    build(
        argparse.Namespace(
            root=root,
            modules=modules,
            pot_archive=pot,
            native_archive=native,
            odoo_image_id="sha256:test",
            reference_root=None,
        )
    )
    [work] = [
        json.loads(line)
        for line in (root / "i18n/work_queue.jsonl").read_text().splitlines()
    ]
    drafts = root / "i18n/machine_drafts.jsonl"
    drafts.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "task_id": f"{work['identity_sha256']}:singular",
                "identity_sha256": work["identity_sha256"],
                "module": "base",
                "form": "singular",
                "source_sha256": translation_tool.sha256_bytes(
                    work["msgid"].encode()
                ),
                "translation": "Ստեղծել փաստաթուղթ",
                "model": "test-model",
                "model_digest": "sha256:test",
                "review_state": "machine_draft",
                "quality_flags": [],
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    overrides = root / "i18n/review/machine_review_overrides.json"
    overrides.parent.mkdir(parents=True)
    overrides.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "review_state": "automated_qa_only",
                "reviewer": {
                    "supporting_model": "reviewer-model",
                    "supporting_model_digest": "a" * 64,
                },
                "entries": [
                    {
                        "task_id": f"{work['identity_sha256']}:singular",
                        "source_sha256": translation_tool.sha256_bytes(
                            work["msgid"].encode()
                        ),
                        "translation_lines": ["Ստեղծել փաստաթուղթ"],
                        "reason": "Terminology review",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    report = apply_drafts(
        argparse.Namespace(
            root=root,
            work_queue=root / "i18n/work_queue.jsonl",
            drafts=drafts,
            remaining_work_queue=root / "i18n/remaining_work_queue.jsonl",
            review_overrides=overrides,
            model="test-model",
            model_digest="sha256:test",
        )
    )
    assert report["automated_review_overrides"] == 1
    assert report["status"]["review_states"] == {"automated_qa_only": 1}
    assert report["status"]["production_ready"] is False
    overlay = (root / "i18n/overlays/base/hy.po").read_text()
    assert "A1 review-state: automated_qa_only" in overlay
    assert f"a1-automated-qa:reviewer-model@{'a' * 64}" in overlay
    source_rows = exact_graph_source_rows(root)
    assert any(row["identity_sha256"] == work["identity_sha256"] for row in source_rows)

    override_payload = json.loads(overrides.read_text())
    override_payload["entries"][0]["translation_lines"] = [
        "Ստեղծել նոր փաստաթուղթ"
    ]
    overrides.write_text(json.dumps(override_payload, ensure_ascii=False))
    second_report = apply_drafts(
        argparse.Namespace(
            root=root,
            work_queue=root / "i18n/work_queue.jsonl",
            drafts=drafts,
            remaining_work_queue=root / "i18n/remaining_work_queue.jsonl",
            review_overrides=overrides,
            model="test-model",
            model_digest="sha256:test",
        )
    )
    assert second_report["status"]["review_states"] == {"automated_qa_only": 1}
    revised_overlay = (root / "i18n/overlays/base/hy.po").read_text()
    assert 'msgstr "Ստեղծել նոր փաստաթուղթ"' in revised_overlay


def test_review_override_is_scoped_to_module_work_item(tmp_path):
    root = tmp_path / "repo"
    matrix = root / "data/governance/odoo_install_matrix_v0.8.json"
    matrix.parent.mkdir(parents=True)
    matrix.write_text('{"install_order": ["module_a", "module_b"]}\n', encoding="utf-8")
    modules = root / "installed.txt"
    modules.write_text("module_a\nmodule_b\n", encoding="utf-8")
    pot = root / "pot.tgz"
    native = root / "native.tgz"
    _archive(
        pot,
        {
            "module_a/i18n/module_a.pot": _catalog("Currency"),
            "module_b/i18n/module_b.pot": _catalog("Currency"),
        },
    )
    _archive(
        native,
        {
            "module_a/i18n/hy_AM.po": _catalog("Currency"),
            "module_b/i18n/hy_AM.po": _catalog("Currency", "Արժույթ"),
        },
    )
    build(
        argparse.Namespace(
            root=root,
            modules=modules,
            pot_archive=pot,
            native_archive=native,
            odoo_image_id="sha256:test",
            reference_root=None,
        )
    )
    work_rows = [
        json.loads(line)
        for line in (root / "i18n/work_queue.jsonl").read_text().splitlines()
    ]
    work = next(row for row in work_rows if row["module"] == "module_a")
    drafts = root / "i18n/machine_drafts.jsonl"
    drafts.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "task_id": f"{work['identity_sha256']}:singular",
                "identity_sha256": work["identity_sha256"],
                "module": "module_a",
                "form": "singular",
                "source_sha256": translation_tool.sha256_bytes(work["msgid"].encode()),
                "translation": "Արժույթ",
                "model": "test-model",
                "model_digest": "sha256:test",
                "review_state": "machine_draft",
                "quality_flags": [],
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    overrides = root / "i18n/review/module_a_overrides.json"
    overrides.parent.mkdir(parents=True)
    overrides.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "review_state": "automated_qa_only",
                "reviewer": {
                    "supporting_model": "reviewer-model",
                    "supporting_model_digest": "a" * 64,
                },
                "entries": [
                    {
                        "task_id": f"{work['identity_sha256']}:singular",
                        "source_sha256": translation_tool.sha256_bytes(work["msgid"].encode()),
                        "translation": "Արժույթ",
                        "reason": "Terminology review",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    report = apply_drafts(
        argparse.Namespace(
            root=root,
            work_queue=root / "i18n/work_queue.jsonl",
            drafts=drafts,
            remaining_work_queue=root / "i18n/remaining_work_queue.jsonl",
            review_overrides=overrides,
            model="test-model",
            model_digest="sha256:test",
        )
    )
    assert report["status"]["structurally_complete"] is True
    assert 'msgstr "Արժույթ"' in (root / "i18n/overlays/module_a/hy.po").read_text()
    assert 'msgstr "Արժույթ"' in (root / "i18n/overlays/module_b/hy.po").read_text()


def test_review_override_rejects_human_approval_claim(tmp_path):
    path = tmp_path / "overrides.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "review_state": "human_reviewed",
                "reviewer": {
                    "supporting_model": "reviewer-model",
                    "supporting_model_digest": "a" * 64,
                },
                "entries": [],
            }
        )
    )
    with pytest.raises(DraftError, match="cannot assert human approval"):
        load_review_overrides(path, [])
