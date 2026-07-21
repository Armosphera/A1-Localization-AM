#!/usr/bin/env python3
"""Build and validate Armenian overlays for the exact installed Odoo graph.

The tool deliberately works from Odoo's database-backed i18n exports.  It does
not edit Odoo or OCA source trees.  Runtime imports consume the generated
``i18n/overlays/<module>/hy.po`` files after the locked graph is installed.
"""

from __future__ import annotations

import argparse
import ast
import collections
import hashlib
import json
import re
import sys
import tarfile
from collections.abc import Iterable
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

SCHEMA_VERSION = 1
PRINTF_RE = re.compile(
    r"%%"
    r"|%\([^)]+\)[#0 +\-]?(?:\d+|\*)?(?:\.\d+)?[hlL]?[diouxXeEfFgGcrsa]"
    r"|%[#0 +\-]?(?:\d+|\*)?(?:\.\d+)?[hlL]?[diouxXeEfFgGcrsa](?![A-Za-z])"
)
BRACE_RE = re.compile(r"\{[A-Za-z_][A-Za-z0-9_]*(?:![rsa])?(?::[^{}]+)?\}")
TAG_RE = re.compile(r"</?([A-Za-z][A-Za-z0-9:_-]*)(?:\s[^>]*)?>")
ENTITY_RE = re.compile(r"&(?:[A-Za-z][A-Za-z0-9]+|#[0-9]+|#x[0-9A-Fa-f]+);")
RST_TOKEN_RE = re.compile(
    r"(?m:^[ \t]*\.\.[ \t]+(?:\|[A-Za-z0-9_-]+\|[ \t]+)?[A-Za-z][A-Za-z0-9_-]*::)"
    r"|(?m:^[ \t]*:[A-Za-z0-9_-]+:)"
    r"|(?<!\w):[A-Za-z][A-Za-z0-9_-]*:"
    r"|(?<![A-Za-z0-9_])\|[A-Za-z0-9_-]+\|(?![A-Za-z0-9_])"
    r"|sha256:[0-9a-f]{64}"
)
RST_DELIMITER_RE = re.compile(r"``|`|\\\*|\*\*|\*|__")
FIELD_RE = re.compile(r"^(msgctxt|msgid|msgid_plural|msgstr(?:\[(\d+)\])?)\s+(.*)$")
PROVENANCE_PREFIX = "A1 provenance: "
REVIEW_STATE_PREFIX = "A1 review-state: "
APPROVED_REVIEW_STATES = {"human_reviewed", "owner_reviewed_reference"}
SCOPE_EXACT = "exact"
SCOPE_SUBSET = "subset"
SCOPES = (SCOPE_EXACT, SCOPE_SUBSET)
MODULE_NAME_RE = re.compile(r"[a-z0-9_]+")
# Preserve the first H2-complete 129-module graph identity while removing the
# export clock from future builds. The value has no translation semantics.
CANONICAL_PO_TIMESTAMP = "2026-07-19 11:28+0000"
VOLATILE_PO_HEADERS = ("POT-Creation-Date", "PO-Revision-Date")
REFERENCE_PROVENANCE_WRAPPERS = (
    "reference-module-exact:",
    "reference-global-exact:",
)


class TranslationGraphError(RuntimeError):
    """Raised when an exact-graph artifact violates the release contract."""


@dataclass
class PoEntry:
    line: int = 0
    msgctxt: str = ""
    msgid: str = ""
    msgid_plural: str = ""
    msgstr: str = ""
    msgstr_plural: dict[int, str] = field(default_factory=dict)
    flags: set[str] = field(default_factory=set)
    references: list[str] = field(default_factory=list)
    extracted_comments: list[str] = field(default_factory=list)

    @property
    def identity(self) -> tuple[str, str, str]:
        return self.msgctxt, self.msgid, self.msgid_plural

    @property
    def key(self) -> str:
        return sha256_json(list(self.identity))

    @property
    def translated(self) -> bool:
        if "fuzzy" in self.flags:
            return False
        if self.msgid_plural:
            return set(self.msgstr_plural) == {0, 1} and all(value.strip() for value in self.msgstr_plural.values())
        return bool(self.msgstr.strip())

    @property
    def translation(self) -> tuple[str, tuple[tuple[int, str], ...]]:
        return self.msgstr, tuple(sorted(self.msgstr_plural.items()))


@dataclass(frozen=True)
class ReferenceCandidate:
    entry: PoEntry
    provenance: str
    review_state: str


def canonical_json(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def sha256_json(value: Any) -> str:
    return sha256_bytes(canonical_json(value))


def decode_po_string(raw: str, path: Path, line: int) -> str:
    try:
        value = ast.literal_eval(raw)
    except (SyntaxError, ValueError) as exc:
        raise TranslationGraphError(f"{path}:{line}: invalid PO string: {exc}") from exc
    if not isinstance(value, str):
        raise TranslationGraphError(f"{path}:{line}: PO value is not a string")
    return value


def parse_po(path: Path) -> list[PoEntry]:
    entries: list[PoEntry] = []
    current = PoEntry()
    active_field: tuple[str, int | None] | None = None
    pending_legacy_metadata = ""

    def has_content() -> bool:
        return bool(
            current.msgid
            or current.msgstr
            or current.msgid_plural
            or current.msgstr_plural
            or current.msgctxt
            or current.flags
            or current.references
            or current.extracted_comments
        )

    def flush() -> None:
        nonlocal current, active_field, pending_legacy_metadata
        if has_content() and current.msgid:
            entries.append(current)
        current = PoEntry()
        active_field = None
        pending_legacy_metadata = ""

    for line_number, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            flush()
            continue
        if line.startswith("#,"):
            current.flags.update(flag.strip() for flag in line[2:].split(","))
            continue
        if line.startswith("#:"):
            current.references.extend(line[2:].strip().split())
            continue
        if line.startswith("#."):
            current.extracted_comments.append(line[2:].strip())
            continue
        if line.startswith("# A1 provenance:"):
            value = line.removeprefix("# A1 provenance:").strip()
            if value:
                current.extracted_comments.append(PROVENANCE_PREFIX + value)
            else:
                pending_legacy_metadata = PROVENANCE_PREFIX
            continue
        if line.startswith("# A1 review-state:"):
            value = line.removeprefix("# A1 review-state:").strip()
            if value:
                current.extracted_comments.append(REVIEW_STATE_PREFIX + value)
            else:
                pending_legacy_metadata = REVIEW_STATE_PREFIX
            continue
        if pending_legacy_metadata and line.startswith("# "):
            current.extracted_comments.append(pending_legacy_metadata + line.removeprefix("# ").strip())
            pending_legacy_metadata = ""
            continue
        if line.startswith("#"):
            pending_legacy_metadata = ""
            continue

        match = FIELD_RE.match(line)
        if match:
            field_name, plural_index, raw_value = match.groups()
            if field_name == "msgid" and current.msgid:
                flush()
            if not current.line:
                current.line = line_number
            value = decode_po_string(raw_value, path, line_number)
            if field_name == "msgctxt":
                current.msgctxt = value
                active_field = (field_name, None)
            elif field_name == "msgid":
                current.msgid = value
                active_field = (field_name, None)
            elif field_name == "msgid_plural":
                current.msgid_plural = value
                active_field = (field_name, None)
            elif plural_index is not None:
                index = int(plural_index)
                current.msgstr_plural[index] = value
                active_field = ("msgstr_plural", index)
            else:
                current.msgstr = value
                active_field = ("msgstr", None)
            continue

        if line.startswith('"'):
            if active_field is None:
                # Header continuations are intentionally ignored.
                continue
            value = decode_po_string(line, path, line_number)
            field_name, plural_index = active_field
            if field_name == "msgstr_plural":
                assert plural_index is not None
                current.msgstr_plural[plural_index] = current.msgstr_plural.get(plural_index, "") + value
            else:
                setattr(current, field_name, getattr(current, field_name) + value)
            continue
        raise TranslationGraphError(f"{path}:{line_number}: unsupported PO syntax: {line[:80]}")
    flush()
    return entries


def load_unique_entries(path: Path) -> dict[tuple[str, str, str], PoEntry]:
    result: dict[tuple[str, str, str], PoEntry] = {}
    for entry in parse_po(path):
        if entry.identity in result:
            raise TranslationGraphError(f"{path}: duplicate source identity {entry.identity!r}")
        result[entry.identity] = entry
    return result


def _tokens(value: str) -> dict[str, collections.Counter[str]]:
    return {
        "printf": collections.Counter(PRINTF_RE.findall(value)),
        "brace": collections.Counter(BRACE_RE.findall(value)),
        "markup": collections.Counter(TAG_RE.findall(value)),
        "entity": collections.Counter(ENTITY_RE.findall(value)),
    }


def validate_text(source: str, target: str) -> list[str]:
    if not target.strip():
        return ["empty translation"]
    issues: list[str] = []
    source_tokens = _tokens(source)
    target_tokens = _tokens(target)
    for label in source_tokens:
        if source_tokens[label] != target_tokens[label]:
            issues.append(f"{label} mismatch")
    if RST_TOKEN_RE.search(source):
        if collections.Counter(RST_TOKEN_RE.findall(source)) != collections.Counter(RST_TOKEN_RE.findall(target)):
            issues.append("rst-token mismatch")
        if collections.Counter(RST_DELIMITER_RE.findall(source)) != collections.Counter(
            RST_DELIMITER_RE.findall(target)
        ):
            issues.append("rst-delimiter mismatch")
    if source.count("\n") != target.count("\n"):
        issues.append("newline-count mismatch")
    source_leading = source[: len(source) - len(source.lstrip())]
    target_leading = target[: len(target) - len(target.lstrip())]
    if source_leading != target_leading:
        issues.append("leading-whitespace mismatch")
    source_trailing = source[len(source.rstrip()) :]
    target_trailing = target[len(target.rstrip()) :]
    if source_trailing != target_trailing:
        issues.append("trailing-whitespace mismatch")
    return issues


def validate_translation(source: PoEntry, candidate: PoEntry) -> list[str]:
    if source.identity != candidate.identity:
        return ["source identity mismatch"]
    if "fuzzy" in candidate.flags:
        return ["fuzzy translation"]
    if source.msgid_plural:
        if set(candidate.msgstr_plural) != {0, 1}:
            return ["Armenian plural translation must contain forms 0 and 1"]
        return [
            *(f"plural[0] {item}" for item in validate_text(source.msgid, candidate.msgstr_plural[0])),
            *(f"plural[1] {item}" for item in validate_text(source.msgid_plural, candidate.msgstr_plural[1])),
        ]
    return validate_text(source.msgid, candidate.msgstr)


def _po_quote(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def write_overlay(
    path: Path,
    module: str,
    source_entries: Iterable[PoEntry],
    translations: dict[tuple[str, str, str], tuple[PoEntry, str, str]],
    source_hash: str,
) -> None:
    lines = [
        "# Armenian translation overlay for the exact A1 Suite installed graph.",
        f"# Module: {module}",
        'msgid ""',
        'msgstr ""',
        _po_quote("Project-Id-Version: Odoo Server 19.0\n"),
        _po_quote("Language: hy_AM\n"),
        _po_quote("MIME-Version: 1.0\n"),
        _po_quote("Content-Type: text/plain; charset=UTF-8\n"),
        _po_quote("Content-Transfer-Encoding: 8bit\n"),
        _po_quote("Plural-Forms: nplurals=2; plural=(n != 1);\n"),
        _po_quote(f"X-A1-Module: {module}\n"),
        _po_quote(f"X-A1-Source-POT-SHA256: {source_hash}\n"),
        "",
    ]
    for source in source_entries:
        lines.append(f"#. module: {module}")
        for comment in source.extracted_comments:
            if (
                comment.startswith("module:")
                or comment.startswith(PROVENANCE_PREFIX)
                or comment.startswith(REVIEW_STATE_PREFIX)
            ):
                continue
            lines.append(f"#. {comment}")
        translated = translations.get(source.identity)
        if translated:
            candidate, provenance, review_state = translated
            lines.append(f"#. {PROVENANCE_PREFIX}{provenance}")
            lines.append(f"#. {REVIEW_STATE_PREFIX}{review_state}")
        else:
            candidate = PoEntry()
        if source.references:
            lines.append("#: " + " ".join(source.references))
        if source.msgctxt:
            lines.append(f"msgctxt {_po_quote(source.msgctxt)}")
        lines.append(f"msgid {_po_quote(source.msgid)}")
        if source.msgid_plural:
            lines.append(f"msgid_plural {_po_quote(source.msgid_plural)}")
            lines.append(f"msgstr[0] {_po_quote(candidate.msgstr_plural.get(0, ''))}")
            lines.append(f"msgstr[1] {_po_quote(candidate.msgstr_plural.get(1, ''))}")
        else:
            lines.append(f"msgstr {_po_quote(candidate.msgstr)}")
        lines.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def write_empty_pot(path: Path, module: str) -> None:
    lines = [
        f"# Exact Odoo export recorded no translatable terms for {module}.",
        'msgid ""',
        'msgstr ""',
        _po_quote("Project-Id-Version: Odoo Server 19.0\n"),
        _po_quote("MIME-Version: 1.0\n"),
        _po_quote("Content-Type: text/plain; charset=UTF-8\n"),
        "",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def write_canonical_source_pot(source: Path, destination: Path) -> None:
    """Persist an Odoo POT without export-time-only header drift."""
    text = source.read_text(encoding="utf-8")
    for header in VOLATILE_PO_HEADERS:
        text = re.sub(
            rf'^"{re.escape(header)}: .*\\n"$',
            lambda _match, header=header: (f'"{header}: {CANONICAL_PO_TIMESTAMP}\\n"'),
            text,
            flags=re.MULTILINE,
        )
    destination.write_text(text, encoding="utf-8")


def archive_files(path: Path) -> dict[str, bytes]:
    result: dict[str, bytes] = {}
    try:
        with tarfile.open(path, "r:gz") as archive:
            for member in archive.getmembers():
                if not member.isfile():
                    continue
                member_path = PurePosixPath(member.name)
                if member_path.is_absolute() or ".." in member_path.parts:
                    raise TranslationGraphError(f"{path}: unsafe archive member {member.name!r}")
                stream = archive.extractfile(member)
                if stream is None:
                    raise TranslationGraphError(f"{path}: cannot read archive member {member.name!r}")
                result[str(member_path)] = stream.read()
    except (OSError, tarfile.TarError) as exc:
        raise TranslationGraphError(f"cannot read archive {path}: {exc}") from exc
    return result


def catalog_from_archive(files: dict[str, bytes], module: str, names: Iterable[str], work_dir: Path) -> Path | None:
    for name in names:
        key = f"{module}/i18n/{name}"
        payload = files.get(key)
        if payload is not None:
            path = work_dir / module / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
            return path
    return None


def load_modules(path: Path) -> list[str]:
    modules = [line.strip() for line in path.read_text(encoding="utf-8").splitlines()]
    if not modules or any(not module for module in modules):
        raise TranslationGraphError(f"{path}: installed module list is empty or malformed")
    if modules != sorted(set(modules)):
        raise TranslationGraphError(f"{path}: installed modules must be unique and sorted")
    if any(not MODULE_NAME_RE.fullmatch(module) for module in modules):
        raise TranslationGraphError(f"{path}: invalid module identifier")
    return modules


def _module_sequence(value: Any, label: str) -> list[str]:
    if (
        not isinstance(value, list)
        or not value
        or any(not isinstance(module, str) or not MODULE_NAME_RE.fullmatch(module) for module in value)
    ):
        raise TranslationGraphError(f"{label} must be a non-empty module list")
    if len(value) != len(set(value)):
        raise TranslationGraphError(f"{label} contains duplicate modules")
    return value


def install_phases(root: Path) -> list[tuple[str, list[str]]]:
    matrix_path = root / "data" / "governance" / "odoo_install_matrix_v0.8.json"
    try:
        matrix = json.loads(matrix_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise TranslationGraphError(f"cannot read install matrix {matrix_path}: {exc}") from exc
    if not isinstance(matrix, dict):
        raise TranslationGraphError("install matrix must be a mapping")
    install_order = _module_sequence(matrix.get("install_order"), "install_order")
    raw_phases = matrix.get("install_phases")
    if not isinstance(raw_phases, list) or not raw_phases:
        raise TranslationGraphError("install_phases must be a non-empty list")

    phases: list[tuple[str, list[str]]] = []
    seen_ids: set[str] = set()
    for index, phase in enumerate(raw_phases):
        if not isinstance(phase, dict):
            raise TranslationGraphError(f"install_phases[{index}] must be a mapping")
        phase_id = phase.get("id")
        if not isinstance(phase_id, str) or not MODULE_NAME_RE.fullmatch(phase_id) or phase_id in seen_ids:
            raise TranslationGraphError(f"install_phases[{index}] has an invalid or duplicate id")
        modules = _module_sequence(phase.get("modules"), f"install_phases[{index}].modules")
        phases.append((phase_id, modules))
        seen_ids.add(phase_id)

    flattened = [module for _phase_id, modules in phases for module in modules]
    if flattened != install_order:
        raise TranslationGraphError("install_phases must flatten exactly to install_order")
    if len(flattened) != len(set(flattened)):
        raise TranslationGraphError("install_phases contain duplicate modules")
    return phases


def _yaml_mapping(path: Path, label: str) -> dict[str, Any]:
    try:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise TranslationGraphError(f"cannot read {label} {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise TranslationGraphError(f"{label} must be a mapping")
    return value


def _addon_modules(path: Path) -> set[str]:
    if not path.is_dir():
        return set()
    return {manifest.parent.name for manifest in path.rglob("__manifest__.py")}


def validate_installed_profile(root: Path, modules_path: Path) -> dict[str, Any]:
    root = root.resolve()
    installed_list = load_modules(modules_path)
    installed = set(installed_list)
    phases = install_phases(root)
    expected_a1 = {module for _phase_id, modules in phases for module in modules}

    policy = _yaml_mapping(root / "release" / "module_policy.yml", "module policy")
    if policy.get("schema_version") != 1:
        raise TranslationGraphError("unsupported module-policy schema")
    pins = _yaml_mapping(root / "addons_oca" / "pins.yml", "OCA source lock")
    raw_pins = pins.get("certified_modules")
    if not isinstance(raw_pins, list) or not raw_pins:
        raise TranslationGraphError("OCA source lock has no certified_modules")

    tiers: dict[str, str] = {}
    for index, pin in enumerate(raw_pins):
        if not isinstance(pin, dict):
            raise TranslationGraphError(f"certified_modules[{index}] must be a mapping")
        module = pin.get("module")
        tier = pin.get("distribution_tier")
        if (
            not isinstance(module, str)
            or not MODULE_NAME_RE.fullmatch(module)
            or tier not in {"default", "optional", "held"}
            or module in tiers
        ):
            raise TranslationGraphError(f"certified_modules[{index}] has an invalid module or distribution tier")
        tiers[module] = tier

    a1_available = _addon_modules(root / "addons_a1")
    oca_available = _addon_modules(root / "addons_oca")
    default_oca = {module for module, tier in tiers.items() if tier == "default"}
    non_default_oca = set(tiers) - default_oca
    native_bridges = set(policy.get("native_valuation_bridges") or [])
    disabled = set(policy.get("disable_auto_install") or []) - native_bridges
    forbidden = set(policy.get("forbidden_oca_modules") or [])

    issues: list[str] = []
    missing_a1 = expected_a1 - installed
    if missing_a1:
        issues.append(f"missing required A1 modules={sorted(missing_a1)}")
    unexpected_a1 = (installed & a1_available) - expected_a1
    if unexpected_a1:
        issues.append(f"unexpected A1 modules={sorted(unexpected_a1)}")
    missing_default_oca = default_oca - installed
    if missing_default_oca:
        issues.append(f"missing default OCA modules={sorted(missing_default_oca)}")
    unexpected_oca = (installed & oca_available) - default_oca
    if unexpected_oca:
        issues.append(f"non-default or unpinned OCA modules={sorted(unexpected_oca)}")
    installed_non_default = installed & non_default_oca
    if installed_non_default:
        issues.append(f"optional or held OCA modules={sorted(installed_non_default)}")
    installed_disabled = installed & disabled
    if installed_disabled:
        issues.append(f"disabled auto-install modules={sorted(installed_disabled)}")
    installed_forbidden = installed & forbidden
    if installed_forbidden:
        issues.append(f"forbidden finance modules={sorted(installed_forbidden)}")

    allowed_accounting = policy.get("allowed_accounting_dependencies") or {}
    guarded_bridges = policy.get("guarded_native_bridges") or {}
    if not isinstance(allowed_accounting, dict) or not isinstance(guarded_bridges, dict):
        raise TranslationGraphError("module policy guard mappings must be mappings")
    for module, guard in {**allowed_accounting, **guarded_bridges}.items():
        if module in installed and guard not in installed:
            issues.append(f"{module} is installed without required guard {guard}")

    if issues:
        raise TranslationGraphError("installed profile is not release-safe: " + "; ".join(issues))
    return {
        "schema_version": 1,
        "installed_modules": len(installed_list),
        "required_a1_modules": len(expected_a1),
        "default_oca_modules": len(default_oca),
        "install_phases": [phase_id for phase_id, _modules in phases],
        "profile_safe": True,
    }


def module_origins(root: Path, modules: list[str]) -> dict[str, str]:
    a1 = {manifest.parent.name for manifest in (root / "addons_a1").glob("*/__manifest__.py")}
    oca: set[str] = set()
    oca_root = root / "addons_oca"
    if oca_root.is_dir():
        for manifest in oca_root.rglob("__manifest__.py"):
            oca.add(manifest.parent.name)
    return {module: "a1" if module in a1 else "oca" if module in oca else "odoo" for module in modules}


def _reference_catalogs(
    reference_root: Path | list[Path] | None,
) -> list[tuple[str, Path]]:
    if reference_root is None:
        return []
    roots = [reference_root] if isinstance(reference_root, Path) else reference_root
    catalogs: list[tuple[str, Path]] = []
    for root in roots:
        overlay_root = root / "i18n" / "overlays"
        catalogs.extend(sorted((path.parent.name, path) for path in overlay_root.glob("*/hy.po") if path.is_file()))
    return catalogs


def reference_memory(
    reference_root: Path | list[Path] | None,
) -> tuple[
    dict[str, dict[tuple[str, str, str], ReferenceCandidate]],
    dict[tuple[str, str, str], ReferenceCandidate],
    set[tuple[str, str, str]],
]:
    by_module: dict[str, dict[tuple[str, str, str], ReferenceCandidate]] = {}
    candidates: dict[
        tuple[str, str, str],
        dict[
            tuple[str, tuple[tuple[int, str], ...]],
            list[ReferenceCandidate],
        ],
    ] = {}
    for module, path in _reference_catalogs(reference_root):
        entries = load_unique_entries(path)
        module_candidates: dict[tuple[str, str, str], ReferenceCandidate] = {}
        for identity, entry in entries.items():
            provenance = _entry_metadata(entry, PROVENANCE_PREFIX, f"reference-module:{module}")
            review_state = _entry_metadata(entry, REVIEW_STATE_PREFIX, "existing_unreviewed")
            candidate = ReferenceCandidate(entry, provenance, review_state)
            module_candidates[identity] = candidate
            if not entry.translated:
                continue
            candidates.setdefault(identity, {}).setdefault(entry.translation, []).append(candidate)
        by_module[module] = module_candidates
    unambiguous: dict[tuple[str, str, str], ReferenceCandidate] = {}
    conflicts: set[tuple[str, str, str]] = set()
    for identity, translations in candidates.items():
        if len(translations) == 1:
            matching = next(iter(translations.values()))
            unambiguous[identity] = min(
                matching,
                key=lambda candidate: (
                    candidate.review_state not in APPROVED_REVIEW_STATES,
                    candidate.review_state,
                    candidate.provenance,
                ),
            )
        else:
            conflicts.add(identity)
    return by_module, unambiguous, conflicts


def _entry_metadata(entry: PoEntry, prefix: str, fallback: str) -> str:
    values = [
        comment.removeprefix(prefix).strip() for comment in entry.extracted_comments if comment.startswith(prefix)
    ]
    return values[0] if len(values) == 1 and values[0] else fallback


def _reference_option(
    candidate: ReferenceCandidate | None, fallback_provenance: str
) -> tuple[PoEntry | None, str, str]:
    if candidate is None:
        return None, fallback_provenance, "existing_unreviewed"
    provenance = candidate.provenance
    while True:
        for wrapper in REFERENCE_PROVENANCE_WRAPPERS:
            if provenance.startswith(wrapper):
                provenance = provenance.removeprefix(wrapper)
                break
        else:
            break
    provenance = provenance or "unknown-reference"
    return (
        candidate.entry,
        f"{fallback_provenance}:{provenance}",
        candidate.review_state,
    )


def _a1_candidate_order(
    current: PoEntry | None,
    module_reference: tuple[PoEntry | None, str, str],
    global_reference: tuple[PoEntry | None, str, str],
) -> list[tuple[PoEntry | None, str, str]]:
    """Preserve review only when the current A1 translation is unchanged."""
    references = [module_reference, global_reference]
    matching: list[tuple[PoEntry | None, str, str]] = []
    remaining: list[tuple[PoEntry | None, str, str]] = []
    for option in references:
        entry = option[0]
        if (
            current is not None
            and current.translated
            and entry is not None
            and entry.translated
            and entry.translation == current.translation
        ):
            matching.append(option)
        else:
            remaining.append(option)
    return [
        *matching,
        (current, "current-a1-module-catalog", "automated_qa_only"),
        *remaining,
    ]


def _candidate(
    source: PoEntry,
    candidates: Iterable[tuple[PoEntry | None, str, str]],
    rejected: list[dict[str, Any]],
    module: str,
) -> tuple[PoEntry, str, str] | None:
    for entry, provenance, review_state in candidates:
        if entry is None or not entry.translated:
            continue
        issues = validate_translation(source, entry)
        if not issues:
            return entry, provenance, review_state
        rejected.append(
            {
                "module": module,
                "identity_sha256": source.key,
                "provenance": provenance,
                "issues": issues,
            }
        )
    return None


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_json(payload))


def _clean_generated(root: Path) -> None:
    for directory, pattern in (
        (root / "i18n" / "exact_pot", "*.pot"),
        (root / "i18n" / "overlays", "*/hy.po"),
    ):
        if directory.is_dir():
            for path in directory.glob(pattern):
                path.unlink()


def build(args: argparse.Namespace) -> dict[str, Any]:
    root = args.root.resolve()
    modules = load_modules(args.modules)
    pot_files = archive_files(args.pot_archive)
    native_files = archive_files(args.native_archive)
    origins = module_origins(root, modules)
    reference_by_module, reference_global, reference_conflicts = reference_memory(args.reference_root)
    exact_pot = root / "i18n" / "exact_pot"
    overlays = root / "i18n" / "overlays"
    work = root / "i18n" / ".work"
    _clean_generated(root)
    work.mkdir(parents=True, exist_ok=True)

    module_records: dict[str, dict[str, Any]] = {}
    missing_rows: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    total_terms = translated_terms = 0
    provenance_totals: collections.Counter[str] = collections.Counter()

    for module in modules:
        source_temp = catalog_from_archive(pot_files, module, [f"{module}.pot"], work / "pot")
        source_path = exact_pot / f"{module}.pot"
        source_path.parent.mkdir(parents=True, exist_ok=True)
        if source_temp is None:
            source_export_state = "no_terms"
            write_empty_pot(source_path, module)
        else:
            source_export_state = "exported"
            write_canonical_source_pot(source_temp, source_path)
        source_entries = list(load_unique_entries(source_path).values())
        native_temp = catalog_from_archive(native_files, module, ["hy_AM.po", "hy.po"], work / "native")
        native = load_unique_entries(native_temp) if native_temp else {}
        current_a1_path = root / "addons_a1" / module / "i18n" / "hy.po"
        current_a1 = load_unique_entries(current_a1_path) if current_a1_path.is_file() else native
        exact_reference = reference_by_module.get(module, {})
        selected: dict[tuple[str, str, str], tuple[PoEntry, str, str]] = {}

        for source in source_entries:
            if origins[module] == "a1":
                order = _a1_candidate_order(
                    current_a1.get(source.identity),
                    _reference_option(
                        exact_reference.get(source.identity),
                        "reference-module-exact",
                    ),
                    _reference_option(
                        reference_global.get(source.identity),
                        "reference-global-exact",
                    ),
                )
            else:
                order = [
                    _reference_option(
                        exact_reference.get(source.identity),
                        "reference-module-exact",
                    ),
                    _reference_option(
                        reference_global.get(source.identity),
                        "reference-global-exact",
                    ),
                    (
                        native.get(source.identity),
                        "odoo19-native-armenian-export",
                        "upstream_unreviewed",
                    ),
                ]
            candidate = _candidate(source, order, rejected, module)
            if candidate is not None:
                selected[source.identity] = candidate
                provenance_totals[candidate[1]] += 1
            else:
                missing_rows.append(
                    {
                        "module": module,
                        "origin": origins[module],
                        "identity_sha256": source.key,
                        "msgctxt": source.msgctxt,
                        "msgid": source.msgid,
                        "msgid_plural": source.msgid_plural,
                        "references": source.references,
                        "reference_conflict": source.identity in reference_conflicts,
                    }
                )

        source_hash = sha256_file(source_path)
        overlay_path = overlays / module / "hy.po"
        write_overlay(overlay_path, module, source_entries, selected, source_hash)
        terms = len(source_entries)
        translated = len(selected)
        total_terms += terms
        translated_terms += translated
        module_records[module] = {
            "origin": origins[module],
            "source_export_state": source_export_state,
            "terms": terms,
            "translated": translated,
            "coverage_percent": round(100.0 * translated / terms, 4) if terms else 100.0,
            "pot_sha256": source_hash,
        }

    matrix_path = root / "data" / "governance" / "odoo_install_matrix_v0.8.json"
    graph_material = {
        module: {
            "origin": record["origin"],
            "source_export_state": record["source_export_state"],
            "terms": record["terms"],
            "pot_sha256": record["pot_sha256"],
        }
        for module, record in module_records.items()
    }
    inventory = {
        "schema_version": SCHEMA_VERSION,
        "odoo_image_id": args.odoo_image_id,
        "catalog_normalization": {
            "schema_version": 1,
            "canonical_timestamp": CANONICAL_PO_TIMESTAMP,
            "volatile_headers": list(VOLATILE_PO_HEADERS),
        },
        "install_matrix_sha256": sha256_file(matrix_path),
        "installed_modules_sha256": sha256_file(args.modules),
        "graph_sha256": sha256_json(graph_material),
        "modules": module_records,
        "totals": {
            "modules": len(modules),
            "a1_modules": sum(origin == "a1" for origin in origins.values()),
            "oca_modules": sum(origin == "oca" for origin in origins.values()),
            "odoo_modules": sum(origin == "odoo" for origin in origins.values()),
            "terms": total_terms,
            "translated": translated_terms,
            "missing": total_terms - translated_terms,
            "coverage_percent": round(100.0 * translated_terms / total_terms, 4) if total_terms else 100.0,
        },
        "provenance": dict(sorted(provenance_totals.items())),
        "reference_conflicting_identities": len(reference_conflicts),
        "rejected_candidates": rejected,
    }
    _write_json(exact_pot / "inventory.json", inventory)
    work_queue = root / "i18n" / "work_queue.jsonl"
    work_queue.write_text(
        "".join(canonical_json(row).decode("utf-8") for row in missing_rows),
        encoding="utf-8",
    )
    status = validate(root, args.modules)
    refresh_overlay_inventory(root, status)
    return inventory


def refresh_overlay_inventory(root: Path, status: dict[str, Any]) -> dict[str, Any]:
    source_path = root / "i18n" / "exact_pot" / "inventory.json"
    source = json.loads(source_path.read_text(encoding="utf-8"))
    payload = deepcopy(source)
    for module, module_status in status["modules"].items():
        record = payload["modules"][module]
        record.update(
            {
                "translated": module_status["translated"],
                "coverage_percent": module_status["coverage_percent"],
                "overlay_sha256": sha256_file(root / "i18n" / "overlays" / module / "hy.po"),
            }
        )
    payload["totals"].update(status["totals"])
    payload["review_states"] = status["review_states"]
    payload["review_pending"] = status["review_pending"]
    payload["structurally_complete"] = status["structurally_complete"]
    payload["production_ready"] = status["production_ready"]
    payload["source_inventory_sha256"] = sha256_file(source_path)
    _write_json(root / "i18n" / "overlays" / "inventory.json", payload)
    _write_json(root / "i18n" / "coverage.json", payload)
    return payload


def _scope_modules(
    graph_modules: list[str], modules_path: Path | None, scope: str
) -> list[str]:
    """The modules this validation run is answerable for.

    ``exact`` is the release-integrity gate: the deployment must be the whole
    certified graph. ``subset`` narrows the gate to what a database actually
    installs, for importing into a deployment that runs a profile rather than
    the full graph. Narrowing is not lowering — every scoped module still has
    to satisfy every check below, and a module outside the certified graph is
    refused outright because nothing certifies its translations.
    """
    if scope not in SCOPES:
        raise TranslationGraphError(f"unsupported scope {scope!r}")
    if modules_path is None:
        return graph_modules
    installed = load_modules(modules_path)
    if scope == SCOPE_EXACT:
        if graph_modules != installed:
            raise TranslationGraphError("exact graph inventory does not match installed modules")
        return graph_modules
    uncertified = sorted(set(installed) - set(graph_modules))
    if uncertified:
        raise TranslationGraphError(
            "installed modules outside the certified exact graph: " + ", ".join(uncertified)
        )
    return installed


def validate(
    root: Path, modules_path: Path | None = None, scope: str = SCOPE_EXACT
) -> dict[str, Any]:
    inventory_path = root / "i18n" / "exact_pot" / "inventory.json"
    try:
        inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise TranslationGraphError(f"cannot read exact graph inventory: {exc}") from exc
    if inventory.get("schema_version") != SCHEMA_VERSION:
        raise TranslationGraphError("unsupported exact graph inventory schema")
    module_records = inventory.get("modules")
    if not isinstance(module_records, dict):
        raise TranslationGraphError("exact graph module inventory is malformed")
    modules = _scope_modules(sorted(module_records), modules_path, scope)

    issues: list[str] = []
    module_status: dict[str, dict[str, Any]] = {}
    total = translated = 0
    review_states: collections.Counter[str] = collections.Counter()
    for module in modules:
        record = module_records[module]
        pot = root / "i18n" / "exact_pot" / f"{module}.pot"
        overlay = root / "i18n" / "overlays" / module / "hy.po"
        if pot.is_symlink():
            issues.append(f"{module}: symbolic exact POT is forbidden")
            continue
        if not pot.is_file():
            issues.append(f"{module}: missing exact POT")
            continue
        pot_sha256 = sha256_file(pot)
        if pot_sha256 != record.get("pot_sha256"):
            issues.append(f"{module}: missing or drifted exact POT")
            continue
        if overlay.is_symlink():
            issues.append(f"{module}: symbolic Armenian overlay is forbidden")
            continue
        if not overlay.is_file():
            issues.append(f"{module}: missing Armenian overlay")
            continue
        overlay_sha256 = sha256_file(overlay)
        source = load_unique_entries(pot)
        target = load_unique_entries(overlay)
        if sha256_file(pot) != pot_sha256 or sha256_file(overlay) != overlay_sha256:
            issues.append(f"{module}: catalog changed during validation")
            continue
        stale = sorted(set(target) - set(source))
        if stale:
            issues.append(f"{module}: {len(stale)} stale overlay identities")
        translated_here = 0
        for identity, source_entry in source.items():
            target_entry = target.get(identity)
            if target_entry is None or not target_entry.translated:
                continue
            entry_issues = validate_translation(source_entry, target_entry)
            if entry_issues:
                issues.append(f"{module}: invalid translation {source_entry.msgid!r}: " + ", ".join(entry_issues))
            else:
                translated_here += 1
                review_values = [
                    comment.removeprefix(REVIEW_STATE_PREFIX)
                    for comment in target_entry.extracted_comments
                    if comment.startswith(REVIEW_STATE_PREFIX)
                ]
                provenance_values = [
                    comment.removeprefix(PROVENANCE_PREFIX)
                    for comment in target_entry.extracted_comments
                    if comment.startswith(PROVENANCE_PREFIX)
                ]
                if len(review_values) != 1:
                    issues.append(f"{module}: translation {source_entry.msgid!r} must have one review state")
                else:
                    review_states[review_values[0]] += 1
                if len(provenance_values) != 1:
                    issues.append(f"{module}: translation {source_entry.msgid!r} must have one provenance")
        terms = len(source)
        total += terms
        translated += translated_here
        module_status[module] = {
            "origin": record.get("origin"),
            "overlay_sha256": overlay_sha256,
            "terms": terms,
            "translated": translated_here,
            "missing": terms - translated_here,
            "coverage_percent": round(100.0 * translated_here / terms, 4) if terms else 100.0,
        }
    structurally_complete = not issues and translated == total
    review_pending = sum(count for state, count in review_states.items() if state not in APPROVED_REVIEW_STATES)
    production_ready = structurally_complete and review_pending == 0
    status = {
        "schema_version": SCHEMA_VERSION,
        "graph_sha256": inventory.get("graph_sha256"),
        "scope": scope,
        "scoped_modules": modules,
        "modules": module_status,
        "totals": {
            "modules": len(modules),
            "terms": total,
            "translated": translated,
            "missing": total - translated,
            "coverage_percent": round(100.0 * translated / total, 4) if total else 100.0,
        },
        "issues": issues,
        "review_states": dict(sorted(review_states.items())),
        "review_pending": review_pending,
        "structurally_complete": structurally_complete,
        "production_ready": production_ready,
        "complete": production_ready,
    }
    return status


def _print_status(status: dict[str, Any]) -> None:
    totals = status["totals"]
    state = "PASS" if status.get("complete") else "HOLD"
    print(
        f"[i18n-graph] {state} modules={totals['modules']} terms={totals['terms']} "
        f"translated={totals['translated']} missing={totals['missing']} "
        f"coverage={totals['coverage_percent']}% review_pending={status.get('review_pending', 0)}"
    )
    for issue in status.get("issues", []):
        print(f"[i18n-graph] FAIL {issue}", file=sys.stderr)


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build and validate exact installed-graph Armenian catalogs.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    build_parser = subparsers.add_parser("build")
    build_parser.add_argument("--root", type=Path, default=Path.cwd())
    build_parser.add_argument("--modules", type=Path, required=True)
    build_parser.add_argument("--pot-archive", type=Path, required=True)
    build_parser.add_argument("--native-archive", type=Path, required=True)
    build_parser.add_argument("--odoo-image-id", required=True)
    build_parser.add_argument("--reference-root", type=Path, action="append")
    build_parser.add_argument("--allow-incomplete", action="store_true")

    validate_parser = subparsers.add_parser("validate")
    validate_parser.add_argument("--root", type=Path, default=Path.cwd())
    validate_parser.add_argument("--modules", type=Path)
    validate_parser.add_argument("--json-out", type=Path)
    validate_parser.add_argument("--allow-incomplete", action="store_true")
    validate_parser.add_argument(
        "--scope",
        choices=SCOPES,
        default=SCOPE_EXACT,
        help=(
            "exact: --modules must equal the certified graph (default). "
            "subset: --modules must be a subset of it, validated on its own terms."
        ),
    )

    phases_parser = subparsers.add_parser("install-phases")
    phases_parser.add_argument("--root", type=Path, default=Path.cwd())

    profile_parser = subparsers.add_parser("validate-profile")
    profile_parser.add_argument("--root", type=Path, default=Path.cwd())
    profile_parser.add_argument("--modules", type=Path, required=True)
    profile_parser.add_argument("--json-out", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = make_parser().parse_args(argv)
    try:
        if args.command == "install-phases":
            for phase_id, modules in install_phases(args.root.resolve()):
                print(f"{phase_id}\t{','.join(modules)}")
            return 0
        if args.command == "validate-profile":
            profile = validate_installed_profile(args.root, args.modules)
            if args.json_out:
                _write_json(args.json_out, profile)
            print(
                "[i18n-profile] PASS "
                f"modules={profile['installed_modules']} "
                f"a1={profile['required_a1_modules']} "
                f"oca_default={profile['default_oca_modules']} "
                f"phases={len(profile['install_phases'])}"
            )
            return 0
        if args.command == "build":
            inventory = build(args)
            status = validate(args.root.resolve(), args.modules)
            status["build_provenance"] = inventory.get("provenance", {})
        else:
            status = validate(args.root.resolve(), args.modules, getattr(args, "scope", SCOPE_EXACT))
        if getattr(args, "json_out", None):
            _write_json(args.json_out, status)
        _print_status(status)
        if not status["complete"] and not args.allow_incomplete:
            return 1
        return 0
    except (OSError, UnicodeError, ValueError, TranslationGraphError) as exc:
        print(f"[i18n-graph] FAIL {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
