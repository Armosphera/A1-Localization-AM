import { test } from "node:test";
import { strict as assert } from "node:assert";
import { resolve as resolvePath } from "node:path";
import { fileURLToPath } from "node:url";
import { dirname } from "node:path";
import { createAllIngestors } from "../src/ingestors/index.js";
import { DocumentNormalizer } from "../src/normalizer.js";
import { loadAllFixtures, FIXTURES_ROOT } from "./fixtures-loader.js";

const __dirname = dirname(fileURLToPath(import.meta.url));

void __dirname;

const ingestors = createAllIngestors(FIXTURES_ROOT);

test("ArlisIngestor loads its fixtures", async () => {
  const records = await ingestors.arlis.fetch();
  assert.ok(records.length >= 1);
  const norm = ingestors.arlis.normalize(records[0]);
  assert.equal(norm.source_name, "arlis");
  assert.ok(norm.content_sections.length >= 1);
  assert.match(norm.version_hash, /^[a-f0-9]{64}$/);
});

test("SrcTaxIngestor loads its fixtures", async () => {
  const records = await ingestors.src_tax.fetch();
  assert.ok(records.length >= 1);
  const norm = ingestors.src_tax.normalize(records[0]);
  assert.equal(norm.source_name, "src_tax");
});

test("SrcCustomsIngestor loads its fixtures", async () => {
  const records = await ingestors.src_customs.fetch();
  assert.ok(records.length >= 1);
  const norm = ingestors.src_customs.normalize(records[0]);
  assert.equal(norm.source_name, "src_customs");
});

test("MinistryEconomyIngestor loads its fixtures", async () => {
  const records = await ingestors.ministry_economy.fetch();
  assert.ok(records.length >= 1);
  const norm = ingestors.ministry_economy.normalize(records[0]);
  assert.equal(norm.source_name, "ministry_economy");
});

test("ExportDocsIngestor loads its fixtures", async () => {
  const records = await ingestors.export_docs.fetch();
  assert.ok(records.length >= 1);
  const norm = ingestors.export_docs.normalize(records[0]);
  assert.equal(norm.source_name, "export_docs");
});

test("NationalSingleWindowIngestor loads its fixtures", async () => {
  const records = await ingestors.national_single_window.fetch();
  assert.ok(records.length >= 1);
  const norm = ingestors.national_single_window.normalize(records[0]);
  assert.equal(norm.source_name, "national_single_window");
});

test("DocumentNormalizer recomputes version_hash", async () => {
  const fixtures = await loadAllFixtures();
  const normalizer = new DocumentNormalizer();
  const seen = new Set<string>();
  for (const { sourceDir, record } of fixtures) {
    const sourceName = record.source_name as Parameters<typeof normalizer.normalize>[0];
    const norm = normalizer.normalize(sourceName, record);
    assert.notEqual(norm.version_hash, "0".repeat(64));
    assert.match(norm.version_hash, /^[a-f0-9]{64}$/);
    assert.ok(!seen.has(norm.version_hash), "version_hash should be unique");
    seen.add(norm.version_hash);
    void sourceDir;
  }
});