"""Commercial-safe A1 voice TTS selection and runtime contracts."""

from .benchmark import build_listening_packet, evaluate_review, load_benchmark
from .contract import VoiceTTSError, load_selection, validate_selection
from .linux_certification import (
    load_lock as load_linux_lock,
)
from .linux_certification import (
    runtime_tree_sha256 as linux_runtime_tree_sha256,
)
from .linux_certification import (
    validate_matrix_receipt as validate_linux_matrix_receipt,
)
from .normalization import armenian_integer_to_words, normalize_for_speech
from .runtime import (
    RuntimeManifest,
    SynthesisReceipt,
    SynthesisResult,
    TTSRuntime,
    VoiceRoute,
    load_runtime_manifest,
)

__all__ = [
    "RuntimeManifest",
    "SynthesisReceipt",
    "SynthesisResult",
    "TTSRuntime",
    "VoiceRoute",
    "VoiceTTSError",
    "armenian_integer_to_words",
    "build_listening_packet",
    "evaluate_review",
    "linux_runtime_tree_sha256",
    "load_benchmark",
    "load_linux_lock",
    "load_runtime_manifest",
    "load_selection",
    "normalize_for_speech",
    "validate_linux_matrix_receipt",
    "validate_selection",
]
