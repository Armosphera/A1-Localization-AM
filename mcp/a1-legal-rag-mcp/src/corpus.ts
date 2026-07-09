import { randomUUID } from "node:crypto";
import type { LegalDocument, SourceName } from "./schemas/legal-document.js";
import type { LegalChunk } from "./schemas/legal-chunk.js";
import type { LegalSource } from "./schemas/legal-source.js";
import type { LegalIngestionRun } from "./schemas/legal-ingestion-run.js";
import type { Ingestor } from "./ingestors/types.js";
import { Chunker } from "./chunker.js";
import type { VectorStore } from "./vector-store/types.js";
import type { EmbeddingProvider } from "./embedding/types.js";

/**
 * Single source of truth for the legal RAG corpus. Holds documents,
 * exposes chunked slices, runs ingestor refreshes, and writes coverage
 * stats. The vector store is populated lazily on first `index()` call.
 */
export class Corpus {
  private readonly documents = new Map<string, LegalDocument>();
  private readonly chunks = new Map<string, LegalChunk>();
  private readonly ingestors: Record<SourceName, Ingestor>;
  private readonly chunker: Chunker;
  private readonly vectorStore: VectorStore;
  private readonly embedder: EmbeddingProvider;
  private lastIndexed = false;

  constructor(
    ingestors: Record<SourceName, Ingestor>,
    vectorStore: VectorStore,
    embedder: EmbeddingProvider,
  ) {
    this.ingestors = ingestors;
    this.vectorStore = vectorStore;
    this.embedder = embedder;
    this.chunker = new Chunker({ maxTokensPerChunk: 512 });
  }

  get size(): number {
    return this.documents.size;
  }

  get chunkCount(): number {
    return this.chunks.size;
  }

  allDocuments(): LegalDocument[] {
    return Array.from(this.documents.values());
  }

  document(id: string): LegalDocument | undefined {
    return this.documents.get(id);
  }

  documentByActNumber(actNumber: string): LegalDocument | undefined {
    for (const d of this.documents.values()) {
      if (d.act_number === actNumber) return d;
    }
    return undefined;
  }

  allChunks(): LegalChunk[] {
    return Array.from(this.chunks.values());
  }

  chunk(id: string): LegalChunk | undefined {
    return this.chunks.get(id);
  }

  /** Coverage stats per source. */
  listSources(): LegalSource[] {
    const bySource = new Map<SourceName, LegalDocument[]>();
    for (const d of this.documents.values()) {
      const list = bySource.get(d.source_name) ?? [];
      list.push(d);
      bySource.set(d.source_name, list);
    }
    const out: LegalSource[] = [];
    for (const sourceName of Object.keys(this.ingestors) as SourceName[]) {
      const docs = bySource.get(sourceName) ?? [];
      const chunksForSource = this.allChunks().filter(
        (c) => c.source_name === sourceName,
      );
      out.push({
        source_name: sourceName,
        document_count: docs.length,
        chunk_count: chunksForSource.length,
        in_force_count: docs.filter((d) => d.status === "in_force").length,
        expired_count: docs.filter((d) => d.status === "expired").length,
        repealed_count: docs.filter((d) => d.status === "repealed").length,
        draft_count: docs.filter((d) => d.status === "draft").length,
        last_ingested_at: docs
          .map((d) => d.retrieved_at)
          .sort()
          .slice(-1)[0] ?? new Date(0).toISOString(),
      });
    }
    return out;
  }

  /** Pull all fixtures → normalize → chunk → embed → upsert. */
  async refreshAll(): Promise<LegalIngestionRun[]> {
    const runs: LegalIngestionRun[] = [];
    for (const sourceName of Object.keys(this.ingestors) as SourceName[]) {
      const run = await this.refreshSource(sourceName);
      runs.push(run);
    }
    this.lastIndexed = true;
    return runs;
  }

  /** Refresh one source. Returns the ingestion run record. */
  async refreshSource(sourceName: SourceName): Promise<LegalIngestionRun> {
    const startedAt = new Date();
    const ingestor = this.ingestors[sourceName];
    if (!ingestor) {
      return {
        run_id: randomUUID(),
        source_name: sourceName,
        started_at: startedAt.toISOString(),
        finished_at: new Date().toISOString(),
        status: "failed",
        document_count: 0,
        errors: [`unknown source '${sourceName}'`],
      };
    }
    const errors: string[] = [];
    let docCount = 0;
    try {
      const records = await ingestor.fetch();
      // Remove existing docs/chunks for this source before re-adding
      // (so a refresh doesn't double-index).
      for (const d of Array.from(this.documents.values())) {
        if (d.source_name === sourceName) this.documents.delete(d.document_id);
      }
      for (const c of Array.from(this.chunks.values())) {
        if (c.source_name === sourceName) this.chunks.delete(c.chunk_id);
      }
      // For v0.1 we re-index everything for this source by clearing
      // and re-embedding. Simpler and well-tested for fixtures.
      this.vectorStore.clear();
      this.chunks.clear();

      for (const record of records) {
        const doc = ingestor.normalize(record);
        this.documents.set(doc.document_id, doc);
        const chunks = this.chunker.chunk(doc);
        for (const chunk of chunks) {
          this.chunks.set(chunk.chunk_id, chunk);
          const vec = this.embedder.embed(chunk.text);
          this.vectorStore.upsert(chunk.chunk_id, vec, {
            document_id: chunk.document_id,
            act_number: chunk.act_number,
            source_name: chunk.source_name,
            authority: chunk.authority,
            status: chunk.status,
            language: chunk.language,
            article_number: chunk.article_number,
            section_title: chunk.section_title,
            text: chunk.text,
          });
        }
        docCount += 1;
      }
    } catch (err) {
      errors.push((err as Error).message);
    }
    return {
      run_id: randomUUID(),
      source_name: sourceName,
      started_at: startedAt.toISOString(),
      finished_at: new Date().toISOString(),
      status: errors.length === 0 ? "ok" : errors.length < docCount ? "partial" : "failed",
      document_count: docCount,
      errors,
    };
  }

  isIndexed(): boolean {
    return this.lastIndexed;
  }
}