"""Deterministic model-off harness; never eligible as production evidence."""

from __future__ import annotations

from dataclasses import dataclass

from .canonical import digest
from .errors import ContractError


@dataclass(frozen=True)
class FakeAudio:
    language: str
    audio_sha256: str
    duration_ms: int
    production_evidence: bool = False


class FakeVoiceProvider:
    """Synthetic provider used to prove orchestration with every model disabled."""

    provider_id = "fake-model-off"
    production_eligible = False

    def synthesize(self, *, language: str, text: str) -> FakeAudio:
        if language not in {"hy", "ru", "en", "ar"} or not isinstance(text, str) or not text.strip():
            raise ContractError("fake_synthesis_input_invalid")
        return FakeAudio(
            language=language,
            audio_sha256=digest({"provider": self.provider_id, "language": language, "text": text}),
            duration_ms=max(160, min(4_000, len(text) * 35)),
        )
