import { test } from "node:test";
import { strict as assert } from "node:assert";
import {
  NOT_LEGAL_ADVICE_DISCLAIMER,
  ARMENIAN_DISCLAIMER,
} from "../src/answer.js";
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
  const engine = new AnswerEngine(
    vectorStore,
    embedder,
    corpus.allDocuments(),
    { topK: 5, minScore: 0.5 },
  );
  return { engine, corpus };
}

test("disclaimer constants contain the required substrings", () => {
  assert.match(NOT_LEGAL_ADVICE_DISCLAIMER, /NOT LEGAL ADVICE/);
  assert.match(ARMENIAN_DISCLAIMER, /իրավական խորհրդատվություն չէ/);
});

test("every successful answer includes the NOT LEGAL ADVICE disclaimer", async () => {
  const { engine, corpus } = await buildEngine();
  // Query with the chunk text directly (not section text) so the mock
  // embedder yields cosine ≈ 1.0 against the corresponding chunk —
  // the only reliable way to trigger an `answered` outcome under the
  // 0.5 minScore threshold.
  const chunks = corpus.allChunks();
  const queries = chunks.slice(0, 5).map((c) => c.text);
  let answeredCount = 0;
  for (const q of queries) {
    const result = await engine.answer(q);
    if (!result.ok) continue;
    answeredCount += 1;
    assert.match(
      result.answer_md,
      /NOT LEGAL ADVICE/,
      `answer must contain 'NOT LEGAL ADVICE'`,
    );
    assert.match(
      result.answer_md,
      /իրավական խորհրդատվություն չէ/,
      `answer must contain Armenian disclaimer`,
    );
  }
  assert.ok(
    answeredCount > 0,
    `at least one chunk-derived query should match — chunk count ${chunks.length}`,
  );
});