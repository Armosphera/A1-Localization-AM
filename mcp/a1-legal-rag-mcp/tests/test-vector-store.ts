import { test } from "node:test";
import { strict as assert } from "node:assert";
import { MemoryVectorStore } from "../src/vector-store/memory.js";
import { MockEmbeddingProvider } from "../src/embedding/mock.js";

test("MemoryVectorStore.upsert + query returns top-k by similarity", () => {
  const store = new MemoryVectorStore(64);
  const embedder = new MockEmbeddingProvider(64);
  const docs = {
    a: "VAT rate is 20 percent under Article 167 of the Tax Code",
    b: "Honey export to Russia requires quality certificate",
    c: "Wine export to the European Union under GSP+ preferential tariff",
  };
  for (const [id, text] of Object.entries(docs)) {
    store.upsert(id, embedder.embed(text));
  }
  assert.equal(store.size(), 3);
  const results = store.query(embedder.embed("What is the VAT rate?"), 3);
  assert.equal(results.length, 3);
  assert.ok(results[0].score >= results[1].score);
  assert.ok(results[1].score >= results[2].score);
  assert.equal(results[0].id, "a", "VAT query should match 'a' as top hit");
});

test("MemoryVectorStore rejects mismatched vector length", () => {
  const store = new MemoryVectorStore(64);
  assert.throws(() => store.upsert("x", new Array(8).fill(0)));
});

test("MemoryVectorStore.query with k=0 returns empty array", () => {
  const store = new MemoryVectorStore(64);
  const embedder = new MockEmbeddingProvider(64);
  store.upsert("x", embedder.embed("x"));
  assert.deepEqual(store.query(embedder.embed("x"), 0), []);
});

test("MemoryVectorStore.clear empties the store", () => {
  const store = new MemoryVectorStore(64);
  store.upsert("x", new Array(64).fill(0));
  assert.equal(store.size(), 1);
  store.clear();
  assert.equal(store.size(), 0);
});

test("MemoryVectorStore.upsert replaces existing entry", () => {
  const store = new MemoryVectorStore(64);
  const v1 = new Array(64).fill(0.1);
  const v2 = new Array(64).fill(0.9);
  store.upsert("x", v1);
  store.upsert("x", v2);
  assert.equal(store.size(), 1);
  const result = store.query(v2, 1);
  assert.equal(result[0].id, "x");
  assert.ok(result[0].score > 0.99);
});