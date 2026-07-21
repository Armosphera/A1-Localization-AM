from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from rag.engine.ate2_semantic_retrieval import (
    EXPECTED_DIMENSION,
    EXPECTED_MODEL_ID,
    EXPECTED_MODEL_REVISION,
    SemanticContractError,
    SQLiteATE2SemanticRetriever,
    create_semantic_index,
    inspect_semantic_index,
    load_ate2_lock,
    normalize_transliterated_armenian_query,
)
from rag.engine.legal_rag_engine import CorpusContractError, answer, create_index, load_corpus

ROOT = Path(__file__).resolve().parents[1]
MODEL_LOCK = ROOT / "data/governance/ate2_legal_semantic_lock_v1.json"
MANIFEST = ROOT / "rag/fixtures/legal_corpus_v1/manifest.json"
POLICY = ROOT / "data/governance/legal_rag_source_policy_v1.json"


class DeterministicATE2Double:
    model_id = EXPECTED_MODEL_ID
    model_revision = EXPECTED_MODEL_REVISION
    dimension = EXPECTED_DIMENSION

    @staticmethod
    def _topic(text: str) -> int:
        lowered = text.casefold()
        if "hashvayin plan" in lowered or "հաշվային պլան" in lowered:
            return 0
        if "harkayin" in lowered or "հարկային" in lowered:
            return 1
        if "մասնագիտական" in lowered:
            return 2
        return 3

    def encode(self, texts, *, role):
        assert role in {"query", "passage"}
        vectors = []
        for text in texts:
            vector = [0.0] * self.dimension
            vector[self._topic(text)] = 1.0
            vectors.append(vector)
        return vectors


def _snapshot():
    return load_corpus(MANIFEST, POLICY)


def _semantic_index(tmp_path: Path):
    snapshot = _snapshot()
    path = tmp_path / "semantic.sqlite3"
    create_semantic_index(
        path,
        snapshot.documents,
        corpus_sha256=snapshot.metadata["corpus_sha256"],
        model_lock_path=MODEL_LOCK,
        embedder=DeterministicATE2Double(),
    )
    lock_sha256 = hashlib.sha256(MODEL_LOCK.read_bytes()).hexdigest()
    return snapshot, path, lock_sha256


def _retriever(tmp_path: Path):
    snapshot, index, lock_sha256 = _semantic_index(tmp_path)
    return snapshot, SQLiteATE2SemanticRetriever(
        index,
        expected_index_sha256=hashlib.sha256(index.read_bytes()).hexdigest(),
        model_dir=tmp_path / "model-not-used-by-test-double",
        model_lock_path=MODEL_LOCK,
        expected_model_lock_sha256=lock_sha256,
        embedder=DeterministicATE2Double(),
        query_normalizer=lambda value: (value, False),
    )


def test_exact_ate2_lock_and_semantic_index_are_hash_bound_and_deterministic(tmp_path):
    lock, lock_sha256 = load_ate2_lock(MODEL_LOCK)
    snapshot, first, _ = _semantic_index(tmp_path / "first")
    _, second, _ = _semantic_index(tmp_path / "second")
    metadata = inspect_semantic_index(
        first,
        expected_corpus_sha256=snapshot.metadata["corpus_sha256"],
        expected_model_lock_sha256=lock_sha256,
    )

    assert lock["model"]["model_id"] == EXPECTED_MODEL_ID
    assert lock["model"]["revision"] == EXPECTED_MODEL_REVISION
    assert lock["release_controls"]["customer_production_enabled"] is False
    assert metadata["document_count"] == 4
    assert metadata["dimension"] == EXPECTED_DIMENSION
    assert first.read_bytes() == second.read_bytes()


def test_calibration_scores_can_include_candidates_below_the_locked_runtime_threshold(tmp_path):
    snapshot, retriever = _retriever(tmp_path)

    runtime = retriever.retrieve("հարկային", corpus_sha256=snapshot.metadata["corpus_sha256"], limit=10)
    calibration = retriever.score_candidates(
        "հարկային",
        corpus_sha256=snapshot.metadata["corpus_sha256"],
        limit=10,
        minimum_score=-1.0,
    )

    assert len(runtime) < len(calibration) == 4
    assert calibration == sorted(calibration, key=lambda item: (-item["score"], item["document_id"]))


@pytest.mark.parametrize("minimum_score", [-1.01, 1.01, float("nan"), True])
def test_calibration_threshold_is_bounded(minimum_score, tmp_path):
    snapshot, retriever = _retriever(tmp_path)
    with pytest.raises(SemanticContractError, match="calibration threshold"):
        retriever.score_candidates(
            "հարկային",
            corpus_sha256=snapshot.metadata["corpus_sha256"],
            limit=10,
            minimum_score=minimum_score,
        )


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        (
            "harkayin gumarnery inchpes en hashvarkvum",
            "հարկային գումարները ինչպես են հաշվարկվում",
        ),
        (
            "storagrutyan iravunknery hashvapahakan pastatghterum",
            "ստորագրության իրավունքները հաշվապահական փաստաթղթերում",
        ),
        (
            "artaarjuytov gorcarqnery petq e grancel",
            "արտարժույթով գործարքները պետք է գրանցել",
        ),
        (
            "mikrodzernarkatirutyan subyekti hashvarky",
            "միկրոձեռնարկատիրության սուբյեկտի հաշվարկը",
        ),
    ],
)
def test_eastern_armenian_query_normalizer_uses_domain_safe_deterministic_forms(query, expected):
    assert normalize_transliterated_armenian_query(query) == (expected, True)


@pytest.mark.parametrize("query", ["overall shipping charges", "tax calculation rules", "ԱԱՀ rate calculation"])
def test_eastern_armenian_query_normalizer_does_not_rewrite_english_or_mixed_script(query):
    assert normalize_transliterated_armenian_query(query) == (query, False)


def test_eastern_armenian_query_normalizer_preserves_business_terms_and_document_codes():
    query = "harkayin VAT hashvarky Armsoft B8030260210 AMD"
    assert normalize_transliterated_armenian_query(query) == (
        "հարկային VAT հաշվարկը Armsoft B8030260210 AMD",
        True,
    )


def test_transliterated_armenian_query_uses_semantic_candidates_then_authority_gate(tmp_path):
    snapshot, retriever = _retriever(tmp_path)
    database = tmp_path / "legal.sqlite3"
    create_index(database, snapshot.documents, snapshot.metadata)

    result = answer(
        database,
        "orinakeli hashvayin plany vortex e sahmanvats",
        risk_level="high",
        semantic_retriever=retriever,
    )

    assert not result["refusal"]
    assert result["citations"][0]["document_id"] == "arlis-coa-39n"
    assert result["retrieval"] == {
        "mode": "hybrid_ate2_lexical",
        "model_id": EXPECTED_MODEL_ID,
        "model_lock_sha256": hashlib.sha256(MODEL_LOCK.read_bytes()).hexdigest(),
        "model_revision": EXPECTED_MODEL_REVISION,
        "minimum_cosine_score": 0.6,
        "query_normalizer": "a1-eastern-armenian-latin-v2",
        "semantic_used": True,
    }


class FixedSemanticRetriever:
    model_identity = {
        "dimension": EXPECTED_DIMENSION,
        "model_id": EXPECTED_MODEL_ID,
        "model_lock_sha256": hashlib.sha256(MODEL_LOCK.read_bytes()).hexdigest(),
        "model_revision": EXPECTED_MODEL_REVISION,
        "minimum_cosine_score": 0.6,
        "query_normalizer": "a1-eastern-armenian-latin-v2",
    }

    def __init__(self, hits):
        self.hits = hits

    def retrieve(self, query, *, corpus_sha256, limit):
        assert query and len(corpus_sha256) == 64 and limit == 100
        return self.hits


def test_semantic_similarity_cannot_make_secondary_source_high_impact_eligible(tmp_path):
    snapshot = _snapshot()
    database = tmp_path / "legal.sqlite3"
    create_index(database, snapshot.documents, snapshot.metadata)
    secondary = next(document for document in snapshot.documents if document.id == "accountant-secondary-commentary")
    result = answer(
        database,
        "bardzr azdetsutyan profesional meknabanutyun",
        risk_level="high",
        semantic_retriever=FixedSemanticRetriever(
            [
                {
                    "content_sha256": secondary.content_sha256,
                    "document_id": secondary.id,
                    "score": 0.99,
                }
            ]
        ),
    )

    assert result["refusal"]
    assert result["reason_code"] == "source_authority_is_insufficient"
    assert result["citations"] == []
    assert result["retrieval"]["semantic_used"] is True


@pytest.mark.parametrize("failure", ["unknown", "content_drift", "duplicate"])
def test_semantic_identity_ambiguity_is_rejected_instead_of_ignored(tmp_path, failure):
    snapshot = _snapshot()
    database = tmp_path / "legal.sqlite3"
    create_index(database, snapshot.documents, snapshot.metadata)
    document = snapshot.documents[0]
    hit = {
        "content_sha256": document.content_sha256,
        "document_id": document.id,
        "score": 0.9,
    }
    if failure == "unknown":
        hit["document_id"] = "unknown-semantic-document"
    elif failure == "content_drift":
        hit["content_sha256"] = "0" * 64
    hits = [hit, dict(hit)] if failure == "duplicate" else [hit]

    with pytest.raises(CorpusContractError, match="semantic"):
        answer(database, "semantic-only-query", semantic_retriever=FixedSemanticRetriever(hits))


def test_semantic_index_tampering_and_unsafe_mode_fail_closed(tmp_path):
    snapshot, index, lock_sha256 = _semantic_index(tmp_path)
    index.chmod(0o640)
    with pytest.raises(SemanticContractError, match="unsafe"):
        inspect_semantic_index(index)
    index.chmod(0o600)
    with sqlite3.connect(index) as connection:
        connection.execute(
            "UPDATE semantic_embeddings SET content_sha256 = ? WHERE document_id = ?",
            ("0" * 64, snapshot.documents[0].id),
        )
        connection.commit()
    with pytest.raises(SemanticContractError, match="embeddings differ"):
        inspect_semantic_index(index, expected_model_lock_sha256=lock_sha256)


def test_semantic_lock_rejects_identity_drift(tmp_path):
    payload = json.loads(MODEL_LOCK.read_text(encoding="utf-8"))
    payload["model"]["model_id"] = "another/model"
    path = tmp_path / "lock.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(SemanticContractError, match="not approved"):
        load_ate2_lock(path)


def test_semantic_lock_rejects_schema_drift_and_writable_file(tmp_path):
    payload = json.loads(MODEL_LOCK.read_text(encoding="utf-8"))
    payload["unexpected"] = True
    path = tmp_path / "lock.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(SemanticContractError, match="fields differ"):
        load_ate2_lock(path)

    path.write_bytes(MODEL_LOCK.read_bytes())
    path.chmod(0o666)
    with pytest.raises(SemanticContractError, match="writable"):
        load_ate2_lock(path)


def test_semantic_retriever_rejects_below_threshold_hit(tmp_path):
    snapshot = _snapshot()
    database = tmp_path / "legal.sqlite3"
    create_index(database, snapshot.documents, snapshot.metadata)
    document = snapshot.documents[0]
    with pytest.raises(CorpusContractError, match="score"):
        answer(
            database,
            "semantic-only-query",
            semantic_retriever=FixedSemanticRetriever(
                [
                    {
                        "content_sha256": document.content_sha256,
                        "document_id": document.id,
                    "score": 0.59999999,
                    }
                ]
            ),
        )


def test_semantic_index_rejects_overwrite_and_extra_schema(tmp_path):
    snapshot, index, _lock_sha256 = _semantic_index(tmp_path)
    with pytest.raises(SemanticContractError, match="already exists"):
        create_semantic_index(
            index,
            snapshot.documents,
            corpus_sha256=snapshot.metadata["corpus_sha256"],
            model_lock_path=MODEL_LOCK,
            embedder=DeterministicATE2Double(),
        )

    with sqlite3.connect(index) as connection:
        connection.execute("CREATE TABLE unexpected_payload (value TEXT)")
        connection.commit()
    with pytest.raises(SemanticContractError, match="schema differs"):
        inspect_semantic_index(index)


def test_optional_linux_profile_preserves_the_lean_model_off_default():
    base_unit = (ROOT / "packaging/systemd/a1-suite-copilot-gateway.service").read_text(encoding="utf-8")
    semantic = (ROOT / "packaging/systemd/a1-suite-copilot-ate2.conf.example").read_text(encoding="utf-8")
    requirements = (ROOT / "packaging/copilot_semantic_linux/requirements.direct.txt").read_text(encoding="utf-8")

    assert "MemoryMax=512M" in base_unit
    assert "MemoryMax=6G" in semantic
    assert "HF_HUB_OFFLINE=1" in semantic
    assert "TRANSFORMERS_OFFLINE=1" in semantic
    for exact in ("torch==2.7.1+cpu", "transformers==4.55.3", "tokenizers==0.21.4"):
        assert exact in requirements


def test_ate2_linux_dependency_contract_is_architecture_bound_and_cpu_only():
    locks = {
        "amd64": ("x86_64", "8f8b3cfc53010a4b4a3c7ecb88c212e9decc4f5eeb6af75c3c803937d2d60947"),
        "arm64": ("aarch64", "3bf2db5adf77b433844f080887ade049c4705ddf9fe1a32023ff84ff735aa5ad"),
    }
    payloads = {}
    for architecture, (wheel_architecture, wheel_sha256) in locks.items():
        path = ROOT / f"packaging/copilot_semantic_linux/requirements.linux-{architecture}.lock.txt"
        payload = path.read_text(encoding="utf-8")
        payloads[architecture] = payload
        assert "--index-url https://pypi.org/simple" in payload
        assert "--only-binary :all:" in payload
        assert f"manylinux_2_28_{wheel_architecture}.whl#sha256={wheel_sha256}" in payload
        assert "torch==" not in payload
        assert not any(token in payload.casefold() for token in ("nvidia", "cuda", "triton", "rocm"))
    assert payloads["amd64"] != payloads["arm64"]
