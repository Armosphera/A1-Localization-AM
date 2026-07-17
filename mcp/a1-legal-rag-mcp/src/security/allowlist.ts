import type { LegalRagConfig } from '../config.js';
import type { Role } from '../config.js';

const WRITE_PATTERN = /(apply|write|update|delete|destroy)/i;

type ToolGate = {
  allow: Role[];
  reason?: string;
};

const LEGAL_ALLOWLIST: Record<string, ToolGate> = {
  'legal.list_sources': { allow: ['viewer', 'operator', 'admin'] },
  'legal.search': { allow: ['viewer', 'operator', 'admin'] },
  'legal.answer': { allow: ['viewer', 'operator', 'admin'] },
  'legal.check_export_requirements': { allow: ['viewer', 'operator', 'admin'] },
  'legal.validate_citations': { allow: ['viewer', 'operator', 'admin'] },
  'legal.discovery_status': { allow: ['viewer', 'operator', 'admin'] },
  'legal.config_redacted': { allow: ['viewer', 'operator', 'admin'] },
};

export function isWriteTool(toolName: string): boolean {
  return WRITE_PATTERN.test(toolName);
}

export function assertRoleAllowed(toolName: string, role: Role): void {
  const gate = LEGAL_ALLOWLIST[toolName];
  if (!gate) {
    throw new Error(`Tool "${toolName}" is not registered in the Legal RAG MCP allowlist.`);
  }
  if (!gate.allow.includes(role)) {
    throw new Error(`Tool "${toolName}" is blocked: role "${role}" is not in the allowlist [${gate.allow.join(', ')}].`);
  }
}

export function assertReadOnlyTool(toolName: string): void {
  if (isWriteTool(toolName)) {
    throw new Error(`Tool "${toolName}" is blocked: write/destructive tools are disabled in A1 Legal RAG MCP v0.6.`);
  }
}

export function listAllowedTools(role: Role): string[] {
  return Object.entries(LEGAL_ALLOWLIST)
    .filter(([, gate]) => gate.allow.includes(role))
    .map(([tool]) => tool);
}

export function discoveryStatus(config: LegalRagConfig): Record<string, unknown> {
  return {
    role: config.role,
    transport: config.transport,
    networkExposed: config.networkExposed,
    localStudioMode: config.localStudioMode,
    bindHost: config.bindHost,
    port: config.port,
    allowedTools: listAllowedTools(config.role),
    allowedMode: config.localStudioMode ? 'local_studio' : 'network_exposed',
  };
}
