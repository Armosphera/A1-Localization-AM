import { test } from "node:test";
import { strict as assert } from "node:assert";
import { MockEmbeddingProvider } from "../src/embedding/mock.js";
import { cosineSimilarity } from "../src/vector-store/memory.js";

test("MockEmbeddingProvider is deterministic", () => {
  const provider = new MockEmbeddingProvider(64);
  const v1 = provider.embed("hello world");
  const v2 = provider.embed("hello world");
  assert.deepEqual(v1, v2);
});

test("MockEmbeddingProvider.cosine(near-identical) > 0.99", () => {
  const provider = new MockEmbeddingProvider(64);
  const a = provider.embed("Article 167 of the Tax Code VAT rate is 20 percent");
  const b = provider.embed("Article 167 of the Tax Code VAT rate is 20 percent");
  const sim = cosineSimilarity(a, b);
  assert.ok(
    sim > 0.99,
    `cosine similarity for identical inputs should be ~1 — got ${sim}`,
  );
});

test("MockEmbeddingProvider dims match constructor", () => {
  for (const dim of [32, 64, 128]) {
    const provider = new MockEmbeddingProvider(dim);
    const v = provider.embed("test");
    assert.equal(v.length, dim);
  }
});

test("MockEmbeddingProvider.embedAll batches consistently", () => {
  const provider = new MockEmbeddingProvider(64);
  const texts = ["alpha", "beta", "alpha"];
  const vecs = provider.embedAll(texts);
  assert.equal(vecs.length, 3);
  assert.deepEqual(vecs[0], vecs[2]);
  assert.notDeepEqual(vecs[0], vecs[1]);
});

test("MockEmbeddingProvider rejects invalid dims", () => {
  assert.throws(() => new MockEmbeddingProvider(4));
  assert.throws(() => new MockEmbeddingProvider(99999));
});