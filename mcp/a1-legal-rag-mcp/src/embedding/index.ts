import { MockEmbeddingProvider } from "./mock.js";
import type { EmbeddingProvider } from "./types.js";

export type { EmbeddingProvider } from "./types.js";
export { MockEmbeddingProvider };

/** Factory used by the boot wiring. */
export function createDefaultEmbedder(dim = 64): EmbeddingProvider {
  return new MockEmbeddingProvider(dim);
}