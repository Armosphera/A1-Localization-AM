import { test } from 'node:test';
import assert from 'node:assert/strict';
import { buildRig, callTool, readAuditLog } from './helpers.js';

test('legacy.login_check returns ok for mock fixture', async () => {
  const rig = buildRig();
  try {
    const result = await callTool<{ ok: boolean }>(rig, 'legacy.login_check', { challenge: 'ping' });
    assert.equal(result.ok, true);
  } finally {
    rig.cleanup();
  }
});

test('password value never appears in any log line', async () => {
  const password = 'ultra-secret-pw-9981';
  const rig = buildRig({ password });
  try {
    await callTool(rig, 'legacy.login_check', { challenge: 'ping' });
    await callTool(rig, 'legacy.health_check');
    // Read the audit log and verify the password string is NOT present.
    const entries = await readAuditLog(rig.auditPath);
    assert.ok(entries.length >= 2);
    const serialized = JSON.stringify(entries);
    assert.ok(
      !serialized.includes(password),
      `audit log must not contain password; saw: ${serialized.slice(0, 200)}`,
    );
  } finally {
    rig.cleanup();
  }
});

test('login response does not include the password', async () => {
  const password = 'another-secret-2244';
  const rig = buildRig({ password });
  try {
    const result = await callTool<{ ok: boolean; detail?: string }>(rig, 'legacy.login_check', {
      challenge: 'hi',
    });
    const serialized = JSON.stringify(result);
    assert.ok(!serialized.includes(password));
  } finally {
    rig.cleanup();
  }
});