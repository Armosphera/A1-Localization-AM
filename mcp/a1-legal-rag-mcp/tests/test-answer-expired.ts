import { test } from "node:test";
import { strict as assert } from "node:assert";
import { Corpus } from "../src/corpus.js";
import { createMemoryVectorStore } from "../src/vector-store/index.js";
import { createDefaultEmbedder } from "../src/embedding/index.js";
import { createAllIngestors } from "../src/ingestors/index.js";
import { AnswerEngine } from "../src/answer.js";
import { FIXTURES_ROOT } from "./fixtures-loader.js";

test("legal.answer refuses to cite an expired act and emits a warning", async () => {
  const embedder = createDefaultEmbedder(64);
  const vectorStore = createMemoryVectorStore(embedder.dim);
  const corpus = new Corpus(
    createAllIngestors(FIXTURES_ROOT),
    vectorStore,
    embedder,
  );
  await corpus.refreshAll();

  // Mark ALL documents in the corpus as expired so the only possible
  // matches are expired — guarantees the engine returns a refused_expired
  // outcome regardless of which fixture the query happens to hit.
  const originals = corpus.allDocuments().map((d) => d.status);
  for (const d of corpus.allDocuments()) d.status = "expired";

  const engine = new AnswerEngine(
    vectorStore,
    embedder,
    corpus.allDocuments(),
    { topK: 5, minScore: 0.5 },
  );
  // Use a chunk-derived query so the mock embedder yields cosine ~ 1.0.
  const queryText = corpus.allChunks()[0]?.text ?? "x";
  const result = await engine.answer(queryText);

  // Restore originals for subsequent tests.
  for (let i = 0; i < corpus.allDocuments().length; i++) {
    corpus.allDocuments()[i].status = originals[i];
  }

  assert.equal(
    result.ok,
    false,
    "expired corpus must refuse to answer",
  );
  if (!result.ok) {
    assert.equal(result.outcome, "refused_expired");
    assert.match(result.refusal_reason, /expired/i);
    assert.match(result.answer_md, /refused/);
    assert.equal(result.cited_document_ids.length, 0);
  }
});