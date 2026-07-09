import { test } from "node:test";
import { strict as assert } from "node:assert";
import { readFile } from "node:fs/promises";
import { resolve as resolvePath } from "node:path";
import { fileURLToPath } from "node:url";
import { dirname } from "node:path";
import { loadAllFixtures, FIXTURES_ROOT } from "./fixtures-loader.js";

const __dirname = dirname(fileURLToPath(import.meta.url));
const SCHEMA_ROOT = resolvePath(
  __dirname,
  "..",
  "..",
  "..",
  "rag",
  "schemas",
);

/**
 * Lightweight structural validator. The schemas under rag/schemas/ are
 * JSON Schema draft-07; for v0.1 we assert only the required fields +
 * status enum (matches what the citation validator cares about). A
 * real schema-validator (ajv) is out of scope for this PR.
 */
const REQUIRED_FIELDS = [
  "document_id",
  "source_name",
  "source_url",
  "source_type",
  "jurisdiction",
  "authority",
  "act_number",
  "title_hy",
  "title_ru",
  "title_en",
  "adopted_date",
  "effective_date",
  "status",
  "version_hash",
  "language",
  "retrieved_at",
  "content_sections",
];

const ALLOWED_STATUS = new Set([
  "in_force",
  "repealed",
  "expired",
  "draft",
]);

const ALLOWED_SOURCES = new Set([
  "arlis",
  "src_tax",
  "src_customs",
  "ministry_economy",
  "export_docs",
  "national_single_window",
]);

test("rag/schemas/legal.document.json is parseable", async () => {
  const text = await readFile(
    resolvePath(SCHEMA_ROOT, "legal.document.json"),
    "utf-8",
  );
  const schema = JSON.parse(text);
  assert.equal(typeof schema, "object");
  assert.equal(schema.type, "object");
  assert.ok(Array.isArray(schema.required));
  for (const field of REQUIRED_FIELDS) {
    assert.ok(
      schema.required.includes(field),
      `schema is missing required field ${field}`,
    );
  }
});

test("every fixture satisfies the required-field contract", async () => {
  const fixtures = await loadAllFixtures();
  assert.ok(fixtures.length >= 6, "at least 6 fixture files expected");
  for (const { sourceDir, file, record } of fixtures) {
    for (const field of REQUIRED_FIELDS) {
      assert.ok(
        field in record,
        `${sourceDir}/${file} missing required field ${field}`,
      );
    }
    assert.ok(
      ALLOWED_SOURCES.has(record.source_name as string),
      `${sourceDir}/${file} has invalid source_name ${record.source_name}`,
    );
    assert.ok(
      ALLOWED_STATUS.has(record.status as string),
      `${sourceDir}/${file} has invalid status ${record.status}`,
    );
    assert.ok(
      Array.isArray(record.content_sections) &&
        (record.content_sections as unknown[]).length > 0,
      `${sourceDir}/${file} must have at least one content_section`,
    );
  }
});

test("every fixture sits under a known source folder", async () => {
  const fixtures = await loadAllFixtures();
  const seen = new Set<string>();
  for (const { sourceDir } of fixtures) seen.add(sourceDir);
  for (const expected of [
    "arlis",
    "src_tax",
    "src_customs",
    "ministry_economy",
    "export_docs",
    "national_single_window",
  ]) {
    assert.ok(seen.has(expected), `expected source '${expected}' to be present`);
  }
});

test("FIXTURES_ROOT resolves to a real directory", async () => {
  const { stat } = await import("node:fs/promises");
  const s = await stat(FIXTURES_ROOT);
  assert.ok(s.isDirectory());
});