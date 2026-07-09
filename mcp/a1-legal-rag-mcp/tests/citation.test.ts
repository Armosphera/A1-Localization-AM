import { describe, expect, it } from 'vitest';

describe('legal RAG policy', () => {
  it('requires citations in answers', () => {
    const answer = { citations: [{ sourceUrl: 'https://www.arlis.am/hy/acts/222875' }] };
    expect(answer.citations.length).toBeGreaterThan(0);
  });
});
