#!/usr/bin/env python3
"""Complete exact A1-owned Russian catalogs with a pinned local model."""

from __future__ import annotations

import argparse
import collections
import json
import re
import sys
import tarfile
import tempfile
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.exact_translation_graph import (  # noqa: E402
    PROVENANCE_PREFIX,
    REVIEW_STATE_PREFIX,
    PoEntry,
    TranslationGraphError,
    canonical_json,
    load_unique_entries,
    sha256_file,
    validate_text,
)
from scripts.product_language_baseline import (  # noqa: E402
    _russian_translation_issues,
    _validate_owner_authorization,
)
from scripts.translate_graph_ollama import (  # noqa: E402
    DEFAULT_API,
    DEFAULT_MODEL,
    DEFAULT_MODEL_DIGEST,
    DraftError,
    OllamaClient,
    SegmentTask,
    batches,
    is_safe_invariant,
    marker_prompt_instruction,
    protect_text,
    restore_text,
    sha256_bytes,
    translate_batch_resilient,
)

DEFAULT_AUTHORIZATION = Path("private/release_evidence/product-language-blanket-authorization-20260722.json")
DEFAULT_DRAFTS = Path("i18n/russian/machine_drafts.jsonl")
DEFAULT_REPORT = Path("data/evidence/product_languages/a1_russian_catalog_generation_v1.json")
CYRILLIC_RE = re.compile(r"[А-Яа-яЁё]")
TRANSLATABLE_WORD_RE = re.compile(r"\b[A-Za-z][a-z]{2,}\b")
PRESERVED_EXTRA_MARKER = "A1 catalog-scope: component-reviewed-extra"


class RussianCatalogError(RuntimeError):
    """Raised when a Russian catalog cannot be completed safely."""


@dataclass(frozen=True)
class TranslationChoice:
    candidate: PoEntry
    provenance: str


def _quote(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _header(module: str, source_hash: str) -> list[str]:
    return [
        "# Russian translation catalog for the exact A1 Suite installed graph.",
        f"# Module: {module}",
        'msgid ""',
        'msgstr ""',
        _quote("Project-Id-Version: Odoo Server 19.0\n"),
        _quote("PO-Revision-Date: 2026-07-22 00:00+0000\n"),
        _quote("Last-Translator: A1 Suite local translation pipeline\n"),
        _quote("Language-Team: A1 Suite Russian\n"),
        _quote("Language: ru\n"),
        _quote("MIME-Version: 1.0\n"),
        _quote("Content-Type: text/plain; charset=UTF-8\n"),
        _quote("Content-Transfer-Encoding: 8bit\n"),
        _quote(
            "Plural-Forms: nplurals=3; plural=(n%10==1 && n%100!=11 ? 0 : "
            "n%10>=2 && n%10<=4 && (n%100<10 || n%100>=20) ? 1 : 2);\n"
        ),
        _quote(f"X-A1-Module: {module}\n"),
        _quote(f"X-A1-Source-POT-SHA256: {source_hash}\n"),
        "",
    ]


def write_russian_catalog(
    path: Path,
    *,
    module: str,
    source_entries: Iterable[PoEntry],
    translations: dict[tuple[str, str, str], TranslationChoice],
    source_hash: str,
    authorization_sha256: str,
) -> None:
    lines = _header(module, source_hash)
    for source in source_entries:
        choice = translations.get(source.identity)
        if choice is None:
            raise RussianCatalogError(f"missing final translation:{module}:{source.key}")
        issues = _russian_translation_issues(source, choice.candidate)
        if issues:
            raise RussianCatalogError(f"invalid final translation:{module}:{source.key}:{issues}")
        lines.append(f"#. module: {module}")
        for comment in source.extracted_comments:
            if (
                comment.startswith("module:")
                or comment.startswith(PROVENANCE_PREFIX)
                or comment.startswith(REVIEW_STATE_PREFIX)
            ):
                continue
            lines.append(f"#. {comment}")
        lines.append(f"#. {PROVENANCE_PREFIX}{choice.provenance}")
        lines.append(
            f"#. {REVIEW_STATE_PREFIX}owner_delegated_ai_reviewed:"
            f"{authorization_sha256}"
        )
        if source.references:
            lines.append("#: " + " ".join(source.references))
        if source.msgctxt:
            lines.append(f"msgctxt {_quote(source.msgctxt)}")
        lines.append(f"msgid {_quote(source.msgid)}")
        if source.msgid_plural:
            lines.append(f"msgid_plural {_quote(source.msgid_plural)}")
            for index in (0, 1, 2):
                lines.append(f"msgstr[{index}] {_quote(choice.candidate.msgstr_plural[index])}")
        else:
            lines.append(f"msgstr {_quote(choice.candidate.msgstr)}")
        lines.append("")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text("\n".join(lines), encoding="utf-8")
    temporary.replace(path)


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line_number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip():
            continue
        try:
            row = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise RussianCatalogError(f"{path}:{line_number}:invalid JSON") from exc
        if not isinstance(row, dict):
            raise RussianCatalogError(f"{path}:{line_number}:expected object")
        rows.append(row)
    return rows


def _write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(b"".join(canonical_json(row) for row in rows))
    temporary.replace(path)


def _parse_catalog_with_header_repair(path: Path, temp_root: Path) -> dict[tuple[str, str, str], PoEntry]:
    try:
        return load_unique_entries(path)
    except TranslationGraphError:
        lines = path.read_text(encoding="utf-8").splitlines()
        body_index = next((index for index, line in enumerate(lines) if line.startswith("#. module:")), None)
        if body_index is None:
            raise
        module = path.parents[1].name
        repaired = temp_root / f"{module}.legacy-repaired.ru.po"
        repaired.parent.mkdir(parents=True, exist_ok=True)
        repaired.write_text("\n".join(_header(module, "0" * 64) + lines[body_index:]) + "\n", encoding="utf-8")
        return load_unique_entries(repaired)


def _translation_tuple(entry: PoEntry) -> tuple[str, tuple[tuple[int, str], ...]]:
    return entry.msgstr, tuple(sorted(entry.msgstr_plural.items()))


def _catalog_provenance(entry: PoEntry) -> str:
    values = {
        comment.removeprefix(PROVENANCE_PREFIX)
        for comment in entry.extracted_comments
        if comment.startswith(PROVENANCE_PREFIX)
    }
    if len(values) > 1:
        raise RussianCatalogError(f"catalog entry has ambiguous provenance:{entry.key}")
    return next(iter(values), "existing-russian-catalog")


def _explicit_catalog_extras(
    sources: dict[tuple[str, str, str], PoEntry],
    current: dict[tuple[str, str, str], PoEntry],
) -> dict[tuple[str, str, str], PoEntry]:
    extras: dict[tuple[str, str, str], PoEntry] = {}
    for identity, entry in current.items():
        if identity in sources or PRESERVED_EXTRA_MARKER not in entry.extracted_comments:
            continue
        if not entry.references:
            raise RussianCatalogError(f"component catalog extra is unbound:{entry.key}")
        issues = _russian_translation_issues(entry, entry)
        if issues:
            raise RussianCatalogError(f"component catalog extra is invalid:{entry.key}:{issues}")
        extras[identity] = entry
    return extras


def _candidate_from_tuple(source: PoEntry, value: tuple[str, tuple[tuple[int, str], ...]]) -> PoEntry:
    return PoEntry(
        msgctxt=source.msgctxt,
        msgid=source.msgid,
        msgid_plural=source.msgid_plural,
        msgstr=value[0],
        msgstr_plural=dict(value[1]),
    )


def _reference_memory(
    root: Path,
    *,
    source_archive: Path,
    temp_root: Path,
) -> dict[tuple[str, str], dict[tuple[str, tuple[tuple[int, str], ...]], set[str]]]:
    memory: dict[
        tuple[str, str],
        dict[tuple[str, tuple[tuple[int, str], ...]], set[str]],
    ] = collections.defaultdict(lambda: collections.defaultdict(set))
    paths: list[tuple[Path, str]] = []
    with tarfile.open(source_archive, "r:xz") as archive:
        for member in archive.getmembers():
            member_path = Path(member.name)
            if not (member.isfile() and member_path.name == "ru.po" and member_path.parent.name == "i18n"):
                continue
            extracted = archive.extractfile(member)
            if extracted is None:
                continue
            target = temp_root / "odoo" / f"{member_path.parent.parent.name}.ru.po"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(extracted.read())
            paths.append((target, f"pinned-odoo:{member.name}"))
    paths.extend((path, f"pinned-oca:{path.as_posix()}") for path in sorted((root / "addons_oca").glob("**/i18n/ru.po")))
    paths.extend((path, f"existing-a1:{path.as_posix()}") for path in sorted((root / "addons_a1").glob("*/i18n/ru.po")))
    for path, provenance in paths:
        try:
            entries = _parse_catalog_with_header_repair(path, temp_root)
        except (OSError, UnicodeError, TranslationGraphError):
            continue
        for entry in entries.values():
            if _russian_translation_issues(entry, entry):
                continue
            memory[(entry.msgid, entry.msgid_plural)][_translation_tuple(entry)].add(provenance)
    return memory


class RussianOllamaClient(OllamaClient):
    def _translate(
        self,
        tasks: list[SegmentTask],
        *,
        retries: int,
        seed: int = 0,
        repair_instruction: str = "",
    ) -> list[str]:
        inputs = [
            {
                "context": task.context or None,
                "id": str(index),
                "module": task.module,
                "plural_form": task.form,
                "source": task.protected.masked,
            }
            for index, task in enumerate(tasks)
        ]
        prompt = (
            "Translate each Odoo 19 ERP user-interface source into concise, natural professional Russian. "
            "Use standard Russian accounting, budgeting, cash-flow, import, inventory, security, and approval "
            "terminology. Translate meaning rather than word-for-word. Return one non-empty string per input in "
            "the same order. "
            + marker_prompt_instruction(tasks)
            + "Keep product names, identifiers, standards, and acronyms such as A1 Suite, Odoo, Armsoft, AMD, "
            "API, XML, SHA-256, UUID, SQL, PDF, XLSX, and IBAN unchanged where appropriate. Use these forms when "
            "relevant: budget=бюджет; variance=отклонение; rolling forecast=скользящий прогноз; ledger=регистр; "
            "reconciliation=сверка; quarantine=карантин; payable=кредиторская задолженность; "
            "receivable=дебиторская задолженность. Do not add explanations. "
            + (f"Repair instruction: {repair_instruction} " if repair_instruction else "")
            + "Inputs:\n"
            + json.dumps(inputs, ensure_ascii=False, separators=(",", ":"))
        )
        payload = {
            "format": {
                "properties": {
                    "translations": {
                        "items": {"minLength": 1, "type": "string"},
                        "maxItems": len(tasks),
                        "minItems": len(tasks),
                        "type": "array",
                    }
                },
                "required": ["translations"],
                "type": "object",
            },
            "keep_alive": "30m",
            "messages": [
                {
                    "content": "You are the A1 Suite Russian ERP localization translator. Output only schema-valid JSON.",
                    "role": "system",
                },
                {"content": prompt, "role": "user"},
            ],
            "model": self.model,
            "options": {"num_ctx": 16384, "num_predict": 4096, "seed": seed, "temperature": 0},
            "stream": False,
            "think": False,
        }
        last_error: Exception | None = None
        for attempt in range(retries + 1):
            try:
                response = self.request("/api/chat", payload)
                content = json.loads(response["message"]["content"])
                values = content["translations"]
                if not isinstance(values, list) or len(values) != len(tasks):
                    raise DraftError("model result count mismatch")
                if not all(isinstance(value, str) and value.strip() for value in values):
                    raise DraftError("model returned an empty or non-string translation")
                return values
            except (DraftError, KeyError, TypeError, json.JSONDecodeError) as exc:
                last_error = exc
                if attempt < retries:
                    time.sleep(1 + attempt)
        raise DraftError(f"Russian model batch failed after retries: {last_error}")


def _quality_issues(source: str, translation: str) -> list[str]:
    issues = validate_text(source, translation)
    if (
        len(TRANSLATABLE_WORD_RE.findall(source)) >= 2
        and not CYRILLIC_RE.search(translation)
        and not is_safe_invariant(source, translation)
    ):
        issues.append("translation lacks Russian script")
    return issues


def _draft_map(path: Path, *, model: str, digest: str) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for row in _load_jsonl(path):
        task_id = row.get("task_id")
        if (
            not isinstance(task_id, str)
            or task_id in result
            or row.get("model") != model
            or row.get("model_digest") != digest
        ):
            raise RussianCatalogError("Russian draft cache identity or model lock mismatch")
        result[task_id] = row
    return result


def _retain_valid_drafts(
    drafts: dict[str, dict[str, Any]],
    tasks: dict[str, SegmentTask],
) -> dict[str, dict[str, Any]]:
    valid: dict[str, dict[str, Any]] = {}
    for task_id, row in drafts.items():
        task = tasks.get(task_id)
        if (
            task is not None
            and row.get("source_sha256") == sha256_bytes(task.source.encode())
            and not _quality_issues(task.source, str(row.get("translation", "")))
        ):
            valid[task_id] = row
    return valid


def _translate_tasks(
    client: RussianOllamaClient,
    tasks: list[SegmentTask],
    drafts: dict[str, dict[str, Any]],
    drafts_path: Path,
) -> None:
    pending = [task for task in tasks if task.task_id not in drafts]
    completed = 0
    for batch in batches(pending, max_items=16, max_chars=6000):
        translated, failures = translate_batch_resilient(client, batch)
        if failures:
            detail = "; ".join(f"{task.task_id}:{error}" for task, error in failures)
            raise RussianCatalogError(f"Russian model batch failed:{detail}")
        for task, raw_value in translated:
            restored = restore_text(task.protected, raw_value)
            issues = _quality_issues(task.source, restored)
            if issues:
                repair_value = client.translate_repair(task, ", ".join(issues))
                restored = restore_text(task.protected, repair_value)
                issues = _quality_issues(task.source, restored)
            if issues:
                raise RussianCatalogError(f"Russian draft failed QA:{task.task_id}:{issues}")
            drafts[task.task_id] = {
                "model": client.model,
                "model_digest": client.digest,
                "review_state": "machine_draft_owner_authorized",
                "schema_version": 1,
                "source_sha256": sha256_bytes(task.source.encode()),
                "task_id": task.task_id,
                "translation": restored,
            }
        _write_jsonl(drafts_path, [drafts[key] for key in sorted(drafts)])
        completed += len(batch)
        print(f"[ru-catalog] translated={completed}/{len(pending)} cached={len(drafts)}", flush=True)


def build_catalogs(
    root: Path,
    *,
    authorization_path: Path,
    drafts_path: Path,
    report_path: Path,
    model: str,
    model_digest: str,
    api: str,
    timeout: int,
) -> dict[str, Any]:
    root = root.resolve()
    authorization_sha256 = _validate_owner_authorization(authorization_path)
    inventory_path = root / "i18n/exact_pot/inventory.json"
    inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
    source_lock = json.loads((root / "vendor/source/odoo-community-19-source.lock.json").read_text())
    source_archive = root / source_lock["corresponding_source"]["path"]
    if sha256_file(source_archive) != source_lock["corresponding_source"]["sha256"]:
        raise RussianCatalogError("pinned Odoo source archive drift")

    client = RussianOllamaClient(
        api=api,
        model=model,
        digest=model_digest,
        timeout=timeout,
        retries=2,
    )
    client.verify_model()
    drafts = _draft_map(drafts_path, model=model, digest=model_digest)
    module_sources: dict[str, dict[tuple[str, str, str], PoEntry]] = {}
    selected: dict[str, dict[tuple[str, str, str], TranslationChoice]] = {}
    stats = {"existing": 0, "invariant": 0, "model": 0, "preserved_extra": 0, "reference": 0}
    model_applied: set[str] = set()
    all_singular_sources: dict[str, SegmentTask] = {}

    with tempfile.TemporaryDirectory() as temp_dir:
        temp_root = Path(temp_dir)
        memory = _reference_memory(root, source_archive=source_archive, temp_root=temp_root)
        unresolved: dict[str, SegmentTask] = {}
        for module, record in sorted(inventory["modules"].items()):
            if record["origin"] != "a1":
                continue
            sources = load_unique_entries(root / "i18n/exact_pot" / f"{module}.pot")
            if not sources:
                module_sources[module] = sources
                continue
            current_path = root / "addons_a1" / module / "i18n" / "ru.po"
            current = (
                _parse_catalog_with_header_repair(current_path, temp_root)
                if current_path.is_file()
                else {}
            )
            extras = _explicit_catalog_extras(sources, current)
            module_sources[module] = {**sources, **extras}
            selected[module] = {
                identity: TranslationChoice(entry, _catalog_provenance(entry))
                for identity, entry in extras.items()
            }
            stats["preserved_extra"] += len(extras)
            for identity, source in sources.items():
                if not source.msgid_plural:
                    all_singular_sources.setdefault(
                        source.key,
                        SegmentTask(
                            context=source.msgctxt,
                            form="singular",
                            identity_sha256=source.key,
                            module=module,
                            protected=protect_text(source.msgid),
                            source=source.msgid,
                            task_id=source.key,
                        ),
                    )
                existing = current.get(identity)
                if not _russian_translation_issues(source, existing):
                    provenance = _catalog_provenance(existing)
                    selected[module][identity] = TranslationChoice(existing, provenance)
                    if provenance.startswith("ollama:"):
                        model_applied.add(source.key)
                    elif provenance.startswith("exact-russian-reference:"):
                        stats["reference"] += 1
                    elif provenance == "safe-invariant":
                        stats["invariant"] += 1
                    else:
                        stats["existing"] += 1
                    continue
                references = memory.get((source.msgid, source.msgid_plural), {})
                valid_references: list[tuple[tuple[str, tuple[tuple[int, str], ...]], set[str]]] = []
                for translation, provenance in references.items():
                    candidate = _candidate_from_tuple(source, translation)
                    if not _russian_translation_issues(source, candidate):
                        valid_references.append((translation, provenance))
                unique = {translation for translation, _provenance in valid_references}
                if len(unique) == 1:
                    translation = next(iter(unique))
                    provenance = sorted(
                        item for value, sources_set in valid_references if value == translation for item in sources_set
                    )
                    selected[module][identity] = TranslationChoice(
                        _candidate_from_tuple(source, translation),
                        "exact-russian-reference:" + sha256_bytes(canonical_json(provenance)),
                    )
                    stats["reference"] += 1
                    continue
                if not source.msgid_plural and is_safe_invariant(source.msgid, source.msgid):
                    selected[module][identity] = TranslationChoice(
                        PoEntry(msgctxt=source.msgctxt, msgid=source.msgid, msgstr=source.msgid),
                        "safe-invariant",
                    )
                    stats["invariant"] += 1
                    continue
                if source.msgid_plural:
                    raise RussianCatalogError(f"unresolved Russian plural requires explicit handling:{module}:{source.key}")
                task = all_singular_sources[source.key]
                unresolved.setdefault(source.key, task)

        drafts = _retain_valid_drafts(drafts, all_singular_sources)
        _write_jsonl(drafts_path, [drafts[key] for key in sorted(drafts)])
        _translate_tasks(client, list(unresolved.values()), drafts, drafts_path)

        for module, sources in module_sources.items():
            if not sources:
                continue
            for identity, source in sources.items():
                if identity in selected[module]:
                    continue
                row = drafts.get(source.key)
                if row is None:
                    raise RussianCatalogError(f"missing Russian model draft:{module}:{source.key}")
                candidate = PoEntry(
                    msgctxt=source.msgctxt,
                    msgid=source.msgid,
                    msgstr=row["translation"],
                )
                issues = _russian_translation_issues(source, candidate)
                if issues:
                    raise RussianCatalogError(f"invalid Russian model draft:{module}:{source.key}:{issues}")
                selected[module][identity] = TranslationChoice(
                    candidate,
                    f"ollama:{model}@{model_digest}:machine-draft-ru",
                )
                model_applied.add(source.key)
        stats["model"] = len(model_applied)

        catalog_hashes: dict[str, str] = {}
        for module, sources in sorted(module_sources.items()):
            if not sources:
                continue
            path = root / "addons_a1" / module / "i18n" / "ru.po"
            write_russian_catalog(
                path,
                module=module,
                source_entries=sources.values(),
                translations=selected[module],
                source_hash=inventory["modules"][module]["pot_sha256"],
                authorization_sha256=authorization_sha256,
            )
            load_unique_entries(path)
            catalog_hashes[module] = sha256_file(path)

    report = {
        "authorization_sha256": authorization_sha256,
        "catalog_sha256": catalog_hashes,
        "exact_graph_sha256": inventory["graph_sha256"],
        "installed_modules_sha256": inventory["installed_modules_sha256"],
        "model": model,
        "model_digest": model_digest,
        "processed_by": "AI under the owner's explicit 2026-07-22 blanket translation authorization",
        "schema_version": 1,
        "stats": stats,
        "status": "PASS_A1_RUSSIAN_CATALOG_GENERATION",
        "waives_engineering_gates": False,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_bytes(canonical_json(report))
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--authorization", type=Path, default=DEFAULT_AUTHORIZATION)
    parser.add_argument("--drafts", type=Path, default=DEFAULT_DRAFTS)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--model-digest", default=DEFAULT_MODEL_DIGEST)
    parser.add_argument("--api", default=DEFAULT_API)
    parser.add_argument("--timeout", type=int, default=600)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    authorization = args.authorization if args.authorization.is_absolute() else root / args.authorization
    drafts = args.drafts if args.drafts.is_absolute() else root / args.drafts
    report = args.report if args.report.is_absolute() else root / args.report
    try:
        payload = build_catalogs(
            root,
            authorization_path=authorization,
            drafts_path=drafts,
            report_path=report,
            model=args.model,
            model_digest=args.model_digest,
            api=args.api,
            timeout=args.timeout,
        )
        print(f"[ru-catalog] {payload['status']} stats={payload['stats']}")
        return 0
    except (
        DraftError,
        KeyError,
        OSError,
        RussianCatalogError,
        TranslationGraphError,
        ValueError,
        tarfile.TarError,
    ) as exc:
        print(f"[ru-catalog] HOLD: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
