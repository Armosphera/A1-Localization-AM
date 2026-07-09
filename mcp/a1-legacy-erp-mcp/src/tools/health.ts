import type { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { z } from 'zod';
import type { LegacyAdapter } from '../adapters/types.js';
import type { AuditLogger } from '../audit.js';

/**
 * Wrap a tool handler so:
 *   - `start` timestamp is captured
 *   - on success, audit log gets `result_status: 'ok'`
 *   - on error, audit log gets `result_status: 'error'` and the
 *     error message is rethrown (and returned to the MCP caller as
 *     a tool error)
 *
 * The audit log uses redacted args (see audit.ts).
 */
export async function auditToolCall<T>(args: {
  audit: AuditLogger;
  tool_name: string;
  args: unknown;
  caller?: string;
  fn: () => Promise<T>;
}): Promise<T> {
  const start = Date.now();
  try {
    const out = await args.fn();
    await args.audit.append({
      tool_name: args.tool_name,
      args: args.args,
      result_status: 'ok',
      duration_ms: Date.now() - start,
      caller: args.caller,
    });
    return out;
  } catch (err) {
    const message = err instanceof Error ? err.message : String(err);
    await args.audit.append({
      tool_name: args.tool_name,
      args: args.args,
      result_status: 'error',
      duration_ms: Date.now() - start,
      caller: args.caller,
      error_message: message,
    });
    throw err;
  }
}

/** Helper: register the health tool. */
export function registerHealthTool(
  server: McpServer,
  adapter: LegacyAdapter,
  audit: AuditLogger,
): void {
  server.tool(
    'legacy.health_check',
    'Ping the legacy ERP, return server status. Read-only.',
    {},
    async (args, _extra) => {
      const result = await auditToolCall({
        audit,
        tool_name: 'legacy.health_check',
        args,
        fn: () => adapter.health(),
      });
      return { content: [{ type: 'text', text: JSON.stringify(result) }] };
    },
  );
}

/** Helper: shared zod schemas for common shapes. */
export const searchInputSchema = {
  query: z.string().min(1, 'query is required'),
  limit: z.number().int().min(1).max(1000).optional(),
};