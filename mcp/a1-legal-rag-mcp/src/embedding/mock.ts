import { createHash } from "node:crypto";
import type { EmbeddingProvider } from "./types.js";

/**
 * Deterministic mock embedder. Hashes the input string into a fixed-size
 * vector via SHA-256 stream expansion. Same input → same vector (so
 * cosine similarity is reproducible across runs and useful as a retrieval
 * baseline). NOT semantically meaningful — just good enough to
 * exercise the vector-store plumbing in tests.
 */
export class MockEmbeddingProvider implements EmbeddingProvider {
  readonly modelId = "mock-sha256-v1";
  readonly dim: number;

  constructor(dim = 64) {
    if (dim < 8 || dim > 4096) {
      throw new Error(`MockEmbeddingProvider dim must be 8..4096 — got ${dim}`);
    }
    this.dim = dim;
  }

  embed(text: string): number[] {
    return this.embedAll([text])[0];
  }

  embedAll(texts: string[]): number[][] {
    return texts.map((text) => this.deterministicVector(text));
  }

  private deterministicVector(text: string): number[] {
    const vector: number[] = new Array(this.dim);
    const bytes = Math.ceil(this.dim / 8); // 8 bits per byte → 8 dims
    let counter = 0;
    while (counter < bytes) {
      const input = `${text}::${counter}`;
      const hex = createHash("sha256").update(input).digest();
      for (let i = 0; i + 4 < hex.length && counter * 8 < this.dim; i += 4) {
        const fill = Math.min(8, this.dim - counter * 8);
        for (let j = 0; j < fill; j++) {
          const bit = (hex[i + Math.floor(j / 8)] >> (7 - (j % 8))) & 1;
          // Map {0,1} → {-1,+1} for a cosine-friendly scale.
          vector[counter * 8 + j] = bit === 1 ? 1 : -1;
        }
        counter += 1;
        if (counter * 8 >= this.dim) break;
      }
    }
    // Renormalize so cosine-sim isn't dominated by length.
    const norm = Math.hypot(...vector);
    if (norm > 0) {
      for (let i = 0; i < vector.length; i++) vector[i] /= norm;
    }
    return vector;
  }
}