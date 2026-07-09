from pathlib import Path

from rag.engine.legal_rag_engine import answer, create_index, load_fixture, search

ROOT = Path(__file__).resolve().parents[1]


def test_legal_rag_returns_citations(tmp_path):
    db = tmp_path / "legal.sqlite"
    docs = load_fixture(ROOT / "rag/fixtures/initial_legal_fixture.json")
    create_index(db, docs)
    result = answer(db, "export customs certificate")
    assert result["citations"]
    assert not result["refusal"]


def test_legal_rag_refuses_without_source(tmp_path):
    db = tmp_path / "legal.sqlite"
    create_index(db, [])
    result = answer(db, "unindexed topic")
    assert result["refusal"]
    assert result["citations"] == []
