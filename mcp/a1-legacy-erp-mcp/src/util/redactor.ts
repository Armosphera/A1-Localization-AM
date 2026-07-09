/**
 * Redactor — strips sensitive strings (passwords, session tokens, cookie
 * values) from any text before logging or persisting.
 *
 * Pure functional helper. No I/O. Safe to call from anywhere.
 */

export interface RedactionOptions {
  /** A specific password string to scrub (preferred — exact match). */
  password?: string;
  /** Additional exact-match secrets to strip (e.g. API tokens). */
  extraSecrets?: string[];
  /** If true, replace redacted substrings with a generic marker. */
  useMarker?: boolean;
}

const MARKER = '[REDACTED]';

/**
 * Each pattern has TWO capture groups:
 *   group 1: literal prefix (e.g. "ASP.NET_SessionId=", "Bearer ")
 *   group 2: the credential value to be redacted
 *
 * This split keeps the replacement logic uniform: every pattern's
 * credential is the LAST capture group.
 */
export const DEFAULT_PATTERNS: RegExp[] = [
  // Cookie-style: ASP.NET_SessionId=<value>;
  /((?:ASP\.NET_SessionId|ASPSESSIONID|PHPSESSID|JSESSIONID|sessionid|auth_token)=)([^;,\s"'`]+)/gi,
  // Authorization: Bearer <token>
  /(Bearer\s+)([A-Za-z0-9._\-+/=]+)/gi,
  // Authorization: Basic <base64>
  /(Basic\s+)([A-Za-z0-9._\-+/=]+)/gi,
  // password=<value> in URL query / form data — keep the "=" in the prefix
  /(password=)([^\s&"'`]+)/gi,
  // "password":"<value>" / 'password':'<value>' (JSON) — credential is
  // captured WITHOUT the surrounding quotes; the replacement adds
  // the closing quote around the marker.
  /("password"\s*:\s*")([^"]*)"/gi,
  /('password'\s*:\s*')([^']*)'/gi,
];

/**
 * Redact sensitive substrings from `input`.
 *
 * Strategy:
 *   1. Replace each exact secret (password, extraSecrets) with the marker.
 *   2. Apply default regex patterns to catch generic credential shapes.
 *   3. If `useMarker` is true, the marker is `[REDACTED]`; otherwise the
 *      secret is replaced with a same-length asterisk block to preserve
 *      length cues.
 */
export function redact(input: string, options: RedactionOptions = {}): string {
  if (typeof input !== 'string' || input.length === 0) {
    return input;
  }

  let out = input;
  const { password, extraSecrets = [], useMarker = true } = options;

  const replaceExact = (secret: string): void => {
    if (!secret || secret.length === 0) return;
    const replacement = useMarker ? MARKER : '*'.repeat(Math.min(secret.length, 16));
    const escaped = secret.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    out = out.replace(new RegExp(escaped, 'g'), replacement);
  };

  if (password) replaceExact(password);
  for (const s of extraSecrets) replaceExact(s);

  for (const pat of DEFAULT_PATTERNS) {
    out = out.replace(pat, (match, prefix, credential) => {
      // `rest` includes offset (number) and full string (string). We
      // don't need them.
      const replacement = useMarker ? MARKER : '*'.repeat(8);
      if (typeof credential !== 'string' || credential.length === 0) return match;
      if (typeof prefix !== 'string') return match;
      // JSON-style: if the prefix ends with a quote AND the original
      // match ends with the same quote, the credential was originally
      // bracketed by quotes. Re-add the closing quote around the marker.
      const lastChar = prefix[prefix.length - 1];
      const quoteChar = lastChar === '"' ? '"' : lastChar === "'" ? "'" : null;
      // If the prefix ends with the opening quote AND the original
      // match ends with the same quote (closing quote), the credential
      // was originally bracketed. Append the closing quote.
      if (quoteChar && match.endsWith(quoteChar)) {
        return `${prefix}${replacement}${quoteChar}`;
      }
      return `${prefix}${replacement}`;
    });
  }

  return out;
}

/**
 * Convenience: redact an arbitrary object for audit logging.
 * Recursively walks the object; replaces any string field.
 */
export function redactObject<T>(value: T, options: RedactionOptions = {}): T {
  if (value === null || value === undefined) return value;
  if (typeof value === 'string') return redact(value, options) as unknown as T;
  if (Array.isArray(value)) {
    return value.map((v) => redactObject(v, options)) as unknown as T;
  }
  if (typeof value === 'object') {
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(value as Record<string, unknown>)) {
      out[k] = redactObject(v, options);
    }
    return out as T;
  }
  return value;
}

export const REDACTED_MARKER = MARKER;