#!/usr/bin/env python3
"""Bounded, model-gated post-STT transcript validation.

The guard deliberately receives text, not audio, and never has an Odoo or
provider credential. A TensorFlow model may score a transcript, but it cannot
rewrite it or execute an action. The launcher decides whether a non-pass
result is advisory (shadow mode) or blocks the voice turn (enforce mode).

The model contract is intentionally small: a Keras ``.keras`` artifact accepts
one string input and returns one finite acceptance probability in [0, 1]. The
artifact must be supplied and hash-bound by deployment configuration.
"""

from __future__ import annotations

import hashlib
import math
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MAX_TEXT_BYTES = 8 * 1024
SUPPORTED_LANGUAGES = frozenset({"hy", "ru", "en", "ar"})
VALID_STATUSES = frozenset({"pass", "review", "blocked", "unavailable"})


class ModelLoadError(RuntimeError):
    """Raised when the configured TensorFlow artifact cannot be trusted."""


def _float_env(name: str, default: float) -> float:
    try:
        value = float(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        return default
    return value


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class GuardResult:
    status: str
    reason_codes: tuple[str, ...] = ()
    text_sha256: str = ""
    score: float | None = None
    model: str = ""
    model_sha256: str = ""

    def as_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "status": self.status,
            "reason_codes": list(self.reason_codes),
            "text_sha256": self.text_sha256,
            "model": self.model,
            "model_sha256": self.model_sha256,
        }
        if self.score is not None:
            result["score"] = self.score
        return result


class TensorFlowTextScorer:
    """Load and score the hash-bound Keras transcript model lazily."""

    def __init__(self, model_path: str, expected_sha256: str = ""):
        path = Path(model_path).expanduser()
        if not path.is_file():
            raise ModelLoadError("model artifact is not a regular file")
        actual_sha256 = sha256_file(path)
        expected = expected_sha256.strip().lower()
        if expected and actual_sha256 != expected:
            raise ModelLoadError("model artifact digest mismatch")
        if path.suffix.lower() not in {".keras", ".h5", ".hdf5"}:
            raise ModelLoadError("model artifact must be .keras or HDF5")
        try:
            import tensorflow as tf  # type: ignore[import-not-found]
        except Exception as error:  # noqa: BLE001 — report only a type
            raise ModelLoadError("tensorflow import failed") from error
        try:
            model = tf.keras.models.load_model(str(path), compile=False)
        except Exception as error:  # noqa: BLE001 — artifact is untrusted input
            raise ModelLoadError("tensorflow model load failed") from error
        if not callable(getattr(model, "predict", None)):
            raise ModelLoadError("tensorflow model has no predict method")
        self.path = path
        self.model = model
        self.model_sha256 = actual_sha256

    @property
    def name(self) -> str:
        return self.path.name

    def score(self, text: str) -> float:
        try:
            raw = self.model.predict([text], verbose=0)
            if isinstance(raw, (list, tuple)):
                if len(raw) != 1:
                    raise ValueError("model returned multiple outputs")
                raw = raw[0]
            if hasattr(raw, "reshape"):
                raw = raw.reshape(-1)
            if hasattr(raw, "size") and raw.size != 1:
                raise ValueError("model returned multiple scores")
            if hasattr(raw, "item"):
                raw = raw.item()
            value = float(raw)
        except Exception as error:  # noqa: BLE001 — caller fails closed
            raise ModelLoadError("tensorflow model inference failed") from error
        if not math.isfinite(value) or not 0.0 <= value <= 1.0:
            raise ModelLoadError("tensorflow model returned an invalid score")
        return value


class TranscriptGuard:
    """Evaluate text without persisting or mutating the transcript."""

    def __init__(
        self,
        scorer: TensorFlowTextScorer | Any | None = None,
        *,
        max_text_bytes: int = MAX_TEXT_BYTES,
        pass_threshold: float = 0.90,
        review_threshold: float = 0.65,
        model_name: str = "",
        model_sha256: str = "",
    ):
        if not 0.0 <= review_threshold <= pass_threshold <= 1.0:
            raise ValueError("thresholds must satisfy 0 <= review <= pass <= 1")
        self.scorer = scorer
        self.max_text_bytes = max_text_bytes
        self.pass_threshold = pass_threshold
        self.review_threshold = review_threshold
        self.model_name = model_name or getattr(scorer, "name", "")
        self.model_sha256 = model_sha256 or getattr(scorer, "model_sha256", "")

    @property
    def model_loaded(self) -> bool:
        return self.scorer is not None

    def metadata(self) -> dict[str, Any]:
        return {
            "model_loaded": self.model_loaded,
            "model": self.model_name,
            "model_sha256": self.model_sha256,
            "pass_threshold": self.pass_threshold,
            "review_threshold": self.review_threshold,
            "max_text_bytes": self.max_text_bytes,
        }

    def evaluate(self, text: str, language: str = "") -> GuardResult:
        if not isinstance(text, str):
            return GuardResult("blocked", ("text_not_string",))
        digest = sha256_text(text)
        if not text.strip():
            return GuardResult("blocked", ("empty_transcript",), digest,
                               model=self.model_name,
                               model_sha256=self.model_sha256)
        if len(text.encode("utf-8")) > self.max_text_bytes:
            return GuardResult("blocked", ("text_too_large",), digest,
                               model=self.model_name,
                               model_sha256=self.model_sha256)

        deterministic = []
        if "\ufffd" in text:
            deterministic.append("replacement_character")
        if language not in SUPPORTED_LANGUAGES:
            deterministic.append("unsupported_language")

        if self.scorer is None:
            return GuardResult("unavailable", ("model_unavailable", *deterministic),
                               digest, model=self.model_name,
                               model_sha256=self.model_sha256)
        try:
            score = float(self.scorer.score(text))
        except Exception:  # noqa: BLE001 — do not expose model internals
            return GuardResult("unavailable", ("model_inference_error",), digest,
                               model=self.model_name,
                               model_sha256=self.model_sha256)
        if not math.isfinite(score) or not 0.0 <= score <= 1.0:
            return GuardResult("unavailable", ("invalid_model_score",), digest,
                               model=self.model_name,
                               model_sha256=self.model_sha256)
        if deterministic:
            status = "review"
            reasons = tuple(deterministic)
        elif score >= self.pass_threshold:
            status = "pass"
            reasons = ()
        elif score >= self.review_threshold:
            status = "review"
            reasons = ("low_model_confidence",)
        else:
            status = "blocked"
            reasons = ("very_low_model_confidence",)
        return GuardResult(status, reasons, digest, round(score, 6),
                           self.model_name, self.model_sha256)


def build_guard_from_env() -> TranscriptGuard:
    model_path = os.environ.get("A1_STT_GUARD_MODEL_PATH", "").strip()
    scorer = None
    model_name = ""
    model_sha256 = ""
    if model_path:
        expected_sha256 = os.environ.get("A1_STT_GUARD_MODEL_SHA256", "").strip()
        if not expected_sha256:
            raise ModelLoadError("model artifact digest is required")
        scorer = TensorFlowTextScorer(
            model_path,
            expected_sha256,
        )
        model_name = scorer.name
        model_sha256 = scorer.model_sha256
    return TranscriptGuard(
        scorer,
        max_text_bytes=max(256, int(os.environ.get(
            "A1_STT_GUARD_MAX_TEXT_BYTES", str(MAX_TEXT_BYTES)))),
        pass_threshold=_float_env("A1_STT_GUARD_PASS_THRESHOLD", 0.90),
        review_threshold=_float_env("A1_STT_GUARD_REVIEW_THRESHOLD", 0.65),
        model_name=model_name,
        model_sha256=model_sha256,
    )


def unavailable_result(reason: str = "model_unavailable") -> GuardResult:
    return GuardResult("unavailable", (reason,))
