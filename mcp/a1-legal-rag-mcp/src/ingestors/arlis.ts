import { FixtureFileIngestor } from "./base.js";

/**
 * ARLIS — Armenian Legal Information System (arlis.am).
 * v0.1 reads fixture JSON. Real implementation would scrape
 * https://www.arlis.am/hy/acts/ via the same `DocumentNormalizer`.
 */
export class ArlisIngestor extends FixtureFileIngestor {
  readonly sourceId = "arlis" as const;
  constructor(fixturesPath: string) {
    super(fixturesPath, "arlis");
  }
}