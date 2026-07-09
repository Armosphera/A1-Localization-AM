import { test } from "node:test";
import { strict as assert } from "node:assert";
import { CitationValidator } from "../src/citation.js";
import type { LegalDocument } from "../src/schemas/legal-document.js";

function doc(
  document_id: string,
  status: LegalDocument["status"],
  retrieved_at = new Date().toISOString(),
): LegalDocument {
  return {
    document_id,
    source_name: "arlis",
    source_url: "https://example.com",
    source_type: "law",
    jurisdiction: "RA",
    authority: "Test",
    act_number: "T-1",
    title_hy: "t",
    title_ru: "t",
    title_en: "t",
    adopted_date: "2026-01-01",
    effective_date: "2026-01-01",
    status,
    version_hash: "0".repeat(64),
    language: "hy",
    topic_tags: [],
    export_tags: [],
    business_function_tags: [],
    sector_tags: [],
    retrieved_at,
    content_sections: [
      { article_number: "1", section_title: "x", text: "x" },
    ],
  };
}

test("CitationValidator rejects missing citation", () => {
  const v = new CitationValidator([]);
  const result = v.validate([], {});
  assert.equal(result.valid, false);
  assert.ok(result.issues.some((i) => i.includes("no documents cited")));
});

test("CitationValidator rejects unknown document id", () => {
  const v = new CitationValidator([doc("a", "in_force")]);
  const result = v.validate(["nonexistent"], {});
  assert.equal(result.valid, false);
  assert.ok(result.issues.some((i) => i.includes("not found in corpus")));
});

test("CitationValidator rejects repealed act", () => {
  const v = new CitationValidator([doc("a", "repealed")]);
  const result = v.validate(["a"], {});
  assert.equal(result.valid, false);
  assert.ok(result.issues.some((i) => i.includes("repealed")));
});

test("CitationValidator rejects expired act", () => {
  const v = new CitationValidator([doc("a", "expired")]);
  const result = v.validate(["a"], {});
  assert.equal(result.valid, false);
  assert.ok(result.issues.some((i) => i.includes("expired")));
});

test("CitationValidator rejects stale document older than maxAgeDays", () => {
  const long_ago = new Date(Date.now() - 1000 * 60 * 60 * 24 * 800).toISOString();
  const v = new CitationValidator([doc("a", "in_force", long_ago)]);
  const result = v.validate(["a"], { maxAgeDays: 30 });
  assert.equal(result.valid, false);
  assert.ok(result.issues.some((i) => i.includes("stale")));
});

test("CitationValidator accepts a fresh in_force document", () => {
  const v = new CitationValidator([doc("a", "in_force")]);
  const result = v.validate(["a"], { maxAgeDays: 365 });
  assert.equal(result.valid, true);
  assert.deepEqual(result.issues, []);
});

test("CitationValidator.allowEmpty lets empty citations pass", () => {
  const v = new CitationValidator([]);
  const result = v.validate([], { allowEmpty: true });
  assert.equal(result.valid, true);
});

test("CitationValidator.resolveAll returns documents in order", () => {
  const v = new CitationValidator([doc("a", "in_force"), doc("b", "draft")]);
  const result = v.resolveAll(["b", "a", "missing"]);
  assert.equal(result.length, 2);
  assert.equal(result[0].document_id, "b");
  assert.equal(result[1].document_id, "a");
});