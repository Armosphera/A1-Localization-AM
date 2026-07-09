import type { ContentSection, LegalDocument } from "./schemas/legal-document.js";
import type { LegalChunk } from "./schemas/legal-chunk.js";

/**
 * Approximate tokenizer that splits text on whitespace and CJK-style
 * punctuation. We deliberately avoid pulling in a real tokenizer for
 * v0.1 — the fixture sizes are small and per-chunk budgets are loose.
 */
export function countTokens(text: string): number {
  if (!text) return 0;
  // Roughly: words + Armenian/Hy words. Each whitespace-delimited unit
  // counts as 1 token. This is a coarse approximation — good enough for
  // fixture-scale corpora.
  return text.trim().split(/\s+/u).filter(Boolean).length;
}

export interface ChunkerOptions {
  maxTokensPerChunk?: number;
}

/**
 * Chunks a `LegalDocument` by `content_sections`. Each section becomes
 * either 1 chunk (if it fits in the budget) or multiple chunks (split
 * mid-text at sentence boundaries). Article number + section title are
 * preserved on every emitted chunk.
 */
export class Chunker {
  private readonly maxTokens: number;

  constructor(opts: ChunkerOptions = {}) {
    this.maxTokens = Math.max(64, opts.maxTokensPerChunk ?? 512);
  }

  chunk(doc: LegalDocument): LegalChunk[] {
    const chunks: LegalChunk[] = [];
    let chunkIndex = 0;
    for (const section of doc.content_sections) {
      const totalTokens = countTokens(section.text);
      if (totalTokens <= this.maxTokens) {
        chunks.push(this.makeChunk(doc, section, section.text, chunkIndex++));
        continue;
      }
      const subChunks = this.splitSection(doc, section);
      for (const text of subChunks) {
        chunks.push(this.makeChunk(doc, section, text, chunkIndex++));
      }
    }
    return chunks;
  }

  private splitSection(doc: LegalDocument, section: ContentSection): string[] {
    const sentences = section.text.split(/(?<=[.?!։])\s+/u).filter(Boolean);
    const out: string[] = [];
    let buffer: string[] = [];
    let bufferTokens = 0;
    for (const sentence of sentences) {
      const sentenceTokens = countTokens(sentence);
      if (bufferTokens + sentenceTokens > this.maxTokens && buffer.length > 0) {
        out.push(buffer.join(" "));
        buffer = [sentence];
        bufferTokens = sentenceTokens;
        continue;
      }
      buffer.push(sentence);
      bufferTokens += sentenceTokens;
    }
    if (buffer.length > 0) out.push(buffer.join(" "));
    // Fallback: if no sentence split worked, hard-split on whitespace.
    if (out.length === 0) {
      const words = section.text.split(/\s+/u);
      const stride = this.maxTokens;
      for (let i = 0; i < words.length; i += stride) {
        out.push(words.slice(i, i + stride).join(" "));
      }
    }
    // Reference `doc` so the linter is happy about the captured arg.
    void doc;
    return out;
  }

  private makeChunk(
    doc: LegalDocument,
    section: ContentSection,
    text: string,
    chunkIndex: number,
  ): LegalChunk {
    return {
      chunk_id: `${doc.document_id}::${section.article_number}::${chunkIndex}`,
      document_id: doc.document_id,
      act_number: doc.act_number,
      source_name: doc.source_name,
      authority: doc.authority,
      status: doc.status,
      language: doc.language,
      article_number: section.article_number,
      section_title: section.section_title,
      text,
      token_count: countTokens(text),
      chunk_index: chunkIndex,
    };
  }
}