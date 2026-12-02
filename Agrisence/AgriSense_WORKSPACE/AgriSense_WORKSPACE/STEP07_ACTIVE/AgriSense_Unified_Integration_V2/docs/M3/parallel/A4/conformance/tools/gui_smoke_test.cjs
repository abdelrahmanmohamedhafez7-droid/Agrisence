#!/usr/bin/env node
/* A4-04 GUI runtime smoke test — offline, no browser, no network.
 *
 * Boots gui-prototype/fixtures/bundle.js + gui-prototype/app.js against a
 * minimal DOM stub, then asserts:
 *   - the scenario select is populated from the bundle (13 scenarios)
 *   - all 12 views render non-trivial content when navigated
 *   - nav clicks move aria-current correctly
 *   - scenario change highlights fixtures and navigates to the first view
 *   - a fixture simulation-preview button logs a SIMULATION PREVIEW ONLY line
 *   - the event log receives the boot entry
 * Exit: 0 = all assertions pass, 1 = any failure.
 *
 * Run: node conformance/tools/gui_smoke_test.cjs <a4_dir>
 */
"use strict";
const fs = require("fs");
const vm = require("vm");
const path = require("path");

const a4 = path.resolve(process.argv[2] || ".");
const gui = path.join(a4, "gui-prototype");

let failures = 0;
let checks = 0;
function assert(ok, msg) {
  checks += 1;
  if (!ok) { failures += 1; console.log("FAIL: " + msg); }
}

// ---------------- minimal DOM stub ----------------
class StubEl {
  constructor(tag) {
    this.tagName = tag;
    this.children = [];
    this.attrs = {};
    this.listeners = {};
    this._text = "";
    this.className = "";
    this.hidden = false;
    this.value = "";
  }
  get firstChild() { return this.children[0] || null; }
  get lastChild() { return this.children[this.children.length - 1] || null; }
  set textContent(v) { this._text = String(v); this.children = []; }
  get textContent() {
    return this._text + this.children.map((c) => (c.textContent || "")).join("");
  }
  appendChild(c) { this.children.push(c); return c; }
  insertBefore(c, ref) {
    const i = ref ? this.children.indexOf(ref) : -1;
    if (i >= 0) this.children.splice(i, 0, c); else this.children.push(c);
    return c;
  }
  removeChild(c) {
    const i = this.children.indexOf(c);
    if (i >= 0) this.children.splice(i, 1);
    return c;
  }
  setAttribute(k, v) { this.attrs[k] = String(v); if (k === "class") this.className = String(v); }
  removeAttribute(k) { delete this.attrs[k]; }
  getAttribute(k) { return this.attrs[k] !== undefined ? this.attrs[k] : null; }
  addEventListener(ev, fn) { (this.listeners[ev] = this.listeners[ev] || []).push(fn); }
  dispatchEvent(ev) { (this.listeners[ev.type] || []).forEach((fn) => fn(ev)); return true; }
  querySelector(sel) { return queryIn(this, sel)[0] || null; }
  querySelectorAll(sel) { return queryIn(this, sel); }
  get classList() {
    const self = this;
    return {
      add(c) {
        const s = new Set(self.className.split(/\s+/).filter(Boolean));
        s.add(c); self.className = [...s].join(" ");
      },
      remove(c) { self.className = self.className.split(/\s+/).filter((x) => x && x !== c).join(" "); },
      contains(c) { return self.className.split(/\s+/).includes(c); },
    };
  }
}
function matches(el, sel) {
  if (!(el instanceof StubEl)) return false;
  const m = sel.match(/^\.([A-Za-z0-9_-]+)(?:\[data-([a-z-]+)="([^"]+)"\])?$/);
  if (!m) return false;
  if (!String(el.className || "").split(/\s+/).includes(m[1])) return false;
  if (m[2] && el.getAttribute("data-" + m[2]) !== m[3]) return false;
  return true;
}
function queryIn(root, sel) {
  const out = [];
  (function walk(el) {
    if (matches(el, sel)) out.push(el);
    for (const c of el.children) {
      if (c instanceof StubEl) walk(c);
    }
  })(root);
  return out;
}

const VIEW_IDS = [
  "onboarding", "quality-freshness", "history", "journeys", "soil-climate",
  "irrigation-advice", "irrigation-accounting", "windows-ab", "camera-disease",
  "alerts", "registry-lifecycle", "system-health",
];
const registry = {};
const roots = [];
VIEW_IDS.forEach((vid) => {
  const sec = new StubEl("section");
  sec.className = "view";
  const body = new StubEl("div");
  body.className = "view-body";
  sec.appendChild(body);
  registry["view-" + vid] = sec;
  roots.push(sec);
});
const navButtons = VIEW_IDS.map((vid) => {
  const b = new StubEl("button");
  b.className = "nav-btn";
  b.setAttribute("data-view", vid);
  b.setAttribute("aria-controls", "view-" + vid);
  roots.push(b);
  return b;
});
["main", "scenario-select", "scenario-info", "event-log"].forEach((id) => {
  registry[id] = new StubEl(id === "main" ? "main" : "div");
  registry[id].id = id;
});
const scenarioSelect = registry["scenario-select"];
const scenarioInfo = registry["scenario-info"];
const eventLog = registry["event-log"];

const doc = {
  createElement: (t) => new StubEl(t),
  createTextNode: (t) => ({ nodeType: 3, textContent: String(t) }),
  getElementById: (id) => registry[id] || null,
  querySelector: (sel) => {
    for (const r of roots) { const hit = queryIn(r, sel); if (hit.length) return hit[0]; }
    return null;
  },
  querySelectorAll: (sel) => {
    const out = [];
    for (const r of roots) out.push(...queryIn(r, sel));
    return out;
  },
  addEventListener: () => {},
};
const win = { location: { hash: "" }, addEventListener: (ev, fn) => { win["_" + ev] = fn; } };

global.window = win;
global.document = doc;

// ---------------- boot the prototype ----------------
vm.runInThisContext(fs.readFileSync(path.join(gui, "fixtures", "bundle.js"), "utf8"), { filename: "bundle.js" });
assert(!!win.A4_GUI_BUNDLE, "bundle did not define window.A4_GUI_BUNDLE");
const B = win.A4_GUI_BUNDLE;

vm.runInThisContext(fs.readFileSync(path.join(gui, "app.js"), "utf8"), { filename: "app.js" });

// ---------------- assertions ----------------
assert(B && B.view_order && B.view_order.length === 12, "bundle view_order must have 12 views");
assert(scenarioSelect.children.length === 13,
  `scenario select must hold 13 options, got ${scenarioSelect.children.length}`);
assert(eventLog.children.length >= 1, "event log must receive the boot entry");
assert(/FIXTURE-ONLY|fixture/i.test(eventLog.textContent), "boot log must state fixture-only nature");

// navigate through every view via its nav button
VIEW_IDS.forEach((vid, i) => {
  const btn = navButtons[i];
  assert((btn.listeners.click || []).length === 1, `nav button ${vid} must have a click listener`);
  btn.listeners.click[0]({ type: "click" });
  const body = registry["view-" + vid].querySelector(".view-body");
  assert(body.children.length >= 2, `view ${vid}: rendered body must have >=2 panels, got ${body.children.length}`);
  assert(body.textContent.length > 120, `view ${vid}: rendered text too short (${body.textContent.length} chars)`);
  assert(btn.attrs["aria-current"] === "true", `view ${vid}: nav button must carry aria-current=true`);
  assert(win.location.hash === "#/" + vid, `view ${vid}: hash must be #/${vid}, got ${win.location.hash}`);
});

// other views must not be aria-current after the last navigation
assert(navButtons[0].attrs["aria-current"] === undefined, "previous view must lose aria-current");

// fixture cards rendered in a fixture-heavy view
navButtons[VIEW_IDS.indexOf("irrigation-accounting")].listeners.click[0]({ type: "click" });
const cards = queryIn(registry["view-irrigation-accounting"], ".fixture-card");
assert(cards.length === B.views["irrigation-accounting"].fixture_ids.length,
  `irrigation-accounting must render ${B.views["irrigation-accounting"].fixture_ids.length} fixture cards, got ${cards.length}`);

// simulation preview button on a card logs a preview line
const logBefore = eventLog.children.length;
const simBtn = cards[0].children.find((c) => c instanceof StubEl && c.attrs && c.attrs["data-sim"] === "preview");
assert(!!simBtn, "fixture card must contain a data-sim=preview button");
if (simBtn) {
  simBtn.listeners.click[0]({ type: "click" });
  assert(eventLog.children.length === logBefore + 1, "sim preview must append exactly one log entry");
  assert(/SIMULATION PREVIEW ONLY/.test(eventLog.children[0].textContent),
    "newest log entry must be a SIMULATION PREVIEW ONLY line");
  assert(/NOT_AUTHORIZED/.test(eventLog.children[0].textContent),
    "preview log must state PHYSICAL_ACTUATION=NOT_AUTHORIZED");
}

// scenario change: select J3, expect highlight + navigation to first affected view
scenarioSelect.value = "J3";
(scenarioSelect.listeners.change || []).forEach((fn) => fn({ type: "change" }));
assert(scenarioInfo.children.length >= 1, "scenario info panel must be populated");
assert(/J3/.test(scenarioInfo.textContent), "scenario info must name J3");
const j3 = B.scenarios["J3"];
const journeysBtn = navButtons[VIEW_IDS.indexOf(j3.views[0])];
assert(journeysBtn.attrs["aria-current"] === "true",
  `scenario change must navigate to first affected view (${j3.views[0]})`);
const allCards = VIEW_IDS.flatMap((vid) => queryIn(registry["view-" + vid], ".fixture-card"));
const hl = allCards.filter((c) => c.classList.contains("in-scenario"));
const dim = allCards.filter((c) => c.classList.contains("dimmed"));
assert(hl.length + dim.length > 0, "scenario highlight/dim must apply to fixture cards");
assert(/no request|No request/.test(scenarioInfo.textContent), "scenario info must state nothing is sent");

// journey preset buttons on the journeys view
navButtons[VIEW_IDS.indexOf("journeys")].listeners.click[0]({ type: "click" });
const presetBtns = queryIn(registry["view-journeys"], ".sim-btn").filter(
  (b) => /^J[1-6] —/.test(b.textContent));
assert(presetBtns.length === 6, `journeys view must render 6 preset buttons, got ${presetBtns.length}`);
const logBefore2 = eventLog.children.length;
presetBtns[2].listeners.click[0]({ type: "click" }); // J3
// the preset click selects the scenario (one change-log entry) and logs its own preview line
assert(eventLog.children.length === logBefore2 + 2,
  `preset click must log scenario-change + preview entries (2), got ${eventLog.children.length - logBefore2}`);
assert(/preset J3/.test(eventLog.children[0].textContent), "newest log entry must be the J3 preset preview");
assert(/Scenario selected locally: J3/.test(eventLog.children[1].textContent), "second-newest must be the scenario-change line");

// no network was possible: assert the stub saw no remote constructs
const appSrc = fs.readFileSync(path.join(gui, "app.js"), "utf8");
assert(!/fetch\(|XMLHttpRequest|WebSocket|EventSource/.test(appSrc), "app.js must not construct network primitives");

console.log(`GUI smoke test: checks=${checks} failures=${failures}`);
process.exit(failures ? 1 : 0);
