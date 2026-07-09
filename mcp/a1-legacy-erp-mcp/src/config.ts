import { z } from 'zod';

/**
 * Zod schema for the Legacy ERP MCP environment.
 *
 * Security contract:
 *   - LEGACY_ERP_PASSWORD is REQUIRED.
 *   - The value is NEVER logged. The summary in `summarizeConfig`
 *     exposes `password_set: true|false` only.
 */
const envSchema = z
  .object({
    LEGACY_ERP_URL: z.string().url().default('http://172.16.10.111/SPAYKACRM/main.aspx'),
    LEGACY_ERP_USER: z.string().min(1).default('a1mcp_ro'),
    LEGACY_ERP_PASSWORD: z.string().min(1, 'LEGACY_ERP_PASSWORD is required'),
    LEGACY_ERP_ADAPTER: z
      .enum(['mock', 'api', 'database', 'export', 'form', 'browser'])
      .default('mock'),
    LEGACY_ERP_OPERATOR_APPROVED: z
      .string()
      .optional()
      .transform((v) => v === 'true' || v === '1'),
    LEGACY_ERP_BROWSER_AUTOMATION_ENABLED: z
      .string()
      .optional()
      .transform((v) => v === 'true' || v === '1'),
    A1_MCP_TRANSPORT: z.enum(['stdio', 'http']).default('stdio'),
    A1_MCP_BIND_HOST: z.string().default('127.0.0.1'),
    A1_MCP_LEGACY_PORT: z.coerce.number().int().min(1).max(65535).default(7411),
    A1_AUDIT_LOG_PATH: z.string().default('./audit.log'),
    NODE_ENV: z.string().default('development'),
  })
  .superRefine((cfg, ctx) => {
    if (cfg.LEGACY_ERP_ADAPTER === 'browser') {
      if (!cfg.LEGACY_ERP_BROWSER_AUTOMATION_ENABLED) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          message:
            'LEGACY_ERP_ADAPTER=browser requires LEGACY_ERP_BROWSER_AUTOMATION_ENABLED=true',
          path: ['LEGACY_ERP_BROWSER_AUTOMATION_ENABLED'],
        });
      }
      if (!cfg.LEGACY_ERP_OPERATOR_APPROVED) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          message:
            'LEGACY_ERP_ADAPTER=browser requires LEGACY_ERP_OPERATOR_APPROVED=true (operator must explicitly approve browser automation)',
          path: ['LEGACY_ERP_OPERATOR_APPROVED'],
        });
      }
    }
    if (cfg.A1_MCP_TRANSPORT === 'http' && cfg.A1_MCP_BIND_HOST !== '127.0.0.1') {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message:
          'A1_MCP_BIND_HOST must be 127.0.0.1; binding to 0.0.0.0 or public interfaces is forbidden for this MCP',
        path: ['A1_MCP_BIND_HOST'],
      });
    }
  });

export type LegacyErpConfig = z.infer<typeof envSchema>;

/**
 * Load and validate config from `process.env`.
 *
 * Throws `ZodError` if required values are missing or invalid.
 * NEVER logs the password value.
 */
export function loadConfig(env: NodeJS.ProcessEnv = process.env): LegacyErpConfig {
  const parsed = envSchema.safeParse(env);
  if (!parsed.success) {
    const issues = parsed.error.issues
      .map((i) => `${i.path.join('.') || '(root)'}: ${i.message}`)
      .join('; ');
    // Surface the validation error message only — never echo env values.
    throw new Error(`Invalid configuration: ${issues}`);
  }
  return parsed.data;
}

/**
 * Return a JSON-safe summary of the config with the password REMOVED.
 * Use this when logging or auditing config state.
 */
export function summarizeConfig(cfg: LegacyErpConfig): Record<string, unknown> {
  return {
    LEGACY_ERP_URL: cfg.LEGACY_ERP_URL,
    LEGACY_ERP_USER: cfg.LEGACY_ERP_USER,
    password_set: cfg.LEGACY_ERP_PASSWORD.length > 0,
    LEGACY_ERP_ADAPTER: cfg.LEGACY_ERP_ADAPTER,
    LEGACY_ERP_OPERATOR_APPROVED: cfg.LEGACY_ERP_OPERATOR_APPROVED,
    LEGACY_ERP_BROWSER_AUTOMATION_ENABLED: cfg.LEGACY_ERP_BROWSER_AUTOMATION_ENABLED,
    A1_MCP_TRANSPORT: cfg.A1_MCP_TRANSPORT,
    A1_MCP_BIND_HOST: cfg.A1_MCP_BIND_HOST,
    A1_MCP_LEGACY_PORT: cfg.A1_MCP_LEGACY_PORT,
    A1_AUDIT_LOG_PATH: cfg.A1_AUDIT_LOG_PATH,
    NODE_ENV: cfg.NODE_ENV,
  };
}