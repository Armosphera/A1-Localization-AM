"""Immutable-media transcription through the ordered Armenian-first chain."""

from __future__ import annotations

import json
import os
import resource
import shutil
import stat
import subprocess
import tempfile
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .contract import RuntimeApproval, load_approval, load_lock, parse_json_object, profile_map
from .errors import VoiceSTTError


@dataclass(frozen=True)
class TranscriptionResult:
    text: str
    provider_profile_id: str
    detected_language: str
    mean_token_probability: float


def _within(path: Path, roots: tuple[Path, ...]) -> bool:
    return any(path == root or root in path.parents for root in roots)


def _copy_media(path: Path, target: Path, *, approval: RuntimeApproval, controls: dict[str, Any]) -> None:
    if not path.is_absolute():
        raise VoiceSTTError("media_path_not_absolute")
    try:
        path_meta = path.lstat()
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise VoiceSTTError("media_unreadable") from exc
    if stat.S_ISLNK(path_meta.st_mode) or not stat.S_ISREG(path_meta.st_mode) or not _within(resolved, approval.media_roots):
        raise VoiceSTTError("media_boundary_invalid")
    extension = path.suffix.casefold()
    if extension not in controls["allowed_extensions"]:
        raise VoiceSTTError("media_extension_rejected")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        raise VoiceSTTError("media_unreadable") from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or (before.st_dev, before.st_ino) != (path_meta.st_dev, path_meta.st_ino)
            or before.st_nlink != 1
            or before.st_uid != os.geteuid()
            or stat.S_IMODE(before.st_mode) & 0o022
            or not controls["min_audio_bytes"] <= before.st_size <= controls["max_audio_bytes"]
        ):
            raise VoiceSTTError("media_metadata_rejected")
        header = os.pread(descriptor, 12, 0)
        expected_container = controls["extension_aliases"][extension]
        valid_container = {
            ".flac": header.startswith(b"fLaC"),
            ".mp3": header.startswith(b"ID3") or (len(header) >= 2 and header[0] == 0xFF and header[1] & 0xE0 == 0xE0),
            ".ogg": header.startswith(b"OggS"),
            ".wav": header.startswith(b"RIFF") and header[8:12] == b"WAVE",
        }[expected_container]
        if not valid_container:
            raise VoiceSTTError("media_container_rejected")
        with os.fdopen(os.dup(descriptor), "rb") as source, target.open("xb") as output:
            shutil.copyfileobj(source, output, length=1024 * 1024)
        target.chmod(0o600)
        after = os.fstat(descriptor)
        stable_before = (before.st_size, before.st_mtime_ns, before.st_ctime_ns, before.st_ino, before.st_dev)
        stable_after = (after.st_size, after.st_mtime_ns, after.st_ctime_ns, after.st_ino, after.st_dev)
        if stable_before != stable_after or target.stat().st_size != before.st_size:
            raise VoiceSTTError("media_changed_during_copy")
    finally:
        os.close(descriptor)


def _child_limits(max_output_bytes: int, timeout_seconds: int) -> None:
    os.umask(0o077)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_FSIZE, (max_output_bytes * 2, max_output_bytes * 2))
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
    resource.setrlimit(resource.RLIMIT_CPU, (timeout_seconds, timeout_seconds + 1))


def _safe_transcript(text: str, *, max_chars: int) -> str:
    normalized = unicodedata.normalize("NFC", text).strip()
    if not normalized or len(normalized) > max_chars:
        raise VoiceSTTError("transcript_length_invalid")
    for character in normalized:
        codepoint = ord(character)
        category = unicodedata.category(character)
        if character in "\n\t" or character.isdigit() or character.isspace():
            continue
        if (
            0x0020 <= codepoint <= 0x024F
            or 0x0400 <= codepoint <= 0x052F
            or 0x0530 <= codepoint <= 0x058F
            or 0x2000 <= codepoint <= 0x206F
            or 0x20A0 <= codepoint <= 0x20CF
        ) and category not in {"Cc", "Cf", "Cs", "Co", "Cn"}:
            continue
        raise VoiceSTTError("transcript_script_rejected")
    return normalized


def _parse_result(path: Path, *, profile: dict[str, Any], controls: dict[str, Any]) -> TranscriptionResult:
    try:
        metadata = path.lstat()
        raw = path.read_bytes()
    except OSError as exc:
        raise VoiceSTTError("transcript_output_missing") from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode) or not 0 < len(raw) <= controls["max_output_bytes"]:
        raise VoiceSTTError("transcript_output_invalid")
    payload = parse_json_object(raw, code="transcript_json_invalid")
    result = payload.get("result")
    segments = payload.get("transcription")
    if not isinstance(result, dict) or not isinstance(segments, list) or not segments:
        raise VoiceSTTError("transcript_shape_invalid")
    detected = result.get("language")
    if detected not in controls["allowed_result_languages"]:
        raise VoiceSTTError("transcript_language_rejected")
    text_parts: list[str] = []
    probabilities: list[float] = []
    for segment in segments:
        if not isinstance(segment, dict) or not isinstance(segment.get("text"), str):
            raise VoiceSTTError("transcript_shape_invalid")
        text_parts.append(segment["text"])
        tokens = segment.get("tokens")
        if not isinstance(tokens, list):
            raise VoiceSTTError("transcript_tokens_missing")
        for token in tokens:
            if not isinstance(token, dict):
                raise VoiceSTTError("transcript_tokens_invalid")
            token_text = token.get("text")
            probability = token.get("p")
            if (
                isinstance(token_text, str)
                and not token_text.startswith("<|")
                and isinstance(probability, (int, float))
                and not isinstance(probability, bool)
                and 0.0 <= float(probability) <= 1.0
            ):
                probabilities.append(float(probability))
    if not probabilities:
        raise VoiceSTTError("transcript_confidence_missing")
    text = _safe_transcript("".join(text_parts), max_chars=controls["max_transcript_chars"])
    mean_probability = sum(probabilities) / len(probabilities)
    if mean_probability < float(profile["acceptance"]["minimum_mean_token_probability"]):
        raise VoiceSTTError("transcript_confidence_low")
    if profile["role"] == "primary":
        armenian = sum(1 for character in text if 0x0530 <= ord(character) <= 0x058F and character.isalpha())
        non_armenian = sum(
            1
            for character in text
            if character.isalpha() and not 0x0530 <= ord(character) <= 0x058F
        )
        total_letters = armenian + non_armenian
        if (
            detected != "hy"
            or armenian < profile["acceptance"]["minimum_armenian_letters"]
            or (total_letters and non_armenian / total_letters > profile["acceptance"]["maximum_non_armenian_letter_ratio"])
        ):
            raise VoiceSTTError("armenian_primary_quality_gate_failed")
    return TranscriptionResult(
        text=text,
        provider_profile_id=profile["profile_id"],
        detected_language=detected,
        mean_token_probability=mean_probability,
    )


def _append_audit(path: Path | None, payload: dict[str, Any]) -> None:
    if path is None:
        return
    parent = path.parent
    try:
        parent_meta = parent.lstat()
    except OSError as exc:
        raise VoiceSTTError("audit_parent_invalid") from exc
    if stat.S_ISLNK(parent_meta.st_mode) or not stat.S_ISDIR(parent_meta.st_mode) or stat.S_IMODE(parent_meta.st_mode) & 0o077:
        raise VoiceSTTError("audit_parent_invalid")
    flags = (
        os.O_WRONLY
        | os.O_APPEND
        | os.O_CREAT
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_CLOEXEC", 0)
    )
    try:
        descriptor = os.open(path, flags, 0o600)
        metadata = os.fstat(descriptor)
        if (
            not stat.S_ISREG(metadata.st_mode)
            or metadata.st_nlink != 1
            or metadata.st_uid != os.geteuid()
            or stat.S_IMODE(metadata.st_mode) & 0o077
        ):
            os.close(descriptor)
            raise VoiceSTTError("audit_file_invalid")
        with os.fdopen(descriptor, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n")
    except VoiceSTTError:
        raise
    except OSError as exc:
        raise VoiceSTTError("audit_write_failed") from exc


class VoiceRunner:
    """Run the exact Armenian-primary and multilingual-fallback chain."""

    def __init__(
        self,
        *,
        lock_path: Path,
        checksum_path: Path,
        approval_path: Path,
        required_scope: str = "customer-production",
    ) -> None:
        self.lock, self.lock_sha256 = load_lock(lock_path, checksum_path)
        self.approval = load_approval(
            approval_path,
            lock=self.lock,
            lock_sha256=self.lock_sha256,
            required_scope=required_scope,
        )

    def _run_profile(
        self,
        profile: dict[str, Any],
        media: Path,
        output_base: Path,
        workdir: Path,
        *,
        decode_language: str,
    ) -> TranscriptionResult:
        controls = self.lock["runtime_controls"]
        output_json = output_base.with_suffix(".json")
        stdout_path = workdir / "engine.stdout"
        stderr_path = workdir / "engine.stderr"
        command = [
            str(self.approval.binary.path),
            "-m",
            str(self.approval.models[profile["profile_id"]].path),
            "-f",
            str(media),
            "-l",
            decode_language,
            "-bo",
            "5",
            "-bs",
            "5",
            "-tp",
            "0",
            "-nf",
            "-sns",
            "-np",
            "-nt",
            "-ojf",
            "-of",
            str(output_base),
        ]
        environment = {
            "HOME": str(workdir),
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "PATH": "/usr/bin:/bin",
            "TMPDIR": str(workdir),
        }
        try:
            with stdout_path.open("xb") as stdout, stderr_path.open("xb") as stderr:
                completed = subprocess.run(
                    command,
                    stdin=subprocess.DEVNULL,
                    stdout=stdout,
                    stderr=stderr,
                    env=environment,
                    cwd=workdir,
                    close_fds=True,
                    start_new_session=True,
                    timeout=controls["timeout_seconds"],
                    check=False,
                    preexec_fn=lambda: _child_limits(controls["max_output_bytes"], controls["timeout_seconds"]),
                )
        except subprocess.TimeoutExpired as exc:
            raise VoiceSTTError("engine_timeout") from exc
        except (OSError, subprocess.SubprocessError) as exc:
            raise VoiceSTTError("engine_launch_failed") from exc
        if completed.returncode != 0:
            raise VoiceSTTError("engine_failed")
        return _parse_result(output_json, profile=profile, controls=controls)

    def transcribe(self, media_path: Path, *, language_hint: str = "auto") -> TranscriptionResult:
        if language_hint not in {"auto", "hy", "ru", "ar", "en"}:
            raise VoiceSTTError("language_hint_invalid")
        profiles = profile_map(self.lock)
        provider_chain = self.lock["provider_chain"] if language_hint == "hy" else self.lock["provider_chain"][1:]
        failures: list[str] = []
        try:
            with tempfile.TemporaryDirectory(prefix="a1-voice-stt-") as temporary:
                workdir = Path(temporary)
                workdir.chmod(0o700)
                source_extension = media_path.suffix.casefold()
                normalized_extension = self.lock["runtime_controls"]["extension_aliases"].get(source_extension, "")
                copied = workdir / f"input{normalized_extension}"
                _copy_media(
                    media_path,
                    copied,
                    approval=self.approval,
                    controls=self.lock["runtime_controls"],
                )
                for index, profile_id in enumerate(provider_chain):
                    profile = profiles[profile_id]
                    decode_language = (
                        language_hint
                        if profile["role"] == "fallback" and language_hint in {"ru", "ar", "en"}
                        else profile["language"]
                    )
                    profile_dir = workdir / f"provider-{index}"
                    profile_dir.mkdir(mode=0o700)
                    try:
                        result = self._run_profile(
                            profile,
                            copied,
                            profile_dir / "result",
                            profile_dir,
                            decode_language=decode_language,
                        )
                    except VoiceSTTError as exc:
                        failures.append(exc.code)
                        continue
                    _append_audit(
                        self.approval.audit_log,
                        {
                            "at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                            "fallback_used": profile_id == self.lock["provider_chain"][1],
                            "language_hint": language_hint,
                            "profile_id": profile_id,
                            "status": "success",
                        },
                    )
                    return result
        except VoiceSTTError:
            raise
        except OSError as exc:
            raise VoiceSTTError("temporary_workspace_failed") from exc
        _append_audit(
            self.approval.audit_log,
            {
                "at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "failure_codes": failures,
                "language_hint": language_hint,
                "status": "failed",
            },
        )
        raise VoiceSTTError("provider_chain_exhausted")
