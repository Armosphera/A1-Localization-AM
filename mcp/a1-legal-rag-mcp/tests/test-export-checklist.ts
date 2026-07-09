import { test } from "node:test";
import { strict as assert } from "node:assert";
import { Corpus } from "../src/corpus.js";
import { createMemoryVectorStore } from "../src/vector-store/index.js";
import { createDefaultEmbedder } from "../src/embedding/index.js";
import { createAllIngestors } from "../src/ingestors/index.js";
import { FIXTURES_ROOT } from "./fixtures-loader.js";

async function buildCorpus() {
  const embedder = createDefaultEmbedder(64);
  const vectorStore = createMemoryVectorStore(embedder.dim);
  const corpus = new Corpus(
    createAllIngestors(FIXTURES_ROOT),
    vectorStore,
    embedder,
  );
  await corpus.refreshAll();
  return { corpus };
}

test("checklist for {honey, RU} returns >=3 items from export_docs", async () => {
  const { corpus } = await buildCorpus();
  const docs = corpus
    .allDocuments()
    .filter((d) => d.source_name === "export_docs");
  assert.ok(docs.length >= 1, "export_docs fixture must be present");
  const productLc = "honey";
  const countryLc = "ru";
  const items: unknown[] = [];
  for (const d of docs) {
    const haystack =
      `${d.title_en} ${d.title_ru} ${d.title_hy} ${d.act_number} ${d.export_tags.join(" ")}`.toLowerCase();
    const matchesProduct = haystack.includes(productLc);
    const matchesCountry = haystack.includes(countryLc);
    if (!matchesProduct && !matchesCountry) continue;
    for (const s of d.content_sections) items.push(s);
  }
  assert.ok(
    items.length >= 3,
    `expected at least 3 checklist items, got ${items.length}`,
  );
});

test("checklist for {wine, EU} returns >=3 items from export_docs", async () => {
  const { corpus } = await buildCorpus();
  const docs = corpus
    .allDocuments()
    .filter((d) => d.source_name === "export_docs");
  const productLc = "wine";
  const countryLc = "eu";
  const items: string[] = [];
  for (const d of docs) {
    const haystack =
      `${d.title_en} ${d.title_ru} ${d.title_hy} ${d.act_number} ${d.export_tags.join(" ")}`.toLowerCase();
    if (!haystack.includes(productLc) && !haystack.includes(countryLc)) continue;
    for (const s of d.content_sections) items.push(s.section_title);
  }
  assert.ok(items.length >= 3);
});