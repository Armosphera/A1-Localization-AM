import type { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { z } from 'zod';
import type { LegacyAdapter } from '../adapters/types.js';
import type { AuditLogger } from '../audit.js';
import { auditToolCall } from './health.js';

const dateRangeSchema = {
  date_from: z.string().optional(),
  date_to: z.string().optional(),
  limit: z.number().int().min(1).max(10000).optional(),
};

export function registerSalesTools(
  server: McpServer,
  adapter: LegacyAdapter,
  audit: AuditLogger,
): void {
  server.tool(
    'legacy.get_sales_orders',
    'Read sales orders (read-only).',
    dateRangeSchema,
    async (args, _extra) => {
      const result = await auditToolCall({
        audit,
        tool_name: 'legacy.get_sales_orders',
        args,
        fn: () =>
          adapter.getSalesOrders({
            date_from: args.date_from,
            date_to: args.date_to,
            limit: args.limit,
          }),
      });
      return { content: [{ type: 'text', text: JSON.stringify(result) }] };
    },
  );

  server.tool(
    'legacy.get_shipments',
    'Read shipments / delivery notes (read-only).',
    dateRangeSchema,
    async (args, _extra) => {
      const result = await auditToolCall({
        audit,
        tool_name: 'legacy.get_shipments',
        args,
        fn: () =>
          adapter.getShipments({
            date_from: args.date_from,
            date_to: args.date_to,
            limit: args.limit,
          }),
      });
      return { content: [{ type: 'text', text: JSON.stringify(result) }] };
    },
  );

  server.tool(
    'legacy.get_invoices_readonly',
    'Read invoices (read-only).',
    dateRangeSchema,
    async (args, _extra) => {
      const result = await auditToolCall({
        audit,
        tool_name: 'legacy.get_invoices_readonly',
        args,
        fn: () =>
          adapter.getInvoicesReadonly({
            date_from: args.date_from,
            date_to: args.date_to,
            limit: args.limit,
          }),
      });
      return { content: [{ type: 'text', text: JSON.stringify(result) }] };
    },
  );
}