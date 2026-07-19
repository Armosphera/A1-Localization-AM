"""One governed WAV.am speech -> A1 Agent -> speech turn."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from .client import WavAmClient


class AgentResponse(Protocol):
    status: str
    summary: str

    def materialize(self) -> dict[str, Any]: ...


class Agent(Protocol):
    def handle(self, message: str, *, context: Any, locale: str | None = None) -> AgentResponse: ...


@dataclass(frozen=True)
class VoiceTurn:
    transcript: str
    language: str
    agent_response: dict[str, Any]
    audio: bytes
    audio_content_type: str
    input_audio_sha256: str
    output_audio_sha256: str

    def observation(self) -> dict[str, Any]:
        """Return the stable, audio-free observation suitable for audit and orchestration."""
        return {
            "status": self.agent_response["status"],
            "summary": self.agent_response["summary"],
            "next_actions": self.agent_response["next_actions"],
            "artifacts": {
                "input_audio_sha256": self.input_audio_sha256,
                "output_audio_sha256": self.output_audio_sha256,
                "audio_content_type": self.audio_content_type,
                "language": self.language,
                "provider": "wav.am",
            },
        }


class A1WavVoicePipeline:
    """WAV handles speech only; the governed A1 Agent remains the decision boundary."""

    def __init__(self, *, speech: WavAmClient, agent: Agent) -> None:
        self.speech = speech
        self.agent = agent

    def handle_turn(
        self,
        audio: bytes,
        *,
        context: Any,
        voice_id: str,
        classification: str = "synthetic",
    ) -> VoiceTurn:
        transcript = self.speech.transcribe(audio, classification=classification, language="hy")
        response = self.agent.handle(transcript.text, context=context, locale="hy_AM")
        materialized = response.materialize()
        spoken = self.speech.synthesize(response.summary, voice_id=voice_id, classification=classification)
        return VoiceTurn(
            transcript=transcript.text,
            language=transcript.language,
            agent_response=materialized,
            audio=spoken.audio,
            audio_content_type=spoken.content_type,
            input_audio_sha256=transcript.input_sha256,
            output_audio_sha256=spoken.output_sha256,
        )
