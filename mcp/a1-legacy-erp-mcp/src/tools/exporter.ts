import type { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { z } from 'zod';
import type { LegacyAdapter } from '../adapters/types.js';
import type { AuditLogger } from '../audit.js';
import { auditToolCall } from './health.js';

const columnMappingSchema = z.object({
  source_column: z.string(),
  target_column: z.string(),
  transform: z.string().optional(),
});

export function registerExporterTools(
  server: McpServer,
  adapter: LegacyAdapter,
  audit: AuditLogger,
): void {
  server.tool(
    'legacy.export_table',
    'Export a list/table to CSV or JSON. Read-only.',
    {
      table: z.string().min(1),
      columns: z.array(z.string()).optional(),
      date_from: z.string().optional(),
      date_to: z.string().optional(),
      format: z.enum(['csv', 'json']).optional(),
      limit: z.number().int().min(1).max(100000).optional(),
    },
    async (args, _extra) => {
      const result = await auditToolCall({
        audit,
        tool_name: 'legacy.export_table',
        args,
        fn: () => adapter.exportTable(args),
      });
      return { content: [{ type: 'text', text: JSON.stringify(result) }] };
    },
  );

  server.tool(
    'legacy.delta_since',
    'Compute delta of a table since a checkpoint timestamp (ISO). Read-only.',
    {
      table: z.string().min(1),
      since: z.string().min(1),
    },
    async (args, _extra) => {
      // The MockAdapter implements `deltaSince`; for other adapters,
      // we fall back to a manual implementation that uses
      // `exportTable`.
      const result = await auditToolCall({
        audit,
        tool_name: 'legacy.delta_since',
        args,
        fn: async () => {
          const t = (adapter as unknown as { deltaSince?: (a: { table: string; since: string }) => Promise<unknown> }).deltaSince;
          if (typeof t === 'function') {
            return t({ table: args.table, since: args.since });
          }
          const exp = await adapter.exportTable({
            table: args.table,
            format: 'json',
            limit: 100000,
          });
          return {
            since: args.since,
            table: args.table,
            changes: exp.rows,
          };
        },
      });
      return { content: [{ type: 'text', text: JSON.stringify(result) }] };
    },
  );

  server.tool(
    'legacy.map_preview',
    'Preview column mapping for an export. Pure function over a sample row.',
    {
      sample: z.record(z.unknown()),
      mappings: z.array(columnMappingSchema),
    },
    async (args, _extra) => {
      const result = await auditToolCall({
        audit,
        tool_name: 'legacy.map_preview',
        args,
        fn: async () => {
          const projected: Record<string, unknown> = {};
          const unmapped: string[] = [];
          const usedTargets = new Set<string>();
          for (const m of args.mappings) {
            if (!(m.source_column in args.sample)) continue;
            const val = args.sample[m.source_column];
            projected[m.target_column] = m.transform ? `[transform:${m.transform}] ${String(val)}` : val;
            usedTargets.add(m.target_column);
          }
          for (const k of Object.keys(args.sample)) {
            if (!args.mappings.some((m) => m.source_column === k)) unmapped.push(k);
          }
          return {
            projected,
            unmapped_source_columns: unmapped,
            target_columns_used: Array.from(usedTargets),
          };
        },
      });
      return { content: [{ type: 'text', text: JSON.stringify(result) }] };
    },
  );
}