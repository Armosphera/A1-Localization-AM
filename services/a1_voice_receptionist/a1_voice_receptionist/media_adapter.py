"""Optional Pipecat/LiveKit media boundary for the A1 control plane."""

from __future__ import annotations

import importlib.metadata
from dataclasses import dataclass
from typing import Any

from .errors import ContractError

EXPECTED_PACKAGES = {
    "livekit": "1.1.13",
    "livekit-api": "1.2.0",
    "pipecat-ai": "1.5.0",
}
LANGUAGE_ENUMS = {
    "ar": "AR",
    "en": "EN",
    "hy": "HY_AM",
    "ru": "RU",
}


@dataclass(frozen=True)
class MediaRuntimeIdentity:
    package_versions: dict[str, str]
    supported_languages: tuple[str, ...]
    transport_class: str


class PipecatLiveKitAdapter:
    """Build media frames without granting the media layer A1 tool authority."""

    @staticmethod
    def _package_versions() -> dict[str, str]:
        versions: dict[str, str] = {}
        for package, expected in EXPECTED_PACKAGES.items():
            try:
                observed = importlib.metadata.version(package)
            except importlib.metadata.PackageNotFoundError as exc:
                raise ContractError("media_runtime_package_missing") from exc
            if observed != expected:
                raise ContractError("media_runtime_package_version_invalid")
            versions[package] = observed
        return versions

    @classmethod
    def runtime_identity(cls) -> MediaRuntimeIdentity:
        try:
            from livekit import rtc
            from pipecat.transports.livekit.transport import LiveKitTransport
        except (ImportError, ModuleNotFoundError) as exc:
            raise ContractError("media_runtime_import_failed") from exc
        if not hasattr(rtc, "Room") or LiveKitTransport.__name__ != "LiveKitTransport":
            raise ContractError("media_runtime_transport_invalid")
        return MediaRuntimeIdentity(
            package_versions=cls._package_versions(),
            supported_languages=tuple(sorted(LANGUAGE_ENUMS)),
            transport_class=f"{LiveKitTransport.__module__}.{LiveKitTransport.__name__}",
        )

    @staticmethod
    def transcription_frame(*, language: str, finalized: bool = True) -> Any:
        if language not in LANGUAGE_ENUMS:
            raise ContractError("media_language_unsupported")
        try:
            from pipecat.frames.frames import TranscriptionFrame
            from pipecat.transcriptions.language import Language
        except (ImportError, ModuleNotFoundError) as exc:
            raise ContractError("media_runtime_import_failed") from exc
        language_value = getattr(Language, LANGUAGE_ENUMS[language], None)
        if language_value is None or language_value.value not in {language, "hy-AM"}:
            raise ContractError("media_language_mapping_invalid")
        return TranscriptionFrame(
            text="a1-model-off-certification",
            user_id="a1-certification-user",
            timestamp="2026-07-19T00:00:00Z",
            language=language_value,
            finalized=finalized,
        )

    @staticmethod
    def interruption_frame() -> Any:
        try:
            from pipecat.frames.frames import InterruptionFrame
        except (ImportError, ModuleNotFoundError) as exc:
            raise ContractError("media_runtime_import_failed") from exc
        return InterruptionFrame()

    @staticmethod
    def end_frame() -> Any:
        try:
            from pipecat.frames.frames import EndFrame
        except (ImportError, ModuleNotFoundError) as exc:
            raise ContractError("media_runtime_import_failed") from exc
        return EndFrame(reason="model_off_certification")

    @classmethod
    def model_off_self_test(cls) -> dict[str, Any]:
        identity = cls.runtime_identity()
        frames = {language: cls.transcription_frame(language=language) for language in sorted(LANGUAGE_ENUMS)}
        if any(frame.finalized is not True for frame in frames.values()):
            raise ContractError("media_transcription_finalization_invalid")
        interruption = cls.interruption_frame()
        terminal = cls.end_frame()
        if interruption.__class__.__name__ != "InterruptionFrame" or terminal.__class__.__name__ != "EndFrame":
            raise ContractError("media_control_frame_invalid")
        return {
            "four_language_frames": sorted(frames),
            "interruption_frame": interruption.__class__.__name__,
            "package_versions": identity.package_versions,
            "terminal_frame": terminal.__class__.__name__,
            "transport_class": identity.transport_class,
        }


__all__ = ["EXPECTED_PACKAGES", "MediaRuntimeIdentity", "PipecatLiveKitAdapter"]
