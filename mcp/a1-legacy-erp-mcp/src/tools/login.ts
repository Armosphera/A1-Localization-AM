import type { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { z } from 'zod';
import type { LegacyAdapter } from '../adapters/types.js';
import type { AuditLogger } from '../audit.js';
import { auditToolCall } from './health.js';

/**
 * legacy.login_check — verifies stored credentials are accepted.
 *
 * SECURITY: This tool MUST NOT return the password. The audit log
 * payload is automatically redacted (see audit.ts). The handler
 * itself never echoes credentials back.
 */
export function registerLoginTool(
  server: McpServer,
  adapter: LegacyAdapter,
  audit: AuditLogger,
  cfg: { password: string },
): void {
  server.tool(
    'legacy.login_check',
    'Verify stored credentials are accepted. NEVER returns the password.',
    {
      // Accept a placeholder arg so callers can’t accidentally pass
      // a password in plain text. The schema forces a non-empty
      // throwaway string and the audit redactor scrubs any match
      // against `cfg.password` regardless of the field name.
      challenge: z.string().min(1),
    },
    async (args, _extra) => {
      // Intentionally never log `password` or any raw credential here.
      // The audit helper redacts the configured password from args
      // automatically.
      const result = await auditToolCall({
        audit,
        tool_name: 'legacy.login_check',
        // We pass only the challenge here — never the password.
        args: { challenge_present: Boolean(args.challenge) },
        fn: async () => adapter.loginCheck(),
      });
      // Double belt-and-suspenders: scrub any accidental leak of the
      // configured password from the response payload before return.
      const scrubbed = JSON.parse(
        JSON.stringify(result, (_k, v) =>
          typeof v === 'string' && v.includes(cfg.password) ? '[REDACTED]' : v,
        ),
      );
      return { content: [{ type: 'text', text: JSON.stringify(scrubbed) }] };
    },
  );
}