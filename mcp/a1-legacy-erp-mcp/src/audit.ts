import { createHash } from 'node:crypto';

export interface AuditEvent {
  tool: string;
  inputHash?: string;
  status: 'started' | 'success' | 'error' | 'blocked';
  message?: string;
  decisionReason?: string;
  role?: string;
  caller?: string;
  durationMs?: number;
  timestamp: string;
}

const SECRET_PATTERNS = [
  /password/gi,
  /passwd/gi,
  /pwd/gi,
  /viewstate/gi,
  /eventvalidation/gi,
  /cookie/gi,
  /token/gi,
];

export function stableHash(input: unknown): string {
  const text = JSON.stringify(input ?? {}, Object.keys((input as Record<string, unknown>) ?? {}).sort());
  return createHash('sha256').update(text).digest('hex');
}

export function redactText(text: string): string {
  let result = text;
  for (const pattern of SECRET_PATTERNS) {
    result = result.replace(pattern, 'redacted');
  }
  result = result.replace(/([A-Za-z0-9_%-]+)=([^&\s]+)/g, (match, key) => {
    return SECRET_PATTERNS.some((p) => p.test(key)) ? `${key}=***REDACTED***` : match;
  });
  return result;
}

export function audit(event: Omit<AuditEvent, 'timestamp'>): void {
  const safe: AuditEvent = {
    ...event,
    message: event.message ? redactText(event.message) : undefined,
    timestamp: new Date().toISOString(),
  };
  process.stderr.write(`[audit] ${JSON.stringify(safe)}\n`);
}
