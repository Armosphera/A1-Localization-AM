/**
 * EmbeddingProvider — pluggable so we can swap the mock for a real
 * onnx/OpenAI/Gemini embedder later (or pgvector-backed retrieval).
 */
export interface EmbeddingProvider {
  readonly modelId: string;
  readonly dim: number;
  embed(text: string): number[];
  embedAll(texts: string[]): number[][];
}