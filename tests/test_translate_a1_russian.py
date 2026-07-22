import pytest

from scripts.exact_translation_graph import PoEntry, load_unique_entries
from scripts.translate_a1_russian import (
    PRESERVED_EXTRA_MARKER,
    RussianCatalogError,
    TranslationChoice,
    _catalog_provenance,
    _explicit_catalog_extras,
    _parse_catalog_with_header_repair,
    _quality_issues,
    _retain_valid_drafts,
    write_russian_catalog,
)
from scripts.translate_graph_ollama import SegmentTask, protect_text, sha256_bytes

AUTHORIZATION = "a" * 64
SOURCE_HASH = "b" * 64


def test_writer_emits_parseable_source_bound_owner_authorized_catalog(tmp_path):
    source = PoEntry(
        msgctxt="button",
        msgid="Approve %(name)s",
        references=["code:addons/a1_mod/models/example.py:0"],
    )
    candidate = PoEntry(msgctxt="button", msgid=source.msgid, msgstr="Утвердить %(name)s")
    path = tmp_path / "ru.po"

    write_russian_catalog(
        path,
        module="a1_mod",
        source_entries=[source],
        translations={source.identity: TranslationChoice(candidate, "fixture")},
        source_hash=SOURCE_HASH,
        authorization_sha256=AUTHORIZATION,
    )

    loaded = load_unique_entries(path)
    assert loaded[source.identity].msgstr == "Утвердить %(name)s"
    text = path.read_text(encoding="utf-8")
    assert f"X-A1-Source-POT-SHA256: {SOURCE_HASH}" in text
    assert f"owner_delegated_ai_reviewed:{AUTHORIZATION}" in text


def test_writer_rejects_placeholder_drift_or_missing_translation(tmp_path):
    source = PoEntry(msgid="Approve %(name)s")
    candidate = PoEntry(msgid=source.msgid, msgstr="Утвердить")

    with pytest.raises(RussianCatalogError, match="invalid final translation"):
        write_russian_catalog(
            tmp_path / "ru.po",
            module="a1_mod",
            source_entries=[source],
            translations={source.identity: TranslationChoice(candidate, "fixture")},
            source_hash=SOURCE_HASH,
            authorization_sha256=AUTHORIZATION,
        )


def test_quality_gate_requires_russian_for_translatable_prose_but_allows_invariants():
    assert "translation lacks Russian script" in _quality_issues(
        "Approve the budget",
        "Approve the budget",
    )
    assert _quality_issues("https://example.com", "https://example.com") == []
    assert _quality_issues("Approve the budget", "Утвердить бюджет") == []


def test_legacy_malformed_header_can_be_recovered_without_changing_entries(tmp_path):
    path = tmp_path / "a1_mod" / "i18n" / "ru.po"
    path.parent.mkdir(parents=True)
    path.write_text(
        'msgid ""\nmsgstr ""\n"Language: ru_RU\n"\n\n'
        "#. module: a1_mod\n"
        'msgid "Budget"\n'
        'msgstr "Бюджет"\n',
        encoding="utf-8",
    )

    loaded = _parse_catalog_with_header_repair(path, tmp_path / "repaired")

    assert loaded[("", "Budget", "")].msgstr == "Бюджет"


def test_writer_supports_all_three_russian_plural_forms(tmp_path):
    source = PoEntry(msgid="One item", msgid_plural="Many items")
    candidate = PoEntry(
        msgid=source.msgid,
        msgid_plural=source.msgid_plural,
        msgstr_plural={0: "Один элемент", 1: "Несколько элементов", 2: "Много элементов"},
    )
    path = tmp_path / "ru.po"

    write_russian_catalog(
        path,
        module="a1_mod",
        source_entries=[source],
        translations={source.identity: TranslationChoice(candidate, "fixture")},
        source_hash=SOURCE_HASH,
        authorization_sha256=AUTHORIZATION,
    )

    assert load_unique_entries(path)[source.identity].msgstr_plural == candidate.msgstr_plural


def test_generated_provenance_survives_a_catalog_roundtrip(tmp_path):
    source = PoEntry(msgid="Approve the budget")
    candidate = PoEntry(msgid=source.msgid, msgstr="Утвердить бюджет")
    path = tmp_path / "ru.po"
    provenance = "ollama:pinned-model@" + "c" * 64 + ":machine-draft-ru"

    write_russian_catalog(
        path,
        module="a1_mod",
        source_entries=[source],
        translations={source.identity: TranslationChoice(candidate, provenance)},
        source_hash=SOURCE_HASH,
        authorization_sha256=AUTHORIZATION,
    )

    loaded = load_unique_entries(path)[source.identity]
    assert _catalog_provenance(loaded) == provenance


def test_valid_model_draft_is_retained_after_catalog_becomes_complete():
    source = "Approve the budget"
    task = SegmentTask(
        context="",
        form="singular",
        identity_sha256="task-1",
        module="a1_mod",
        protected=protect_text(source),
        source=source,
        task_id="task-1",
    )
    draft = {
        "source_sha256": sha256_bytes(source.encode()),
        "translation": "Утвердить бюджет",
    }

    assert _retain_valid_drafts({"task-1": draft}, {"task-1": task}) == {"task-1": draft}


def test_only_explicit_valid_component_catalog_extras_are_preserved():
    source = PoEntry(msgid="Current source")
    preserved = PoEntry(
        msgid="Display Name",
        msgstr="Отображаемое имя",
        references=["model:ir.model.fields,field_description:a1_mod.field_res_users__display_name"],
        extracted_comments=[PRESERVED_EXTRA_MARKER],
    )
    stale = PoEntry(msgid="Old label", msgstr="Старая метка", references=["model:old"])

    assert _explicit_catalog_extras(
        {source.identity: source},
        {preserved.identity: preserved, stale.identity: stale},
    ) == {preserved.identity: preserved}


def test_unbound_explicit_component_catalog_extra_fails_closed():
    extra = PoEntry(
        msgid="Display Name",
        msgstr="Отображаемое имя",
        extracted_comments=[PRESERVED_EXTRA_MARKER],
    )

    with pytest.raises(RussianCatalogError, match="component catalog extra is unbound"):
        _explicit_catalog_extras({}, {extra.identity: extra})
