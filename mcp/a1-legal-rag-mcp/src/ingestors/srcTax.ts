import { FixtureFileIngestor } from "./base.js";

/**
 * SRC tax clarifications (petekamutner.am).
 * v0.1 reads fixture JSON; the real connector would fetch VS-* numbered
 * clarifications via the SRC public API when one becomes available.
 */
export class SrcTaxIngestor extends FixtureFileIngestor {
  readonly sourceId = "src_tax" as const;
  constructor(fixturesPath: string) {
    super(fixturesPath, "src_tax");
  }
}