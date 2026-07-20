#!/usr/bin/env python3
"""Exact-locked local ATE-2 semantic retrieval for the A1 legal corpus."""

from __future__ import annotations

import hashlib
import importlib
import importlib.metadata
import json
import math
import os
import re
import sqlite3
import stat
import struct
import tempfile
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any, Protocol

SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
SAFE_ID_RE = re.compile(r"[a-z0-9][a-z0-9._-]{2,127}\Z")
MODEL_REVISION_RE = re.compile(r"[0-9a-f]{40}\Z")
MAX_LOCK_BYTES = 256 * 1024
MAX_QUERY_CHARS = 4_000
MAX_RESULTS = 100
MAX_DOCUMENTS = 50_000
MAX_PASSAGE_CHARS = 250_000
EXPECTED_MODEL_ID = "Metric-AI/armenian-text-embeddings-2-large"
EXPECTED_MODEL_REVISION = "49cbcc0eca0e8c1b452f8d44c47b9d12ac892ebe"
EXPECTED_MODEL_SNAPSHOT_TREE_SHA256 = "ff25d9abf04978448ef2644fd211494aef1e8f8ab81273ad2c49cc912aa94562"
EXPECTED_DIMENSION = 1024
EXPECTED_MINIMUM_COSINE_SCORE = 0.6
EXPECTED_PREFIXES = {"query_prefix": "query: ", "passage_prefix": "passage: "}
EXPECTED_QUERY_NORMALIZER = "a1-eastern-armenian-latin-v2"
ARMENIAN_RE = re.compile(r"[\u0531-\u058F]")
LATIN_RE = re.compile(r"[A-Za-z]")
LATIN_WORD_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]+(?![A-Za-z0-9])")
TRANSLITERATION_STRONG_PREFIXES = (
    "apranq",
    "artaarjuyt",
    "dzernark",
    "finans",
    "glkhavor",
    "gorcarq",
    "gumar",
    "hamarvel",
    "hark",
    "hashv",
    "himnavov",
    "iravun",
    "karogh",
    "matakarar",
    "mikro",
    "napatak",
    "nerkayac",
    "partakan",
    "pastat",
    "storagr",
    "subyekt",
    "texapox",
)
TRANSLITERATION_STRONG_WORDS = frozenset(
    {"erb", "ev", "inch", "inchpes", "ov", "uni", "vor", "voronq", "vorpes", "vortegh", "vortex"}
)
TRANSLITERATION_SECONDARY_RE = re.compile(r"(?:kh|gh|sh|ch|zh|dz|ts|utyun|utyan|akan|ayin|ner|vum|ats|ogh)")
PRESERVED_LATIN_TERMS = frozenset({"amd", "api", "armsoft", "csv", "ifrs", "odoo", "pdf", "sql", "vat", "xlsx", "xml"})
EASTERN_ARMENIAN_PREFIXES = (
    ("mikrodzernarkatir", "միկրոձեռնարկատիր"),
    ("pastatght", "փաստաթղթ"),
    ("artaarjuyt", "արտարժույթ"),
    ("himnavov", "հիմնավորվ"),
    ("texapox", "տեղափոխ"),
    ("gorcarq", "գործարք"),
    ("iravunk", "իրավունք"),
    ("vortegh", "որտեղ"),
    ("vortex", "որտեղ"),
    ("voronq", "որոնք"),
    ("napatak", "նպատակ"),
    ("chsht", "ճշտ"),
    ("vor", "որ"),
)
EASTERN_ARMENIAN_SEQUENCES = (
    ("utyun", "ություն"),
    ("utyan", "ության"),
    ("sh", "շ"),
    ("ch", "չ"),
    ("zh", "ժ"),
    ("dz", "ձ"),
    ("ts", "ծ"),
    ("gh", "ղ"),
    ("kh", "խ"),
    ("th", "թ"),
    ("ph", "փ"),
    ("rr", "ռ"),
)
EASTERN_ARMENIAN_LETTERS = {
    "a": "ա",
    "b": "բ",
    "c": "ց",
    "d": "դ",
    "e": "ե",
    "f": "ֆ",
    "g": "գ",
    "h": "հ",
    "i": "ի",
    "j": "ջ",
    "k": "կ",
    "l": "լ",
    "m": "մ",
    "n": "ն",
    "o": "ո",
    "p": "պ",
    "q": "ք",
    "r": "ր",
    "s": "ս",
    "t": "տ",
    "u": "ու",
    "v": "վ",
    "w": "վ",
    "x": "խ",
    "z": "զ",
}


class SemanticContractError(ValueError):
    """The semantic model or index cannot be trusted under the A1 contract."""


class EmbeddingProvider(Protocol):
    model_id: str
    model_revision: str
    dimension: int

    def encode(self, texts: Sequence[str], *, role: str) -> list[list[float]]: ...


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise SemanticContractError(message)


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise SemanticContractError(f"duplicate semantic JSON key: {key}")
        result[key] = value
    return result


def _canonical_json(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value)).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
                digest.update(chunk)
    except OSError as exc:
        raise SemanticContractError("semantic artifact is unreadable") from exc
    return digest.hexdigest()


def _read_json(path: Path) -> tuple[dict[str, Any], str]:
    try:
        info = os.lstat(path)
        raw = path.read_bytes()
    except OSError as exc:
        raise SemanticContractError("semantic lock is unavailable") from exc
    _require(not stat.S_ISLNK(info.st_mode) and stat.S_ISREG(info.st_mode), "semantic lock is unsafe")
    _require(stat.S_IMODE(info.st_mode) & 0o022 == 0, "semantic lock is group or world writable")
    _require(0 < len(raw) <= MAX_LOCK_BYTES, "semantic lock size is invalid")
    try:
        payload = json.loads(raw.decode("utf-8"), object_pairs_hook=_strict_object)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise SemanticContractError("semantic lock is invalid") from exc
    _require(isinstance(payload, dict), "semantic lock must be an object")
    return payload, hashlib.sha256(raw).hexdigest()


def _snapshot_tree_digest(files: list[dict[str, Any]]) -> str:
    lines = [f"{item['path']}\t{item['size']}\t{item['sha256']}\n" for item in files]
    return hashlib.sha256("".join(lines).encode()).hexdigest()


def load_ate2_lock(path: Path, *, expected_sha256: str = "") -> tuple[dict[str, Any], str]:
    lock, lock_sha256 = _read_json(path)
    if expected_sha256:
        _require(SHA256_RE.fullmatch(expected_sha256) is not None, "semantic lock expected hash is invalid")
        _require(lock_sha256 == expected_sha256, "semantic lock hash differs")
    _require(
        set(lock) == {"candidate_status", "embedding", "model", "release_controls", "runtime", "schema_version"},
        "semantic lock fields differ",
    )
    _require(lock["schema_version"] == 1, "semantic lock schema is unsupported")
    _require(
        lock["candidate_status"] == "implementation_complete_runtime_and_domain_certification_hold",
        "semantic candidate status differs",
    )
    model = lock["model"]
    embedding = lock["embedding"]
    runtime = lock["runtime"]
    controls = lock["release_controls"]
    _require(isinstance(model, dict) and isinstance(embedding, dict), "semantic model contract is invalid")
    _require(
        set(model)
        == {
            "architecture",
            "base_model",
            "license",
            "model_id",
            "parameter_count",
            "revision",
            "snapshot_files",
            "snapshot_tree_sha256",
            "version",
        },
        "semantic model fields differ",
    )
    _require(model.get("model_id") == EXPECTED_MODEL_ID, "semantic model identity is not approved")
    _require(model.get("revision") == EXPECTED_MODEL_REVISION, "semantic model revision is not approved")
    _require(MODEL_REVISION_RE.fullmatch(model["revision"]) is not None, "semantic model revision is invalid")
    _require(
        model.get("license") == "MIT"
        and model.get("architecture") == "XLMRobertaModel"
        and model.get("base_model") == "intfloat/multilingual-e5-large"
        and model.get("parameter_count") == 559_890_432
        and model.get("version") == "2.0",
        "semantic model metadata differs",
    )
    _require(
        embedding
        == {
            "dimension": EXPECTED_DIMENSION,
            "max_input_tokens": 512,
            "minimum_cosine_score": EXPECTED_MINIMUM_COSINE_SCORE,
            "normalization": "l2",
            "passage_prefix": "passage: ",
            "pooling": "attention_mask_mean",
            "query_normalizer": {
                "component": "a1_eastern_armenian_latin_normalizer",
                "contract_version": "2.0.0",
                "minimum_signal_count": 2,
                "mode": "deterministic_eastern_armenian_domain_safe_v2",
                "strong_signal_required": True,
                "third_party_runtime_dependency": False,
                "tracked_source": "rag/engine/ate2_semantic_retrieval.py",
            },
            "query_prefix": "query: ",
        },
        "semantic embedding contract differs",
    )
    files = model.get("snapshot_files")
    _require(isinstance(files, list) and files, "semantic snapshot file list is invalid")
    paths: list[str] = []
    for item in files:
        _require(isinstance(item, dict) and set(item) == {"path", "sha256", "size"}, "semantic snapshot file entry is invalid")
        file_path = item["path"]
        _require(
            isinstance(file_path, str)
            and file_path
            and not file_path.startswith("/")
            and ".." not in Path(file_path).parts,
            "semantic snapshot path is invalid",
        )
        _require(isinstance(item["size"], int) and not isinstance(item["size"], bool) and item["size"] > 0, "semantic snapshot size is invalid")
        _require(isinstance(item["sha256"], str) and SHA256_RE.fullmatch(item["sha256"]) is not None, "semantic snapshot hash is invalid")
        paths.append(file_path)
    _require(paths == sorted(set(paths)), "semantic snapshot files are not uniquely sorted")
    _require(model.get("snapshot_tree_sha256") == _snapshot_tree_digest(files), "semantic snapshot tree hash differs")
    _require(
        model["snapshot_tree_sha256"] == EXPECTED_MODEL_SNAPSHOT_TREE_SHA256,
        "semantic snapshot tree identity differs",
    )
    _require(
        runtime
        == {
            "device": "cpu",
            "huggingface_hub": "0.34.4",
            "local_files_only": True,
            "safetensors": "0.6.2",
            "tokenizers": "0.21.4",
            "torch": "2.7.1+cpu",
            "transformers": "4.55.3",
            "trust_remote_code": False,
        },
        "semantic runtime dependency contract differs",
    )
    _require(
        controls
        == {
            "authority_gates_run_after_retrieval": True,
            "customer_production_enabled": False,
            "domain_evaluation_status": "frozen_full_domain_development_benchmark_required",
            "fallback_policy": "explicit_lexical_mode_only_no_silent_model_substitution",
            "minimum_cosine_score_status": "locked_runtime_floor_must_pass_full_domain_benchmark",
            "model_can_generate_answers": False,
            "production_provider_tuple_signed": False,
            "runtime_architecture_certifications": [],
            "semantic_role": "candidate_generation_and_ranking_only",
        },
        "semantic release controls differ",
    )
    return lock, lock_sha256


def verify_model_snapshot(model_dir: Path, lock: dict[str, Any]) -> str:
    model_dir = model_dir.expanduser()
    _require(model_dir.is_absolute(), "semantic model directory must be absolute")
    try:
        root_info = os.lstat(model_dir)
    except OSError as exc:
        raise SemanticContractError("semantic model directory is unavailable") from exc
    _require(
        stat.S_ISDIR(root_info.st_mode)
        and not stat.S_ISLNK(root_info.st_mode)
        and stat.S_IMODE(root_info.st_mode) & 0o022 == 0
        and model_dir.resolve(strict=True) == model_dir,
        "semantic model directory is unsafe",
    )
    expected = {item["path"]: item for item in lock["model"]["snapshot_files"]}
    actual: set[str] = set()
    for candidate in model_dir.rglob("*"):
        relative = candidate.relative_to(model_dir).as_posix()
        info = os.lstat(candidate)
        _require(not stat.S_ISLNK(info.st_mode), "semantic model snapshot contains a symlink")
        if stat.S_ISDIR(info.st_mode):
            _require(
                stat.S_IMODE(info.st_mode) & 0o022 == 0,
                "semantic model snapshot contains a writable directory",
            )
            continue
        _require(stat.S_ISREG(info.st_mode), "semantic model snapshot contains an unsafe object")
        _require(stat.S_IMODE(info.st_mode) & 0o022 == 0, "semantic model snapshot is group or world writable")
        actual.add(relative)
    _require(actual == set(expected), "semantic model snapshot file set differs")
    for relative, item in expected.items():
        candidate = model_dir / relative
        _require(candidate.stat().st_size == item["size"], "semantic model snapshot size differs")
        _require(_sha256_file(candidate) == item["sha256"], "semantic model snapshot hash differs")
    return lock["model"]["snapshot_tree_sha256"]


def _transliterate_eastern_armenian_word(word: str) -> str:
    lowered = word.casefold()
    if lowered == "e":
        return "է"
    if lowered == "ev":
        return "և"
    prefix = ""
    for candidate, replacement in EASTERN_ARMENIAN_PREFIXES:
        if lowered.startswith(candidate):
            prefix = replacement
            lowered = lowered[len(candidate) :]
            break
    output: list[str] = [prefix]
    offset = 0
    while offset < len(lowered):
        if lowered[offset] == "y":
            previous = lowered[offset - 1] if offset else ""
            output.append("ը" if offset == len(lowered) - 1 and previous not in "aeiouy" else "յ")
            offset += 1
            continue
        for candidate, replacement in EASTERN_ARMENIAN_SEQUENCES:
            if lowered.startswith(candidate, offset):
                output.append(replacement)
                offset += len(candidate)
                break
        else:
            replacement = EASTERN_ARMENIAN_LETTERS.get(lowered[offset])
            _require(replacement is not None, "Eastern Armenian transliteration encountered an invalid letter")
            output.append(replacement)
            offset += 1
    return "".join(output)


def normalize_transliterated_armenian_query(query: str) -> tuple[str, bool]:
    """Conservatively normalize likely Eastern Armenian Latin input before embedding."""

    if ARMENIAN_RE.search(query) or len(LATIN_RE.findall(query)) < 3:
        return query, False
    words = [word.casefold() for word in LATIN_WORD_RE.findall(query)]
    strong = sum(
        word in TRANSLITERATION_STRONG_WORDS
        or any(word.startswith(prefix) for prefix in TRANSLITERATION_STRONG_PREFIXES)
        for word in words
    )
    secondary = sum(TRANSLITERATION_SECONDARY_RE.search(word) is not None for word in words)
    if strong < 1 or strong + secondary < 2:
        return query, False
    def replace(match: re.Match[str]) -> str:
        word = match.group()
        if word.casefold() in PRESERVED_LATIN_TERMS or (len(word) >= 2 and word.isupper()):
            return word
        return _transliterate_eastern_armenian_word(word)

    normalized = LATIN_WORD_RE.sub(replace, query)
    _require(
        isinstance(normalized, str)
        and normalized != query
        and ARMENIAN_RE.search(normalized) is not None
        and len(normalized) <= MAX_QUERY_CHARS,
        "Armenian query normalization failed",
    )
    return normalized, True


def _normalized_vector(values: Sequence[Any], *, dimension: int) -> list[float]:
    _require(len(values) == dimension, "semantic embedding dimension differs")
    vector: list[float] = []
    for value in values:
        _require(isinstance(value, (int, float)) and not isinstance(value, bool), "semantic embedding value is invalid")
        number = float(value)
        _require(math.isfinite(number), "semantic embedding is non-finite")
        vector.append(number)
    norm = math.sqrt(sum(number * number for number in vector))
    _require(abs(norm - 1.0) <= 1e-3, "semantic embedding is not L2 normalized")
    return vector


def _vector_blob(values: Sequence[Any], *, dimension: int) -> bytes:
    normalized = _normalized_vector(values, dimension=dimension)
    return struct.pack(f"<{dimension}f", *normalized)


def _decode_vector(blob: bytes, *, dimension: int) -> tuple[float, ...]:
    _require(len(blob) == dimension * 4, "semantic vector byte length differs")
    values = struct.unpack(f"<{dimension}f", blob)
    _normalized_vector(values, dimension=dimension)
    return values


def _passage(document: Any) -> str:
    tags = " ".join(document.tags)
    passage = f"{document.title}\n{document.text}\n{tags}".strip()
    _require(len(passage) <= MAX_PASSAGE_CHARS and "\x00" not in passage, "semantic passage is too large or invalid")
    return passage


def create_semantic_index(
    path: Path,
    documents: Iterable[Any],
    *,
    corpus_sha256: str,
    model_lock_path: Path,
    embedder: EmbeddingProvider,
    batch_size: int = 8,
) -> dict[str, Any]:
    _require(SHA256_RE.fullmatch(corpus_sha256) is not None, "semantic corpus hash is invalid")
    _require(isinstance(batch_size, int) and not isinstance(batch_size, bool) and 1 <= batch_size <= 64, "semantic batch size is invalid")
    lock, lock_sha256 = load_ate2_lock(model_lock_path)
    dimension = lock["embedding"]["dimension"]
    _require(
        embedder.model_id == lock["model"]["model_id"]
        and embedder.model_revision == lock["model"]["revision"]
        and embedder.dimension == dimension,
        "semantic embedder identity differs",
    )
    ordered = sorted(documents, key=lambda item: item.id)
    _require(
        ordered and len(ordered) <= MAX_DOCUMENTS and len({item.id for item in ordered}) == len(ordered),
        "semantic documents are empty, excessive, or duplicated",
    )
    rows: list[tuple[str, str, bytes]] = []
    for offset in range(0, len(ordered), batch_size):
        batch = ordered[offset : offset + batch_size]
        vectors = embedder.encode([_passage(document) for document in batch], role="passage")
        _require(len(vectors) == len(batch), "semantic embedding batch count differs")
        for document, vector in zip(batch, vectors, strict=True):
            _require(SAFE_ID_RE.fullmatch(document.id) is not None, "semantic document identity is invalid")
            _require(SHA256_RE.fullmatch(document.content_sha256) is not None, "semantic document content hash is invalid")
            rows.append((document.id, document.content_sha256, _vector_blob(vector, dimension=dimension)))
    row_identity = [[document_id, content_sha256, hashlib.sha256(blob).hexdigest()] for document_id, content_sha256, blob in rows]
    metadata = {
        "corpus_sha256": corpus_sha256,
        "dimension": dimension,
        "document_count": len(rows),
        "embedding_rows_sha256": _digest(row_identity),
        "model_id": lock["model"]["model_id"],
        "model_lock_sha256": lock_sha256,
        "model_revision": lock["model"]["revision"],
        "model_snapshot_tree_sha256": lock["model"]["snapshot_tree_sha256"],
        "minimum_cosine_score": lock["embedding"]["minimum_cosine_score"],
        "normalization": lock["embedding"]["normalization"],
        "passage_prefix": lock["embedding"]["passage_prefix"],
        "pooling": lock["embedding"]["pooling"],
        "query_prefix": lock["embedding"]["query_prefix"],
        "schema_version": 1,
    }
    path = path.expanduser()
    _require(path.is_absolute(), "semantic index target must be absolute")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    parent_info = os.lstat(path.parent)
    _require(
        stat.S_ISDIR(parent_info.st_mode)
        and not stat.S_ISLNK(parent_info.st_mode)
        and stat.S_IMODE(parent_info.st_mode) & 0o022 == 0,
        "semantic index parent is unsafe",
    )
    _require(not path.exists() and not path.is_symlink(), "semantic index target already exists or is symbolic")
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        with sqlite3.connect(temporary) as connection:
            connection.execute("PRAGMA journal_mode=DELETE")
            connection.execute("PRAGMA synchronous=FULL")
            connection.execute("CREATE TABLE semantic_metadata (key TEXT PRIMARY KEY, value_json TEXT NOT NULL)")
            connection.execute(
                "CREATE TABLE semantic_embeddings (document_id TEXT PRIMARY KEY, content_sha256 TEXT NOT NULL, vector BLOB NOT NULL)"
            )
            connection.executemany(
                "INSERT INTO semantic_metadata VALUES (?, ?)",
                [(key, json.dumps(value, ensure_ascii=False, sort_keys=True)) for key, value in sorted(metadata.items())],
            )
            connection.executemany("INSERT INTO semantic_embeddings VALUES (?, ?, ?)", rows)
            connection.commit()
            _require(connection.execute("PRAGMA integrity_check").fetchone() == ("ok",), "semantic index integrity check failed")
        os.chmod(temporary, 0o600)
        try:
            os.link(temporary, path, follow_symlinks=False)
        except OSError as exc:
            raise SemanticContractError("semantic index could not be published without overwrite") from exc
        temporary.unlink()
        directory_fd = os.open(path.parent, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        temporary.unlink(missing_ok=True)
    inspect_semantic_index(path, expected_corpus_sha256=corpus_sha256, expected_model_lock_sha256=lock_sha256)
    return metadata


def inspect_semantic_index(
    path: Path,
    *,
    expected_corpus_sha256: str = "",
    expected_model_lock_sha256: str = "",
) -> dict[str, Any]:
    try:
        info = os.lstat(path)
    except OSError as exc:
        raise SemanticContractError("semantic index is unavailable") from exc
    _require(
        stat.S_ISREG(info.st_mode)
        and not stat.S_ISLNK(info.st_mode)
        and info.st_size > 0
        and stat.S_IMODE(info.st_mode) == 0o600,
        "semantic index file is unsafe",
    )
    try:
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as connection:
            schema_rows = connection.execute(
                "SELECT type, name, tbl_name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type, name"
            ).fetchall()
            metadata_columns = connection.execute("PRAGMA table_info(semantic_metadata)").fetchall()
            embedding_columns = connection.execute("PRAGMA table_info(semantic_embeddings)").fetchall()
            metadata_rows = connection.execute("SELECT key, value_json FROM semantic_metadata ORDER BY key").fetchall()
            rows = connection.execute(
                "SELECT document_id, content_sha256, vector FROM semantic_embeddings ORDER BY document_id"
            ).fetchall()
            integrity = connection.execute("PRAGMA integrity_check").fetchone()
    except sqlite3.Error as exc:
        raise SemanticContractError("semantic index is invalid") from exc
    _require(
        schema_rows
        == [
            ("table", "semantic_embeddings", "semantic_embeddings"),
            ("table", "semantic_metadata", "semantic_metadata"),
        ]
        and metadata_columns
        == [
            (0, "key", "TEXT", 0, None, 1),
            (1, "value_json", "TEXT", 1, None, 0),
        ]
        and embedding_columns
        == [
            (0, "document_id", "TEXT", 0, None, 1),
            (1, "content_sha256", "TEXT", 1, None, 0),
            (2, "vector", "BLOB", 1, None, 0),
        ],
        "semantic index schema differs",
    )
    _require(integrity == ("ok",), "semantic index integrity check failed")
    try:
        metadata = {key: json.loads(value) for key, value in metadata_rows}
    except json.JSONDecodeError as exc:
        raise SemanticContractError("semantic index metadata is invalid") from exc
    expected_keys = {
        "corpus_sha256",
        "dimension",
        "document_count",
        "embedding_rows_sha256",
        "model_id",
        "model_lock_sha256",
        "model_revision",
        "model_snapshot_tree_sha256",
        "minimum_cosine_score",
        "normalization",
        "passage_prefix",
        "pooling",
        "query_prefix",
        "schema_version",
    }
    _require(set(metadata) == expected_keys, "semantic index metadata fields differ")
    _require(
        metadata["schema_version"] == 1
        and metadata["model_id"] == EXPECTED_MODEL_ID
        and metadata["model_revision"] == EXPECTED_MODEL_REVISION
        and metadata["dimension"] == EXPECTED_DIMENSION
        and metadata["minimum_cosine_score"] == EXPECTED_MINIMUM_COSINE_SCORE
        and metadata["normalization"] == "l2"
        and metadata["pooling"] == "attention_mask_mean"
        and metadata["model_snapshot_tree_sha256"] == EXPECTED_MODEL_SNAPSHOT_TREE_SHA256
        and {key: metadata[key] for key in EXPECTED_PREFIXES} == EXPECTED_PREFIXES,
        "semantic index contract differs",
    )
    _require(
        metadata["document_count"] == len(rows) and 0 < len(rows) <= MAX_DOCUMENTS,
        "semantic index document count differs",
    )
    _require(
        isinstance(metadata["corpus_sha256"], str)
        and SHA256_RE.fullmatch(metadata["corpus_sha256"]) is not None,
        "semantic index corpus hash is invalid",
    )
    _require(
        isinstance(metadata["model_lock_sha256"], str)
        and SHA256_RE.fullmatch(metadata["model_lock_sha256"]) is not None,
        "semantic model lock hash is invalid",
    )
    if expected_corpus_sha256:
        _require(metadata["corpus_sha256"] == expected_corpus_sha256, "semantic index corpus hash differs")
    if expected_model_lock_sha256:
        _require(metadata["model_lock_sha256"] == expected_model_lock_sha256, "semantic index model lock differs")
    identity: list[list[str]] = []
    seen: set[str] = set()
    for document_id, content_sha256, blob in rows:
        _require(SAFE_ID_RE.fullmatch(document_id) is not None and document_id not in seen, "semantic index document identity is invalid")
        _require(SHA256_RE.fullmatch(content_sha256) is not None, "semantic index content hash is invalid")
        _decode_vector(blob, dimension=metadata["dimension"])
        seen.add(document_id)
        identity.append([document_id, content_sha256, hashlib.sha256(blob).hexdigest()])
    _require(metadata["embedding_rows_sha256"] == _digest(identity), "semantic index embeddings differ")
    return metadata


class LocalATE2Embedder:
    """Offline CPU implementation matching the exact model-card pooling contract."""

    def __init__(self, model_dir: Path, lock_path: Path, *, expected_lock_sha256: str) -> None:
        self.lock, self.lock_sha256 = load_ate2_lock(lock_path, expected_sha256=expected_lock_sha256)
        verify_model_snapshot(model_dir, self.lock)
        self.model_dir = model_dir
        self.model_id = self.lock["model"]["model_id"]
        self.model_revision = self.lock["model"]["revision"]
        self.dimension = self.lock["embedding"]["dimension"]
        self._tokenizer: Any = None
        self._model: Any = None
        self._torch: Any = None

    def _load(self) -> None:
        if self._model is not None:
            return
        expected = self.lock["runtime"]
        for package, key in (
            ("torch", "torch"),
            ("transformers", "transformers"),
            ("safetensors", "safetensors"),
            ("tokenizers", "tokenizers"),
            ("huggingface-hub", "huggingface_hub"),
        ):
            try:
                version = importlib.metadata.version(package)
            except importlib.metadata.PackageNotFoundError as exc:
                raise SemanticContractError("semantic runtime dependency is unavailable") from exc
            _require(version == expected[key], "semantic runtime dependency version differs")
        try:
            torch = importlib.import_module("torch")
            transformers = importlib.import_module("transformers")
            tokenizer = transformers.AutoTokenizer.from_pretrained(
                self.model_dir,
                local_files_only=True,
                trust_remote_code=False,
            )
            model = transformers.AutoModel.from_pretrained(
                self.model_dir,
                local_files_only=True,
                trust_remote_code=False,
            )
        except Exception as exc:
            raise SemanticContractError("semantic model could not be loaded locally") from exc
        model.eval()
        self._torch = torch
        self._tokenizer = tokenizer
        self._model = model

    def encode(self, texts: Sequence[str], *, role: str) -> list[list[float]]:
        _require(role in {"query", "passage"} and texts and len(texts) <= 64, "semantic encoding request is invalid")
        _require(all(isinstance(text, str) and text.strip() and "\x00" not in text for text in texts), "semantic input text is invalid")
        self._load()
        prefix = self.lock["embedding"][f"{role}_prefix"]
        inputs = self._tokenizer(
            [prefix + text.strip() for text in texts],
            max_length=self.lock["embedding"]["max_input_tokens"],
            padding=True,
            truncation=True,
            return_tensors="pt",
        )
        with self._torch.inference_mode():
            outputs = self._model(**inputs)
            mask = inputs["attention_mask"].unsqueeze(-1).expand(outputs.last_hidden_state.size()).float()
            pooled = (outputs.last_hidden_state * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1e-9)
            normalized = self._torch.nn.functional.normalize(pooled, p=2, dim=1)
        vectors = normalized.detach().cpu().float().tolist()
        return [_normalized_vector(vector, dimension=self.dimension) for vector in vectors]


class SQLiteATE2SemanticRetriever:
    def __init__(
        self,
        index_path: Path,
        *,
        expected_index_sha256: str,
        model_dir: Path,
        model_lock_path: Path,
        expected_model_lock_sha256: str,
        embedder: EmbeddingProvider | None = None,
        query_normalizer: Callable[[str], tuple[str, bool]] | None = None,
    ) -> None:
        _require(SHA256_RE.fullmatch(expected_index_sha256) is not None, "semantic expected index hash is invalid")
        self.index_path = index_path.expanduser()
        self.expected_index_sha256 = expected_index_sha256
        self.model_dir = model_dir.expanduser()
        self.model_lock_path = model_lock_path.expanduser()
        self.lock, self.model_lock_sha256 = load_ate2_lock(
            self.model_lock_path,
            expected_sha256=expected_model_lock_sha256,
        )
        self._embedder = embedder
        self._query_normalizer = query_normalizer or normalize_transliterated_armenian_query
        self._runtime_embedder: EmbeddingProvider | None = None

    @property
    def model_identity(self) -> dict[str, Any]:
        return {
            "dimension": self.lock["embedding"]["dimension"],
            "model_id": self.lock["model"]["model_id"],
            "model_lock_sha256": self.model_lock_sha256,
            "model_revision": self.lock["model"]["revision"],
            "minimum_cosine_score": self.lock["embedding"]["minimum_cosine_score"],
            "query_normalizer": EXPECTED_QUERY_NORMALIZER,
        }

    @property
    def available(self) -> bool:
        try:
            if not self.index_path.is_absolute() or _sha256_file(self.index_path) != self.expected_index_sha256:
                return False
            inspect_semantic_index(self.index_path, expected_model_lock_sha256=self.model_lock_sha256)
            if self._embedder is None:
                if self._runtime_embedder is None:
                    self._runtime_embedder = LocalATE2Embedder(
                        self.model_dir,
                        self.model_lock_path,
                        expected_lock_sha256=self.model_lock_sha256,
                    )
            else:
                _require(
                    self._embedder.model_id == self.lock["model"]["model_id"]
                    and self._embedder.model_revision == self.lock["model"]["revision"]
                    and self._embedder.dimension == self.lock["embedding"]["dimension"],
                    "semantic embedder identity differs",
                )
        except (OSError, SemanticContractError):
            return False
        return True

    def binds_corpus(self, corpus_sha256: str) -> bool:
        try:
            metadata = inspect_semantic_index(
                self.index_path,
                expected_corpus_sha256=corpus_sha256,
                expected_model_lock_sha256=self.model_lock_sha256,
            )
        except SemanticContractError:
            return False
        return metadata["corpus_sha256"] == corpus_sha256

    def retrieve(self, query: str, *, corpus_sha256: str, limit: int) -> list[dict[str, Any]]:
        return self.score_candidates(
            query,
            corpus_sha256=corpus_sha256,
            limit=limit,
            minimum_score=self.lock["embedding"]["minimum_cosine_score"],
        )

    def score_candidates(
        self,
        query: str,
        *,
        corpus_sha256: str,
        limit: int,
        minimum_score: float = -1.0,
    ) -> list[dict[str, Any]]:
        """Return exact cosine-ranked candidates for offline threshold calibration."""
        _require(isinstance(query, str) and 0 < len(query.strip()) <= MAX_QUERY_CHARS and "\x00" not in query, "semantic query is invalid")
        _require(isinstance(limit, int) and not isinstance(limit, bool) and 1 <= limit <= MAX_RESULTS, "semantic result limit is invalid")
        _require(
            isinstance(minimum_score, (int, float))
            and not isinstance(minimum_score, bool)
            and math.isfinite(float(minimum_score))
            and -1.0 <= float(minimum_score) <= 1.0,
            "semantic calibration threshold is invalid",
        )
        _require(self.available and self.binds_corpus(corpus_sha256), "semantic retriever is unavailable")
        embedder = self._embedder or self._runtime_embedder
        _require(embedder is not None, "semantic embedder is unavailable")
        normalized_query, _normalized = self._query_normalizer(query.strip())
        query_vector = _normalized_vector(embedder.encode([normalized_query], role="query")[0], dimension=embedder.dimension)
        try:
            with sqlite3.connect(f"file:{self.index_path}?mode=ro", uri=True) as connection:
                rows = connection.execute(
                    "SELECT document_id, content_sha256, vector FROM semantic_embeddings ORDER BY document_id"
                ).fetchall()
        except sqlite3.Error as exc:
            raise SemanticContractError("semantic index query failed") from exc
        scored: list[dict[str, Any]] = []
        for document_id, content_sha256, blob in rows:
            vector = _decode_vector(blob, dimension=embedder.dimension)
            score = sum(left * right for left, right in zip(query_vector, vector, strict=True))
            _require(math.isfinite(score) and -1.0001 <= score <= 1.0001, "semantic score is invalid")
            if score >= float(minimum_score):
                scored.append(
                    {
                        "content_sha256": content_sha256,
                        "document_id": document_id,
                        "score": round(score, 8),
                    }
                )
        scored.sort(key=lambda item: (-item["score"], item["document_id"]))
        return scored[:limit]
