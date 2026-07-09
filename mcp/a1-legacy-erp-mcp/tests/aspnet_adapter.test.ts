import { describe, expect, it } from 'vitest';
import { extractHiddenFields, extractNavigationLinks } from '../src/adapters/AspNetWebFormsAdapter.js';
import { redactObject, redactString } from '../src/security/redaction.js';

const html = `<form><input type="hidden" name="__VIEWSTATE" value="secret" /><input type="hidden" name="__EVENTVALIDATION" value="ev" /><a href="main.aspx#5781982">Finance screen</a></form>`;

describe('ASP.NET WebForms discovery helpers', () => {
  it('extracts hidden fields safely', () => {
    const fields = extractHiddenFields(html);
    expect(fields.__VIEWSTATE).toBe('secret');
    expect(fields.__EVENTVALIDATION).toBe('ev');
  });

  it('extracts navigation links', () => {
    const links = extractNavigationLinks(html);
    expect(links[0].href).toBe('main.aspx#5781982');
  });

  it('redacts secrets', () => {
    expect(redactString('password=abc token=def')).toContain('***REDACTED***');
    expect(redactObject({ password: 'abc', nested: { cookie: 'def' } })).toEqual({ password: '***REDACTED***', nested: { cookie: '***REDACTED***' } });
  });
});
