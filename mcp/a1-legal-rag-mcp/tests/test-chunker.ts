import { test } from "node:test";
import { strict as assert } from "node:assert";
import { Chunker, countTokens } from "../src/chunker.js";
import { createAllIngestors } from "../src/ingestors/index.js";
import { DocumentNormalizer } from "../src/normalizer.js";
import { FIXTURES_ROOT } from "./fixtures-loader.js";

test("countTokens is non-zero for non-empty text", () => {
  assert.ok(countTokens("Հայաստանի Հանրապետություն") > 0);
  assert.equal(countTokens(""), 0);
  assert.equal(countTokens("   "), 0);
});

test("Chunker produces at least one chunk per content_section", async () => {
  const ingestors = createAllIngestors(FIXTURES_ROOT);
  const normalizer = new DocumentNormalizer();
  const records = await ingestors.arlis.fetch();
  const doc = normalizer.normalize("arlis", records[0]);
  const chunker = new Chunker({ maxTokensPerChunk: 256 });
  const chunks = chunker.chunk(doc);
  assert.ok(chunks.length >= doc.content_sections.length);
  for (const chunk of chunks) {
    assert.equal(chunk.document_id, doc.document_id);
    assert.ok(chunk.article_number.length > 0);
    assert.ok(chunk.section_title.length >= 0);
    assert.ok(chunk.text.length > 0);
    assert.ok(chunk.token_count > 0);
  }
});

test("Chunker keeps article_number on every chunk", async () => {
  const ingestors = createAllIngestors(FIXTURES_ROOT);
  const normalizer = new DocumentNormalizer();
  const chunker = new Chunker({ maxTokensPerChunk: 64 });
  const records = await ingestors.src_tax.fetch();
  const doc = normalizer.normalize("src_tax", records[0]);
  const chunks = chunker.chunk(doc);
  for (const chunk of chunks) {
    assert.ok(chunk.article_number, `chunk ${chunk.chunk_id} missing article_number`);
  }
});

test("Chunker splits long sections but preserves chunk order", () => {
  const chunker = new Chunker({ maxTokensPerChunk: 16 });
  const longText = Array.from(
    { length: 200 },
    (_, i) => `Sentence number ${i}.`,
  ).join(" ");
  const doc = {
    document_id: "test-doc",
    source_name: "arlis" as const,
    source_url: "https://example.com",
    source_type: "law" as const,
    jurisdiction: "RA" as const,
    authority: "test",
    act_number: "TEST-1",
    title_hy: "t",
    title_ru: "t",
    title_en: "t",
    adopted_date: "2026-01-01",
    effective_date: "2026-01-01",
    status: "in_force" as const,
    version_hash: "0".repeat(64),
    language: "en" as const,
    topic_tags: [],
    export_tags: [],
    business_function_tags: [],
    sector_tags: [],
    retrieved_at: "2026-01-01T00:00:00.000Z",
    content_sections: [
      {
        article_number: "1",
        section_title: "long",
        text: longText,
      },
    ],
  };
  const chunks = chunker.chunk(doc);
  assert.ok(chunks.length > 1, "long section should split into multiple chunks");
  for (let i = 1; i < chunks.length; i++) {
    assert.equal(
      chunks[i].chunk_index,
      chunks[i - 1].chunk_index + 1,
      "chunk_index must be sequential",
    );
  }
});