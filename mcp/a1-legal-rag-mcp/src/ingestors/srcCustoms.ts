import { FixtureFileIngestor } from "./base.js";

/**
 * SRC customs department — EAEU customs code excerpts and Armenia
 * customs procedures.
 */
export class SrcCustomsIngestor extends FixtureFileIngestor {
  readonly sourceId = "src_customs" as const;
  constructor(fixturesPath: string) {
    super(fixturesPath, "src_customs");
  }
}