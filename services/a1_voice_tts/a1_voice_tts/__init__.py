"""Commercial-safe A1 voice TTS selection contract."""

from .contract import VoiceTTSError, load_selection, validate_selection

__all__ = ["VoiceTTSError", "load_selection", "validate_selection"]
