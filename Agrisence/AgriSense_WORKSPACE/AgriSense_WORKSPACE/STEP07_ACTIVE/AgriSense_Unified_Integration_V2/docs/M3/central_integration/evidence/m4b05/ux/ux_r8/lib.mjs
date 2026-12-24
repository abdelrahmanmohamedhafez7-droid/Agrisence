/** What the UX-R8 browser scripts share. Text only: no recording and no screenshot is ever made. */
import { createRequire } from "node:module";
import { execSync } from "node:child_process";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
const HERE = path.dirname(fileURLToPath(import.meta.url));
const { chromium } = createRequire(path.resolve(HERE, "../../../../../../../user_web/package.json"))("playwright");
export const { ORIGIN, UX_OWNER, UX_PASSWORD, UX_CHROMIUM, UX_LIBS, UX_FONTS } = process.env; // never printed
export const HEAD = { "x-notebook-request": "1", origin: ORIGIN };
export const wait = (ms) => new Promise((done) => setTimeout(done, ms));
export const until = async (test, ms = 15000) => { const end = Date.now() + ms; while (Date.now() < end) { if (await test()) return true; await wait(100); } return false; };
export const launch = () => chromium.launch({ executablePath: UX_CHROMIUM, env: { ...process.env, LD_LIBRARY_PATH: UX_LIBS, FONTCONFIG_PATH: UX_FONTS, FONTCONFIG_FILE: `${UX_FONTS}/fonts.conf` },
  args: ["--no-sandbox", "--disable-dev-shm-usage", "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
export const sign = (context, username) => context.request.post(`${ORIGIN}/api/bff/session`, { data: { username, password: UX_PASSWORD }, headers: HEAD });
/** The commit and the tree of the notebook under test, and whether its files are exactly those of the commit. */
const git = (what) => execSync(`git ${what}`, { cwd: process.env.V2 ?? HERE, env: { ...process.env, GIT_OPTIONAL_LOCKS: "0" } }).toString().trim();
export const under = () => ({ commit: git("rev-parse HEAD"), tree: git("rev-parse HEAD^{tree}"), files_as_committed: git("status --porcelain -- user_web api services rules") === "" });
export function report(file, name) {
  const rows = [], notes = { under_test: under(), when: new Date().toISOString() };
  return { rows, notes,
    ok: (text, pass, detail) => { rows.push({ name: text, pass: Boolean(pass), ...(pass ? {} : { detail }) }); console.log(pass ? "  ok  " : "  FAIL", text, pass ? "" : JSON.stringify(detail)?.slice(0, 1200)); },
    save: () => { const all = existsSync(file) ? JSON.parse(readFileSync(file, "utf8")) : {};
      all[name] = { passed: rows.filter((row) => row.pass).length, total: rows.length, ...notes, checks: rows }; writeFileSync(file, `${JSON.stringify(all, null, 1)}\n`);
      console.log(`${name}: ${all[name].passed}/${all[name].total}`); } };
}
export const locale = (context, lang) => context.addInitScript((value) => { if (!sessionStorage.getItem("set")) { localStorage.setItem("agrisense.notebook.locale", value); sessionStorage.setItem("set", "1"); } }, lang);

// What a page must be, read without a picture. The four checks below are those of ux_r7/acceptance.mjs, unchanged.
export const inspect = (s) => s.page.evaluate(() => {
  const main = document.querySelector("main"), text = main.innerText;
  return { over: document.documentElement.scrollWidth - innerWidth, dir: document.documentElement.dir, canvases: document.querySelectorAll("canvas").length,
    small: [...main.querySelectorAll("button, select, input:not([type=file]):not([type=checkbox])")].filter((e) => e.offsetParent && e.offsetHeight < 32).map((e) => (e.textContent || e.id).slice(0, 30)),
    unnamed: [...main.querySelectorAll("button, select, input:not([type=file])")].filter((e) => e.offsetParent && !(e.textContent.trim() || e.getAttribute("aria-label") || e.labels?.length)).length,
    raw: [...new Set(text.match(/\b[a-z0-9]+_[a-z0-9_]+\b|\b[A-Z]{2,}_[A-Z_]+\b|\/api\/\S*|\bplot-\d\b|\bfarm-a\b|\bG0[1-4]\b|undefined|\bNaN\b|\[object/g) ?? [])] };
});
/** Text that is cut off, runs out of its box, or lies on other text. A picture is not needed to see that. */
export const layout = (s) => s.page.evaluate(() => {
  const main = document.querySelector("main"), out = [];
  const shown = (e) => e.offsetParent && !e.closest(".sr-only") && getComputedStyle(e).visibility !== "hidden";
  for (const e of main.querySelectorAll("h1,h2,h3,p,dt,dd,button,label,.track li,.pill,.scene-facts li,summary")) {
    if (!shown(e)) continue;
    if (e.scrollWidth > e.clientWidth + 2 && getComputedStyle(e).display !== "inline") out.push(["wide", e.textContent.trim().slice(0, 40), e.scrollWidth - e.clientWidth]);
    const box = e.getBoundingClientRect(); if (box.width && (box.left < -1 || box.right > innerWidth + 1)) out.push(["off screen", e.textContent.trim().slice(0, 40)]);
  }
  const blocks = [...main.querySelectorAll(".scene, .card, .verdict, .alert, .alert-counts, .notice, .place-facts, .seg, .leaf-stage, .leaf-side")].filter(shown);
  for (const [i, x] of blocks.entries()) for (const y of blocks.slice(i + 1)) {
    if (x.contains(y) || y.contains(x)) continue;
    const p = x.getBoundingClientRect(), q = y.getBoundingClientRect();
    if (Math.min(p.right, q.right) - Math.max(p.left, q.left) > 2 && Math.min(p.bottom, q.bottom) - Math.max(p.top, q.top) > 2) out.push(["overlap", x.className, y.className]);
  }
  return out;
});
/** Text whose colour is too close to the plain colour behind it (WCAG AA). Text on a gradient or a picture is left out and counted. */
export const contrast = (s) => s.page.evaluate(() => {
  const parse = (c) => { const n = c.match(/[\d.]+/g)?.map(Number); return n && !/color\(|oklch|lab/.test(c) ? [n[0], n[1], n[2], n[3] ?? 1] : null; };
  const lum = ([r, g, b]) => [r, g, b].map((v) => v / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)).reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
  const over = (a, b) => [0, 1, 2].map((i) => a[i] * a[3] + b[i] * (1 - a[3])).concat(1), low = []; let read = 0, skipped = 0;
  for (const e of document.querySelector("main").querySelectorAll("*")) {
    if (![...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()) || !e.offsetParent || e.closest(".sr-only, [disabled], [aria-disabled=true]")) continue;
    const layers = []; let solid = false, odd = false;
    for (let at = e; at && !solid; at = at.parentElement) { const style = getComputedStyle(at); if (style.backgroundImage !== "none") { odd = true; break; } const c = parse(style.backgroundColor); if (!c) { odd = true; break; } if (c[3] > 0) layers.push(c); solid = c[3] === 1; }
    const style = getComputedStyle(e), ink = parse(style.color);
    if (odd || !solid || !ink) { skipped += 1; continue; }
    const back = layers.reverse().reduce((under, c) => over(c, under)), a = lum(over(ink, back)), b = lum(back), ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05), px = parseFloat(style.fontSize);
    read += 1; if (ratio < (px >= 24 || (px >= 18.66 && Number(style.fontWeight) >= 700) ? 3 : 4.5)) low.push([e.textContent.trim().slice(0, 40), Number(ratio.toFixed(2))]);
  }
  return { read, skipped, low };
});
export const fine = (seen, dir = "ltr") => seen.over <= 0 && !seen.raw.length && !seen.small.length && !seen.unnamed && seen.dir === dir && seen.canvases <= 1;
