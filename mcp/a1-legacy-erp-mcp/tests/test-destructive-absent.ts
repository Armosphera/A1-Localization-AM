import { test } from 'node:test';
import assert from 'node:assert/strict';
import { glob } from 'node:fs/promises';
import { join } from 'node:path';

/**
 * Static guard: scan the tools/ source for destructive tool names.
 *
 * Forbids (per v0.1 security contract):
 *   - tool names containing: delete, drop, truncate, post_journal, create_invoice
 *
 * We scan ONLY the tools/ directory (the public MCP surface). Other
 * code paths (types, adapters) are not directly callable as tools and
 * are explicitly out of scope for this guard.
 */
const FORBIDDEN = ['delete', 'drop', 'truncate', 'post_journal', 'create_invoice'];

test('no destructive tool names in tools/', async () => {
  const root = join(import.meta.dirname ?? __dirname, '..', 'src', 'tools');
  const offenders: string[] = [];
  for await (const f of glob('**/*.ts', { cwd: root })) {
    const { readFile } = await import('node:fs/promises');
    const text = await readFile(join(root, f), 'utf8');
    for (const word of FORBIDDEN) {
      // Tool names are registered via server.tool('legacy.foo', ...)
      // or 'odoo.bar' — scan for those quoted strings.
      const re = new RegExp(`['"\`](legacy|odoo)\\.[^'"\`]*${word}[^'"\`]*['"\`]`, 'i');
      if (re.test(text)) offenders.push(`${f}: matches ${word}`);
    }
  }
  assert.deepEqual(
    offenders,
    [],
    `destructive tool names found:\n${offenders.join('\n')}`,
  );
});

test('no destructive function names in tools/ (excluding comments)', async () => {
  const root = join(import.meta.dirname ?? __dirname, '..', 'src', 'tools');
  const offenders: string[] = [];
  for await (const f of glob('**/*.ts', { cwd: root })) {
    const { readFile } = await import('node:fs/promises');
    const raw = await readFile(join(root, f), 'utf8');
    // Strip comments so we only check actual code.
    const text = raw
      .replace(/\/\*[\s\S]*?\*\//g, '')
      .replace(/\/\/.*$/gm, '');
    for (const word of FORBIDDEN) {
      const re = new RegExp(`\\b${word}\\w*\\b`, 'i');
      if (re.test(text)) offenders.push(`${f}: ${word}`);
    }
  }
  assert.deepEqual(
    offenders,
    [],
    `forbidden identifiers found in tools/:\n${offenders.join('\n')}`,
  );
});