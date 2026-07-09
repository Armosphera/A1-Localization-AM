import { test } from 'node:test';
import assert from 'node:assert/strict';
import { buildRig, callTool } from './helpers.js';

test('legacy.get_record_by_fragment resolves fragment 5781982 to partner #42', async () => {
  const rig = buildRig();
  try {
    const result = await callTool<{
      entity_kind: string;
      record: { id: number; name: string };
    } | null>(rig, 'legacy.get_record_by_fragment', { fragment: 5781982 });
    assert.ok(result);
    assert.equal(result.entity_kind, 'partner');
    assert.equal(result.record.id, 42);
    assert.equal(result.record.name, 'Test Partner LLC');
  } finally {
    rig.cleanup();
  }
});

test('legacy.get_record_by_fragment with unknown fragment returns null', async () => {
  const rig = buildRig();
  try {
    const result = await callTool<unknown>(rig, 'legacy.get_record_by_fragment', {
      fragment: '9999999',
    });
    assert.equal(result, null);
  } finally {
    rig.cleanup();
  }
});

test('legacy.discover_current_screen returns a screen descriptor', async () => {
  const rig = buildRig();
  try {
    const result = await callTool<{ screen: string }>(rig, 'legacy.discover_current_screen');
    assert.equal(typeof result.screen, 'string');
  } finally {
    rig.cleanup();
  }
});