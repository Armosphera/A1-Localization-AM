"""Deterministic and fail-closed C2 legal-corpus snapshot tests."""

from __future__ import annotations

import copy
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from scripts import legal_corpus_snapshot as snapshot

FIXTURE = snapshot.ROOT / "tests" / "fixtures" / "legal_corpus_c2"
SPEC = FIXTURE / "spec.json"
EXPECTED = json.loads((FIXTURE / "expected.json").read_text(encoding="utf-8"))


class TestLegalCorpusSnapshot(unittest.TestCase):
    def build(self, root: Path) -> snapshot.SnapshotResult:
        return snapshot.build_snapshot(SPEC, root / "snapshots")

    def test_synthetic_snapshot_is_reproducible_idempotent_and_protected(self):
        with tempfile.TemporaryDirectory() as first_temp, tempfile.TemporaryDirectory() as second_temp:
            first = self.build(Path(first_temp))
            repeated = self.build(Path(first_temp))
            second = self.build(Path(second_temp))

            self.assertEqual(first.snapshot_id, EXPECTED["snapshot_id"])
            self.assertEqual(first.manifest_sha256, EXPECTED["manifest_sha256"])
            self.assertEqual(first, repeated)
            self.assertEqual(first.snapshot_id, second.snapshot_id)
            self.assertEqual(
                (first.path / "manifest.json").read_bytes(),
                (second.path / "manifest.json").read_bytes(),
            )
            self.assertEqual(snapshot.verify_snapshot(first.path), first)
            self.assertEqual(first.document_count, 1)
            self.assertEqual(first.passage_count, 2)
            for path in [first.path, *first.path.rglob("*")]:
                self.assertEqual(path.stat().st_mode & 0o077, 0)

    def test_manifest_has_metadata_only_while_private_document_has_passages(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = self.build(Path(temporary))
            manifest_bytes = (result.path / "manifest.json").read_bytes()
            self.assertNotIn("ՍԻՆԹԵՏԻԿ".encode(), manifest_bytes)
            manifest = json.loads(manifest_bytes)
            document = json.loads((result.path / manifest["documents"][0]["file"]).read_bytes())
            self.assertTrue(document["passages"][0]["text"].startswith("ՍԻՆԹԵՏԻԿ ԹԵՍՏԱՅԻՆ ՆՅՈՒԹ"))
            self.assertFalse(manifest["source_body_may_enter_git"])
            self.assertFalse(manifest["contains_external_source_text"])
            self.assertFalse(manifest["runtime_integration_enabled"])
            self.assertFalse(manifest["production_release_enabled"])

    def test_object_tampering_is_detected(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = self.build(Path(temporary))
            manifest = json.loads((result.path / "manifest.json").read_bytes())
            target = result.path / manifest["objects"][0]["path"]
            target.write_bytes(target.read_bytes() + b"tamper")
            os.chmod(target, 0o600)
            with self.assertRaises(snapshot.CorpusSnapshotError):
                snapshot.verify_snapshot(result.path)

    def test_training_redistribution_and_production_escalation_are_denied(self):
        with tempfile.TemporaryDirectory() as temporary:
            fixture = Path(temporary) / "fixture"
            shutil.copytree(FIXTURE, fixture)
            request_path = fixture / "request.json"
            spec_path = fixture / "spec.json"
            for flag in ("model_training", "redistribution", "bulk_crawl"):
                request = json.loads((FIXTURE / "request.json").read_text(encoding="utf-8"))
                request[flag] = True
                request_path.write_text(json.dumps(request), encoding="utf-8")
                with self.subTest(flag=flag), self.assertRaises(snapshot.CorpusSnapshotError):
                    snapshot.build_snapshot(spec_path, Path(temporary) / f"output-{flag}")
            spec = json.loads((FIXTURE / "spec.json").read_text(encoding="utf-8"))
            spec["production_release_enabled"] = True
            spec_path.write_text(json.dumps(spec), encoding="utf-8")
            request_path.write_bytes((FIXTURE / "request.json").read_bytes())
            with self.assertRaises(snapshot.CorpusSnapshotError):
                snapshot.build_snapshot(spec_path, Path(temporary) / "output-production")

    def test_symbolic_link_source_is_denied(self):
        with tempfile.TemporaryDirectory() as temporary:
            fixture = Path(temporary) / "fixture"
            shutil.copytree(FIXTURE, fixture)
            source = fixture / "source.txt"
            source.unlink()
            source.symlink_to(FIXTURE / "source.txt")
            with self.assertRaises(snapshot.CorpusSnapshotError):
                snapshot.build_snapshot(fixture / "spec.json", Path(temporary) / "output")

    def test_unmarked_text_cannot_be_disguised_as_synthetic(self):
        with tempfile.TemporaryDirectory() as temporary:
            fixture = Path(temporary) / "fixture"
            shutil.copytree(FIXTURE, fixture)
            (fixture / "extracted.txt").write_text("Սա նշագրված սինթետիկ նյութ չէ։\n", encoding="utf-8")
            with self.assertRaises(snapshot.CorpusSnapshotError):
                snapshot.build_snapshot(fixture / "spec.json", Path(temporary) / "output")

    def test_external_original_cannot_hide_behind_marked_synthetic_extraction(self):
        with tempfile.TemporaryDirectory() as temporary:
            fixture = Path(temporary) / "fixture"
            shutil.copytree(FIXTURE, fixture)
            (fixture / "source.txt").write_text("External body hidden by fixture extraction.\n", encoding="utf-8")
            with self.assertRaises(snapshot.CorpusSnapshotError):
                snapshot.build_snapshot(fixture / "spec.json", Path(temporary) / "output")

    def test_non_synthetic_source_body_cannot_live_in_tracked_tree(self):
        with self.assertRaises(snapshot.CorpusSnapshotError):
            snapshot._protected_location(FIXTURE / "source.txt", False, "source file")

    def test_lineage_requires_closed_non_overlapping_predecessor(self):
        prior = {
            "document_id": "act-v1",
            "publication_date": "2025-01-01",
            "effective_from": "2025-01-01",
            "effective_to": None,
            "supersedes_document_id": None,
        }
        current = {
            "document_id": "act-v2",
            "publication_date": "2026-01-01",
            "effective_from": "2026-01-01",
            "effective_to": None,
            "supersedes_document_id": "act-v1",
        }
        with self.assertRaises(snapshot.CorpusSnapshotError):
            snapshot._validate_lineage([prior, current])
        closed = copy.deepcopy(prior)
        closed["effective_to"] = "2025-12-31"
        snapshot._validate_lineage([closed, current])

    def test_text_normalization_and_long_passages_are_deterministic(self):
        raw = ("  Առաջին\r\n\r\n" + "բ" * (snapshot.MAX_PASSAGE_CHARS + 5) + "  ").encode()
        normalized = snapshot._normalize_text(raw)
        passages = snapshot.chunk_text(normalized)
        self.assertEqual(passages[0], "Առաջին")
        self.assertEqual(len(passages[1]), snapshot.MAX_PASSAGE_CHARS)
        self.assertEqual(len(passages[2]), 5)
        self.assertEqual(snapshot._normalize_text(normalized), normalized)


if __name__ == "__main__":
    unittest.main()
