"""Curated legal and Armsoft provider adapters."""

from __future__ import annotations

import hashlib
import json
import os
import socket
import stat
import uuid
from pathlib import Path
from typing import Any, Protocol

from .canonical import strict_object
from .errors import ContractError, ProviderUnavailable

MAX_PROVIDER_RESPONSE = 2 * 1024 * 1024
ARMSOFT_ACTIONS = frozenset(
    {
        "reconcile",
        "supplier_balances",
        "sync_now",
        "sync_status",
        "trace_document",
        "trace_supplier",
        "unmapped_records",
    }
)


class LegalProvider(Protocol):
    @property
    def available(self) -> bool: ...

    def answer(self, question: str) -> dict[str, Any]: ...


class ArmsoftProvider(Protocol):
    @property
    def available(self) -> bool: ...

    def call(
        self,
        action: str,
        payload: dict[str, Any],
        *,
        actor_id: int,
        company_id: int,
    ) -> dict[str, Any]: ...


class UnavailableLegalProvider:
    available = False

    def answer(self, question: str) -> dict[str, Any]:
        del question
        raise ProviderUnavailable("legal RAG provider is unavailable")


class UnavailableArmsoftProvider:
    available = False

    def call(
        self,
        action: str,
        payload: dict[str, Any],
        *,
        actor_id: int,
        company_id: int,
    ) -> dict[str, Any]:
        del action, payload, actor_id, company_id
        raise ProviderUnavailable("Armsoft provider is unavailable")


class SQLiteLegalProvider:
    def __init__(
        self,
        database: Path,
        *,
        expected_corpus_sha256: str,
        expected_index_sha256: str,
        mode: str,
        semantic_retriever: Any | None = None,
    ) -> None:
        self.database = database.expanduser()
        self.expected_corpus_sha256 = expected_corpus_sha256
        self.expected_index_sha256 = expected_index_sha256
        self.mode = mode
        self.semantic_retriever = semantic_retriever

    def _index_sha256(self) -> str:
        digest = hashlib.sha256()
        try:
            with self.database.open("rb") as handle:
                for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                    digest.update(chunk)
        except OSError as exc:
            raise ProviderUnavailable("legal RAG provider is unavailable") from exc
        return digest.hexdigest()

    def _metadata(self) -> dict[str, Any]:
        from rag.engine.legal_rag_engine import CorpusContractError, inspect_index

        try:
            metadata = inspect_index(self.database)
        except CorpusContractError as exc:
            raise ProviderUnavailable("legal RAG provider is unavailable") from exc
        if metadata["corpus_sha256"] != self.expected_corpus_sha256:
            raise ProviderUnavailable("legal RAG provider is unavailable")
        if self.mode == "production" and (
            metadata["corpus_kind"] != "production" or metadata["production_approved"] is not True
        ):
            raise ProviderUnavailable("legal RAG provider is unavailable")
        if self.mode not in {"evaluation", "production"}:
            raise ProviderUnavailable("legal RAG provider is unavailable")
        if self.semantic_retriever is not None and (
            not self.semantic_retriever.available
            or not self.semantic_retriever.binds_corpus(metadata["corpus_sha256"])
        ):
            raise ProviderUnavailable("legal semantic retrieval is unavailable")
        return metadata

    @property
    def semantic_available(self) -> bool:
        return bool(self.semantic_retriever is not None and self.available)

    @property
    def semantic_model_identity(self) -> dict[str, Any]:
        if self.semantic_retriever is None:
            return {}
        return dict(self.semantic_retriever.model_identity)

    @property
    def available(self) -> bool:
        try:
            info = os.lstat(self.database)
        except OSError:
            return False
        if not (
            self.database.is_absolute()
            and stat.S_ISREG(info.st_mode)
            and not stat.S_ISLNK(info.st_mode)
            and stat.S_IMODE(info.st_mode) == 0o600
            and info.st_uid == os.geteuid()
        ):
            return False
        try:
            if self._index_sha256() != self.expected_index_sha256:
                return False
            self._metadata()
        except ProviderUnavailable:
            return False
        return True

    def answer(self, question: str) -> dict[str, Any]:
        if not self.available:
            raise ProviderUnavailable("legal RAG provider is unavailable")
        from rag.engine.ate2_semantic_retrieval import SemanticContractError
        from rag.engine.legal_rag_engine import CorpusContractError, answer

        try:
            result = answer(self.database, question, semantic_retriever=self.semantic_retriever)
        except (CorpusContractError, SemanticContractError) as exc:
            raise ProviderUnavailable("legal semantic retrieval is unavailable") from exc
        if not isinstance(result, dict):
            raise ContractError("legal RAG provider returned an invalid result")
        result["corpus_mode"] = self.mode
        return result


class ArmsoftGatewayProvider:
    def __init__(self, socket_path: Path, timeout: float = 15.0) -> None:
        self.socket_path = socket_path.expanduser()
        self.timeout = timeout

    @property
    def available(self) -> bool:
        try:
            parent = os.lstat(self.socket_path.parent)
            target = os.lstat(self.socket_path)
        except OSError:
            return False
        return bool(
            self.socket_path.is_absolute()
            and not self.socket_path.is_symlink()
            and stat.S_ISDIR(parent.st_mode)
            and not stat.S_ISLNK(parent.st_mode)
            and not stat.S_IMODE(parent.st_mode) & 0o027
            and stat.S_ISSOCK(target.st_mode)
            and not stat.S_ISLNK(target.st_mode)
            and not stat.S_IMODE(target.st_mode) & 0o007
        )

    @staticmethod
    def _read(connection: socket.socket) -> bytes:
        received = bytearray()
        while len(received) <= MAX_PROVIDER_RESPONSE:
            chunk = connection.recv(min(16_384, MAX_PROVIDER_RESPONSE + 1 - len(received)))
            if not chunk:
                break
            received.extend(chunk)
            if b"\n" in chunk:
                break
        line, separator, remainder = bytes(received).partition(b"\n")
        if not separator or remainder or len(line) > MAX_PROVIDER_RESPONSE:
            raise ContractError("Armsoft provider response framing is invalid")
        return line

    def call(
        self,
        action: str,
        payload: dict[str, Any],
        *,
        actor_id: int,
        company_id: int,
    ) -> dict[str, Any]:
        if action not in ARMSOFT_ACTIONS or not isinstance(payload, dict):
            raise ContractError("Armsoft provider action is invalid")
        if not self.available:
            raise ProviderUnavailable("Armsoft provider is unavailable")
        request_id = uuid.uuid4().hex
        request = {
            "protocol_version": 1,
            "request_id": request_id,
            "action": action,
            "actor_id": actor_id,
            "company_id": company_id,
            "payload": payload,
        }
        encoded = (json.dumps(request, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode(
            "utf-8"
        )
        if len(encoded) > 64 * 1024:
            raise ContractError("Armsoft provider request is too large")
        connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            connection.settimeout(self.timeout)
            connection.connect(str(self.socket_path))
            connection.sendall(encoded)
            raw = self._read(connection)
        except OSError as exc:
            raise ProviderUnavailable("Armsoft provider is unavailable") from exc
        finally:
            connection.close()
        try:
            response = json.loads(raw.decode("utf-8"), object_pairs_hook=strict_object)
        except (UnicodeError, json.JSONDecodeError, ValueError) as exc:
            raise ContractError("Armsoft provider response is invalid") from exc
        expected = {"protocol_version", "request_id", "ok", "result"}
        if not isinstance(response, dict) or not response.get("ok"):
            raise ContractError("Armsoft provider request was denied")
        if (
            set(response) != expected
            or response.get("protocol_version") != 1
            or response.get("request_id") != request_id
            or not isinstance(response.get("result"), dict)
        ):
            raise ContractError("Armsoft provider response identity is invalid")
        return response["result"]
