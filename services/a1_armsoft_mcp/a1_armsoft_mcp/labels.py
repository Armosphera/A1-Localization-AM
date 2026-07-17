"""Hash-bound optional display labels that never alter source evidence."""

from __future__ import annotations

import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from a1_armsoft_mirror.errors import ContractError


SHA256 = re.compile(r"[0-9a-f]{64}\Z")
SAFE_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@/-]{1,127}\Z")
SAFE_LOCALES = frozenset({"en_US", "hy_AM", "ru_RU"})


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate display-label key")
        result[key] = value
    return result


@dataclass(frozen=True)
class DisplayLabel:
    entity_type: str
    entity_key: str
    source_content_sha256: str
    locale: str
    label: str


class DisplayLabelCatalog:
    def __init__(self, profile_id: str, labels: Sequence[DisplayLabel]) -> None:
        self.profile_id = profile_id
        self._labels = {
            (item.locale, item.entity_type, item.entity_key, item.source_content_sha256): item.label
            for item in labels
        }
        if len(self._labels) != len(labels):
            raise ContractError("Armsoft display-label catalog contains duplicate bindings")

    @classmethod
    def empty(cls, profile_id: str) -> "DisplayLabelCatalog":
        return cls(profile_id, ())

    @classmethod
    def load(cls, path: Path, *, profile_id: str) -> "DisplayLabelCatalog":
        candidate = Path(path).expanduser()
        if not candidate.is_absolute() or candidate.is_symlink():
            raise ContractError("Armsoft display-label catalog path is unsafe")
        try:
            info = os.lstat(candidate)
            if (
                not stat.S_ISREG(info.st_mode)
                or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) != 0o600
            ):
                raise ContractError("Armsoft display-label catalog must be owner-only mode 0600")
            payload = json.loads(
                candidate.read_text(encoding="utf-8"),
                object_pairs_hook=_strict_object,
            )
        except ContractError:
            raise
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
            raise ContractError("Armsoft display-label catalog cannot be loaded") from exc
        if not isinstance(payload, dict) or set(payload) != {
            "schema_version",
            "profile_id",
            "approval_sha256",
            "labels",
        }:
            raise ContractError("Armsoft display-label catalog shape is invalid")
        if (
            payload["schema_version"] != 1
            or payload["profile_id"] != profile_id
            or not isinstance(payload["approval_sha256"], str)
            or not SHA256.fullmatch(payload["approval_sha256"])
            or not isinstance(payload["labels"], list)
            or len(payload["labels"]) > 10_000
        ):
            raise ContractError("Armsoft display-label catalog identity is invalid")
        labels = []
        for value in payload["labels"]:
            if not isinstance(value, dict) or set(value) != {
                "entity_type",
                "entity_key",
                "source_content_sha256",
                "locale",
                "label",
            }:
                raise ContractError("Armsoft display-label binding shape is invalid")
            if (
                not isinstance(value["entity_type"], str)
                or not SAFE_KEY.fullmatch(value["entity_type"])
                or not isinstance(value["entity_key"], str)
                or not SAFE_KEY.fullmatch(value["entity_key"])
                or not isinstance(value["source_content_sha256"], str)
                or not SHA256.fullmatch(value["source_content_sha256"])
                or value["locale"] not in SAFE_LOCALES
                or not isinstance(value["label"], str)
                or not 1 <= len(value["label"].strip()) <= 255
                or any(ord(character) < 32 and character not in "\t" for character in value["label"])
            ):
                raise ContractError("Armsoft display-label binding is invalid")
            labels.append(DisplayLabel(**{**value, "label": value["label"].strip()}))
        return cls(profile_id, labels)

    def enrich(self, result: Mapping[str, Any], *, locale: str | None) -> dict[str, Any]:
        copied = dict(result)
        records = copied.get("records")
        if locale not in SAFE_LOCALES or not isinstance(records, list):
            return copied
        enriched = [self._record(dict(record), locale) for record in records if isinstance(record, dict)]
        labels = {
            record.get("entity_key"): record.get("display_label")
            for record in enriched
            if record.get("display_label")
        }
        for record in enriched:
            payload = record.get("payload")
            if not isinstance(payload, dict):
                continue
            partner_content = record.get("partner_content_sha256")
            partner_key = payload.get("partner_key")
            if isinstance(partner_key, str) and isinstance(partner_content, str):
                partner_label = self._labels.get(
                    (locale, "partner", partner_key, partner_content)
                )
                if partner_label:
                    record["partner_display_label"] = partner_label
            item_label = labels.get(payload.get("item_key"))
            unit_label = labels.get(payload.get("unit_key"))
            partner_label = labels.get(partner_key)
            if item_label:
                record["item_display_label"] = item_label
            if unit_label:
                record["unit_display_label"] = unit_label
            if partner_label:
                record["partner_display_label"] = partner_label
        copied["records"] = enriched
        copied["display_locale"] = locale
        copied["source_values_unchanged"] = True
        return copied

    def label_for(self, record: Mapping[str, Any], locale: str | None) -> str | None:
        if locale not in SAFE_LOCALES:
            return None
        entity_type = record.get("entity_type")
        entity_key = record.get("entity_key")
        content_sha256 = record.get("content_sha256")
        if not all(isinstance(value, str) for value in (entity_type, entity_key, content_sha256)):
            return None
        return self._labels.get((locale, entity_type, entity_key, content_sha256))

    def _record(self, record: dict[str, Any], locale: str) -> dict[str, Any]:
        label = self.label_for(record, locale)
        if label:
            record["display_label"] = label
        return record
