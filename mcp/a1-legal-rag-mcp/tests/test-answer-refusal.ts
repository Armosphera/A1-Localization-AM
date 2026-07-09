import { test } from "node:test";
import { strict as assert } from "node:assert";
import { Corpus } from "../src/corpus.js";
import { createMemoryVectorStore } from "../src/vector-store/index.js";
import { createDefaultEmbedder } from "../src/embedding/index.js";
import { createAllIngestors } from "../src/ingestors/index.js";
import { AnswerEngine } from "../src/answer.js";
import { FIXTURES_ROOT } from "./fixtures-loader.js";

async function buildEngine() {
  const embedder = createDefaultEmbedder(64);
  const vectorStore = createMemoryVectorStore(embedder.dim);
  const corpus = new Corpus(
    createAllIngestors(FIXTURES_ROOT),
    vectorStore,
    embedder,
  );
  await corpus.refreshAll();
  // Use a minScore > the random-noise floor (0.125 stddev on 64-dim
  // unit vectors) so unrelated queries reliably fall below threshold.
  const engine = new AnswerEngine(
    vectorStore,
    embedder,
    corpus.allDocuments(),
    { topK: 5, minScore: 0.5 },
  );
  return { engine, corpus };
}

test("legal.answer refuses when no evidence matches", async () => {
  const { engine } = await buildEngine();
  // Random tokenized nonsense has cosine ≈ 0 against any chunk in the
  // 64-dim mock vector space; a 0.5 floor reliably filters it out.
  const result = await engine.answer(
    "qwertyzzz-asdfgh-12345-this-question-is-deliberately-nonsense",
  );
  assert.equal(result.ok, false);
  if (!result.ok) {
    assert.equal(result.outcome, "refused_no_evidence");
    assert.match(result.answer_md, /refused: no evidence/);
    assert.equal(result.cited_document_ids.length, 0);
  }
});

test("refusal answer contains no citations", async () => {
  const { engine } = await buildEngine();
  const result = await engine.answer("asdfghjkl-qwertyuiop-zzzzz-9999");
  assert.equal(result.ok, false);
  if (!result.ok) {
    assert.equal(result.cited_document_ids.length, 0);
    // The disclaimer still appears in the rendered refusal markdown.
    assert.match(result.answer_md, /NOT LEGAL ADVICE/);
  }
});

test("legal.answer refuses empty question", async () => {
  const { engine } = await buildEngine();
  const result = await engine.answer("   ");
  assert.equal(result.ok, false);
  if (!result.ok) {
    assert.equal(result.outcome, "refused_no_evidence");
  }
});