import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const PACKAGE = JSON.parse(await readFile(new URL("../package.json", import.meta.url), "utf8"));
const MAIN_SOURCE = await readFile(new URL("../src/main.js", import.meta.url), "utf8");

test("package.json and SHELL_VERSION are one identity", () => {
  const match = MAIN_SOURCE.match(/const SHELL_VERSION = "([^"]+)";/);
  assert.ok(match, "SHELL_VERSION literal is present");
  assert.equal(match[1], PACKAGE.version);
  assert.equal(PACKAGE.version, "0.1.0");
});

test("the version does not imply production readiness or a released backend", () => {
  assert.equal(PACKAGE.version, "0.1.0");
  assert.equal(PACKAGE.private, true);
  assert.equal(PACKAGE.dependencies && Object.keys(PACKAGE.dependencies).length, 0);
  assert.doesNotMatch(MAIN_SOURCE, /SHELL_VERSION = "1\.0\.0"/);
});
