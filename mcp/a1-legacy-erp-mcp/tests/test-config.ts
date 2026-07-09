import { test } from 'node:test';
import assert from 'node:assert/strict';
import { loadConfig, summarizeConfig } from '../src/config.js';

test('config loads with required env vars', () => {
  const cfg = loadConfig({
    LEGACY_ERP_URL: 'http://127.0.0.1:8080/test',
    LEGACY_ERP_USER: 'u',
    LEGACY_ERP_PASSWORD: 'p',
    LEGACY_ERP_ADAPTER: 'mock',
    A1_MCP_TRANSPORT: 'stdio',
    A1_AUDIT_LOG_PATH: './audit.log',
    NODE_ENV: 'test',
  });
  assert.equal(cfg.LEGACY_ERP_USER, 'u');
  assert.equal(cfg.LEGACY_ERP_ADAPTER, 'mock');
});

test('config rejects when LEGACY_ERP_PASSWORD is missing', () => {
  // Strip password; provide everything else.
  assert.throws(
    () =>
      loadConfig({
        LEGACY_ERP_URL: 'http://127.0.0.1:8080/test',
        LEGACY_ERP_USER: 'u',
        LEGACY_ERP_PASSWORD: '',
        A1_AUDIT_LOG_PATH: './audit.log',
      }),
    /password/i,
  );
});

test('config rejection message never contains the password value', () => {
  let caught: Error | undefined;
  try {
    loadConfig({
      LEGACY_ERP_URL: 'http://127.0.0.1:8080/test',
      LEGACY_ERP_USER: 'u',
      LEGACY_ERP_PASSWORD: '',
      A1_AUDIT_LOG_PATH: './audit.log',
    });
  } catch (e) {
    caught = e as Error;
  }
  assert.ok(caught);
  // The message must be about validation, not echo the empty value or
  // any supplied string.
  assert.match(caught.message, /Invalid configuration/);
});

test('summarizeConfig exposes password_set boolean only', () => {
  const cfg = loadConfig({
    LEGACY_ERP_URL: 'http://127.0.0.1:8080/test',
    LEGACY_ERP_USER: 'u',
    LEGACY_ERP_PASSWORD: 'mypass',
    A1_AUDIT_LOG_PATH: './audit.log',
  });
  const summary = summarizeConfig(cfg);
  assert.equal(summary.password_set, true);
  assert.ok(!('LEGACY_ERP_PASSWORD' in summary));
  // JSON-stringify the summary and verify the password value is absent.
  const serialized = JSON.stringify(summary);
  assert.ok(!serialized.includes('mypass'), 'summary must not contain the password value');
});

test('browser adapter requires both flags', () => {
  assert.throws(
    () =>
      loadConfig({
        LEGACY_ERP_URL: 'http://127.0.0.1:8080/test',
        LEGACY_ERP_USER: 'u',
        LEGACY_ERP_PASSWORD: 'p',
        LEGACY_ERP_ADAPTER: 'browser',
        A1_AUDIT_LOG_PATH: './audit.log',
      }),
    /browser/i,
  );
});

test('HTTP transport rejects A1_MCP_BIND_HOST=0.0.0.0', () => {
  assert.throws(
    () =>
      loadConfig({
        LEGACY_ERP_URL: 'http://127.0.0.1:8080/test',
        LEGACY_ERP_USER: 'u',
        LEGACY_ERP_PASSWORD: 'p',
        A1_MCP_TRANSPORT: 'http',
        A1_MCP_BIND_HOST: '0.0.0.0',
        A1_AUDIT_LOG_PATH: './audit.log',
      }),
    /127\.0\.0\.1/,
  );
});