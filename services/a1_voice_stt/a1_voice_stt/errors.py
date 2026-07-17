"""Stable error codes for the A1 voice launcher."""

from __future__ import annotations


class VoiceSTTError(RuntimeError):
    """A bounded policy or runtime failure safe to expose without values."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code
