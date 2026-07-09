import { test } from 'node:test';
import assert from 'node:assert/strict';
import { redact, redactObject, REDACTED_MARKER } from '../src/util/redactor.js';

test('redacts a literal password value', () => {
  const out = redact('hello secret123 world', { password: 'secret123' });
  assert.ok(out.includes(REDACTED_MARKER));
  assert.ok(!out.includes('secret123'));
});

test('redacts ASP.NET_SessionId cookie', () => {
  const input = 'Cookie: ASP.NET_SessionId=abcd1234efgh; Path=/; HttpOnly';
  const out = redact(input);
  assert.ok(!out.includes('abcd1234efgh'));
  assert.ok(out.includes(REDACTED_MARKER));
});

test('redacts Bearer tokens', () => {
  const input = 'Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.payload.signature';
  const out = redact(input);
  assert.ok(!out.includes('eyJhbGciOiJIUzI1NiJ9'));
  assert.ok(out.includes('Bearer ' + REDACTED_MARKER));
});

test('redacts JSON password fields', () => {
  const input = '{"username":"u","password":"topsecret"}';
  const out = redact(input);
  assert.ok(!out.includes('topsecret'));
  assert.ok(out.includes('"password":"' + REDACTED_MARKER + '"'));
});

test('redacts URL query password', () => {
  const input = '/login?user=u&password=topsecret&next=/';
  const out = redact(input);
  assert.ok(!out.includes('topsecret'));
});

test('redactObject walks nested structures', () => {
  const input = {
    a: 'hello',
    nested: {
      b: 'ASP.NET_SessionId=abcd1234;',
      list: ['secret123', 'plain'],
    },
  };
  const out = redactObject(input, { password: 'secret123' });
  assert.equal((out as { a: string }).a, 'hello');
  assert.ok(
    !JSON.stringify(out).includes('secret123'),
    'password value must not appear in any nested string',
  );
  assert.ok(!JSON.stringify(out).includes('abcd1234'));
});

test('does not error on empty input', () => {
  assert.equal(redact(''), '');
  assert.equal(redact('nothing to redact'), 'nothing to redact');
});

test('extraSecrets are also redacted', () => {
  const out = redact('api token: XYZ-SUPER', { extraSecrets: ['XYZ-SUPER'] });
  assert.ok(!out.includes('XYZ-SUPER'));
});