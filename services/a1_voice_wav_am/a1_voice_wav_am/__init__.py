"""Approval-gated WAV.am adapter for A1 voice evaluation."""

from .client import (
    HttpRequest,
    HttpResponse,
    HttpsTransport,
    SpeechResult,
    TranscriptResult,
    WavAmClient,
)
from .contract import ApiContract, WavAmError, WavAmSettings, load_api_contract, preflight
from .pipeline import A1WavVoicePipeline, VoiceTurn

__all__ = [
    "ApiContract",
    "A1WavVoicePipeline",
    "HttpsTransport",
    "HttpRequest",
    "HttpResponse",
    "SpeechResult",
    "TranscriptResult",
    "VoiceTurn",
    "WavAmClient",
    "WavAmError",
    "WavAmSettings",
    "load_api_contract",
    "preflight",
]
