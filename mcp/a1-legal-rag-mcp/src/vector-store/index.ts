import { MemoryVectorStore } from "./memory.js";
import type { VectorStore } from "./types.js";

export type { VectorStore, ScoredResult } from "./types.js";
export { MemoryVectorStore, cosineSimilarity } from "./memory.js";

export function createMemoryVectorStore(dim: number): VectorStore {
  return new MemoryVectorStore(dim);
}