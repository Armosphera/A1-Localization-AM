import type { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { z } from 'zod';
import type { LegacyAdapter } from '../adapters/types.js';
import type { AuditLogger } from '../audit.js';
import { auditToolCall } from './health.js';

export function registerStockTool(
  server: McpServer,
  adapter: LegacyAdapter,
  audit: AuditLogger,
): void {
  server.tool(
    'legacy.get_stock_balance',
    'Read stock on hand, optionally filtered by warehouse or SKU.',
    {
      warehouse: z.string().optional(),
      sku: z.string().optional(),
    },
    async (args, _extra) => {
      const result = await auditToolCall({
        audit,
        tool_name: 'legacy.get_stock_balance',
        args,
        fn: () => adapter.getStockBalance({ warehouse: args.warehouse, sku: args.sku }),
      });
      return { content: [{ type: 'text', text: JSON.stringify(result) }] };
    },
  );
}