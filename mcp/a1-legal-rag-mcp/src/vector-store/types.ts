export interface ScoredResult {
  id: string;
  score: number;
  metadata: Record<string, unknown>;
}

/**
 * Vector store contract. v0.1 ships a `MemoryVectorStore`; a future
 * `PgVectorStore` will share the same interface.
 */
export interface VectorStore {
  readonly dim: number;
  /** Number of stored vectors. */
  size(): number;
  upsert(id: string, vec: number[], metadata?: Record<string, unknown>): void;
  query(vec: number[], k: number): ScoredResult[];
  clear(): void;
}