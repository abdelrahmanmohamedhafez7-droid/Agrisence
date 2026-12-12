import test from "node:test";
import assert from "node:assert/strict";
import { readFile, readdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, "..");
const read = (relative) => readFile(path.join(ROOT, relative), "utf8");

async function walk(relative) {
  const full = path.join(ROOT, relative);
  const entries = await readdir(full, { withFileTypes: true });
  const files = [];
  for (const entry of entries) {
    if (entry.name === "node_modules" || entry.name === "playwright-report") continue;
    const child = path.join(relative, entry.name);
    if (entry.isDirectory()) files.push(...await walk(child));
    else if (entry.isFile()) files.push(child);
  }
  return files;
}

test("the package is private, dependency-free and version-locked", async () => {
  const pkg = JSON.parse(await read("package.json"));
  assert.equal(pkg.name, "agrisense-engineering-studio");
  assert.equal(pkg.private, true);
  assert.equal(pkg.version, "0.1.0");
  assert.deepEqual(pkg.dependencies ?? {}, {});
  assert.deepEqual(pkg.devDependencies ?? {}, {});
  assert.match(pkg.scripts.test, /node --test tests\/\*\.test\.mjs/);
  assert.doesNotMatch(pkg.scripts.test, /interaction|operational/);
});

test("the guide documents the twenty-seven required topics", async () => {
  const guide = await read("ENGINEERING_STUDIO_USER_AND_INTEGRATION_GUIDE.md");
  const numbered = guide.match(/^## \d+\. /gm) ?? [];
  assert.equal(numbered.length, 27, `expected 27 numbered sections, found ${numbered.length}`);
  assert.match(guide, /شروع سريع \(باللهجة المصرية\)/);
});

test("the README carries an Egyptian Arabic quick start", async () => {
  const readme = await read("README.md");
  assert.match(readme, /بدء سريع \(باللهجة المصرية\)/);
  assert.match(readme, /ENGINEERING_STUDIO_USER_AND_INTEGRATION_GUIDE\.md/);
});

test("no source file embeds a machine-specific absolute path", async () => {
  const files = await walk("src");
  for (const file of files) {
    const text = await read(file);
    assert.doesNotMatch(text, /\/home\/|\/Users\/|[A-Za-z]:\\\\/, `${file} contains an absolute path`);
  }
});

test("runtime modules use only relative imports", async () => {
  const files = await walk("src");
  for (const file of files) {
    const text = await read(file);
    const imports = [...text.matchAll(/^import\s+(?:[^'"]*?\s+from\s+)?["']([^"']+)["'];/gm)].map((match) => match[1]);
    for (const specifier of imports) {
      assert.ok(specifier.startsWith("."), `${file} imports non-relative module ${specifier}`);
    }
  }
});

test("the browser suite stays outside the dependency-free runtime", async () => {
  const pkg = JSON.parse(await read("package.json"));
  assert.doesNotMatch(pkg.scripts.test, /browser|playwright/);
  const browserPackage = JSON.parse(await read("tests/browser/package.json"));
  assert.equal(browserPackage.devDependencies["@playwright/test"], "1.49.1");
});

test("journey backend metadata cites the pinned allowlist, not a fixture", async () => {
  const contract = await read("src/domain/journeyContract.js");
  assert.doesNotMatch(contract, /fixture scenario j\d/);
  assert.match(contract, /READ_ONLY_ADAPTER_ALLOWLIST\.json v3/);
});

test("the DOM tooling package is pinned and separately locked", async () => {
  const domPackage = JSON.parse(await read("tests/package.json"));
  assert.equal(domPackage.devDependencies.jsdom, "24.1.3");
  const lock = JSON.parse(await read("tests/package-lock.json"));
  assert.equal(lock.packages["node_modules/jsdom"].version, "24.1.3");
  assert.match(await read("tests/checkGuideParity.mjs"), /guide parity OK/);
});
