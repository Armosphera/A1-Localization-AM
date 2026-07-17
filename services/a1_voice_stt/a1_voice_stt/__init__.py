"""Local, fail-closed Armenian-first speech-to-text for A1 Suite."""

from .errors import VoiceSTTError
from .runner import TranscriptionResult, VoiceRunner

__all__ = ["TranscriptionResult", "VoiceRunner", "VoiceSTTError"]
