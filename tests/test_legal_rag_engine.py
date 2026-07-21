import json
import shutil
import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest

from rag.engine.legal_rag_engine import (
    CorpusContractError,
    answer,
    create_index,
    evaluate,
    inspect_index,
    load_corpus,
    load_fixture,
    search,
)

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "rag/fixtures/legal_corpus_v1/manifest.json"
POLICY = ROOT / "data/governance/legal_rag_source_policy_v1.json"
EVALUATION = ROOT / "rag/evaluations/legal_retrieval_contract_v1.json"


def _snapshot():
    return load_corpus(MANIFEST, POLICY)


def _index(tmp_path: Path) -> Path:
    snapshot = _snapshot()
    database = tmp_path / "legal.sqlite3"
    create_index(database, snapshot.documents, snapshot.metadata)
    return database


def test_manifest_index_and_evaluation_are_exactly_hash_bound(tmp_path):
    snapshot = _snapshot()
    database = _index(tmp_path)
    second_database = tmp_path / "legal-second.sqlite3"
    create_index(second_database, snapshot.documents, snapshot.metadata)
    metadata = inspect_index(database)
    report = evaluate(database, EVALUATION)

    assert snapshot.metadata["document_count"] == 4
    assert metadata["corpus_sha256"] == snapshot.metadata["corpus_sha256"]
    assert metadata["production_approved"] is False
    assert report["status"] == "PASS_SYNTHETIC_CONTRACT_EVALUATION"
    assert report["passed_count"] == report["case_count"] == 5
    assert report["production_approval_effect"] == "none"
    assert database.read_bytes() == second_database.read_bytes()


def test_manifest_rejects_tampered_and_silently_added_documents(tmp_path):
    corpus = tmp_path / "legal_corpus_v1"
    shutil.copytree(MANIFEST.parent, corpus)
    tampered = corpus / "documents/arlis-coa-39n.json"
    tampered.write_text(tampered.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(CorpusContractError, match="differs from manifest"):
        load_corpus(corpus / "manifest.json", POLICY)

    shutil.rmtree(corpus)
    shutil.copytree(MANIFEST.parent, corpus)
    shutil.copy2(corpus / "documents/arlis-coa-39n.json", corpus / "documents/unlisted.json")
    with pytest.raises(CorpusContractError, match="unlisted or missing"):
        load_corpus(corpus / "manifest.json", POLICY)


def test_search_uses_meaningful_armenian_terms_and_authority_rules(tmp_path):
    database = _index(tmp_path)
    grounded = answer(database, "Հարկային հարաբերությունները ո՞ր օրենսգիրքն է կարգավորում", risk_level="high")
    secondary = answer(
        database,
        "Մասնագիտական մեկնաբանությունը բավակա՞ն է որոշում ընդունելու համար",
        risk_level="high",
    )

    assert grounded["citations"][0]["document_id"] == "arlis-tax-code-article-1"
    assert not grounded["refusal"]
    assert secondary["refusal"]
    assert secondary["reason_code"] == "source_authority_is_insufficient"
    assert secondary["citations"] == []


def test_stale_inactive_and_future_sources_refuse_deterministically(tmp_path):
    source = next(document for document in _snapshot().documents if document.id == "arlis-tax-code-article-1")
    cases = [
        (replace(source, status_checked_at="2026-01-01"), "source_status_is_stale"),
        (replace(source, status="repealed"), "source_status_not_active"),
        (replace(source, effective_from="2027-01-01"), "source_not_yet_effective"),
    ]
    for index, (document, reason) in enumerate(cases):
        database = tmp_path / f"legal-{index}.sqlite3"
        create_index(database, [document])
        result = answer(
            database,
            "Հարկային հարաբերությունները կարգավորող օրենսգիրք",
            as_of_date="2026-07-19",
            risk_level="high",
        )
        assert result["refusal"]
        assert result["reason_code"] == reason
        assert result["citations"] == []


def test_unresolved_conflicting_positions_block_the_whole_answer(tmp_path):
    source = next(document for document in _snapshot().documents if document.id == "arlis-tax-code-article-1")
    documents = [
        replace(source, id="tax-position-one", conflict_group="tax-position", position_key="one"),
        replace(source, id="tax-position-two", conflict_group="tax-position", position_key="two"),
    ]
    database = tmp_path / "conflict.sqlite3"
    create_index(database, documents)
    result = answer(
        database,
        "Հարկային հարաբերությունները կարգավորող օրենսգիրք",
        as_of_date="2026-07-19",
        risk_level="high",
    )
    assert result["refusal"]
    assert result["reason_code"] == "unresolved_source_conflict"
    assert result["citations"] == []


def test_citations_expose_temporal_anchor_and_content_identity(tmp_path):
    database = _index(tmp_path)
    result = answer(database, "օրինակելի հաշվային պլան", risk_level="high")
    citation = result["citations"][0]

    assert citation["citation_anchor"] == "Հավելված 1, օրինակելի հաշվային պլան"
    assert citation["status_checked_at"] == "2026-07-19"
    assert citation["effective_from"] == "2026-03-25"
    assert len(citation["content_sha256"]) == 64
    assert result["as_of_date"] == "2026-07-19"
    assert result["corpus_sha256"] == inspect_index(database)["corpus_sha256"]


def test_legacy_fixture_reference_uses_the_governed_manifest(tmp_path):
    documents = load_fixture(ROOT / "rag/fixtures/initial_legal_fixture.json")
    database = tmp_path / "fixture.sqlite3"
    create_index(database, documents)
    assert search(database, "օրինակելի հաշվային պլան")


def test_evaluation_rejects_a_different_corpus_identity(tmp_path):
    database = _index(tmp_path)
    cases = json.loads(EVALUATION.read_text(encoding="utf-8"))
    cases["corpus_sha256"] = "0" * 64
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(cases), encoding="utf-8")
    with pytest.raises(CorpusContractError, match="corpus hash differs"):
        evaluate(database, path)


def test_index_target_symlink_is_rejected(tmp_path):
    target = tmp_path / "target.sqlite3"
    target.write_bytes(b"protected")
    link = tmp_path / "legal.sqlite3"
    link.symlink_to(target)
    with pytest.raises(CorpusContractError, match="must not be a symlink"):
        create_index(link, _snapshot().documents)
    assert target.read_bytes() == b"protected"


def test_index_rejects_non_private_file_mode(tmp_path):
    database = _index(tmp_path)
    database.chmod(0o640)
    with pytest.raises(CorpusContractError, match="file is unsafe"):
        inspect_index(database)


def test_index_rejects_normalized_document_and_search_content_tampering(tmp_path):
    database = _index(tmp_path)
    with sqlite3.connect(database) as connection:
        connection.execute("UPDATE legal_documents SET text = text || ' changed' WHERE id = ?", ("arlis-coa-39n",))
        connection.commit()
    with pytest.raises(CorpusContractError, match="normalized documents differ"):
        inspect_index(database)

    database = tmp_path / "legal-fts.sqlite3"
    snapshot = _snapshot()
    create_index(database, snapshot.documents, snapshot.metadata)
    with sqlite3.connect(database) as connection:
        connection.execute("UPDATE legal_fts SET text = text || ' changed' WHERE id = ?", ("arlis-coa-39n",))
        connection.commit()
    with pytest.raises(CorpusContractError, match="search content differs"):
        inspect_index(database)
