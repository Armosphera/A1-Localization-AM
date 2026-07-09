import { describe, expect, it } from 'vitest';
import { fixtureDocs, LegalStore } from '../src/store/LegalStore.js';

describe('LegalStore', () => {
  const store = new LegalStore(fixtureDocs);

  it('searches with citations', () => {
    const hits = store.search('export certificate');
    expect(hits.length).toBeGreaterThan(0);
    expect(hits[0].document.sourceUrl).toMatch(/^https:\/\//);
  });

  it('refuses ungrounded answer', () => {
    const answer = store.answer('zzzzzzzz unknown matter');
    expect(answer.citations.length).toBe(0);
  });
});
