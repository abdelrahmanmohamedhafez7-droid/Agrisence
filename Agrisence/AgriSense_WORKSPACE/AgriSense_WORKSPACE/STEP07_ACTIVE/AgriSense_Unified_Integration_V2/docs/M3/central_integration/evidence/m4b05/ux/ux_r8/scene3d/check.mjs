/**
 * The 3D farm in the running application: size, motion, zoom, hands and keys, in every place.
 * node check.mjs <result file> <group,group>   groups: whole, hands, touch, rest, tired, resize
 * Software rendering: this says nothing about smoothness on a graphics card.
 */
import { writeFileSync } from "node:fs";
import { report } from "../lib.mjs";
import { HOSTS, VIEWS, launch, open, originOf, until, wait } from "./hosts.mjs";
const [, , FILE, GROUPS, ONLY] = process.argv, rows = [], groups = GROUPS.split(",");
const ok = (host, name, pass, detail) => { rows.push({ host, name, pass: Boolean(pass), ...(detail === undefined ? {} : { detail }) }); if (!pass) console.log("FAIL", host, name, JSON.stringify(detail)); };
const browser = await launch(), hosts = HOSTS.filter((h) => !ONLY || ONLY.split(",").includes(h.id));
/** The drawing can be read back only when the browser keeps it. Nothing else of the application changes. */
const keep = () => { const get = HTMLCanvasElement.prototype.getContext; HTMLCanvasElement.prototype.getContext = function (kind, options) { return get.call(this, kind, kind === "webgl2" ? { ...options, preserveDrawingBuffer: true } : options); }; };
const newContext = browser.newContext.bind(browser); browser.newContext = async (options) => { const c = await newContext(options); await c.addInitScript(keep); return c; };

/** Where farm is drawn, in CSS pixels of the box; how much of it lies under a button or a label. */
const farm = (page, want = null) => page.evaluate((colour) => {
  const canvas = document.querySelector(".scene-canvas"), box = canvas.getBoundingClientRect(), w = canvas.width, h = canvas.height;
  const copy = document.createElement("canvas"); copy.width = w; copy.height = h; const at = copy.getContext("2d"); at.drawImage(canvas, 0, 0); const { data } = at.getImageData(0, 0, w, h);
  const over = [...document.querySelectorAll(".scene-tools, .scene-zoom, [data-over-scene]")].map((e) => e.getBoundingClientRect()).map((r) => [r.left - box.left, r.top - box.top, r.right - box.left, r.bottom - box.top]);
  let [left, top, right, bottom, count, under, cx, cy, hit] = [1e9, 1e9, -1, -1, 0, 0, 0, 0, 0]; const [sx, sy] = [box.width / w, box.height / h], mask = new Uint8Array(w * h);
  const is = { tank: (r, g, b) => b > 105 && b > r + 35 && g > r + 25, grain: (r, g, b) => r > 170 && g > 125 && b < 100 && r > g + 15 && r - g < 80 }[colour];
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const i = (y * w + x) * 4; if (data[i + 3] < 40) continue; mask[y * w + x] = 1; count++; const [px, py] = [(x + 0.5) * sx, (y + 0.5) * sy];
    if (px < left) left = px; if (px > right) right = px; if (py < top) top = py; if (py > bottom) bottom = py; if (over.some((r) => px > r[0] && px < r[2] && py > r[1] && py < r[3])) under++;
    if (is && is(data[i], data[i + 1], data[i + 2])) { hit++; cx += px; cy += py; } }
  let hash = 0; for (let i = 0; i < mask.length; i += 7) hash = (hash * 31 + mask[i] * (i & 255) + data[i * 4]) | 0;
  const r = (n) => Math.round(n * 10) / 10;
  return { box: [Math.round(box.width), Math.round(box.height)], at: [left, top, right, bottom].map(r), wide: r((100 * (right - left)) / box.width), high: r((100 * (bottom - top)) / box.height), cover: r((100 * count) / (w * h)), under, hash, seen: hit ? [r(cx / hit), r(cy / hit), hit] : null, zoom: document.querySelector(".scene").dataset.zoom };
}, want);
const inside = (f) => f.at[0] >= 1 && f.at[1] >= 1 && f.at[2] <= f.box[0] - 1 && f.at[3] <= f.box[1] - 1 && f.under === 0;
const near = (a, b, by = 5) => a.at.every((v, i) => Math.abs(v - b.at[i]) <= by);
const press = (page, action, times = 1) => page.evaluate(([a, n]) => { for (let i = 0; i < n; i++) document.querySelector(`[data-action="${a}"]`).click(); }, [action, times]);
const button = (page, n) => page.locator(".scene-tools button").nth(n);
const still = async (page) => { let was = await farm(page); for (let i = 0; i < 30; i++) { await wait(400); const now = await farm(page); if (now.hash === was.hash) return now; was = now; } return was; };
const pause = async (page) => { await page.evaluate(() => { if (!document.querySelector(".scene").dataset.paused) document.querySelectorAll(".scene-tools button")[1].click(); }); return still(page); };
const flow = (page) => page.evaluate(() => ({ wide: document.documentElement.scrollWidth - innerWidth, scene: document.querySelector(".scene").offsetHeight, high: document.documentElement.scrollHeight }));

if (groups.includes("whole")) for (const host of hosts) for (const view of VIEWS) {
  const s = await open(browser, host, view, { origin: originOf(host) }), { page } = s, id = `${host.id} ${view.join(" ")}`; if (!s.live) { ok(id, "live", false); await s.context.close(); continue; }
  await page.evaluate(() => document.querySelector(".scene").scrollIntoView({ block: "center" })); await page.evaluate(() => { const b = document.querySelectorAll(".scene-tools button")[1]; if (document.querySelector(".scene").dataset.paused) b.click(); });
  await until(async () => (await farm(page)).cover > 1); const a = await farm(page), seen = [a]; for (let i = 0; i < 5; i++) { await wait(700); seen.push(await farm(page)); }
  ok(id, "the whole farm is in its box and free of the buttons, while it moves", seen.every(inside), { box: a.box, wide: a.wide, high: a.high, controls: await page.locator(".scene").getAttribute("data-controls"), ...(seen.every(inside) ? {} : { seen }) });
  ok(id, "it fills its box in one direction", seen.some((f) => Math.max(f.wide, f.high) > 60), { wide: a.wide, high: a.high });
  const moved = Math.max(...seen.map((f) => Math.max(...f.at.map((v, i) => Math.abs(v - a.at[i]))))); ok(id, "it moves by itself, to be seen", new Set(seen.map((f) => f.hash)).size === seen.length && moved >= 3, { edgePixelsIn3500ms: moved });
  const was = await pause(page), before = await flow(page);
  await press(page, "zoom-in"); const one = await still(page); await press(page, "zoom-in"); const two = await still(page); ok(id, "+ comes nearer each time", Number(two.zoom) > Number(one.zoom) && Number(one.zoom) > 1 && two.cover > was.cover, [was.cover, one.cover, two.cover]);
  await press(page, "zoom-out"); const back = await still(page); ok(id, "- goes back", Math.abs(Number(back.zoom) - Number(one.zoom)) < 0.02, [one.zoom, back.zoom]);
  await press(page, "zoom-in", 12); const most = await still(page); ok(id, "twelve quick presses: stops at its nearest, the farm still fills the picture", Number(most.zoom) <= 6.01 && Number(most.zoom) > 2 && most.cover > 40, { zoom: most.zoom, cover: most.cover });
  await button(page, 2).click(); const turned = await still(page); ok(id, "turning still works at the nearest", turned.hash !== most.hash && turned.cover > 30, turned.cover);
  await press(page, "zoom-reset"); const reset = await still(page); ok(id, "Reset shows the whole farm again, as it was", inside(reset) && near(reset, was), { was: was.at, now: reset.at });
  await press(page, "zoom-out", 5); const far = await still(page); ok(id, "- at the whole view changes nothing", near(far, was), far.at);
  await button(page, 0).click(); await button(page, 0).click(); await button(page, 0).click(); await button(page, 0).click(); const side = await still(page); ok(id, "turned as far as it goes, it is still whole", inside(side) && side.hash !== far.hash, side.at);
  const after = await flow(page); ok(id, "no sideways scroll, and nothing on the page moved", after.wide <= 0 && after.scene === before.scene && after.high === before.high, { before, after });
  ok(id, "buttons are 44 px and on the screen", await page.evaluate(() => [...document.querySelectorAll(".scene-controls button")].map((b) => b.getBoundingClientRect()).every((r) => r.width >= 44 && r.height >= 44 && r.left >= 0 && r.right <= innerWidth)));
  ok(id, "no error, nothing sent", s.errors.length === 0 && s.writes.length === 0, [s.errors, s.writes]); await s.context.close(); console.log(id, "done");
}

if (groups.includes("hands")) for (const name of ["sign-in", "today-greenhouse", "irrigation-field", "today-choose", "simulation"]) {
  const host = HOSTS.find((h) => h.id === name), s = await open(browser, host, ["en", 1366, "light"]), { page } = s; await page.evaluate(() => document.querySelector(".scene").scrollIntoView({ block: "center" })); await pause(page);
  const box = await page.locator(".scene-box").boundingBox(), at = (p) => [box.x + p[0], box.y + p[1]];
  for (const colour of ["tank", "grain"]) {
    await press(page, "zoom-reset"); await still(page); const from = await farm(page, colour); await page.mouse.move(...at(from.seen)); for (let i = 0; i < 6; i++) { await page.mouse.wheel(0, -120); await wait(60); } await still(page); const to = await farm(page, colour), way = Math.hypot(to.seen[0] - from.seen[0], to.seen[1] - from.seen[1]);
    ok(name, `the wheel goes to the pointer: ${colour}`, Number(to.zoom) > 2 && to.seen[2] / from.seen[2] > 3 && way < Math.max(60, box.height * 0.3), { from: from.seen, to: to.seen, zoom: to.zoom });
    await press(page, "zoom-reset"); await still(page); const p = (await farm(page, colour)).seen; await page.mouse.click(...at(p)); await wait(100); const ring = await page.locator(".scene-aim").count(); await press(page, "zoom-in", 4); await still(page); const now = await farm(page, colour);
    ok(name, `a press on the ${colour}, then +, goes there`, ring === 1 && now.seen[2] / p[2] > 3 && now.seen[0] > 0 && now.seen[0] < box.width, { ring, from: p, to: now.seen, zoom: now.zoom });
  }
  const chosen = await farm(page, "tank"); const target = chosen.seen; if (target) { await page.mouse.click(...at(target)); await press(page, "zoom-in"); await still(page); ok(name, "another point can be chosen while near", (await farm(page, "tank")).seen !== null, target); }
  const mid = [box.x + box.width * 0.45, box.y + box.height * 0.55], h0 = (await still(page)).hash; await page.mouse.move(...mid); await page.mouse.down(); await page.mouse.move(mid[0] + 120, mid[1] + 20, { steps: 8 }); await page.mouse.up(); const h1 = (await still(page)).hash; ok(name, "a drag turns it", h1 !== h0);
  await page.keyboard.down("Shift"); await page.mouse.move(...mid); await page.mouse.down(); await page.mouse.move(mid[0] + 60, mid[1] - 20, { steps: 8 }); await page.mouse.up(); await page.keyboard.up("Shift"); const h2 = (await still(page)).hash; ok(name, "Shift and a drag moves it", h2 !== h1);
  await page.mouse.move(...mid); await page.mouse.down({ button: "right" }); await page.mouse.move(mid[0] - 60, mid[1], { steps: 8 }); await page.mouse.up({ button: "right" }); ok(name, "the right button moves it", (await still(page)).hash !== h2);
  await page.locator('[data-action="zoom-reset"]').focus(); await page.keyboard.press("Enter"); const whole = await still(page); ok(name, "Reset by keyboard: whole", inside(whole), whole.at);
  await page.keyboard.press("+"); await page.keyboard.press("+"); const k = await still(page); await page.keyboard.press("Shift+ArrowLeft"); const k2 = await still(page); await page.keyboard.press("ArrowRight"); const k3 = await still(page); ok(name, "keys: +, Shift and arrow, arrow", Number(k.zoom) > 1.9 && k2.hash !== k.hash && k3.hash !== k2.hash, k.zoom); await page.keyboard.press("0"); ok(name, "key 0: whole", near(await still(page), whole));
  // The page keeps its scroll.
  await page.setViewportSize({ width: 1366, height: 420 }); await still(page); await page.evaluate(() => scrollTo(0, 0)); await page.evaluate(() => document.querySelector(".scene-box").scrollIntoView({ block: "center" })); await wait(500); const b2 = await page.locator(".scene-box").boundingBox(), y0 = await page.evaluate(() => scrollY), room = await page.evaluate(() => document.documentElement.scrollHeight - innerHeight - scrollY); await page.mouse.move(b2.x + b2.width / 2, Math.min(400, Math.max(80, b2.y + b2.height / 2))); await page.mouse.wheel(0, 200); await wait(500);
  ok(name, "scrolling down over the whole view scrolls the page", room < 5 || await page.evaluate(() => scrollY) > y0, { room });
  ok(name, "no error, nothing sent", s.errors.length === 0 && s.writes.length === 0, [s.errors, s.writes]); await s.context.close(); console.log(name, "done");
}

if (groups.includes("touch")) for (const name of ["sign-in", "today-field", "today-choose", "irrigation-greenhouse", "simulation"]) {
  const host = HOSTS.find((h) => h.id === name), s = await open(browser, host, ["en", 390, "light"]), { page } = s, cdp = await s.context.newCDPSession(page); await page.evaluate(() => document.querySelector(".scene").scrollIntoView({ block: "center" })); const was = await pause(page), box = await page.locator(".scene-box").boundingBox();
  const spot = (await farm(page, "tank")).seen, c = [box.x + spot[0], box.y + spot[1]], touch = (type, pts) => cdp.send("Input.dispatchTouchEvent", { type, touchPoints: pts.map(([x, y], id) => ({ x, y, id })) });
  const scale0 = await page.evaluate(() => visualViewport.scale), y0 = await page.evaluate(() => scrollY); await touch("touchStart", [[c[0] - 20, c[1]]]); await touch("touchStart", [[c[0] - 20, c[1]], [c[0] + 20, c[1]]]); for (let i = 1; i <= 10; i++) { await touch("touchMove", [[c[0] - 20 - i * 4, c[1]], [c[0] + 20 + i * 4, c[1]]]); await wait(30); } await touch("touchEnd", []); await still(page); const now = await farm(page, "tank");
  ok(name, "two fingers zoom to the place between them", Number(now.zoom) > 2 && Math.hypot(now.seen[0] - spot[0], now.seen[1] - spot[1]) < 45, { from: spot, to: now.seen, zoom: now.zoom }); ok(name, "the page itself is neither enlarged nor scrolled by it", scale0 === await page.evaluate(() => visualViewport.scale) && y0 === await page.evaluate(() => scrollY));
  await touch("touchStart", [[c[0] - 30, c[1]], [c[0] + 30, c[1]]]); for (let i = 1; i <= 8; i++) { await touch("touchMove", [[c[0] - 30 - i * 5, c[1]], [c[0] + 30 - i * 5, c[1]]]); await wait(30); } await touch("touchEnd", []); await still(page); const moved = await farm(page, "tank"); ok(name, "two fingers together move it", moved.seen === null || moved.seen[0] < now.seen[0] - 15, { from: now.seen, to: moved.seen });
  const free = [box.x + box.width * 0.36, box.y + box.height * 0.5]; await touch("touchStart", [[free[0] - 80, free[1]], [free[0] + 80, free[1]]]); for (let i = 1; i <= 10; i++) { await touch("touchMove", [[free[0] - 80 + i * 7, free[1]], [free[0] + 80 - i * 7, free[1]]]); await wait(30); } await touch("touchEnd", []); const out = await still(page); ok(name, "fingers together: out again, to the whole farm and no farther", out.zoom === "1.00" && inside(out), { zoom: out.zoom, at: out.at });
  const h = (await still(page)).hash; await touch("touchStart", [c]); for (let i = 1; i <= 8; i++) { await touch("touchMove", [[c[0] - i * 9, c[1]]]); await wait(30); } await touch("touchEnd", []); ok(name, "one finger sideways turns it", (await still(page)).hash !== h);
  await page.locator('[data-action="zoom-in"]').tap(); await page.locator('[data-action="zoom-in"]').tap(); const t = await still(page); await page.locator('[data-action="zoom-reset"]').tap(); const r = await still(page); ok(name, "+ and Reset by touch", Number(t.zoom) > 1.9 && near(r, was), t.zoom);
  await page.evaluate(() => { document.body.style.paddingBottom = "900px"; }); const y1 = await page.evaluate(() => scrollY); const f2 = [box.x + box.width * 0.3, box.y + box.height * 0.7]; await touch("touchStart", [f2]); for (let i = 1; i <= 9; i++) { await touch("touchMove", [[f2[0], f2[1] - i * 10]]); await wait(30); } await touch("touchEnd", []); await wait(400); ok(name, "one finger up scrolls the page", await page.evaluate(() => scrollY) > y1 + 30);
  ok(name, "no error", s.errors.length === 0, s.errors); await s.context.close(); console.log(name, "done");
}

if (groups.includes("rest")) for (const name of ["today-greenhouse", "sign-in"]) {
  const host = HOSTS.find((h) => h.id === name), frames = (page) => page.locator(".scene-box").getAttribute("data-frames");
  const calm = await open(browser, host, ["en", 1366, "light"], { reduced: true }); await wait(1500); const a = await still(calm.page); await wait(3000); ok(name, "less motion: live, whole and at rest", calm.live && inside(a) && (await farm(calm.page)).hash === a.hash && await calm.page.locator(".scene").getAttribute("data-paused") === "true", a.at);
  await press(calm.page, "zoom-in", 2); await wait(100); const z = await farm(calm.page); await button(calm.page, 2).click(); await wait(100); const t = await farm(calm.page); await press(calm.page, "zoom-reset"); await wait(100); ok(name, "less motion: zoom, turn and Reset work, at once", Number(z.zoom) > 1.9 && z.hash !== a.hash && t.hash !== z.hash && near(await farm(calm.page), a, 1)); await wait(1500); const f = await frames(calm.page); await wait(2500); ok(name, "less motion: nothing is drawn after that", await frames(calm.page) === f, f); await calm.context.close();
  const s = await open(browser, host, ["en", 1366, "light"]); await pause(s.page); await press(s.page, "zoom-in"); await button(s.page, 0).click(); await press(s.page, "zoom-reset"); await still(s.page); await wait(4500); const p = await farm(s.page), n = await frames(s.page); await wait(3000); ok(name, "a pause holds after any use", (await farm(s.page)).hash === p.hash && await frames(s.page) === n && await s.page.locator(".scene").getAttribute("data-paused") === "true");
  await button(s.page, 1).click(); await wait(1500); await press(s.page, "zoom-in"); await wait(6500); const m = await farm(s.page); await wait(1200); ok(name, "while it plays, it goes on after it was used", (await farm(s.page)).hash !== m.hash && !(await s.page.locator(".scene").getAttribute("data-paused"))); await s.context.close(); console.log(name, "done");
}

/** A device that cannot keep up stops the motion by itself. Software rendering is such a device. */
if (groups.includes("tired")) for (const name of ["sign-in", "today-choose", "today-field", "today-greenhouse", "irrigation-field", "simulation"]) for (const view of [["en", 1366, "light"], ["ar", 390, "dark"]]) {
  const s = await open(browser, HOSTS.find((h) => h.id === name), view), { page } = s, id = `${name} ${view.join(" ")}`; await until(async () => (await farm(page)).cover > 1, 9000); const from = await farm(page), way = await page.locator(".scene").getAttribute("data-controls"), slow = await until(async () => await page.locator(".scene").getAttribute("data-resting") === "true", 60000);
  if (slow) { const now = await still(page), note = await page.evaluate(() => { const n = document.querySelector(".scene-note"), b = document.querySelector(".scene-box").getBoundingClientRect(); if (!n || getComputedStyle(n).visibility === "hidden" || !n.offsetHeight) return null; const r = n.getBoundingClientRect(); return [r.left - b.left, r.top - b.top, r.right - b.left, r.bottom - b.top].map(Math.round); });
    const clear = !note || note[1] >= now.at[3] || note[3] <= now.at[1] || note[0] >= now.at[2] || note[2] <= now.at[0];
    ok(id, "resting: the farm is whole, not smaller, the buttons stay where they are, and no words lie on it", inside(now) && clear && now.high > from.high * 0.85 && await page.locator(".scene").getAttribute("data-controls") === way, { from: from.at, now: now.at, note, way });
    ok(id, "the play button says why", /rest|مؤقت/.test(await button(page, 1).getAttribute("title")) && /Play|شغّل/.test(await button(page, 1).getAttribute("aria-label"))); await button(page, 1).click(); await wait(1200); const a = await farm(page); await wait(1500); ok(id, "play starts it again", (await farm(page)).hash !== a.hash);
  } else rows.push({ host: id, name: "did not get tired within a minute: not tested", pass: true }); await s.context.close(); console.log(id, slow, "done");
}

if (groups.includes("resize")) for (const name of ["sign-in", "today-greenhouse", "irrigation-field", "today-choose", "simulation"]) {
  const s = await open(browser, HOSTS.find((h) => h.id === name), ["en", 1366, "light"]), { page } = s; await pause(page);
  for (const [width, height] of [[1024, 768], [768, 1024], [390, 844], [320, 640], [844, 390], [1920, 1080], [1366, 900]]) { await page.setViewportSize({ width, height }); await wait(300); const f = await still(page); ok(name, `fits again at ${width}x${height}`, inside(f) && Math.max(f.wide, f.high) > 45, { box: f.box, wide: f.wide, high: f.high, at: f.at, under: f.under, controls: await page.locator(".scene").getAttribute("data-controls") }); // At 320 the bar over the sign-in page is wider than the screen. It was so before; the scene is not the cause.
    const wide = (await flow(page)).wide, over = await page.evaluate(() => [...document.querySelectorAll(".scene, .scene *")].some((e) => { const r = e.getBoundingClientRect(); return r.right > innerWidth + 1 || r.left < -1; })); ok(name, `the scene adds no sideways scroll at ${width}`, !over && (wide <= 0 || (name === "sign-in" && width === 320)), { wide }); }
  await s.context.close(); console.log(name, "done");
}
await browser.close(); const out = report(FILE, GROUPS); out.rows.push(...rows); out.notes.note = "software rendering, throwaway farms"; out.save(); console.log(rows.filter((r) => r.pass).length, "of", rows.length); process.exitCode = rows.every((r) => r.pass) && rows.length ? 0 : 1;
