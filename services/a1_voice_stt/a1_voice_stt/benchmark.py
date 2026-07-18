"""Deterministic, content-minimized Armenian speech-quality evidence."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from .contract import canonical_json, identity_payload, parse_json_object, sha256_file, write_private_json
from .errors import VoiceSTTError

MAX_CONTRACT_BYTES = 128 * 1024
EXPECTED_CORPUS = {
    "audio_archive_sha256": "d881e8f14c602bafe8953f5770bd387c37cdc6bbef8188c7316dd468166bcb33",
    "audio_archive_size": 208_927_496,
    "corpus_id": "google-fleurs-hy-am-dev-70bb2e84",
    "dataset_repository": "google/fleurs",
    "license": "CC-BY-4.0",
    "required_sample_count": 395,
    "role": "public_cross_domain_read_speech",
    "sample_seed": "a1-fleurs-hy-am-v1",
    "snapshot_sha": "70bb2e84b976b7e960aa89f1c648e09c59f894dd",
    "split": "dev",
    "tsv_sha256": "7091af66bfa3c2954d9e04783a9ef1a7cff86bbaf56c0c6877e2287c5f22639b",
    "tsv_size": 368_752,
}
EXPECTED_PROFILES = [
    "armenian-whisper-large-v3-turbo-44df5fa4-f16",
    "whisper-large-v3-5359861c-f16",
]
CRITICAL_TOKEN = re.compile(
    r"(?<![\w])(?:[A-Za-z\u0531-\u0587]*\d[A-Za-z\u0531-\u0587\d.,/_-]*|[+-]?\d[\d\s\u00a0.,/%-]*)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class BenchmarkSample:
    sample_id: str
    filename: str
    reference: str
    audio_samples: int
    speaker_group: str

    @property
    def duration_seconds(self) -> float:
        return self.audio_samples / 16_000


@dataclass(frozen=True)
class PairScore:
    reference_words: int
    word_edits: int
    reference_characters: int
    character_edits: int
    exact_match: bool
    critical_reference_count: int
    critical_tokens_match: bool
    armenian_letter_ratio: float


class _BenchmarkSampleError(VoiceSTTError):
    """A content-free sample failure carrying only bounded timing and identities."""

    def __init__(
        self,
        code: str,
        *,
        elapsed_seconds: float,
        output_sha256: str | None = None,
        output_size: int | None = None,
    ):
        super().__init__(code)
        self.elapsed_seconds = elapsed_seconds
        self.output_sha256 = output_sha256
        self.output_size = output_size


def _read_regular(path: Path, *, code: str, maximum: int = MAX_CONTRACT_BYTES) -> bytes:
    try:
        metadata = path.lstat()
        raw = path.read_bytes()
    except OSError as exc:
        raise VoiceSTTError(code) from exc
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode) or not 0 < len(raw) <= maximum:
        raise VoiceSTTError(code)
    return raw


def load_benchmark_contract(path: Path, checksum_path: Path) -> tuple[dict[str, Any], str]:
    raw = _read_regular(path, code="benchmark_contract_unreadable")
    checksum_raw = _read_regular(checksum_path, code="benchmark_checksum_unreadable", maximum=256)
    try:
        checksum_text = checksum_raw.decode("ascii")
    except UnicodeError as exc:
        raise VoiceSTTError("benchmark_checksum_invalid") from exc
    actual = hashlib.sha256(raw).hexdigest()
    match = re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9_.-]+)\n", checksum_text)
    if match is None or match.group(1) != actual or match.group(2) != path.name:
        raise VoiceSTTError("benchmark_checksum_mismatch")
    contract = parse_json_object(raw, code="benchmark_contract_invalid")
    validate_benchmark_contract(contract)
    return contract, actual


def validate_benchmark_contract(contract: dict[str, Any]) -> None:
    if contract.get("schema_version") != 1 or contract.get("service") != "a1_voice_stt_benchmark":
        raise VoiceSTTError("benchmark_contract_schema_invalid")
    if contract.get("armenian_locale") != "hy-AM-eastern" or contract.get("normalization_version") != 1:
        raise VoiceSTTError("benchmark_locale_invalid")
    if contract.get("supported_profiles") != EXPECTED_PROFILES or contract.get("smoke_sample_count") != 24:
        raise VoiceSTTError("benchmark_profiles_invalid")
    public = contract.get("public_corpus")
    if not isinstance(public, dict):
        raise VoiceSTTError("benchmark_public_corpus_invalid")
    observed = {key: public.get(key) for key in EXPECTED_CORPUS}
    if observed != EXPECTED_CORPUS:
        raise VoiceSTTError("benchmark_public_corpus_invalid")
    if (
        not isinstance(public.get("maximum_wer"), (int, float))
        or isinstance(public.get("maximum_wer"), bool)
        or float(public["maximum_wer"]) > 0.2
        or not isinstance(public.get("maximum_cer"), (int, float))
        or isinstance(public.get("maximum_cer"), bool)
        or float(public["maximum_cer"]) > 0.06
        or not isinstance(public.get("minimum_exact_match_ratio"), (int, float))
        or float(public["minimum_exact_match_ratio"]) < 0.3
        or not isinstance(public.get("minimum_armenian_letter_ratio"), (int, float))
        or float(public["minimum_armenian_letter_ratio"]) < 0.98
    ):
        raise VoiceSTTError("benchmark_public_threshold_weakened")
    business = contract.get("business_corpus_gate")
    if not isinstance(business, dict) or business.get("status") != "required_not_versioned":
        raise VoiceSTTError("benchmark_business_gate_invalid")
    if (
        business.get("consent_and_retention_receipt_required") is not True
        or business.get("minimum_samples", 0) < 120
        or business.get("minimum_speakers", 0) < 8
        or float(business.get("maximum_wer", 1)) > 0.1
        or float(business.get("maximum_cer", 1)) > 0.025
        or business.get("maximum_critical_number_errors") != 0
        or business.get("critical_number_accuracy_minimum") != 1.0
        or business.get("document_id_accuracy_minimum") != 1.0
        or len(business.get("required_domains", [])) < 8
    ):
        raise VoiceSTTError("benchmark_business_gate_weakened")
    policy = contract.get("production_policy")
    if policy != {
        "automatic_promotion_allowed": False,
        "public_read_speech_can_satisfy_business_gate": False,
        "release_effect": "HOLD_UNTIL_BUSINESS_CORPUS_NATIVE_LINUX_AND_OWNER_APPROVAL",
        "requires_linux_amd64_and_arm64": True,
        "requires_owner_approval": True,
    }:
        raise VoiceSTTError("benchmark_production_policy_invalid")


def normalize_text(text: str) -> str:
    normalized = unicodedata.normalize("NFC", text).casefold()
    output: list[str] = []
    for character in normalized:
        category = unicodedata.category(character)
        if character.isalnum() or category.startswith("L") or category.startswith("M"):
            output.append(character)
        else:
            output.append(" ")
    return " ".join("".join(output).split())


def critical_tokens(text: str) -> tuple[str, ...]:
    normalized = unicodedata.normalize("NFKC", text).casefold()
    tokens: list[str] = []
    for match in CRITICAL_TOKEN.finditer(normalized):
        token = re.sub(r"[\s\u00a0]", "", match.group(0)).strip(".,/-")
        if token:
            tokens.append(token)
    return tuple(tokens)


def edit_distance(reference: Sequence[str], hypothesis: Sequence[str]) -> int:
    if len(reference) < len(hypothesis):
        reference, hypothesis = hypothesis, reference
    previous = list(range(len(hypothesis) + 1))
    for row, reference_value in enumerate(reference, start=1):
        current = [row]
        for column, hypothesis_value in enumerate(hypothesis, start=1):
            current.append(
                min(
                    current[-1] + 1,
                    previous[column] + 1,
                    previous[column - 1] + (reference_value != hypothesis_value),
                )
            )
        previous = current
    return previous[-1]


def score_pair(reference: str, hypothesis: str) -> PairScore:
    normalized_reference = normalize_text(reference)
    normalized_hypothesis = normalize_text(hypothesis)
    reference_words = normalized_reference.split()
    hypothesis_words = normalized_hypothesis.split()
    reference_characters = list(normalized_reference.replace(" ", ""))
    hypothesis_characters = list(normalized_hypothesis.replace(" ", ""))
    armenian = sum(1 for value in hypothesis_characters if "\u0531" <= value <= "\u0587" and value.isalpha())
    letters = sum(1 for value in hypothesis_characters if value.isalpha())
    reference_critical = critical_tokens(reference)
    hypothesis_critical = critical_tokens(hypothesis)
    return PairScore(
        reference_words=len(reference_words),
        word_edits=edit_distance(reference_words, hypothesis_words),
        reference_characters=len(reference_characters),
        character_edits=edit_distance(reference_characters, hypothesis_characters),
        exact_match=normalized_reference == normalized_hypothesis,
        critical_reference_count=len(reference_critical),
        critical_tokens_match=reference_critical == hypothesis_critical,
        armenian_letter_ratio=armenian / letters if letters else 0.0,
    )


def parse_fleurs_tsv(path: Path) -> list[BenchmarkSample]:
    raw = _read_regular(path, code="benchmark_tsv_invalid", maximum=4 * 1024 * 1024)
    try:
        rows = csv.reader(raw.decode("utf-8").splitlines(), delimiter="\t")
        samples: list[BenchmarkSample] = []
        filenames: set[str] = set()
        for row in rows:
            if len(row) != 7:
                raise VoiceSTTError("benchmark_tsv_shape_invalid")
            sample_id, filename, _raw_text, reference, _characters, audio_samples, speaker_group = row
            name = Path(filename)
            if (
                not sample_id.isdigit()
                or not filename
                or name.name != filename
                or name.suffix.casefold() != ".wav"
                or filename in filenames
                or not reference.strip()
                or not audio_samples.isdigit()
                or int(audio_samples) <= 0
                or speaker_group not in {"FEMALE", "MALE", "OTHER"}
            ):
                raise VoiceSTTError("benchmark_tsv_row_invalid")
            filenames.add(filename)
            samples.append(
                BenchmarkSample(
                    sample_id=sample_id,
                    filename=filename,
                    reference=reference,
                    audio_samples=int(audio_samples),
                    speaker_group=speaker_group,
                )
            )
    except UnicodeError as exc:
        raise VoiceSTTError("benchmark_tsv_invalid") from exc
    return samples


def select_samples(samples: list[BenchmarkSample], *, seed: str, limit: int) -> list[BenchmarkSample]:
    if limit < 0 or limit > len(samples):
        raise VoiceSTTError("benchmark_sample_limit_invalid")
    ordered = sorted(
        samples,
        key=lambda item: hashlib.sha256(f"{seed}\0{item.filename}".encode()).hexdigest(),
    )
    return ordered if limit == 0 else ordered[:limit]


def verify_public_corpus(
    contract: dict[str, Any],
    *,
    tsv_path: Path,
    audio_archive: Path,
    audio_root: Path,
) -> list[BenchmarkSample]:
    public = contract["public_corpus"]
    for path, expected_size, expected_hash, code in (
        (tsv_path, public["tsv_size"], public["tsv_sha256"], "benchmark_tsv_identity_mismatch"),
        (
            audio_archive,
            public["audio_archive_size"],
            public["audio_archive_sha256"],
            "benchmark_audio_archive_identity_mismatch",
        ),
    ):
        try:
            metadata = path.lstat()
        except OSError as exc:
            raise VoiceSTTError(code) from exc
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
            raise VoiceSTTError(code)
        if metadata.st_size != expected_size or sha256_file(path) != expected_hash:
            raise VoiceSTTError(code)
    samples = parse_fleurs_tsv(tsv_path)
    if len(samples) != public["required_sample_count"]:
        raise VoiceSTTError("benchmark_sample_count_mismatch")
    try:
        root_metadata = audio_root.lstat()
    except OSError as exc:
        raise VoiceSTTError("benchmark_audio_root_invalid") from exc
    if stat.S_ISLNK(root_metadata.st_mode) or not stat.S_ISDIR(root_metadata.st_mode):
        raise VoiceSTTError("benchmark_audio_root_invalid")
    expected_names = {sample.filename for sample in samples}
    observed_names: set[str] = set()
    try:
        for path in audio_root.iterdir():
            metadata = path.lstat()
            if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode) or path.suffix.casefold() != ".wav":
                raise VoiceSTTError("benchmark_audio_file_invalid")
            observed_names.add(path.name)
    except OSError as exc:
        raise VoiceSTTError("benchmark_audio_root_invalid") from exc
    if observed_names != expected_names:
        raise VoiceSTTError("benchmark_audio_set_mismatch")
    return samples


def _decode_whisper_json(path: Path) -> tuple[str, str]:
    raw = _read_regular(path, code="benchmark_engine_output_invalid", maximum=2 * 1024 * 1024)
    payload = parse_json_object(raw, code="benchmark_engine_output_invalid")
    result = payload.get("result")
    transcription = payload.get("transcription")
    if not isinstance(result, dict) or not isinstance(transcription, list) or not transcription:
        raise VoiceSTTError("benchmark_engine_output_invalid")
    language = result.get("language")
    if language != "hy":
        raise VoiceSTTError("benchmark_engine_language_invalid")
    parts: list[str] = []
    for segment in transcription:
        if not isinstance(segment, dict) or not isinstance(segment.get("text"), str):
            raise VoiceSTTError("benchmark_engine_output_invalid")
        parts.append(segment["text"])
    text = unicodedata.normalize("NFC", "".join(parts)).strip()
    if not text or len(text) > 100_000 or "\ufffd" in text:
        raise VoiceSTTError("benchmark_engine_output_invalid")
    return text, language


def _bounded_output_identity(path: Path) -> tuple[str | None, int | None]:
    try:
        metadata = path.lstat()
    except OSError:
        return None, None
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode) or metadata.st_size > 2 * 1024 * 1024:
        return None, metadata.st_size
    try:
        return sha256_file(path), metadata.st_size
    except VoiceSTTError:
        return None, metadata.st_size


def _validate_private_outputs(details_output: Path, receipt_output: Path) -> None:
    if details_output == receipt_output or not details_output.is_absolute() or not receipt_output.is_absolute():
        raise VoiceSTTError("benchmark_output_invalid")
    for path in (details_output, receipt_output):
        try:
            parent = path.parent.lstat()
        except OSError as exc:
            raise VoiceSTTError("private_output_parent_invalid") from exc
        if (
            stat.S_ISLNK(parent.st_mode)
            or not stat.S_ISDIR(parent.st_mode)
            or stat.S_IMODE(parent.st_mode) & 0o077
            or path.exists()
            or path.is_symlink()
        ):
            raise VoiceSTTError("benchmark_output_invalid")


def _copy_stable_audio(source: Path, destination: Path, *, expected_sha256: str) -> None:
    before = identity_payload(source)
    if before["sha256"] != expected_sha256:
        raise VoiceSTTError("benchmark_audio_changed")
    try:
        with source.open("rb") as source_handle, destination.open("xb") as destination_handle:
            shutil.copyfileobj(source_handle, destination_handle, length=1024 * 1024)
        destination.chmod(0o600)
    except OSError as exc:
        raise VoiceSTTError("benchmark_audio_copy_failed") from exc
    after = identity_payload(source)
    if before != after or sha256_file(destination) != expected_sha256:
        raise VoiceSTTError("benchmark_audio_changed")


def _run_sample(
    *,
    binary: Path,
    model: Path,
    audio: Path,
    output_directory: Path,
    threads: int,
    timeout_seconds: int,
) -> tuple[str, str, float]:
    output_base = output_directory / "result"
    command = [
        str(binary),
        "-m",
        str(model),
        "-f",
        str(audio),
        "-l",
        "hy",
        "-t",
        str(threads),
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
    started = time.monotonic()
    try:
        with (output_directory / "stdout").open("xb") as stdout, (output_directory / "stderr").open("xb") as stderr:
            completed = subprocess.run(
                command,
                cwd=output_directory,
                env={"HOME": str(output_directory), "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "PATH": "/usr/bin:/bin"},
                stdin=subprocess.DEVNULL,
                stdout=stdout,
                stderr=stderr,
                timeout=timeout_seconds,
                check=False,
                close_fds=True,
                start_new_session=True,
            )
    except subprocess.TimeoutExpired as exc:
        raise _BenchmarkSampleError(
            "benchmark_engine_timeout",
            elapsed_seconds=time.monotonic() - started,
        ) from exc
    except OSError as exc:
        raise _BenchmarkSampleError(
            "benchmark_engine_launch_failed",
            elapsed_seconds=time.monotonic() - started,
        ) from exc
    elapsed = time.monotonic() - started
    output = output_base.with_suffix(".json")
    output_sha256, output_size = _bounded_output_identity(output)
    if completed.returncode != 0:
        raise _BenchmarkSampleError(
            "benchmark_engine_failed",
            elapsed_seconds=elapsed,
            output_sha256=output_sha256,
            output_size=output_size,
        )
    try:
        text, language = _decode_whisper_json(output)
    except VoiceSTTError as exc:
        raise _BenchmarkSampleError(
            exc.code,
            elapsed_seconds=elapsed,
            output_sha256=output_sha256,
            output_size=output_size,
        ) from exc
    return text, language, elapsed


def _manifest_hash(rows: list[dict[str, Any]]) -> str:
    return hashlib.sha256("".join(canonical_json(row) for row in rows).encode()).hexdigest()


def run_public_benchmark(
    *,
    contract: dict[str, Any],
    contract_sha256: str,
    lock: dict[str, Any],
    lock_sha256: str,
    profile_id: str,
    binary: Path,
    model: Path,
    tsv_path: Path,
    audio_archive: Path,
    audio_root: Path,
    sample_limit: int,
    threads: int,
    timeout_seconds: int,
    details_output: Path,
    receipt_output: Path,
) -> dict[str, Any]:
    _validate_private_outputs(details_output, receipt_output)
    if profile_id not in contract["supported_profiles"]:
        raise VoiceSTTError("benchmark_profile_invalid")
    profiles = {profile["profile_id"]: profile for profile in lock["model_profiles"]}
    if profile_id not in profiles:
        raise VoiceSTTError("benchmark_profile_invalid")
    profile = profiles[profile_id]
    binary_identity = identity_payload(binary)
    model_identity = identity_payload(model)
    if model_identity["sha256"] != profile["runtime_sha256"] or model_identity["size"] != profile["runtime_size"]:
        raise VoiceSTTError("benchmark_model_identity_mismatch")
    if not os.access(binary, os.X_OK):
        raise VoiceSTTError("benchmark_binary_not_executable")
    if not 1 <= threads <= 64 or not 30 <= timeout_seconds <= 900:
        raise VoiceSTTError("benchmark_runtime_limit_invalid")
    samples = verify_public_corpus(
        contract,
        tsv_path=tsv_path,
        audio_archive=audio_archive,
        audio_root=audio_root,
    )
    selected = select_samples(samples, seed=contract["public_corpus"]["sample_seed"], limit=sample_limit)
    details: list[dict[str, Any]] = []
    manifest_rows: list[dict[str, Any]] = []
    total_word_edits = 0
    total_reference_words = 0
    total_character_edits = 0
    total_reference_characters = 0
    exact_matches = 0
    critical_samples = 0
    critical_errors = 0
    total_seconds = 0.0
    total_audio_seconds = 0.0
    minimum_armenian_ratio = 1.0
    failures = 0
    for sample in selected:
        audio = audio_root / sample.filename
        audio_sha256 = sha256_file(audio)
        reference_sha256 = hashlib.sha256(unicodedata.normalize("NFC", sample.reference).encode()).hexdigest()
        manifest_row = {
            "audio_sha256": audio_sha256,
            "filename_sha256": hashlib.sha256(sample.filename.encode()).hexdigest(),
            "reference_sha256": reference_sha256,
            "sample_id": sample.sample_id,
        }
        manifest_rows.append(manifest_row)
        row: dict[str, Any] = {**manifest_row, "duration_seconds": round(sample.duration_seconds, 6)}
        total_audio_seconds += sample.duration_seconds
        try:
            with tempfile.TemporaryDirectory(prefix="a1-stt-benchmark-", dir=receipt_output.parent) as temporary:
                stable_audio = Path(temporary) / "input.wav"
                _copy_stable_audio(audio, stable_audio, expected_sha256=audio_sha256)
                hypothesis, language, elapsed = _run_sample(
                    binary=binary,
                    model=model,
                    audio=stable_audio,
                    output_directory=Path(temporary),
                    threads=threads,
                    timeout_seconds=timeout_seconds,
                )
            score = score_pair(sample.reference, hypothesis)
            total_word_edits += score.word_edits
            total_reference_words += score.reference_words
            total_character_edits += score.character_edits
            total_reference_characters += score.reference_characters
            exact_matches += int(score.exact_match)
            critical_samples += int(score.critical_reference_count > 0)
            critical_errors += int(score.critical_reference_count > 0 and not score.critical_tokens_match)
            total_seconds += elapsed
            minimum_armenian_ratio = min(minimum_armenian_ratio, score.armenian_letter_ratio)
            row.update(
                {
                    "armenian_letter_ratio": round(score.armenian_letter_ratio, 8),
                    "character_edits": score.character_edits,
                    "critical_reference_count": score.critical_reference_count,
                    "critical_tokens_match": score.critical_tokens_match,
                    "detected_language": language,
                    "exact_match": score.exact_match,
                    "hypothesis_sha256": hashlib.sha256(unicodedata.normalize("NFC", hypothesis).encode()).hexdigest(),
                    "inference_seconds": round(elapsed, 6),
                    "reference_characters": score.reference_characters,
                    "reference_words": score.reference_words,
                    "status": "PASS",
                    "word_edits": score.word_edits,
                }
            )
        except VoiceSTTError as exc:
            failures += 1
            failure_score = score_pair(sample.reference, "")
            total_word_edits += failure_score.word_edits
            total_reference_words += failure_score.reference_words
            total_character_edits += failure_score.character_edits
            total_reference_characters += failure_score.reference_characters
            critical_samples += int(failure_score.critical_reference_count > 0)
            critical_errors += int(failure_score.critical_reference_count > 0)
            minimum_armenian_ratio = 0.0
            row.update(
                {
                    "armenian_letter_ratio": 0.0,
                    "character_edits": failure_score.character_edits,
                    "critical_reference_count": failure_score.critical_reference_count,
                    "critical_tokens_match": False,
                    "exact_match": False,
                    "failure_code": exc.code,
                    "reference_characters": failure_score.reference_characters,
                    "reference_words": failure_score.reference_words,
                    "status": "FAIL",
                    "word_edits": failure_score.word_edits,
                }
            )
            if isinstance(exc, _BenchmarkSampleError):
                total_seconds += exc.elapsed_seconds
                row["inference_seconds"] = round(exc.elapsed_seconds, 6)
                if exc.output_sha256 is not None:
                    row["engine_output_sha256"] = exc.output_sha256
                if exc.output_size is not None:
                    row["engine_output_size"] = exc.output_size
        details.append(row)
    sample_count = len(selected)
    wer = total_word_edits / total_reference_words if total_reference_words else 1.0
    cer = total_character_edits / total_reference_characters if total_reference_characters else 1.0
    exact_match_ratio = exact_matches / sample_count if sample_count else 0.0
    public = contract["public_corpus"]
    thresholds_pass = (
        failures == 0
        and wer <= public["maximum_wer"]
        and cer <= public["maximum_cer"]
        and exact_match_ratio >= public["minimum_exact_match_ratio"]
        and minimum_armenian_ratio >= public["minimum_armenian_letter_ratio"]
    )
    full_corpus = sample_count == public["required_sample_count"]
    status = (
        "PASS_PUBLIC_CORPUS_ONLY"
        if thresholds_pass and full_corpus
        else "PASS_DETERMINISTIC_SMOKE_ONLY"
        if thresholds_pass
        else "FAIL_PUBLIC_CORPUS_QUALITY"
    )
    details_payload = {
        "contract_sha256": contract_sha256,
        "profile_id": profile_id,
        "samples": details,
        "schema_version": 1,
        "status": status,
    }
    write_private_json(details_output, details_payload)
    receipt = {
        "artifacts": {
            "binary_sha256": binary_identity["sha256"],
            "binary_size": binary_identity["size"],
            "model_sha256": model_identity["sha256"],
            "model_size": model_identity["size"],
        },
        "benchmark_contract_sha256": contract_sha256,
        "corpus": {
            "audio_archive_sha256": public["audio_archive_sha256"],
            "corpus_id": public["corpus_id"],
            "full_corpus": full_corpus,
            "license": public["license"],
            "sample_count": sample_count,
            "selected_manifest_sha256": _manifest_hash(manifest_rows),
            "speaker_groups": sorted({sample.speaker_group for sample in selected}),
            "tsv_sha256": public["tsv_sha256"],
        },
        "details_sha256": sha256_file(details_output),
        "lock_sha256": lock_sha256,
        "metrics": {
            "armenian_letter_ratio_minimum": round(minimum_armenian_ratio, 8),
            "cer": round(cer, 8),
            "critical_error_count": critical_errors,
            "critical_sample_count": critical_samples,
            "engine_failure_count": failures,
            "exact_match_ratio": round(exact_match_ratio, 8),
            "real_time_factor": round(total_seconds / total_audio_seconds, 8) if total_audio_seconds else None,
            "total_audio_seconds": round(total_audio_seconds, 6),
            "total_inference_seconds": round(total_seconds, 6),
            "wer": round(wer, 8),
        },
        "production_gate_satisfied": False,
        "profile_id": profile_id,
        "release_effect": contract["production_policy"]["release_effect"],
        "runtime": {"threads": threads, "timeout_seconds": timeout_seconds},
        "schema_version": 1,
        "status": status,
    }
    write_private_json(receipt_output, receipt)
    return receipt


def compare_receipts(primary: dict[str, Any], fallback: dict[str, Any]) -> dict[str, Any]:
    if (
        primary.get("schema_version") != 1
        or fallback.get("schema_version") != 1
        or primary.get("profile_id") != EXPECTED_PROFILES[0]
        or fallback.get("profile_id") != EXPECTED_PROFILES[1]
        or primary.get("benchmark_contract_sha256") != fallback.get("benchmark_contract_sha256")
        or primary.get("lock_sha256") != fallback.get("lock_sha256")
        or primary.get("corpus") != fallback.get("corpus")
    ):
        raise VoiceSTTError("benchmark_receipts_not_comparable")
    primary_metrics = primary.get("metrics")
    fallback_metrics = fallback.get("metrics")
    if not isinstance(primary_metrics, dict) or not isinstance(fallback_metrics, dict):
        raise VoiceSTTError("benchmark_receipt_invalid")
    primary_quality_better = (
        primary_metrics["wer"] <= fallback_metrics["wer"]
        and primary_metrics["cer"] <= fallback_metrics["cer"]
        and primary_metrics.get("exact_match_ratio", 0.0) >= fallback_metrics.get("exact_match_ratio", 0.0)
    )
    has_engine_failures = (
        primary_metrics["engine_failure_count"] != 0 or fallback_metrics["engine_failure_count"] != 0
    )
    primary_selected = primary_quality_better and not has_engine_failures
    status = (
        "PASS_PRIMARY_OUTPERFORMS_FALLBACK"
        if primary_selected
        else "HOLD_COMPARISON_ENGINE_FAILURES"
        if has_engine_failures
        else "FAIL_PRIMARY_NOT_BETTER"
    )
    return {
        "benchmark_contract_sha256": primary["benchmark_contract_sha256"],
        "cer_delta_fallback_minus_primary": round(fallback_metrics["cer"] - primary_metrics["cer"], 8),
        "corpus": primary["corpus"],
        "lock_sha256": primary["lock_sha256"],
        "primary_profile_id": primary["profile_id"],
        "fallback_profile_id": fallback["profile_id"],
        "primary_quality_better": primary_quality_better,
        "primary_selected": primary_selected,
        "production_gate_satisfied": False,
        "release_effect": "HOLD_UNTIL_BUSINESS_CORPUS_NATIVE_LINUX_AND_OWNER_APPROVAL",
        "schema_version": 1,
        "status": status,
        "wer_delta_fallback_minus_primary": round(fallback_metrics["wer"] - primary_metrics["wer"], 8),
    }


def load_receipt(path: Path) -> dict[str, Any]:
    return parse_json_object(_read_regular(path, code="benchmark_receipt_invalid", maximum=2 * 1024 * 1024), code="benchmark_receipt_invalid")
