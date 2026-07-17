#!/usr/bin/env python3
"""Create deterministic Armenian machine drafts for an exact-graph work queue.

The tool talks only to a pinned local Ollama model, writes resumable draft
evidence, validates structural tokens, and never marks drafts human-reviewed.
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.exact_translation_graph import (
    PROVENANCE_PREFIX,
    REVIEW_STATE_PREFIX,
    PoEntry,
    TranslationGraphError,
    canonical_json,
    load_unique_entries,
    refresh_overlay_inventory,
    sha256_bytes,
    validate,
    validate_text,
    validate_translation,
    write_overlay,
)


DEFAULT_MODEL = "batiai/qwen3.6-35b:iq4"
DEFAULT_MODEL_DIGEST = (
    "497b90e17daae4c6c2d4df7800d991da9099554f3f2b9dbc18d9f7bec4e288aa"
)
DEFAULT_API = "http://127.0.0.1:11434"
PROTECTED_RE = re.compile(
    r"(?m:^[ \t]*\.\.[ \t]+(?:\|[A-Za-z0-9_-]+\|[ \t]+)?[A-Za-z][A-Za-z0-9_-]*::)"
    r"|(?m:^[ \t]*:[A-Za-z0-9_-]+:)"
    r"|(?<!\w):[A-Za-z][A-Za-z0-9_-]*:"
    r"|(?<![A-Za-z0-9_])\|[A-Za-z0-9_-]+\|(?![A-Za-z0-9_])"
    r"|sha256:[0-9a-f]{64}"
    r"|``|`|\\\*|\*\*|\*|__"
    r"|<!--.*?-->"
    r"|<[^>]+>"
    r"|%\([^)]+\)[#0 +\-]?(?:\d+|\*)?(?:\.\d+)?[hlL]?[diouxXeEfFgGcrsa]"
    r"|%[#0 +\-]?(?:\d+|\*)?(?:\.\d+)?[hlL]?[diouxXeEfFgGcrsa](?![A-Za-z])"
    r"|\{[A-Za-z_][A-Za-z0-9_]*(?:![rsa])?(?::[^{}]+)?\}"
    r"|&(?:[A-Za-z][A-Za-z0-9]+|#[0-9]+|#x[0-9A-Fa-f]+);"
    r"|https?://[^\s<>\"']+"
    r"|[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"
    r"|\n",
    re.DOTALL,
)
MARKER_RE = re.compile(r"\[\[A1P\d{4,}\]\]")
ARMENIAN_RE = re.compile(r"[\u0531-\u0556\u0560-\u0587]")
LOWERCASE_WORD_RE = re.compile(r"\b[A-Za-z][a-z]{2,}\b")
PROMPT_LEAK_RE = re.compile(
    r'(?:context|module|plural_form|source)"\s*:|"id"\s*:'
)
URL_RE = re.compile(r"https?://\S+\Z")
FILENAME_RE = re.compile(r"[A-Za-z0-9_.-]+\.(?:xml|json|csv|xlsx|pdf)\Z", re.I)
TAG_TEXT_RE = re.compile(r"<[^>]+>")
USER_ATTRIBUTE_RE = re.compile(
    r"\b(?:title|alt|aria-label)=(?:\"[^\"]*[A-Za-z][^\"]*\"|'[^']*[A-Za-z][^']*')",
    re.I,
)
USER_ATTRIBUTE_CAPTURE_RE = re.compile(
    r"\b(title|alt|aria-label)=(\")([^\"]*[A-Za-z][^\"]*)(\")"
    r"|\b(title|alt|aria-label)=(')([^']*[A-Za-z][^']*)(')",
    re.I,
)
COMPLEX_MARKER_THRESHOLD = 12
TERMINOLOGY_QUALITY_FLAGS = {
    "բյուջեավորում": "use բյուջետավորում for budgeting",
    "գլխագրի տարբերությունների": "ledger/variance terminology is mistranslated",
    "կոմունիկացիաների": "use հաղորդակցությունների for communication",
    "շարժական կանխատես": "use շարունակաբար թարմացվող կանխատեսում for rolling forecast",
    "տարբերությունների վերլուծություն": "use շեղումների վերլուծություն for variance analysis",
    "զուգավորված": "use համադրված for reconciled",
}


class DraftError(RuntimeError):
    """Raised when a local model or draft violates the translation contract."""


@dataclass(frozen=True)
class ProtectedText:
    masked: str
    values: tuple[tuple[str, str], ...]
    prefix: str
    suffix: str


@dataclass(frozen=True)
class SegmentTask:
    task_id: str
    identity_sha256: str
    module: str
    context: str
    form: str
    source: str
    protected: ProtectedText


def repair_issue_label(issue: str) -> str:
    if "protected marker mismatch" in issue:
        return "a reserved-marker integrity check failed"
    if "mismatch" in issue:
        return "a structural integrity check failed"
    return "the translation failed validation"


def marker_prompt_instruction(tasks: list[SegmentTask]) -> str:
    if any(task.protected.values for task in tasks):
        return (
            "Preserve every [[A1Pnnnn]] marker exactly once and do not invent markers. "
        )
    return "Do not invent reserved protection markers. "


def protect_text(value: str) -> ProtectedText:
    if MARKER_RE.search(value):
        raise DraftError("source text contains a reserved A1 protection marker")
    prefix = value[: len(value) - len(value.lstrip())]
    suffix = value[len(value.rstrip()) :]
    body = value[len(prefix) : len(value) - len(suffix) if suffix else None]
    values: list[tuple[str, str]] = []

    def replace(match: re.Match[str]) -> str:
        marker = f"[[A1P{len(values):04d}]]"
        values.append((marker, match.group(0)))
        return marker

    return ProtectedText(PROTECTED_RE.sub(replace, body), tuple(values), prefix, suffix)


def restore_text(protected: ProtectedText, value: str) -> str:
    expected = collections.Counter(marker for marker, _value in protected.values)
    actual = collections.Counter(MARKER_RE.findall(value))
    if actual != expected:
        raise DraftError(f"protected marker mismatch expected={expected} got={actual}")
    restored = value.strip()
    for marker, original in protected.values:
        restored = restored.replace(marker, original)
    return protected.prefix + restored + protected.suffix


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line_number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip():
            continue
        try:
            row = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise DraftError(f"{path}:{line_number}: invalid JSON: {exc}") from exc
        if not isinstance(row, dict):
            raise DraftError(f"{path}:{line_number}: expected a JSON object")
        rows.append(row)
    return rows


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    payload = b"".join(canonical_json(row) for row in rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(payload)
    temporary.replace(path)


def load_review_overrides(
    path: Path | None, work_rows: list[dict[str, Any]]
) -> tuple[dict[str, dict[str, Any]], str]:
    if path is None or not path.is_file():
        return {}, ""
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1:
        raise DraftError(f"{path}: unsupported review override schema")
    if payload.get("review_state") != "automated_qa_only":
        raise DraftError(f"{path}: review overrides cannot assert human approval")
    reviewer = payload.get("reviewer")
    if not isinstance(reviewer, dict):
        raise DraftError(f"{path}: reviewer metadata is required")
    model = reviewer.get("supporting_model")
    digest = reviewer.get("supporting_model_digest")
    if not isinstance(model, str) or not model.strip():
        raise DraftError(f"{path}: supporting reviewer model is required")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise DraftError(f"{path}: supporting reviewer digest must be sha256 hex")

    tasks = {task.task_id: task for task in make_tasks(work_rows)}
    result: dict[str, dict[str, Any]] = {}
    entries = payload.get("entries")
    if not isinstance(entries, list):
        raise DraftError(f"{path}: entries must be a list")
    for index, row in enumerate(entries, 1):
        if not isinstance(row, dict):
            raise DraftError(f"{path}: entry {index} must be an object")
        task_id = row.get("task_id")
        if not isinstance(task_id, str) or task_id in result:
            raise DraftError(f"{path}: entry {index} has a missing or duplicate task_id")
        task = tasks.get(task_id)
        if task is None:
            raise DraftError(f"{path}: entry {index} references an unknown task")
        if row.get("source_sha256") != _source_hash(task):
            raise DraftError(f"{path}: entry {index} source hash drift")
        translation = row.get("translation")
        translation_lines = row.get("translation_lines")
        if translation is not None and translation_lines is not None:
            raise DraftError(
                f"{path}: entry {index} must use either translation or translation_lines"
            )
        if translation_lines is not None:
            if not isinstance(translation_lines, list) or not all(
                isinstance(line, str) for line in translation_lines
            ):
                raise DraftError(
                    f"{path}: entry {index} translation_lines must be a list of strings"
                )
            trailing_newline = row.get("translation_trailing_newline", False)
            if not isinstance(trailing_newline, bool):
                raise DraftError(
                    f"{path}: entry {index} translation_trailing_newline must be boolean"
                )
            translation = "\n".join(translation_lines)
            if trailing_newline:
                translation += "\n"
            row = {**row, "translation": translation}
        reason = row.get("reason")
        if not isinstance(translation, str) or not translation.strip():
            raise DraftError(f"{path}: entry {index} translation is empty")
        if not isinstance(reason, str) or not reason.strip():
            raise DraftError(f"{path}: entry {index} reason is required")
        structural_issues = validate_text(task.source, translation)
        if structural_issues:
            raise DraftError(
                f"{path}: entry {index} failed structure: {structural_issues}"
            )
        quality_flags = translation_quality_flags(task.source, translation)
        if quality_flags:
            raise DraftError(f"{path}: entry {index} failed QA: {quality_flags}")
        result[task_id] = row
    provenance = f"a1-automated-qa:{model}@{digest}"
    return result, provenance


def exact_graph_source_rows(root: Path) -> list[dict[str, Any]]:
    inventory_path = root / "i18n/exact_pot/inventory.json"
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    rows: list[dict[str, Any]] = []
    for module in sorted(inventory["modules"]):
        pot_path = root / "i18n/exact_pot" / f"{module}.pot"
        for source in load_unique_entries(pot_path).values():
            rows.append(
                {
                    "identity_sha256": source.key,
                    "module": module,
                    "msgctxt": source.msgctxt,
                    "msgid": source.msgid,
                    "msgid_plural": source.msgid_plural,
                }
            )
    return rows


def _forms(row: dict[str, Any]) -> list[tuple[str, str]]:
    if row.get("msgid_plural"):
        return [("0", row["msgid"]), ("1", row["msgid_plural"])]
    return [("singular", row["msgid"])]


def make_tasks(rows: list[dict[str, Any]]) -> list[SegmentTask]:
    tasks: list[SegmentTask] = []
    fingerprints: dict[str, tuple[str, str, str]] = {}
    for row in rows:
        for form, source in _forms(row):
            task_id = f"{row['identity_sha256']}:{form}"
            fingerprint = (source, row.get("msgctxt", ""), form)
            previous = fingerprints.get(task_id)
            if previous is not None:
                if previous != fingerprint:
                    raise DraftError(f"task identity collision: {task_id}")
                continue
            fingerprints[task_id] = fingerprint
            tasks.append(
                SegmentTask(
                    task_id=task_id,
                    identity_sha256=row["identity_sha256"],
                    module=row["module"],
                    context=row.get("msgctxt", ""),
                    form=form,
                    source=source,
                    protected=protect_text(source),
                )
            )
    return tasks


def batches(
    tasks: list[SegmentTask], *, max_items: int, max_chars: int
) -> Iterable[list[SegmentTask]]:
    current: list[SegmentTask] = []
    size = 0
    for task in tasks:
        task_size = len(task.protected.masked)
        if current and (len(current) >= max_items or size + task_size > max_chars):
            yield current
            current = []
            size = 0
        current.append(task)
        size += task_size
    if current:
        yield current


def translate_batch_resilient(
    client: OllamaClient, tasks: list[SegmentTask], *, _isolating: bool = False
) -> tuple[list[tuple[SegmentTask, str]], list[tuple[SegmentTask, str]]]:
    try:
        translate_once = getattr(client, "translate_once", None)
        if _isolating and callable(translate_once):
            values = translate_once(tasks)
        else:
            values = client.translate(tasks)
    except DraftError as exc:
        if len(tasks) == 1:
            return [], [(tasks[0], str(exc))]
        midpoint = len(tasks) // 2
        left_values, left_failures = translate_batch_resilient(
            client, tasks[:midpoint], _isolating=True
        )
        right_values, right_failures = translate_batch_resilient(
            client, tasks[midpoint:], _isolating=True
        )
        return left_values + right_values, left_failures + right_failures
    return list(zip(tasks, values, strict=True)), []


class OllamaClient:
    def __init__(
        self,
        *,
        api: str,
        model: str,
        digest: str,
        timeout: int,
        retries: int,
    ) -> None:
        self.api = api.rstrip("/")
        self.model = model
        self.digest = digest
        self.timeout = timeout
        self.retries = retries

    def request(self, endpoint: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            self.api + endpoint,
            data=data,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                result = json.load(response)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise DraftError(f"Ollama request failed: {exc}") from exc
        if not isinstance(result, dict):
            raise DraftError("Ollama returned a non-object response")
        return result

    def verify_model(self) -> None:
        models = self.request("/api/tags").get("models", [])
        matches = [item for item in models if item.get("name") == self.model]
        if len(matches) != 1:
            raise DraftError(f"pinned local model is not installed: {self.model}")
        actual = matches[0].get("digest")
        if actual != self.digest:
            raise DraftError(
                f"local model digest drift: expected {self.digest}, got {actual}"
            )

    def translate(self, tasks: list[SegmentTask]) -> list[str]:
        return self._translate(tasks, retries=self.retries)

    def translate_once(self, tasks: list[SegmentTask]) -> list[str]:
        return self._translate(tasks, retries=0)

    def translate_repair(self, task: SegmentTask, issue: str) -> str:
        issue_label = repair_issue_label(issue)
        return self._translate(
            [task],
            retries=0,
            seed=1,
            repair_instruction=(
                "The previous answer was rejected because "
                f"{issue_label}. Return a clean translation and do not invent any "
                "reserved protection marker."
            ),
        )[0]

    def _translate(
        self,
        tasks: list[SegmentTask],
        *,
        retries: int,
        seed: int = 0,
        repair_instruction: str = "",
    ) -> list[str]:
        marker_instruction = marker_prompt_instruction(tasks)
        inputs = [
            {
                "id": str(index),
                "source": task.protected.masked,
                "module": task.module,
                "context": task.context or None,
                "plural_form": task.form,
            }
            for index, task in enumerate(tasks)
        ]
        prompt = (
            "Translate each Odoo 19 ERP user-interface source into concise, natural Eastern "
            "Armenian. Use professional Armenian finance, import, inventory, messaging, "
            "security, and e-invoicing terminology. Translate meaning, not word-for-word. "
            "Return exactly one non-empty string per input in the same order. "
            + marker_instruction
            + "Keep international "
            "acronyms, product names, identifiers, and standards such as Odoo, A1, API, UBL, "
            "XML, SMS, OAuth, Gmail, and Outlook when appropriate. Do not include explanations. "
            "Use these A1 glossary forms exactly when relevant: budgeting=բյուջետավորում; "
            "variance=շեղում; rolling forecast=շարունակաբար թարմացվող կանխատեսում; "
            "ledger=մատյան; reconciled=համադրված; communication=հաղորդակցություն; "
            "Ameriabank Business API=Ameriabank բիզնես API; "
            "Ameriabank Internet Bank XML=Ameriabank ինտերնետ բանկի XML. "
            + (f"Repair instruction: {repair_instruction} " if repair_instruction else "")
            + "Inputs:\n"
            + json.dumps(inputs, ensure_ascii=False, separators=(",", ":"))
        )
        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are the A1 Suite Armenian ERP localization translator. "
                        "Output only schema-valid JSON."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "think": False,
            "format": {
                "type": "object",
                "properties": {
                    "translations": {
                        "type": "array",
                        "items": {"type": "string", "minLength": 1},
                        "minItems": len(tasks),
                        "maxItems": len(tasks),
                    }
                },
                "required": ["translations"],
            },
            "keep_alive": "30m",
            "options": {
                "temperature": 0,
                "seed": seed,
                "num_ctx": 16384,
                "num_predict": 4096,
            },
        }
        last_error: Exception | None = None
        for attempt in range(retries + 1):
            try:
                response = self.request("/api/chat", payload)
                content = json.loads(response["message"]["content"])
                values = content["translations"]
                if not isinstance(values, list) or len(values) != len(tasks):
                    raise DraftError(
                        f"model result count mismatch expected={len(tasks)} "
                        f"got={len(values) if isinstance(values, list) else 'non-list'}"
                    )
                if not all(isinstance(value, str) and value.strip() for value in values):
                    raise DraftError("model returned an empty or non-string translation")
                return values
            except (DraftError, KeyError, TypeError, json.JSONDecodeError) as exc:
                last_error = exc
                if attempt < retries:
                    time.sleep(1 + attempt)
        raise DraftError(f"model batch failed after retries: {last_error}")


def translate_task_list_resilient(
    client: OllamaClient, tasks: list[SegmentTask]
) -> list[str]:
    translated: dict[str, str] = {}
    failures: list[tuple[SegmentTask, str]] = []
    for batch in batches(tasks, max_items=16, max_chars=6000):
        batch_values, batch_failures = translate_batch_resilient(client, batch)
        failures.extend(batch_failures)
        for task, value in batch_values:
            try:
                restored = restore_text(task.protected, value)
                structural_issues = validate_text(task.source, restored)
                if structural_issues:
                    raise DraftError(", ".join(structural_issues))
            except DraftError:
                retry_values, retry_failures = translate_batch_resilient(
                    client, [task], _isolating=True
                )
                if retry_failures:
                    failures.extend(retry_failures)
                    continue
                value = retry_values[0][1]
                try:
                    restored = restore_text(task.protected, value)
                    structural_issues = validate_text(task.source, restored)
                    if structural_issues:
                        raise DraftError(", ".join(structural_issues))
                except DraftError as exc:
                    repair = getattr(client, "translate_repair", None)
                    if not callable(repair):
                        failures.append((task, str(exc)))
                        continue
                    try:
                        value = repair(task, str(exc))
                        restored = restore_text(task.protected, value)
                        structural_issues = validate_text(task.source, restored)
                        if structural_issues:
                            raise DraftError(", ".join(structural_issues))
                    except DraftError as repair_error:
                        failures.append((task, str(repair_error)))
                        continue
            translated[task.task_id] = value
    if failures:
        detail = "; ".join(f"{task.task_id}: {error}" for task, error in failures)
        raise DraftError(f"segmented translation failed: {detail}")
    return [translated[task.task_id] for task in tasks]


def translate_segmented(client: OllamaClient, task: SegmentTask) -> str:
    pieces = re.split(f"({MARKER_RE.pattern})", task.protected.masked)
    child_tasks: list[SegmentTask] = []
    child_indexes: list[int] = []
    for index, piece in enumerate(pieces):
        if not piece or MARKER_RE.fullmatch(piece) or not LOWERCASE_WORD_RE.search(piece):
            continue
        child_indexes.append(index)
        child_tasks.append(
            SegmentTask(
                task_id=f"{task.task_id}:segment:{index}",
                identity_sha256=task.identity_sha256,
                module=task.module,
                context=task.context,
                form=task.form,
                source=piece,
                protected=protect_text(piece),
            )
        )
    if child_tasks:
        values = translate_task_list_resilient(client, child_tasks)
        for index, child, value in zip(child_indexes, child_tasks, values, strict=True):
            pieces[index] = restore_text(child.protected, value)
    return "".join(pieces)


def translate_user_attributes(client: OllamaClient, task: SegmentTask) -> str:
    matches = list(USER_ATTRIBUTE_CAPTURE_RE.finditer(task.source))
    if not matches:
        raise DraftError("source has no translatable user-facing attribute")
    child_tasks: list[SegmentTask] = []
    values: list[str] = []
    for index, match in enumerate(matches):
        value = match.group(3) if match.group(3) is not None else match.group(7)
        assert value is not None
        values.append(value)
        child_tasks.append(
            SegmentTask(
                task_id=f"{task.task_id}:attribute:{index}",
                identity_sha256=task.identity_sha256,
                module=task.module,
                context=f"user-facing {match.group(1) or match.group(5)} attribute",
                form=task.form,
                source=value,
                protected=protect_text(value),
            )
        )
    translated_values = translate_task_list_resilient(client, child_tasks)
    output: list[str] = []
    cursor = 0
    for match, child, translated in zip(matches, child_tasks, translated_values, strict=True):
        output.append(task.source[cursor : match.start()])
        name = match.group(1) or match.group(5)
        quote = match.group(2) or match.group(6)
        restored = restore_text(child.protected, translated)
        output.append(f"{name}={quote}{restored}{quote}")
        cursor = match.end()
    output.append(task.source[cursor:])
    return "".join(output)


def _source_hash(task: SegmentTask) -> str:
    return sha256_bytes(task.source.encode("utf-8"))


def draft_map(
    rows: list[dict[str, Any]], *, model: str, digest: str
) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        task_id = row.get("task_id")
        if not isinstance(task_id, str) or task_id in result:
            raise DraftError("draft evidence has a missing or duplicate task_id")
        if row.get("model") != model or row.get("model_digest") != digest:
            raise DraftError(f"draft evidence model lock mismatch: {task_id}")
        result[task_id] = row
    return result


def make_draft_row(
    task: SegmentTask, raw_value: str, *, model: str, digest: str
) -> dict[str, Any]:
    restored = restore_text(task.protected, raw_value)
    return make_draft_row_from_restored(
        task, restored, model=model, digest=digest
    )


def make_draft_row_from_restored(
    task: SegmentTask, restored: str, *, model: str, digest: str
) -> dict[str, Any]:
    structural_issues = validate_text(task.source, restored)
    if structural_issues:
        raise DraftError(", ".join(structural_issues))
    leaked_tokens = [
        match.group(0)
        for match in PROMPT_LEAK_RE.finditer(restored)
        if match.group(0) not in task.source
    ]
    if leaked_tokens:
        raise DraftError(f"prompt payload leakage: {sorted(set(leaked_tokens))}")
    quality = translation_quality_flags(task.source, restored)
    return {
        "schema_version": 1,
        "task_id": task.task_id,
        "identity_sha256": task.identity_sha256,
        "module": task.module,
        "form": task.form,
        "source_sha256": _source_hash(task),
        "translation": restored,
        "model": model,
        "model_digest": digest,
        "review_state": "machine_draft",
        "quality_flags": quality,
    }


def translation_quality_flags(source: str, restored: str) -> list[str]:
    quality: list[str] = []
    if (
        len(LOWERCASE_WORD_RE.findall(source)) >= 2
        and not ARMENIAN_RE.search(restored)
    ):
        quality.append("translation lacks Armenian script")
    if restored == source and len(LOWERCASE_WORD_RE.findall(source)) >= 2:
        quality.append("translation equals translatable source")
    quality.extend(
        message
        for fragment, message in TERMINOLOGY_QUALITY_FLAGS.items()
        if fragment in restored
    )
    return quality


def is_safe_invariant(source: str, translation: str) -> bool:
    if source != translation:
        return False
    stripped = source.strip()
    if URL_RE.fullmatch(stripped) or FILENAME_RE.fullmatch(stripped):
        return True
    if stripped.lower().startswith("urn:"):
        return True
    if USER_ATTRIBUTE_RE.search(stripped):
        return False
    without_tags = TAG_TEXT_RE.sub("", stripped).strip()
    return not without_tags or without_tags in {"X"}


def run_drafts(args: argparse.Namespace) -> int:
    work_rows = load_jsonl(args.work_queue)
    tasks = make_tasks(work_rows)
    existing_rows = load_jsonl(args.drafts)
    existing = draft_map(existing_rows, model=args.model, digest=args.model_digest)
    current_task_ids = {task.task_id for task in tasks}
    stale_task_ids = sorted(set(existing) - current_task_ids)
    for task_id in stale_task_ids:
        del existing[task_id]
    invalidated = 0
    normalized_invariants = 0
    reclassified_quality = 0
    for task in tasks:
        row = existing.get(task.task_id)
        if row and row.get("source_sha256") != _source_hash(task):
            raise DraftError(f"draft source drift: {task.task_id}")
        if row:
            expected_quality = translation_quality_flags(
                task.source, row.get("translation", "")
            )
            if expected_quality and is_safe_invariant(
                task.source, row.get("translation", "")
            ):
                expected_quality = []
                normalized_invariants += 1
            if row.get("quality_flags") != expected_quality:
                row["quality_flags"] = expected_quality
                reclassified_quality += 1
            structural_issues = validate_text(task.source, row.get("translation", ""))
            prompt_leaks = [
                match.group(0)
                for match in PROMPT_LEAK_RE.finditer(row.get("translation", ""))
                if match.group(0) not in task.source
            ]
            retry_quality = (
                args.retry_quality_flags
                and bool(row.get("quality_flags"))
                and not is_safe_invariant(task.source, row.get("translation", ""))
            )
            if structural_issues or prompt_leaks or retry_quality:
                del existing[task.task_id]
                invalidated += 1
    if stale_task_ids or invalidated or normalized_invariants or reclassified_quality:
        write_jsonl(args.drafts, [existing[key] for key in sorted(existing)])
    if stale_task_ids:
        print(f"[i18n-draft] pruned={len(stale_task_ids)} stale draft(s)")
    if normalized_invariants:
        print(
            f"[i18n-draft] normalized={normalized_invariants} safe invariant draft(s)"
        )
    if reclassified_quality:
        print(
            f"[i18n-draft] reclassified={reclassified_quality} draft quality record(s)"
        )
    if invalidated:
        print(f"[i18n-draft] invalidated={invalidated} stale or leaked draft(s)")
    pending = [task for task in tasks if task.task_id not in existing]
    if args.max_items is not None:
        pending = pending[: args.max_items]

    client = OllamaClient(
        api=args.api,
        model=args.model,
        digest=args.model_digest,
        timeout=args.timeout,
        retries=args.retries,
    )
    client.verify_model()
    completed = 0
    quality_flags = 0
    failed_rows: list[dict[str, Any]] = []
    for batch in batches(
        pending, max_items=args.batch_size, max_chars=args.batch_chars
    ):
        translated_tasks, transport_failures = translate_batch_resilient(client, batch)
        batch_rows: list[dict[str, Any]] = []
        for task, error in transport_failures:
            try:
                segmented_value = translate_segmented(client, task)
                row = make_draft_row(
                    task,
                    segmented_value,
                    model=args.model,
                    digest=args.model_digest,
                )
                batch_rows.append(row)
                quality_flags += bool(row["quality_flags"])
            except DraftError as segmented_error:
                failed_rows.append(
                    {
                        "schema_version": 1,
                        "task_id": task.task_id,
                        "identity_sha256": task.identity_sha256,
                        "module": task.module,
                        "source_sha256": _source_hash(task),
                        "model": args.model,
                        "model_digest": args.model_digest,
                        "error": (
                            f"transport failure: {error}; "
                            f"segmented fallback: {segmented_error}"
                        ),
                    }
                )
        for task, raw_value in translated_tasks:
            last_error: DraftError | None = None
            semantic_retries = (
                0
                if len(task.protected.values) > COMPLEX_MARKER_THRESHOLD
                else args.semantic_retries
            )
            for semantic_attempt in range(semantic_retries + 1):
                try:
                    row = make_draft_row(
                        task,
                        raw_value,
                        model=args.model,
                        digest=args.model_digest,
                    )
                    if row["quality_flags"] and USER_ATTRIBUTE_RE.search(task.source):
                        attribute_value = translate_user_attributes(client, task)
                        row = make_draft_row_from_restored(
                            task,
                            attribute_value,
                            model=args.model,
                            digest=args.model_digest,
                        )
                    batch_rows.append(row)
                    quality_flags += bool(row["quality_flags"])
                    last_error = None
                    break
                except DraftError as exc:
                    last_error = exc
                    if semantic_attempt < semantic_retries:
                        retry_values, retry_failures = translate_batch_resilient(
                            client, [task]
                        )
                        if retry_failures:
                            last_error = DraftError(retry_failures[0][1])
                            break
                        raw_value = retry_values[0][1]
            if last_error is not None:
                try:
                    segmented_value = translate_segmented(client, task)
                    row = make_draft_row(
                        task,
                        segmented_value,
                        model=args.model,
                        digest=args.model_digest,
                    )
                    batch_rows.append(row)
                    quality_flags += bool(row["quality_flags"])
                    last_error = None
                except DraftError as exc:
                    last_error = exc
            if last_error is not None:
                failed_rows.append(
                    {
                        "schema_version": 1,
                        "task_id": task.task_id,
                        "identity_sha256": task.identity_sha256,
                        "module": task.module,
                        "source_sha256": _source_hash(task),
                        "model": args.model,
                        "model_digest": args.model_digest,
                        "error": str(last_error),
                    }
                )
        for row in batch_rows:
            existing[row["task_id"]] = row
        write_jsonl(args.drafts, [existing[key] for key in sorted(existing)])
        write_jsonl(args.failures, sorted(failed_rows, key=lambda row: row["task_id"]))
        completed += len(batch)
        print(
            f"[i18n-draft] completed={completed}/{len(pending)} "
            f"saved={len(existing)}/{len(tasks)} quality_flags={quality_flags}",
            flush=True,
        )
    return 1 if failed_rows else 0


def _metadata(entry: PoEntry, prefix: str, fallback: str) -> str:
    values = [
        comment.removeprefix(prefix)
        for comment in entry.extracted_comments
        if comment.startswith(prefix)
    ]
    return values[0] if len(values) == 1 else fallback


def apply_drafts(args: argparse.Namespace) -> dict[str, Any]:
    root = args.root.resolve()
    work_rows = load_jsonl(args.work_queue)
    drafts = draft_map(
        load_jsonl(args.drafts), model=args.model, digest=args.model_digest
    )
    review_overrides, review_provenance = load_review_overrides(
        getattr(args, "review_overrides", None), exact_graph_source_rows(root)
    )
    work_by_module: dict[str, dict[str, dict[str, Any]]] = {}
    for row in work_rows:
        work_by_module.setdefault(row["module"], {})[row["identity_sha256"]] = row

    inventory = json.loads(
        (root / "i18n/exact_pot/inventory.json").read_text(encoding="utf-8")
    )
    remaining: list[dict[str, Any]] = []
    applied = 0
    rejected: list[dict[str, Any]] = []
    provenance = f"ollama:{args.model}@{args.model_digest}:machine-draft"
    for module in sorted(inventory["modules"]):
        pot = root / "i18n/exact_pot" / f"{module}.pot"
        overlay = root / "i18n/overlays" / module / "hy.po"
        sources = load_unique_entries(pot)
        targets = load_unique_entries(overlay)
        selected: dict[tuple[str, str, str], tuple[PoEntry, str, str]] = {}
        for identity, source in sources.items():
            current = targets.get(identity)
            work = work_by_module.get(module, {}).get(source.key)
            singular_review = review_overrides.get(f"{source.key}:singular")
            plural_reviews = [
                review_overrides.get(f"{source.key}:0"),
                review_overrides.get(f"{source.key}:1"),
            ]
            # Translation identities intentionally ignore the owning module so
            # equal source strings can be compared across the exact graph.
            # A review override, however, may only replace the module row that
            # is present in the current work queue. Otherwise a correction for
            # a newly added module can suppress an already translated generic
            # label in every other module sharing the same identity.
            has_review_override = work is not None and (
                bool(singular_review) or any(plural_reviews)
            )
            if current is not None and current.translated and not has_review_override:
                selected[identity] = (
                    current,
                    _metadata(current, PROVENANCE_PREFIX, "existing-overlay"),
                    _metadata(current, REVIEW_STATE_PREFIX, "existing_unreviewed"),
                )
                continue
            if work is None:
                continue
            if source.msgid_plural:
                review_rows = plural_reviews
                if any(review_rows) and not all(review_rows):
                    raise DraftError(
                        f"partial plural review override for {module}:{source.key}"
                    )
                if all(review_rows):
                    plural_values = {
                        0: review_rows[0]["translation"],
                        1: review_rows[1]["translation"],
                    }
                else:
                    first = drafts.get(f"{source.key}:0")
                    second = drafts.get(f"{source.key}:1")
                    if first is None or second is None:
                        remaining.append(work)
                        continue
                    plural_values = {
                        0: first["translation"],
                        1: second["translation"],
                    }
                candidate = PoEntry(
                    msgctxt=source.msgctxt,
                    msgid=source.msgid,
                    msgid_plural=source.msgid_plural,
                    msgstr_plural=plural_values,
                )
            else:
                review_rows = [singular_review]
                if singular_review:
                    translation = singular_review["translation"]
                else:
                    draft = drafts.get(f"{source.key}:singular")
                    if draft is None:
                        remaining.append(work)
                        continue
                    translation = draft["translation"]
                candidate = PoEntry(
                    msgctxt=source.msgctxt,
                    msgid=source.msgid,
                    msgstr=translation,
                )
            issues = validate_translation(source, candidate)
            if issues:
                rejected.append(
                    {
                        "module": module,
                        "identity_sha256": source.key,
                        "issues": issues,
                    }
                )
                remaining.append(work)
                continue
            automated_reviewed = bool(review_rows) and all(review_rows)
            candidate_provenance = (
                f"{provenance};{review_provenance}"
                if automated_reviewed
                else provenance
            )
            candidate_review_state = (
                "automated_qa_only" if automated_reviewed else "machine_draft"
            )
            selected[identity] = (
                candidate,
                candidate_provenance,
                candidate_review_state,
            )
            applied += 1
        write_overlay(
            overlay,
            module,
            sources.values(),
            selected,
            inventory["modules"][module]["pot_sha256"],
        )

    write_jsonl(args.remaining_work_queue, remaining)
    status = validate(root)
    refresh_overlay_inventory(root, status)
    draft_rows = load_jsonl(args.drafts)
    report = {
        "schema_version": 1,
        "model": args.model,
        "model_digest": args.model_digest,
        "applied_entries": applied,
        "remaining_entries": len(remaining),
        "rejected_entries": rejected,
        "draft_quality": {
            "draft_rows": len(draft_rows),
            "quality_flagged": sum(bool(row.get("quality_flags")) for row in draft_rows),
            "prompt_leaks": sum(
                PROMPT_LEAK_RE.search(row.get("translation", "")) is not None
                for row in draft_rows
            ),
        },
        "automated_review_overrides": len(review_overrides),
        "status": status,
    }
    report_path = root / "i18n/machine_draft_report.json"
    report_path.write_bytes(canonical_json(report))
    print(
        f"[i18n-draft] applied={applied} remaining={len(remaining)} "
        f"rejected={len(rejected)} structural_complete={status['structurally_complete']} "
        f"production_ready={status['production_ready']}"
    )
    return report


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Generate and apply pinned local Ollama Armenian translation drafts."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ("run", "apply", "verify-model"):
        subparser = subparsers.add_parser(command)
        subparser.add_argument("--root", type=Path, default=Path.cwd())
        subparser.add_argument("--model", default=DEFAULT_MODEL)
        subparser.add_argument("--model-digest", default=DEFAULT_MODEL_DIGEST)
        subparser.add_argument("--api", default=DEFAULT_API)
        subparser.add_argument("--timeout", type=int, default=600)
        subparser.add_argument("--retries", type=int, default=2)
        subparser.add_argument(
            "--work-queue", type=Path, default=Path("i18n/work_queue.jsonl")
        )
        subparser.add_argument(
            "--remaining-work-queue",
            type=Path,
            default=Path("i18n/remaining_work_queue.jsonl"),
        )
        subparser.add_argument(
            "--drafts", type=Path, default=Path("i18n/machine_drafts.jsonl")
        )
        subparser.add_argument(
            "--failures",
            type=Path,
            default=Path("i18n/machine_draft_failures.jsonl"),
        )
    run_parser = subparsers.choices["run"]
    run_parser.add_argument("--batch-size", type=int, default=16)
    run_parser.add_argument("--batch-chars", type=int, default=6000)
    run_parser.add_argument("--max-items", type=int)
    run_parser.add_argument("--semantic-retries", type=int, default=2)
    run_parser.add_argument("--retry-quality-flags", action="store_true")
    apply_parser = subparsers.choices["apply"]
    apply_parser.add_argument(
        "--review-overrides",
        type=Path,
        default=Path("i18n/review/machine_review_overrides.json"),
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = make_parser().parse_args(argv)
    try:
        if args.command == "verify-model":
            client = OllamaClient(
                api=args.api,
                model=args.model,
                digest=args.model_digest,
                timeout=args.timeout,
                retries=args.retries,
            )
            client.verify_model()
            print(f"[i18n-draft] PASS model={args.model} digest={args.model_digest}")
            return 0
        if args.command == "run":
            return run_drafts(args)
        apply_drafts(args)
        return 0
    except (
        OSError,
        UnicodeError,
        ValueError,
        KeyError,
        TranslationGraphError,
        DraftError,
    ) as exc:
        print(f"[i18n-draft] FAIL {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
