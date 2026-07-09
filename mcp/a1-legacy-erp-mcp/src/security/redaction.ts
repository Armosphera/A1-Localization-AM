const SECRET_KEYS = [/password/i, /pass/i, /token/i, /cookie/i, /viewstate/i, /eventvalidation/i, /authorization/i];

export function redactString(value: string): string {
  return value
    .replace(/(password|pass|token|cookie|authorization)=([^&\s]+)/gi, '$1=***REDACTED***')
    .replace(/(__VIEWSTATE|__EVENTVALIDATION)"?\s+value="[^"]*"/gi, '$1" value="***REDACTED***"');
}

export function redactObject<T>(input: T): T {
  if (input === null || input === undefined) return input;
  if (typeof input === 'string') return redactString(input) as T;
  if (Array.isArray(input)) return input.map((item) => redactObject(item)) as T;
  if (typeof input === 'object') {
    const out: Record<string, unknown> = {};
    for (const [key, value] of Object.entries(input as Record<string, unknown>)) {
      out[key] = SECRET_KEYS.some((pattern) => pattern.test(key)) ? '***REDACTED***' : redactObject(value);
    }
    return out as T;
  }
  return input;
}
