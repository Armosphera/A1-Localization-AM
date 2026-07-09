import type { ScoredResult, VectorStore } from "./types.js";

interface Entry {
  id: string;
  vec: number[];
  metadata: Record<string, unknown>;
}

/**
 * In-memory vector store. Cosine similarity on raw `number[]` vectors
 * stored in a `Map`. Sufficient for fixture-scale corpora and unit
 * tests; the `VectorStore` interface allows a future pgvector swap.
 */
export class MemoryVectorStore implements VectorStore {
  readonly dim: number;
  private readonly entries = new Map<string, Entry>();

  constructor(dim: number) {
    if (!Number.isInteger(dim) || dim < 1) {
      throw new Error(`MemoryVectorStore dim must be positive integer — got ${dim}`);
    }
    this.dim = dim;
  }

  size(): number {
    return this.entries.size;
  }

  clear(): void {
    this.entries.clear();
  }

  upsert(id: string, vec: number[], metadata: Record<string, unknown> = {}): void {
    if (!Array.isArray(vec)) throw new Error("upsert: vec must be an array");
    if (vec.length !== this.dim) {
      throw new Error(`upsert: vec length ${vec.length} != store dim ${this.dim}`);
    }
    this.entries.set(id, { id, vec: [...vec], metadata: { ...metadata } });
  }

  query(vec: number[], k: number): ScoredResult[] {
    if (!Array.isArray(vec)) throw new Error("query: vec must be an array");
    if (vec.length !== this.dim) {
      throw new Error(`query: vec length ${vec.length} != store dim ${this.dim}`);
    }
    if (!Number.isFinite(k) || k < 1) return [];
    const results: ScoredResult[] = [];
    for (const entry of this.entries.values()) {
      results.push({
        id: entry.id,
        score: cosineSimilarity(vec, entry.vec),
        metadata: entry.metadata,
      });
    }
    results.sort((a, b) => b.score - a.score);
    return results.slice(0, Math.min(k, results.length));
  }
}

export function cosineSimilarity(a: number[], b: number[]): number {
  if (a.length !== b.length) {
    throw new Error(`cosine: length mismatch ${a.length} vs ${b.length}`);
  }
  let dot = 0;
  let na = 0;
  let nb = 0;
  for (let i = 0; i < a.length; i++) {
    const av = a[i];
    const bv = b[i];
    dot += av * bv;
    na += av * av;
    nb += bv * bv;
  }
  if (na === 0 || nb === 0) return 0;
  return dot / (Math.sqrt(na) * Math.sqrt(nb));
}