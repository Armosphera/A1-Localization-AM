import { randomUUID } from "node:crypto";
import { mkdir, appendFile } from "node:fs/promises";
import { dirname } from "node:path";
import type { LegalAnswerLog, LegalAnswerOutcome } from "./schemas/legal-answer-log.js";

/**
 * Append-only audit logger. Each call writes one JSONL line to the
 * configured path. The audit log is created lazily on first write.
 *
 * Writes are best-effort: a failed write throws an `Error` so callers
 * can surface it (the MCP server treats audit-log failure as fatal —
 * we never want answers without an audit trail).
 */
export class AnswerAuditLog {
  private readonly path: string;
  private initialised = false;

  constructor(path: string) {
    this.path = path;
  }

  async record(
    question: string,
    outcome: LegalAnswerOutcome,
    citedDocumentIds: string[],
    retrievedChunkCount: number,
    extra: {
      refusal_reason?: string;
      warnings?: string[];
      language_hint?: LegalAnswerLog["language_hint"];
    } = {},
  ): Promise<LegalAnswerLog> {
    if (!this.initialised) {
      await mkdir(dirname(this.path), { recursive: true });
      this.initialised = true;
    }
    const entry: LegalAnswerLog = {
      log_id: randomUUID(),
      timestamp: new Date().toISOString(),
      question,
      language_hint: extra.language_hint ?? "auto",
      outcome,
      refusal_reason: extra.refusal_reason,
      cited_document_ids: citedDocumentIds,
      retrieved_chunk_count: retrievedChunkCount,
      warnings: extra.warnings ?? [],
    };
    await appendFile(this.path, JSON.stringify(entry) + "\n", "utf-8");
    return entry;
  }
}