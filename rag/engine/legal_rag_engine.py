#!/usr/bin/env python3
"""Offline fixture Legal RAG engine for A1.

This is not the production vector database. It is a deterministic, citation-first
prototype used by CI and by developers before PostgreSQL/pgvector is connected.
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class LegalDocument:
    id: str
    title: str
    source_url: str
    source_type: str
    authority: str
    status: str
    language: str
    retrieved_at: str
    text: str
    tags: list[str]


def load_fixture(path: Path) -> list[LegalDocument]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    docs = payload.get("documents", payload if isinstance(payload, list) else [])
    return [LegalDocument(**doc) for doc in docs]


def create_index(db_path: Path, docs: Iterable[LegalDocument]) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as con:
        con.execute("DROP TABLE IF EXISTS legal_documents")
        con.execute("DROP TABLE IF EXISTS legal_fts")
        con.execute(
            """
            CREATE TABLE legal_documents (
              id TEXT PRIMARY KEY,
              title TEXT NOT NULL,
              source_url TEXT NOT NULL,
              source_type TEXT NOT NULL,
              authority TEXT NOT NULL,
              status TEXT NOT NULL,
              language TEXT NOT NULL,
              retrieved_at TEXT NOT NULL,
              text TEXT NOT NULL,
              tags_json TEXT NOT NULL
            )
            """
        )
        con.execute("CREATE VIRTUAL TABLE legal_fts USING fts5(id UNINDEXED, title, text, tags)")
        for doc in docs:
            con.execute(
                "INSERT INTO legal_documents VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (doc.id, doc.title, doc.source_url, doc.source_type, doc.authority, doc.status, doc.language, doc.retrieved_at, doc.text, json.dumps(doc.tags, ensure_ascii=False)),
            )
            con.execute(
                "INSERT INTO legal_fts VALUES (?, ?, ?, ?)",
                (doc.id, doc.title, doc.text, " ".join(doc.tags)),
            )
        con.commit()


def search(db_path: Path, query: str, limit: int = 5) -> list[dict]:
    safe_terms = [term for term in re.split(r"\s+", query.strip()) if term]
    if not safe_terms:
        return []
    # FTS5 boolean grammar is stricter than normal search. Quote terms to avoid syntax failures.
    fts_query = " OR ".join(f'"{term}"' for term in safe_terms[:8])
    with sqlite3.connect(db_path) as con:
        con.row_factory = sqlite3.Row
        rows = con.execute(
            """
            SELECT d.*, snippet(legal_fts, 2, '[', ']', '…', 32) AS snippet,
                   bm25(legal_fts) AS rank
            FROM legal_fts
            JOIN legal_documents d ON d.id = legal_fts.id
            WHERE legal_fts MATCH ?
            ORDER BY rank
            LIMIT ?
            """,
            (fts_query, limit),
        ).fetchall()
    return [
        {
            "id": row["id"],
            "title": row["title"],
            "source_url": row["source_url"],
            "source_type": row["source_type"],
            "authority": row["authority"],
            "status": row["status"],
            "snippet": row["snippet"],
            "rank": row["rank"],
        }
        for row in rows
    ]


def answer(db_path: Path, question: str) -> dict:
    hits = search(db_path, question, limit=5)
    if not hits:
        return {
            "refusal": True,
            "conclusion": "No grounded answer found in the indexed legal corpus.",
            "citations": [],
            "disclaimer": "Not legal advice. Add or refresh official sources before acting.",
        }
    return {
        "refusal": False,
        "conclusion": "Fixture-grounded draft answer. Review cited source text before operational use.",
        "basis": [hit["snippet"] for hit in hits],
        "citations": [
            {"title": hit["title"], "source_url": hit["source_url"], "authority": hit["authority"], "status": hit["status"]}
            for hit in hits
        ],
        "disclaimer": "Not legal advice. Validate with counsel and official source text before action.",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="A1 Legal RAG offline fixture engine")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_index = sub.add_parser("index")
    p_index.add_argument("--fixture", required=True)
    p_index.add_argument("--db", required=True)
    p_search = sub.add_parser("search")
    p_search.add_argument("--db", required=True)
    p_search.add_argument("--query", required=True)
    p_answer = sub.add_parser("answer")
    p_answer.add_argument("--db", required=True)
    p_answer.add_argument("--question", required=True)
    args = parser.parse_args(argv)
    if args.cmd == "index":
        create_index(Path(args.db), load_fixture(Path(args.fixture)))
        print(json.dumps({"ok": True, "db": args.db}, ensure_ascii=False))
    elif args.cmd == "search":
        print(json.dumps({"hits": search(Path(args.db), args.query)}, ensure_ascii=False, indent=2))
    elif args.cmd == "answer":
        print(json.dumps(answer(Path(args.db), args.question), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
