#!/usr/bin/env python3
"""Apply the owner-authorized chrome-menu repair delta to exact Armenian overlays.

The repair set fixes clear defects among the visible-chrome terms that back the
untranslated ``ir_ui_menu`` rows of the live databases (see
``data/evidence/chrome_menus/``): mistranslations, mojibake, typos, and
intra-graph inconsistencies.  Every repair is exact-source and exact-before
bound, mirrors an already-reviewed correct form elsewhere in the graph where
one exists, and is recorded in a public delta manifest.

Without ``--authorization`` the tool only supports ``--dry-run``, which stages
nothing and reports whether every exact-before binding still matches the
overlays.  Applying requires an owner authorization file bound to both the
current ``graph_sha256`` and the ``repair_set_sha256`` of the table below.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from copy import deepcopy
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import apply_translation_h2_receipt  # noqa: E402
from scripts import build_translation_h2_packet as packet_builder  # noqa: E402
from scripts.exact_translation_graph import (  # noqa: E402
    PROVENANCE_PREFIX,
    REVIEW_STATE_PREFIX,
    load_unique_entries,
    refresh_overlay_inventory,
    sha256_file,
    validate,
    validate_translation,
    write_overlay,
)

DELTA_PATH = Path("data/review/chrome_menu_repair_delta.json")
VALIDATION_STATUS_PATH = Path("i18n/validation_status.json")
AUTHORIZATION_DECISION = "APPROVE_CORE_CHROME_MENU_REPAIRS"
PROVENANCE_TEMPLATE = "owner-authorized-chrome-menu-repair:{date}"

# (module, msgid) -> (exact before, after, rationale).  All entries have an
# empty msgctxt.  "align <module>" means the after-form already exists as the
# reviewed translation of the same source term in that module's overlay.
REPAIRS: dict[tuple[str, str], tuple[str, str, str]] = {
    ("base", "Access Rights"): (
        "Իրավունքների անհամապատասխանություն",
        "Հասանելիության իրավունքներ",
        "Before-text means 'rights mismatch'; align web",
    ),
    ("base", "Record Rules"): (
        "Ձևաթղթերի կանոններ",
        "Գրառումների կանոններ",
        "Before-text means 'form/template rules'; align web",
    ),
    ("base", "Scheduled Actions"): (
        "Նախնական գործողություններ",
        "Նախատեսված գործողություններ",
        "Before-text means 'preliminary actions'; align the reviewed "
        "'Scheduled Messages'/'Apply Scheduled Upgrades' family",
    ),
    ("mail", "Scheduled Actions"): (
        "Նախնական գործողություններ",
        "Նախատեսված գործողություններ",
        "Same defect as base; keep ir.cron naming consistent",
    ),
    ("base", "Scheduled Actions Triggers"): (
        "Նախնական գործողությունների խթանիչներ",
        "Նախատեսված գործողությունների գործարկիչներ",
        "'Խթանիչ' means 'stimulant'; trigger is 'գործարկիչ'",
    ),
    ("base", "Logging"): (
        "Մուտքագրում",
        "Լոգեր",
        "Before-text means 'data entry'; ir.logging lists system logs; "
        "align 'Privacy Logs'",
    ),
    ("base", "Attachments"): (
        "Միացվածքներ",
        "Կցվածներ",
        "Non-standard coinage; align mail/web",
    ),
    ("account", "Attachments"): (
        "Միացվածքներ",
        "Կցվածներ",
        "Same defect as base; align mail/web",
    ),
    ("mrp", "Attachments"): (
        "Միացվածքներ",
        "Կցվածներ",
        "Same defect as base; align mail/web",
    ),
    ("base", "Custom Shortcuts"): (
        "Հատուկ կարճ հղումներ",
        "Անհատական դյուրանցումներ",
        "Before-text means 'special short links'; UI shortcut is 'դյուրանցում'",
    ),
    ("base", "Application Terms"): (
        "Կիրառության Պայմաններ",
        "Հավելվածի տերմիններ",
        "Before-text reads as 'terms of use'; the menu lists translatable "
        "UI terms",
    ),
    ("base", "Users & Companies"): (
        "Օգտատերեր & Ընկերություններ",
        "Օգտատերեր և ընկերություններ",
        "Armenian conjunction and casing; align 'Sequences & Identifiers'",
    ),
    ("base", "Sequences & Identifiers"): (
        "Հաջորդականություններ և նույնացուցիչներ",
        "Հաջորդականություններ և նույնականացուցիչներ",
        "Align the reviewed 'External Identifiers' form",
    ),
    ("base", "Apps"): (
        "Ծրագրեր",
        "Հավելվածներ",
        "Three different words are used for Apps; unify on the reviewed "
        "'Third-Party Apps'/'Update Apps List' family",
    ),
    ("base_import_module", "Apps"): (
        "Ծրագրեր",
        "Հավելվածներ",
        "Same unification as base",
    ),
    ("base", "Main Apps"): (
        "Հիմնական կիրառություններ",
        "Հիմնական հավելվածներ",
        "Same unification as base",
    ),
    ("base", "User Devices"): (
        "Օգտատերի սարքեր",
        "Օգտատերերի սարքեր",
        "Broken declension; the menu lists devices of all users",
    ),
    ("base", "Client Actions"): (
        "Հաճախորդի գործողություններ",
        "Կլիենտի գործողություններ",
        "'Հաճախորդ' means customer; ir.actions.client is the web client",
    ),
    ("base", "Outgoing Mail Servers"): (
        "Դուրս եկող նամակների սերվերներ",
        "Ելքային էլ. փոստի սերվերներ",
        "Pair with the reviewed 'Incoming Mail Servers' form",
    ),
    ("base", "Assets"): (
        "Ակտիվներ",
        "Վեբ ռեսուրսներ",
        "ir.asset bundles are web assets, not financial assets; avoids "
        "confusing an accounting audience",
    ),
    ("base", "Profiling"): (
        "Վերլուծություն",
        "Պրոֆիլավորում",
        "Before-text means 'analysis' and collides with Analysis terms",
    ),
    ("mail", "Subtypes"): (
        "Առաջարկել հաջորդ գործունեությունը",
        "Ենթատեսակներ",
        "Before-text means 'Suggest the next activity' (copy of an "
        "unrelated string)",
    ),
    ("mail", "Activity Types"): (
        "Գործունեությունը կատարող",
        "Գործունեության տեսակներ",
        "Before-text means 'the one performing the activity'; align project",
    ),
    ("sale", "Activity Types"): (
        "Գործունեությունը կատարող",
        "Գործունեության տեսակներ",
        "Same defect as mail; align project",
    ),
    ("mail", "Activity Plans"): (
        "Գործունեության վիճակ",
        "Գործունեության պլաններ",
        "Before-text means 'activity status'; align the reviewed singular "
        "'Activity Plan'",
    ),
    ("project", "Activity Plans"): (
        "Գործունեության վիճակ",
        "Գործունեության պլաններ",
        "Same defect as mail",
    ),
    ("sale", "Activity Plans"): (
        "Գործունեության վիճակ",
        "Գործունեության պլաններ",
        "Same defect as mail",
    ),
    ("mail", "Activity Overview"): (
        "Գործունեության գերակայություն",
        "Գործունեության ակնարկ",
        "Before-text means 'activity supremacy/priority'",
    ),
    ("mail", "User Settings"): (
        "Օգտատիրոչ կարգավորումներ",
        "Օգտատիրոջ կարգավորումներ",
        "Typo; align web",
    ),
    ("mail", "Mail Gateway Allowed"): (
        "Թույլատրված էլ. փոսթգեյթեր",
        "Թույլատրված փոստային դարպասներ",
        "'Փոսթգեյթեր' is not an Armenian word",
    ),
    ("mail", "ICE Servers"): (
        "ICE Սերվերներ",
        "ICE սերվերներ",
        "Armenian lowercases common nouns inside a phrase",
    ),
    ("mail", "Email Templates"): (
        "Էլ. ձևանմուշներ",
        "Էլ. փոստի ձևանմուշներ",
        "Before-text reads 'electronic templates'; align 'Incoming Mail "
        "Servers' family",
    ),
    ("sms", "SMS Templates"): (
        "ծՏ ձևանմուշներ",
        "SMS ձևանմուշներ",
        "'ծՏ' is mojibake; SMS stays Latin elsewhere in the module",
    ),
    ("phone_validation", "Phone Blacklist"): (
        "Սև ցուցակ",
        "Հեռախոսահամարների սև ցանկ",
        "Drops 'Phone' and mixes ցուցակ/ցանկ; align 'Email Blacklist'",
    ),
    ("base_setup", "General Settings"): (
        "ԿԱՐԳԱՎՈՐՈՒՄՆԵՐ",
        "Ընդհանուր կարգավորումներ",
        "All-caps 'SETTINGS' on the General Settings menu; align base",
    ),
}


class ChromeMenuRepairError(ValueError):
    """Raised when the chrome-menu delta cannot be applied exactly."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ChromeMenuRepairError(message)


def _metadata(entry, prefix: str, *, module: str) -> str:
    values = [
        comment.removeprefix(prefix)
        for comment in entry.extracted_comments
        if comment.startswith(prefix)
    ]
    _require(
        len(values) == 1 and bool(values[0]),
        f"{module}: entry metadata is missing or duplicated",
    )
    return values[0]


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _atomic_write(path: Path, payload: bytes) -> None:
    temporary = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    temporary.write_bytes(payload)
    os.replace(temporary, path)


def repair_records(repairs: dict[tuple[str, str], tuple[str, str, str]]) -> list[dict[str, Any]]:
    records = [
        {
            "module": module,
            "msgid": source,
            "before": before,
            "after": after,
            "rationale": rationale,
            "source_sha256": _sha256_text(source),
            "before_target_sha256": _sha256_text(before),
            "after_target_sha256": _sha256_text(after),
        }
        for (module, source), (before, after, rationale) in repairs.items()
    ]
    records.sort(key=lambda item: (item["module"], item["msgid"]))
    return records


def repair_set_sha256(repairs: dict[tuple[str, str], tuple[str, str, str]]) -> str:
    return packet_builder.sha256_json(
        [
            [record["module"], record["msgid"], record["before"], record["after"]]
            for record in repair_records(repairs)
        ]
    )


def stage_repairs(
    root: Path,
    repairs: dict[tuple[str, str], tuple[str, str, str]],
    *,
    provenance: str,
) -> dict[Path, tuple[bytes, bytes]]:
    """Return staged overlay payloads as {path: (original, repaired)}."""
    by_module: dict[str, dict[str, tuple[str, str, str]]] = {}
    for (module, source), repair in repairs.items():
        by_module.setdefault(module, {})[source] = repair

    staged: dict[Path, tuple[bytes, bytes]] = {}
    with tempfile.TemporaryDirectory(prefix="a1-chrome-menu-delta-") as temporary:
        staging = Path(temporary)
        for module, module_repairs in sorted(by_module.items()):
            pot_path = root / "i18n/exact_pot" / f"{module}.pot"
            overlay_path = root / "i18n/overlays" / module / "hy.po"
            source_entries = load_unique_entries(pot_path)
            target_entries = load_unique_entries(overlay_path)
            translations = {}
            seen: set[str] = set()
            for identity, source_entry in source_entries.items():
                target = target_entries[identity]
                entry_provenance = _metadata(target, PROVENANCE_PREFIX, module=module)
                review_state = _metadata(target, REVIEW_STATE_PREFIX, module=module)
                repair = (
                    module_repairs.get(source_entry.msgid)
                    if not source_entry.msgctxt
                    else None
                )
                if repair is not None:
                    before, after, _rationale = repair
                    _require(
                        not source_entry.msgid_plural,
                        f"{module}: plural repair is not supported",
                    )
                    _require(
                        source_entry.msgid not in seen,
                        f"{module}: repair source is ambiguous: {source_entry.msgid!r}",
                    )
                    _require(
                        target.msgstr == before,
                        f"{module}: exact before text drifted: {source_entry.msgid!r}",
                    )
                    candidate = deepcopy(target)
                    candidate.msgstr = after
                    _require(
                        not validate_translation(source_entry, candidate),
                        f"{module}: repaired translation is invalid: "
                        f"{source_entry.msgid!r}",
                    )
                    entry_provenance = provenance
                    target = candidate
                    seen.add(source_entry.msgid)
                translations[identity] = (target, entry_provenance, review_state)
            _require(
                seen == set(module_repairs),
                f"{module}: repair source inventory is incomplete",
            )
            staged_path = staging / module / "hy.po"
            write_overlay(
                staged_path,
                module,
                source_entries.values(),
                translations,
                sha256_file(pot_path),
            )
            staged[overlay_path] = (overlay_path.read_bytes(), staged_path.read_bytes())
    return staged


def _authorization(
    path: Path, *, graph_sha256: str, expected_repair_set: str
) -> dict[str, Any]:
    value = apply_translation_h2_receipt._strict_json(path, maximum=256 * 1024)
    _require(
        value.get("decision") == AUTHORIZATION_DECISION,
        "owner authorization decision is not the chrome-menu repair decision",
    )
    _require(
        bool(str(value.get("owner_statement", "")).strip()),
        "owner authorization has no owner statement",
    )
    date = str(value.get("date", ""))
    _require(
        len(date) == 10 and date[4] == "-" and date[7] == "-",
        "owner authorization date must be YYYY-MM-DD",
    )
    binding = value.get("binding", {})
    _require(
        binding.get("graph_sha256") == graph_sha256,
        "owner authorization is not bound to the current exact graph",
    )
    _require(
        binding.get("repair_set_sha256") == expected_repair_set,
        "owner authorization is not bound to this exact repair set",
    )
    return value


def dry_run(root: Path) -> dict[str, Any]:
    coverage = json.loads((root / "i18n/coverage.json").read_text(encoding="utf-8"))
    staged = stage_repairs(
        root, REPAIRS, provenance=PROVENANCE_TEMPLATE.format(date="dry-run")
    )
    return {
        "schema_version": 1,
        "gate": "TRANSLATION_CHROME_MENU_DELTA",
        "mode": "dry_run",
        "graph_sha256": coverage.get("graph_sha256"),
        "repair_count": len(REPAIRS),
        "repair_set_sha256": repair_set_sha256(REPAIRS),
        "modules": sorted({module for module, _source in REPAIRS}),
        "repairs": repair_records(REPAIRS),
        "staged_overlays": {
            str(path.relative_to(root)): {
                "before_sha256": hashlib.sha256(original).hexdigest(),
                "after_sha256": hashlib.sha256(repaired).hexdigest(),
            }
            for path, (original, repaired) in sorted(staged.items())
        },
        "ok": True,
    }


def apply(*, root: Path, authorization: Path, receipt: Path) -> dict[str, Any]:
    root = root.resolve()
    completion_path = root / apply_translation_h2_receipt.COMPLETION_PATH
    completion = apply_translation_h2_receipt._strict_json(
        completion_path, maximum=256 * 1024
    )
    completion_schema = completion.get("schema_version")
    _require(
        isinstance(completion_schema, int)
        and not isinstance(completion_schema, bool)
        and completion_schema >= 2
        and completion.get("status") == "PASS_H2_COMPLETE"
        and completion.get("release_effect") == "PASS"
        and completion.get("production_translation_approved") is True
        and completion.get("mechanical_content_delta_applied") is True,
        "chrome-menu delta requires the mechanically-repaired H2 completion state",
    )
    delta_path = root / DELTA_PATH
    _require(not delta_path.exists(), "public chrome-menu delta already exists")
    _require(not receipt.exists(), "chrome-menu delta receipt already exists")

    coverage_before = json.loads(
        (root / "i18n/coverage.json").read_text(encoding="utf-8")
    )
    graph_sha256 = coverage_before.get("graph_sha256")
    _require(
        completion.get("graph_sha256") == graph_sha256,
        "H2 completion is not bound to the current exact graph",
    )
    expected_repair_set = repair_set_sha256(REPAIRS)
    value = _authorization(
        authorization,
        graph_sha256=graph_sha256,
        expected_repair_set=expected_repair_set,
    )
    provenance = PROVENANCE_TEMPLATE.format(date=value["date"])

    staged = stage_repairs(root, REPAIRS, provenance=provenance)
    before_completion_sha256 = sha256_file(completion_path)
    try:
        for path, (_original, repaired) in staged.items():
            _atomic_write(path, repaired)
        status = validate(root)
        _require(
            not status["issues"] and status["production_ready"] is True,
            "repaired graph is not production-ready",
        )
        coverage = refresh_overlay_inventory(root, status)
        _atomic_write(
            root / VALIDATION_STATUS_PATH, packet_builder.canonical_bytes(status)
        )
    except Exception:
        for path, (original, _repaired) in staged.items():
            _atomic_write(path, original)
        raise

    records = repair_records(REPAIRS)
    public_delta = {
        "schema_version": 1,
        "gate": "TRANSLATION_CHROME_MENU_DELTA",
        "status": "PASS_CHROME_MENU_DELTA",
        "release_effect": "PASS",
        "graph_sha256": graph_sha256,
        "owner_authorization_sha256": sha256_file(authorization),
        "superseded_completion_sha256": before_completion_sha256,
        "repair_count": len(records),
        "repair_set_sha256": expected_repair_set,
        "repairs": records,
        "translation_scope": (
            "Visible-chrome menu terms only; every repair is exact-before bound "
            "and keeps its review state."
        ),
        "provenance": (
            f"Processed by AI under the owner's explicit {value['date']} "
            "chrome-menu repair authorization."
        ),
    }
    _atomic_write(delta_path, packet_builder.canonical_bytes(public_delta))
    private_receipt = {
        **public_delta,
        "public_delta_sha256": sha256_file(delta_path),
        "post_apply_coverage_sha256": sha256_file(root / "i18n/coverage.json"),
        "post_apply_review_pending": coverage["review_pending"],
        "post_apply_production_ready": coverage["production_ready"],
    }
    receipt_path = packet_builder._write_owner_file(
        receipt, packet_builder.canonical_bytes(private_receipt)
    )

    superseding = {
        **completion,
        "schema_version": max(completion_schema, 3),
        "chrome_menu_delta_applied": True,
        "chrome_menu_delta_count": len(records),
        "chrome_menu_delta_manifest_sha256": sha256_file(delta_path),
        "chrome_menu_delta_receipt_sha256": sha256_file(receipt_path),
        "superseded_completion_sha256": before_completion_sha256,
        "translation_content_changed": True,
        "translation_content_change_scope": (
            "owner_authorized_mechanical_placeholder_and_chrome_menu_repairs"
        ),
        "provenance": (
            f"Processed by AI under the owner's explicit {value['date']} "
            "chrome-menu repair authorization; the visible-chrome menu delta "
            "supersedes the placeholder-only completion."
        ),
    }
    _atomic_write(completion_path, packet_builder.canonical_bytes(superseding))
    return superseding


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--authorization", type=Path)
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.dry_run:
            report = dry_run(args.root.resolve())
        else:
            if not (args.authorization and args.receipt):
                parser.error("apply requires --authorization and --receipt")
            report = apply(
                root=args.root,
                authorization=args.authorization,
                receipt=args.receipt,
            )
    except (
        OSError,
        UnicodeError,
        ValueError,
        json.JSONDecodeError,
        ChromeMenuRepairError,
    ) as exc:
        print(f"[i18n-chrome] FAIL {exc}", file=sys.stderr)
        return 2
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(
            json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
    mode = "dry-run" if args.dry_run else "applied"
    print(
        f"[i18n-chrome] PASS {mode} repairs={len(REPAIRS)} "
        f"repair_set_sha256={repair_set_sha256(REPAIRS)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
