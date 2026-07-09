/**
 * Config loader for the legal RAG MCP.
 *
 * Reads env vars and resolves paths relative to the package root (or caller
 * cwd when given). Never throws on missing optional fields — every required
 * field has a sensible default.
 */
import { resolve as resolvePath } from "node:path";
import { fileURLToPath } from "node:url";
import { dirname } from "node:path";

const __dirname = dirname(fileURLToPath(import.meta.url));

/** Path to the package root (where package.json lives). */
export const PACKAGE_ROOT = resolvePath(__dirname, "..", "..");

export type VectorBackend = "memory" | "pgvector";

export interface AppConfig {
  transport: "stdio" | "http";
  bindHost: string;
  bindPort: number;
  vectorBackend: VectorBackend;
  dbUrl: string | undefined;
  fixturesPath: string;
  auditLogPath: string;
  browserAutomationEnabled: boolean;
  liveSubmitEnabled: boolean;
}

/**
 * Read and validate configuration from the process environment. Always
 * returns a usable config — defaults are applied for every field.
 *
 * The function never logs or echoes the value of any secret. The
 * `LEGACY_ERP_PASSWORD`-style patterns don't apply here, but we still
 * keep the audit-friendly structure.
 */
export function loadConfig(env: NodeJS.ProcessEnv = process.env): AppConfig {
  const transport = (env.A1_MCP_TRANSPORT ?? "stdio").toLowerCase();
  if (transport !== "stdio" && transport !== "http") {
    throw new Error(
      `A1_MCP_TRANSPORT must be 'stdio' or 'http' (got: ${transport})`,
    );
  }

  const bindHost = env.A1_MCP_BIND_HOST ?? "127.0.0.1";
  if (bindHost !== "127.0.0.1" && bindHost !== "localhost" && bindHost !== "::1") {
    // Refuse to bind to anything but loopback by default. Operators who
    // actually need LAN access should set the env var explicitly AFTER
    // putting the host behind a WireGuard/Tailscale tunnel. The MCP server
    // itself stays loopback-only.
    throw new Error(
      `A1_MCP_BIND_HOST must be loopback (127.0.0.1, localhost, ::1) — got '${bindHost}'. ` +
        `Use a private tunnel (WireGuard/Tailscale) for LAN access.`,
    );
  }

  const bindPort = Number.parseInt(env.A1_MCP_LEGAL_PORT ?? "7412", 10);
  if (!Number.isFinite(bindPort) || bindPort < 1 || bindPort > 65535) {
    throw new Error(`A1_MCP_LEGAL_PORT must be 1..65535 — got '${env.A1_MCP_LEGAL_PORT}'`);
  }

  const backend = (env.A1_VECTOR_BACKEND ?? "memory").toLowerCase();
  if (backend !== "memory" && backend !== "pgvector") {
    throw new Error(
      `A1_VECTOR_BACKEND must be 'memory' or 'pgvector' — got '${backend}'`,
    );
  }

  const fixturesRaw = env.A1_FIXTURES_PATH ?? "./rag/fixtures";
  const fixturesPath = resolvePath(PACKAGE_ROOT, fixturesRaw);

  const auditRaw = env.A1_LEGAL_AUDIT_LOG_PATH ?? "./legal-answer-audit.jsonl";
  const auditLogPath = resolvePath(PACKAGE_ROOT, auditRaw);

  return {
    transport,
    bindHost,
    bindPort,
    vectorBackend: backend,
    dbUrl: env.A1_LEGAL_RAG_DB_URL,
    fixturesPath,
    auditLogPath,
    browserAutomationEnabled:
      (env.LEGACY_ERP_BROWSER_AUTOMATION_ENABLED ?? "false").toLowerCase() ===
      "true",
    liveSubmitEnabled:
      (env.LEGAL_RAG_LIVE_SUBMIT_ENABLED ?? "false").toLowerCase() === "true",
  };
}