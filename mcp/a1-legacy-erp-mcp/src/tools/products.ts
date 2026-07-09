import type { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { z } from 'zod';
import type { LegacyAdapter } from '../adapters/types.js';
import type { AuditLogger } from '../audit.js';
import { auditToolCall } from './health.js';

export function registerProductTools(
  server: McpServer,
  adapter: LegacyAdapter,
  audit: AuditLogger,
): void {
  server.tool(
    'legacy.search_product',
    'Search items / SKUs.',
    {
      query: z.string().min(1),
      limit: z.number().int().min(1).max(1000).optional(),
    },
    async (args, _extra) => {
      const result = await auditToolCall({
        audit,
        tool_name: 'legacy.search_product',
        args,
        fn: () => adapter.searchProduct(args.query, args.limit),
      });
      return { content: [{ type: 'text', text: JSON.stringify(result) }] };
    },
  );

  server.tool(
    'legacy.get_product',
    'Fetch a single product.',
    {
      id: z.union([z.string(), z.number()]),
    },
    async (args, _extra) => {
      const result = await auditToolCall({
        audit,
        tool_name: 'legacy.get_product',
        args,
        fn: () => adapter.getProduct(args.id),
      });
      return { content: [{ type: 'text', text: JSON.stringify(result) }] };
    },
  );
}