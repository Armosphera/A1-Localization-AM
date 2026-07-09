import type { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { z } from 'zod';
import type { LegacyAdapter } from '../adapters/types.js';
import type { AuditLogger } from '../audit.js';
import { auditToolCall } from './health.js';

export function registerDiscoveryTools(
  server: McpServer,
  adapter: LegacyAdapter,
  audit: AuditLogger,
): void {
  server.tool(
    'legacy.discover_current_screen',
    'Detect what screen/section the operator is currently on.',
    {},
    async (args, _extra) => {
      const result = await auditToolCall({
        audit,
        tool_name: 'legacy.discover_current_screen',
        args,
        fn: () => adapter.discoverCurrentScreen(),
      });
      return { content: [{ type: 'text', text: JSON.stringify(result) }] };
    },
  );

  server.tool(
    'legacy.get_record_by_fragment',
    'Resolve a record by URL fragment (e.g. "#5781982").',
    {
      fragment: z.union([z.string(), z.number()]),
    },
    async (args, _extra) => {
      const result = await auditToolCall({
        audit,
        tool_name: 'legacy.get_record_by_fragment',
        args,
        fn: () => adapter.getRecordByFragment(args.fragment),
      });
      return { content: [{ type: 'text', text: JSON.stringify(result) }] };
    },
  );
}