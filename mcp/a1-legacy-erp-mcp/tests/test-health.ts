import { test } from 'node:test';
import assert from 'node:assert/strict';
import { buildRig, callTool } from './helpers.js';

test('legacy.health_check against mock returns ok', async () => {
  const rig = buildRig();
  try {
    const result = await callTool<{
      ok: boolean;
      adapter: string;
    }>(rig, 'legacy.health_check');
    assert.equal(result.ok, true);
    assert.equal(result.adapter, 'mock');
  } finally {
    rig.cleanup();
  }
});