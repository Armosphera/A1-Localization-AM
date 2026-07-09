import { appendFile, mkdir } from 'node:fs/promises';
import { dirname, resolve } from 'node:path';
import { redactObject, type RedactionOptions } from './util/redactor.js';

/**
 * Audit logger — append-only JSONL writer.
 *
 * Each call appends one line of JSON to `A1_AUDIT_LOG_PATH`. The line
 * shape is:
 *   {
 *     timestamp: ISO8601 string,
 *     tool_name: string,
 *     args_redacted: object,        // redacted version of the tool args
 *     result_status: 'ok' | 'error',
 *     duration_ms: number,
 *     caller: string | undefined    // optional MCP caller identifier
 *   }
 *
 * The logger NEVER writes the password. The redact step uses the
 * provided `password` (if any) as an exact-match scrubber.
 */

export interface AuditEntryInput {
  tool_name: string;
  args: unknown;
  result_status: 'ok' | 'error';
  duration_ms: number;
  caller?: string;
  error_message?: string;
}

export interface AuditEntry extends AuditEntryInput {
  timestamp: string;
  args_redacted: unknown;
}

export class AuditLogger {
  private readonly path: string;
  private readonly password: string | undefined;
  private writeChain: Promise<void> = Promise.resolve();

  constructor(opts: { path: string; password?: string }) {
    this.path = resolve(opts.path);
    this.password = opts.password;
  }

  /**
   * Append an audit entry. Returns the serialized entry that was written.
   * Concurrent calls are serialized via an internal promise chain.
   */
  async append(entry: AuditEntryInput): Promise<AuditEntry> {
    const full: AuditEntry = {
      ...entry,
      timestamp: new Date().toISOString(),
      args_redacted: redactObject(entry.args, {
        password: this.password,
        useMarker: true,
      } as RedactionOptions),
    };
    const line = JSON.stringify(full);
    // Strip any trailing newline so JSONL stays strictly one-line.
    const payload = line.endsWith('\n') ? line : `${line}\n`;
    this.writeChain = this.writeChain
      .catch(() => undefined)
      .then(() => this.writeLine(payload));
    await this.writeChain;
    return full;
  }

  private async writeLine(payload: string): Promise<void> {
    try {
      await mkdir(dirname(this.path), { recursive: true });
      await appendFile(this.path, payload, { encoding: 'utf8' });
    } catch (err) {
      // Audit failures must not crash the MCP. Log to stderr only.
      // eslint-disable-next-line no-console
      console.error(`[audit] failed to append to ${this.path}:`, err);
    }
  }

  /** Resolve the audit log path (for tests). */
  get filePath(): string {
    return this.path;
  }
}