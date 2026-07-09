from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin

from .redaction import redact_value, stable_hash, value_kind


@dataclass
class HtmlControl:
    tag: str
    name: str = ""
    control_id: str = ""
    input_type: str = ""
    label: str = ""
    value_kind: str = ""
    value_hash: str = ""
    required: bool = False
    hidden: bool = False


@dataclass
class HtmlLink:
    href: str
    text: str


@dataclass
class HtmlTable:
    index: int
    headers: list[str] = field(default_factory=list)
    row_count: int = 0


class DiscoveryParser(HTMLParser):
    def __init__(self, base_url: str = "") -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.controls: list[dict[str, Any]] = []
        self.links: list[dict[str, str]] = []
        self.tables: list[dict[str, Any]] = []
        self._current_link: dict[str, str] | None = None
        self._current_table: dict[str, Any] | None = None
        self._current_cell: str | None = None
        self._cell_text: list[str] = []
        self._current_row: list[str] | None = None
        self._labels_by_for: dict[str, str] = {}
        self._current_label_for: str | None = None
        self._current_label_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {k.lower(): (v or "") for k, v in attrs}
        if tag == "label":
            self._current_label_for = attr.get("for", "")
            self._current_label_text = []
        if tag in {"input", "select", "textarea", "button"}:
            value = attr.get("value", "")
            name = attr.get("name", "") or attr.get("id", "")
            control = {
                "tag": tag,
                "name": name,
                "id": attr.get("id", ""),
                "type": attr.get("type", "") if tag == "input" else tag,
                "required": "required" in attr,
                "hidden": tag == "input" and attr.get("type", "").lower() == "hidden",
                "value_kind": value_kind(value),
                "value_hash": stable_hash(value)[:16] if value else "",
                "value_preview": redact_value(name, value, strict=True),
            }
            self.controls.append(control)
        elif tag == "a" and attr.get("href"):
            self._current_link = {"href": urljoin(self.base_url, attr["href"]), "text": ""}
        elif tag == "table":
            self._current_table = {"index": len(self.tables) + 1, "headers": [], "row_count": 0, "sample_cells": []}
        elif tag == "tr" and self._current_table is not None:
            self._current_row = []
        elif tag in {"td", "th"} and self._current_table is not None:
            self._current_cell = tag
            self._cell_text = []

    def handle_data(self, data: str) -> None:
        if self._current_link is not None:
            self._current_link["text"] += data
        if self._current_cell is not None:
            self._cell_text.append(data)
        if self._current_label_for is not None:
            self._current_label_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "label" and self._current_label_for is not None:
            self._labels_by_for[self._current_label_for] = " ".join("".join(self._current_label_text).split())
            self._current_label_for = None
            self._current_label_text = []
        elif tag == "a" and self._current_link is not None:
            self._current_link["text"] = " ".join(self._current_link["text"].split())
            self.links.append(self._current_link)
            self._current_link = None
        elif tag in {"td", "th"} and self._current_table is not None and self._current_cell is not None:
            text = " ".join("".join(self._cell_text).split())
            safe_cell = redact_value(None, text, strict=True)
            if self._current_cell == "th":
                self._current_table["headers"].append(text[:80])
            elif len(self._current_table["sample_cells"]) < 20:
                self._current_table["sample_cells"].append(safe_cell)
            if self._current_row is not None:
                self._current_row.append(text)
            self._current_cell = None
            self._cell_text = []
        elif tag == "tr" and self._current_table is not None and self._current_row is not None:
            if self._current_row:
                self._current_table["row_count"] += 1
            self._current_row = None
        elif tag == "table" and self._current_table is not None:
            self.tables.append(self._current_table)
            self._current_table = None

    def close(self) -> None:
        super().close()
        # Attach labels after all labels have been parsed.
        for control in self.controls:
            label = self._labels_by_for.get(control.get("id", "")) or self._labels_by_for.get(control.get("name", "")) or ""
            control["label"] = label


def infer_candidate_entity(control: dict[str, Any]) -> str:
    hay = " ".join(str(control.get(k, "")) for k in ["name", "id", "label", "type"]).lower()
    if any(token in hay for token in ["partner", "customer", "supplier", "client", "buyer", "seller", "contragent", "payer"]):
        return "partner"
    if any(token in hay for token in ["product", "sku", "item", "goods", "barcode", "material"]):
        return "product"
    if any(token in hay for token in ["warehouse", "stock", "qty", "quantity", "balance"]):
        return "stock"
    if any(token in hay for token in ["order", "invoice", "shipment", "delivery", "waybill"]):
        return "document"
    return "unknown"


def discover_html(html: str, *, url: str = "", fragment: str = "", source: str = "fixture", strict_redaction: bool = True) -> dict[str, Any]:
    parser = DiscoveryParser(url)
    parser.feed(html)
    parser.close()
    controls = parser.controls
    hidden = [c for c in controls if c.get("hidden")]
    candidates: dict[str, int] = {}
    for control in controls:
        entity = infer_candidate_entity(control)
        control["candidate_entity"] = entity
        candidates[entity] = candidates.get(entity, 0) + 1
    return {
        "schema_version": "a1.legacy.discovery.v0.5",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": source,
        "url": url,
        "fragment": fragment,
        "html_hash": stable_hash(html),
        "summary": {
            "control_count": len(controls),
            "hidden_field_count": len(hidden),
            "link_count": len(parser.links),
            "table_count": len(parser.tables),
            "candidate_entities": candidates,
            "strict_redaction": strict_redaction,
        },
        "controls": controls,
        "hidden_field_names": [str(c.get("name") or c.get("id")) for c in hidden],
        "links": parser.links[:100],
        "tables": parser.tables[:20],
        "safety": {
            "contains_raw_values": False,
            "note": "Values are represented by kind/hash only. Review artifact before sharing outside LAN.",
        },
    }
