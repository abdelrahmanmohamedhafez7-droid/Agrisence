import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, "..");
const read = (relative) => fs.readFileSync(path.join(ROOT, relative), "utf8");

const PAGE_IDS = ["overview", "sensors", "journeys", "diagnostics", "irrigation", "ventilation", "camera", "alerts", "settings"];

test("the shell exposes nine navigable page containers", () => {
  const html = read("index.html");
  for (const id of PAGE_IDS) {
    assert.match(html, new RegExp(`<section class="page" id="page-${id}"`), `missing page container ${id}`);
  }
  const links = [...html.matchAll(/data-page-link="([a-z-]+)"/g)].map((match) => match[1]);
  assert.deepEqual(links.sort(), [...PAGE_IDS].sort());
  assert.equal((html.match(/class="page"/g) ?? []).length, 9);
});

test("the document uses semantic landmarks and a skip link", () => {
  const html = read("index.html");
  assert.match(html, /<header[^>]*role="banner"/);
  assert.match(html, /<nav[^>]*aria-label="Studio sections"/);
  assert.match(html, /<main id="main-content"[^>]*tabindex="-1"/);
  assert.match(html, /<footer[^>]*role="contentinfo"/);
  assert.match(html, /<a class="skip-link" href="#main-content"/);
  assert.match(html, /id="route-announce"[^>]*aria-live="polite"/);
  assert.match(html, /<html lang="en" dir="ltr"/);
  assert.match(html, /data-theme="light"/);
});

test("no form submission, inline handler or external asset exists", () => {
  const html = read("index.html");
  assert.equal(/<form/i.test(html), false);
  assert.equal(/\son[a-z]+\s*=\s*["']/i.test(html), false);
  assert.equal(/<script(?![^>]*type="module")[^>]*>[\s\S]*?<\/script>/i.test(html), false);
  assert.equal(/https?:\/\//i.test(html.replace(/https?:\/\/www\.w3\.org/g, "")), false);
  assert.equal(/@import/i.test(read("assets/tokens.css")), false);
  assert.equal(/fonts\.googleapis|fonts\.gstatic/i.test(read("assets/tokens.css")), false);
});

test("stylesheets declare the semantic tokens the design system requires", () => {
  const tokens = read("assets/tokens.css");
  const required = [
    "--surface-canvas", "--surface-raised", "--surface-inset",
    "--text-primary", "--text-secondary", "--border-subtle", "--border-focus",
    "--action-primary-bg", "--action-primary-text",
    "--status-healthy-bg", "--status-warning-bg", "--status-fault-bg",
    "--status-unknown-bg", "--status-offline-bg", "--status-synthetic-bg",
    "--radius-sm", "--radius-md", "--radius-lg",
    "--focus-ring-width", "--focus-ring-offset"
  ];
  for (const token of required) assert.ok(tokens.includes(token), `missing token ${token}`);
  assert.match(tokens, /prefers-reduced-motion/);
  assert.match(tokens, /prefers-contrast/);
  assert.match(tokens, /color-scheme: dark/);
});

test("layout uses logical properties and responsive breakpoints", () => {
  const layout = read("assets/layout.css");
  for (const property of ["inset-inline-start", "margin-inline", "padding-inline", "border-block-end"]) {
    assert.ok(layout.includes(property), `missing logical property ${property}`);
  }
  assert.match(layout, /@media \(max-width: 40rem\)/);
  assert.match(layout, /@media \(max-width: 30rem\)/);
  assert.match(layout, /:focus-visible/);
});

test("status is never conveyed by colour alone", () => {
  const components = read("assets/components.css");
  assert.match(components, /\.badge__icon/);
  assert.match(components, /\.state-card--unavailable/);
  const status = read("src/components/status.js");
  assert.match(status, /aria-hidden/);
  assert.match(status, /textContent/);
});

test("network access is confined to the backend adapter and always same-origin", () => {
  const walk = (directory) => fs.readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(directory, entry.name);
    return entry.isDirectory() ? walk(full) : [full];
  });
  const NETWORK_FILES = new Set(["readOnlyAdapter.js", "backendAdapter.js"]);
  for (const file of walk(path.join(ROOT, "src"))) {
    const source = fs.readFileSync(file, "utf8");
    if ([...NETWORK_FILES].some((name) => file.endsWith(name))) continue;
    assert.equal(/\bfetch\s*\(/.test(source), false, `${file} calls fetch`);
    assert.equal(/\bWebSocket\b/.test(source), false, `${file} opens a WebSocket`);
    assert.equal(/\bEventSource\b/.test(source), false, `${file} opens an EventSource`);
    assert.equal(/\bdocument\.write\b/.test(source), false, `${file} uses document.write`);
    assert.equal(/\binnerHTML\s*=/.test(source), false, `${file} assigns innerHTML`);
    assert.equal(/https?:\/\//.test(source.split("http://www.w3.org/2000/svg").join("")), false, `${file} hard-codes a remote URL`);
  }
});

test("the package declares no runtime dependencies", () => {
  const pkg = JSON.parse(read("package.json"));
  assert.deepEqual(pkg.dependencies, {});
  assert.equal(pkg.type, "module");
  assert.equal(pkg.scripts.test.includes("node --test"), true);
  assert.equal(pkg.scripts.start.includes("serve.mjs"), true);
});

test("the server refuses traversal, hides dotfiles and binds to loopback by default", () => {
  const server = read("serve.mjs");
  assert.match(server, /startsWith\(ROOT \+ path\.sep\)/);
  assert.match(server, /realpath/);
  assert.match(server, /DEFAULT_HOST = "127\.0\.0\.1"/);
  assert.doesNotMatch(server, /ALLOW_NON_LOOPBACK === "1"/);
  assert.match(server, /loopback-only/);
  assert.match(server, /startsWith\("\.\.\/"\)/);
  assert.match(server, /Hidden files and directories are not served/);
  assert.match(server, /Double-encoded path segments are not permitted/);
  assert.match(server, /Malformed percent encoding/);
  assert.match(server, /isServable/);
});

test("the backend adapter can only reach the same-origin proxy, and the mock adapter never reaches anything", () => {
  const adapter = fs.readFileSync(path.join(ROOT, "src/api/backendAdapter.js"), "utf8");
  // Every request is built from a relative /api path: no absolute URL can be formed.
  assert.match(adapter, /this\.url\(/);
  assert.equal(/https?:\/\//.test(adapter.replace("http://www.w3.org/2000/svg", "")), false,
    "the adapter must not contain an absolute URL");
  assert.equal(/credentials:\s*"same-origin"/.test(adapter), true, "credentials are same-origin only");
  const mock = fs.readFileSync(path.join(ROOT, "src/api/mockAdapter.js"), "utf8");
  assert.equal(/\bfetch\s*\(/.test(mock), false, "MOCK has no network path at all");
});

test("no credential literal is embedded in any served source file", () => {
  const walk = (directory) => fs.readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const full = path.join(directory, entry.name);
    return entry.isDirectory() ? walk(full) : [full];
  });
  const forbidden = [
    /Bearer\s+[A-Za-z0-9._-]{8,}/,
    /AGRISENCE_TRUSTED_ADAPTER_TOKEN\s*=/,
    /AGRISENSE_SESSION_TOKEN\s*=/,
    /"session_token"\s*:\s*"[^"]+"/,
    /password\s*[:=]\s*"[^"\s]{4,}"/
  ];
  for (const file of walk(path.join(ROOT, "src"))) {
    const source = fs.readFileSync(file, "utf8");
    for (const pattern of forbidden) {
      assert.equal(pattern.test(source), false, `${file} matches ${pattern}`);
    }
  }
});
