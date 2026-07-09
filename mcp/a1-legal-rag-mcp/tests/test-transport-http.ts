import { test } from "node:test";
import { strict as assert } from "node:assert";
import { startHttpServer } from "../src/transports/http.js";
import { Corpus } from "../src/corpus.js";
import { createMemoryVectorStore } from "../src/vector-store/index.js";
import { createDefaultEmbedder } from "../src/embedding/index.js";
import { createAllIngestors } from "../src/ingestors/index.js";
import { AnswerEngine } from "../src/answer.js";
import { FIXTURES_ROOT } from "./fixtures-loader.js";

async function buildCtx() {
  const embedder = createDefaultEmbedder(64);
  const vectorStore = createMemoryVectorStore(embedder.dim);
  const corpus = new Corpus(
    createAllIngestors(FIXTURES_ROOT),
    vectorStore,
    embedder,
  );
  await corpus.refreshAll();
  const answerEngine = new AnswerEngine(
    vectorStore,
    embedder,
    corpus.allDocuments(),
    { topK: 5 },
  );
  return { corpus, embedder, vectorStore, answerEngine };
}

test("HTTP transport refuses to bind to 0.0.0.0", async () => {
  const ctx = await buildCtx();
  await assert.rejects(
    () => startHttpServer(ctx, "0.0.0.0", 17412),
    /loopback|127\.0\.0\.1/i,
  );
});

test("HTTP transport refuses to bind to a non-loopback host", async () => {
  const ctx = await buildCtx();
  await assert.rejects(
    () => startHttpServer(ctx, "10.0.0.5", 17413),
    /loopback|127\.0\.0\.1/i,
  );
});

test("HTTP transport binds on 127.0.0.1 and responds to a probe", async () => {
  const ctx = await buildCtx();
  const port = 17514 + Math.floor(Math.random() * 1000);
  const handle = await startHttpServer(ctx, "127.0.0.1", port);
  try {
    const response = await fetch(handle.url, {
      method: "POST",
      headers: { "content-type": "application/json", accept: "application/json" },
      body: JSON.stringify({
        jsonrpc: "2.0",
        id: 1,
        method: "tools/list",
        params: {},
      }),
    });
    assert.ok(response.status >= 200 && response.status < 600);
  } finally {
    await handle.close();
  }
});