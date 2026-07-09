#!/usr/bin/env node
/**
 * Test runner — invokes `node --test` once per test file so the glob
 * doesn't need to be expanded by the shell (npm scripts run under `sh`,
 * which doesn't expand globs by default).
 */
import { spawn } from "node:child_process";
import { readdirSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { dirname } from "node:path";

const __dirname = dirname(fileURLToPath(import.meta.url));
const testsDir = join(__dirname, "..", "tests");
const allFiles = readdirSync(testsDir);
const files = allFiles
  .filter((f) => f.startsWith("test-") && f.endsWith(".ts") && !f.endsWith(".d.ts"))
  .sort();

if (files.length === 0) {
  console.error("no test files found in", testsDir);
  process.exit(1);
}

const args = ["--test", "--import", "tsx", "--test-reporter=spec", ...files.map((f) => join("tests", f))];
console.log("spawning: node", args.join(" "));
const child = spawn(process.execPath, args, { stdio: "inherit", env: process.env });
child.on("exit", (code) => process.exit(code ?? 1));