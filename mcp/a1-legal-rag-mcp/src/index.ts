import { loadConfig } from "./config.js";
import { createAllIngestors } from "./ingestors/index.js";
import { Corpus } from "./corpus.js";
import { createMemoryVectorStore } from "./vector-store/index.js";
import { createDefaultEmbedder } from "./embedding/index.js";
import { AnswerEngine } from "./answer.js";
import { AnswerAuditLog } from "./audit.js";
import { startStdioServer } from "./transports/stdio.js";
import { startHttpServer } from "./transports/http.js";

/**
 * Build all long-lived dependencies (corpus, embedder, vector store,
 * audit log, answer engine). Used by both the stdio and http entry
 * points — and by tests, which then run their assertions against the
 * returned `ToolContext`.
 */
export async function buildContext() {
  const config = loadConfig();
  const ingestors = createAllIngestors(config.fixturesPath);
  const embedder = createDefaultEmbedder(64);
  const vectorStore = createMemoryVectorStore(embedder.dim);
  const corpus = new Corpus(ingestors, vectorStore, embedder);
  await corpus.refreshAll();
  const audit = new AnswerAuditLog(config.auditLogPath);
  const answerEngine = new AnswerEngine(
    vectorStore,
    embedder,
    corpus.allDocuments(),
    { topK: 5, minScore: 0, maxAgeDays: 365 },
    audit,
  );
  return { config, corpus, embedder, vectorStore, answerEngine, audit };
}

async function main(): Promise<void> {
  const { config, corpus, embedder, vectorStore, answerEngine } =
    await buildContext();
  const ctx = {
    corpus,
    embedder,
    vectorStore,
    answerEngine,
  };
  if (config.transport === "http") {
    await startHttpServer(ctx, config.bindHost, config.bindPort);
  } else {
    await startStdioServer(ctx);
  }
}

const isMainModule =
  typeof import.meta.url === "string" &&
  process.argv[1] !== undefined &&
  import.meta.url.endsWith(process.argv[1].replace(/\\/g, "/").split("/").pop() ?? "");
if (isMainModule) {
  main().catch((err) => {
    console.error("[a1-legal-rag-mcp] fatal:", err);
    process.exit(1);
  });
}