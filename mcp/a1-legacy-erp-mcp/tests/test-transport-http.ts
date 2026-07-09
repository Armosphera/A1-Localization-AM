import { test } from 'node:test';
import assert from 'node:assert/strict';
import { startHttp } from '../src/transports/http.js';
import { MockAdapter } from '../src/adapters/MockAdapter.js';
import { AuditLogger } from '../src/audit.js';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

test('HTTP transport refuses to bind to 0.0.0.0', async () => {
  const dir = mkdtempSync(join(tmpdir(), 'a1-mcp-http-test-'));
  try {
    const audit = new AuditLogger({ path: join(dir, 'audit.log'), password: 'pw' });
    const adapter = new MockAdapter();
    await assert.rejects(
      () =>
        startHttp({
          host: '0.0.0.0',
          port: 7411,
          adapter,
          audit,
          password: 'pw',
        }),
      /loopback|127\.0\.0\.1|Refusing/,
    );
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('HTTP transport refuses public IP', async () => {
  const dir = mkdtempSync(join(tmpdir(), 'a1-mcp-http-test-'));
  try {
    const audit = new AuditLogger({ path: join(dir, 'audit.log'), password: 'pw' });
    const adapter = new MockAdapter();
    await assert.rejects(
      () =>
        startHttp({
          host: '8.8.8.8',
          port: 7411,
          adapter,
          audit,
          password: 'pw',
        }),
      /loopback|127\.0\.0\.1|Refusing/,
    );
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});

test('HTTP transport binds to 127.0.0.1 successfully', async () => {
  const dir = mkdtempSync(join(tmpdir(), 'a1-mcp-http-test-'));
  let http: Awaited<ReturnType<typeof startHttp>> | undefined;
  try {
    const audit = new AuditLogger({ path: join(dir, 'audit.log'), password: 'pw' });
    const adapter = new MockAdapter();
    http = await startHttp({
      host: '127.0.0.1',
      port: 0, // ephemeral
      adapter,
      audit,
      password: 'pw',
    });
    const addr = http.address();
    assert.ok(addr);
    if (typeof addr === 'object' && addr) {
      assert.equal(addr.address, '127.0.0.1');
    }
  } finally {
    if (http) await new Promise<void>((r) => http!.close(() => r()));
    rmSync(dir, { recursive: true, force: true });
  }
});