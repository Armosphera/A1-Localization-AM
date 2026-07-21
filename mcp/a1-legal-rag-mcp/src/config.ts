import 'dotenv/config';

export type Role = 'viewer' | 'operator' | 'admin';

export interface LegalRagConfig {
  role: Role;
  bindHost: string;
  port: number;
  transport: 'stdio' | 'streamable_http';
  networkExposed: boolean;
  localStudioMode: boolean;
  caller: string;
  corpusMode: 'disabled' | 'synthetic_fixture';
  syntheticFixtureApproved: boolean;
}

function boolEnv(name: string, defaultValue = false): boolean {
  const value = process.env[name];
  if (value === undefined) return defaultValue;
  return ['1', 'true', 'yes', 'y'].includes(value.toLowerCase());
}

export function loadConfig(): LegalRagConfig {
  const role = (process.env.A1_ROLE ?? 'viewer').toLowerCase() as Role;
  const validRoles: Role[] = ['viewer', 'operator', 'admin'];
  if (!validRoles.includes(role)) {
    throw new Error(`A1_ROLE must be one of ${validRoles.join(', ')}. Got "${role}".`);
  }
  const transport = (process.env.MCP_TRANSPORT ?? 'stdio').toLowerCase() as LegalRagConfig['transport'];
  if (transport !== 'stdio' && transport !== 'streamable_http') {
    throw new Error(`MCP_TRANSPORT must be "stdio" or "streamable_http". Got "${transport}".`);
  }
  const networkExposed = boolEnv('A1_MCP_NETWORK_EXPOSED');
  if (transport === 'streamable_http' && !networkExposed) {
    throw new Error('MCP_TRANSPORT=streamable_http requires A1_MCP_NETWORK_EXPOSED=true.');
  }
  const bindHost = process.env.A1_MCP_BIND_HOST ?? '127.0.0.1';
  if (bindHost !== '127.0.0.1' && bindHost !== 'localhost') {
    if (!networkExposed) {
      throw new Error('MCP bind host must remain 127.0.0.1/localhost when A1_MCP_NETWORK_EXPOSED is unset.');
    }
  }
  const localStudioMode = boolEnv('A1_LOCAL_STUDIO_MODE', true);
  const corpusMode = (process.env.A1_LEGAL_RAG_CORPUS_MODE ?? 'disabled').toLowerCase() as LegalRagConfig['corpusMode'];
  if (corpusMode !== 'disabled' && corpusMode !== 'synthetic_fixture') {
    throw new Error('A1_LEGAL_RAG_CORPUS_MODE must be "disabled" or "synthetic_fixture".');
  }
  const syntheticFixtureApproved = boolEnv('A1_LEGAL_RAG_SYNTHETIC_FIXTURE_APPROVED');
  if (corpusMode === 'synthetic_fixture' && !syntheticFixtureApproved) {
    throw new Error('Synthetic legal fixture mode requires explicit approval.');
  }
  if (corpusMode === 'disabled' && syntheticFixtureApproved) {
    throw new Error('Synthetic legal fixture approval is invalid while the corpus is disabled.');
  }
  const config: LegalRagConfig = {
    role,
    bindHost,
    port: Number(process.env.A1_MCP_LEGAL_PORT ?? '7412'),
    transport,
    networkExposed,
    localStudioMode,
    caller: process.env.A1_CALLER ?? 'unknown',
    corpusMode,
    syntheticFixtureApproved,
  };
  return config;
}

export function redactConfig(config: LegalRagConfig): LegalRagConfig {
  // Currently nothing to redact on LegalRagConfig — no secrets, but the
  // function exists so a future config field can be redacted without
  // changing the diagnostic tool's signature.
  return { ...config };
}
