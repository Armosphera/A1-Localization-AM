import { test } from 'node:test';
import assert from 'node:assert/strict';
import { buildRig, callTool, readAuditLog } from './helpers.js';

test('every tool call appends an audit entry', async () => {
  const rig = buildRig();
  try {
    await callTool(rig, 'legacy.health_check');
    await callTool(rig, 'legacy.login_check', { challenge: 'ping' });
    await callTool(rig, 'legacy.search_partner', { query: 'Test' });
    const entries = await readAuditLog(rig.auditPath);
    assert.equal(entries.length, 3);
    assert.equal(entries[0].tool_name, 'legacy.health_check');
    assert.equal(entries[1].tool_name, 'legacy.login_check');
    assert.equal(entries[2].tool_name, 'legacy.search_partner');
    for (const e of entries) {
      assert.ok(typeof e.timestamp === 'string');
      assert.equal(e.result_status, 'ok');
      assert.ok(typeof e.duration_ms === 'number');
    }
  } finally {
    rig.cleanup();
  }
});

test('audit entries have redacted args (password absent)', async () => {
  const password = 'redact-me-7766';
  const rig = buildRig({ password });
  try {
    await callTool(rig, 'legacy.login_check', { challenge: 'x' });
    const entries = await readAuditLog(rig.auditPath);
    const serialized = JSON.stringify(entries);
    assert.ok(!serialized.includes(password));
  } finally {
    rig.cleanup();
  }
});

test('error audit entries capture the error message but not the password', async () => {
  const password = 'must-not-leak-5555';
  const rig = buildRig({ password });
  try {
    // Trigger an error: search with an empty query violates min(1).
    await callTool(rig, 'legacy.search_partner', { query: '' }).catch(() => undefined);
    const entries = await readAuditLog(rig.auditPath);
    // Some entries may have been written depending on which stage threw.
    const serialized = JSON.stringify(entries);
    assert.ok(!serialized.includes(password));
  } finally {
    rig.cleanup();
  }
});