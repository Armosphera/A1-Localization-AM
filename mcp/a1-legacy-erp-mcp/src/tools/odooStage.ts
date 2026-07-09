import type { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { z } from 'zod';
import type { AuditLogger } from '../audit.js';
import { auditToolCall } from './health.js';

/**
 * odoo.* tools — Stage records for Odoo import.
 *
 * IMPORTANT: These tools do NOT call Odoo. They record staging
 * payloads locally (in memory + audit log) so the operator can
 * inspect the staged batch before any real Odoo interaction.
 *
 * The actual `odoo.apply_batch` step requires a separate, explicit
 * operator approval workflow that lives outside v0.1 (and outside
 * this MCP).
 */

interface StagedRecord {
  source_table: string;
  source_id: string | number;
  payload: Record<string, unknown>;
  staged_at: string;
}

const stagingStore = new Map<string, StagedRecord[]>();

function stageId(): string {
  return `batch_${Date.now().toString(36)}_${Math.floor(Math.random() * 1e6).toString(36)}`;
}

export function registerOdooStageTools(server: McpServer, audit: AuditLogger): void {
  server.tool(
    'odoo.stage_records',
    'Stage records for Odoo import. NO live Odoo call is made; records are stored locally for preview.',
    {
      records: z
        .array(
          z.object({
            source_table: z.string(),
            source_id: z.union([z.string(), z.number()]),
            payload: z.record(z.unknown()),
          }),
        )
        .min(1),
    },
    async (args, _extra) => {
      const result = await auditToolCall({
        audit,
        tool_name: 'odoo.stage_records',
        args: { record_count: args.records.length, sources: args.records.map((r) => r.source_table) },
        fn: async () => {
          const id = stageId();
          const staged: StagedRecord[] = args.records.map((r) => ({
            ...r,
            staged_at: new Date().toISOString(),
          }));
          stagingStore.set(id, staged);
          return { batch_id: id, record_count: staged.length };
        },
      });
      return { content: [{ type: 'text', text: JSON.stringify(result) }] };
    },
  );

  server.tool(
    'odoo.preview_batch',
    'Preview a staged batch payload.',
    {
      batch_id: z.string().min(1),
    },
    async (args, _extra) => {
      const result = await auditToolCall({
        audit,
        tool_name: 'odoo.preview_batch',
        args,
        fn: async () => {
          const staged = stagingStore.get(args.batch_id);
          if (!staged) throw new Error(`unknown batch_id: ${args.batch_id}`);
          return { batch_id: args.batch_id, record_count: staged.length, records: staged };
        },
      });
      return { content: [{ type: 'text', text: JSON.stringify(result) }] };
    },
  );

  server.tool(
    'odoo.apply_batch',
    'Apply a staged batch — STUB. Requires operator approval outside v0.1.',
    {
      batch_id: z.string().min(1),
      operator_approval: z.literal(false),
    },
    async (args, _extra) => {
      const result = await auditToolCall({
        audit,
        tool_name: 'odoo.apply_batch',
        args,
        fn: async () => {
          // The schema forces operator_approval=false in v0.1, which
          // means this tool always refuses. When a real apply workflow
          // is implemented, replace the schema with operator_approval:
          // z.boolean() and gate the apply step on true.
          throw new Error(
            'odoo.apply_batch refused: real Odoo apply is out of scope for v0.1; ' +
              'this tool is a stub and only accepts operator_approval=false.',
          );
        },
      });
      return { content: [{ type: 'text', text: JSON.stringify(result) }] };
    },
  );
}

/** Test helper: clear in-memory staging store. */
export function _resetStagingStoreForTests(): void {
  stagingStore.clear();
}