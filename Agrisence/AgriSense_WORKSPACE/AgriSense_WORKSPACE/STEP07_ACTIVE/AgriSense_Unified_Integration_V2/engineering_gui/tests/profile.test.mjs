import test from "node:test";
import assert from "node:assert/strict";

import { ProfileController, PROFILES, DEFAULT_PROFILE, describeProfile } from "../src/api/profile.js";
import { LocaleController, translate, translationCoverage, LOCALES, localeDirection } from "../src/locale.js";
import { ThemeController, THEMES, applyTheme, preferredTheme } from "../src/theme.js";
import { SourceState, STATE } from "../src/state/sourceState.js";
import { SourceError } from "../src/api/errors.js";

test("MOCK is the default profile and the only one enabled without a measured backend", () => {
  // GC-M4-B05 replaced the single disabled placeholder with three real operating
  // profiles. The invariant that must survive: nothing but MOCK is selectable until
  // the proxy has actually reported a configured, authenticated backend.
  assert.equal(DEFAULT_PROFILE, "MOCK");
  const controller = new ProfileController();
  assert.equal(controller.profile, "MOCK");
  assert.equal(PROFILES.MOCK.enabledByDefault, true);
  for (const name of ["SIMULATION", "HARDWARE_MONITORING"]) {
    assert.equal(PROFILES[name].enabledByDefault, false);
    assert.throws(() => controller.select(name), (error) => error.code === "PROFILE_UNAVAILABLE");
  }
  assert.equal(controller.profile, "MOCK");
});

test("a profile switch invalidates outstanding requests", () => {
  const controller = new ProfileController("MOCK");
  const before = controller.generation;
  const tag = { profile: "MOCK", generation: before };
  assert.equal(controller.accepts(tag), true);
  controller.invalidate();
  assert.equal(controller.accepts(tag), false);
  assert.equal(controller.generation, before + 1);
});

test("unknown profiles are rejected", () => {
  const controller = new ProfileController();
  assert.throws(() => controller.select("PRODUCTION"), SourceError);
  assert.throws(() => new ProfileController("NOPE"), SourceError);
});

test("profile descriptions expose the safety properties", () => {
  const mock = describeProfile("MOCK");
  assert.equal(mock.network, false);
  assert.equal(mock.synthetic, true);
  assert.equal(mock.actions, false);
  const simulation = describeProfile("SIMULATION");
  assert.equal(simulation.network, true);
  assert.equal(simulation.actions, true);
  assert.equal(simulation.device, false, "simulation never implies a device");
  const monitoring = describeProfile("HARDWARE_MONITORING");
  assert.equal(monitoring.readOnly, true);
  assert.equal(monitoring.actions, false);
  assert.equal(monitoring.device, true);
  assert.equal(describeProfile("READ_ONLY_BACKEND"), null, "the placeholder profile is gone");
});

test("state transitions are explicit and stale values keep provenance", () => {
  const state = new SourceState("MOCK");
  assert.equal(state.state, STATE.LOADING);
  state.apply({ generation: 0, profile: "MOCK", data: { ok: true }, provenance: "synthetic", state: STATE.READY });
  assert.equal(state.markStale(), STATE.STALE);
  assert.equal(state.actionsEnabled, false);
  state.clearForProfile("MOCK");
  assert.equal(state.data, null);
  assert.equal(state.state, STATE.LOADING);
});

test("locale switching changes direction and translates chrome", () => {
  const locale = new LocaleController("en");
  assert.equal(locale.direction, "ltr");
  assert.equal(locale.peek("nav.label"), "Pages");
  locale.set("ar", { persist: false });
  assert.equal(locale.direction, "rtl");
  assert.equal(locale.peek("nav.label"), "الصفحات");
  assert.equal(localeDirection("ar"), "rtl");
  assert.equal(translate("nav.label", "fr"), "Pages");
  assert.ok(LOCALES.ar.label.length > 0);
});

test("translation coverage is reported rather than implied", () => {
  const coverage = translationCoverage();
  assert.equal(coverage.total > 0, true);
  assert.equal(coverage.translated, coverage.total);
  assert.equal(coverage.ratio, 1);
});

test("theme application persists and reports state", () => {
  const store = new Map();
  const storage = { getItem: (key) => (store.has(key) ? store.get(key) : null), setItem: (key, value) => store.set(key, value) };
  const fakeDocument = { documentElement: { dataset: {} } };
  const previous = globalThis.document;
  globalThis.document = fakeDocument;
  try {
    applyTheme(THEMES.dark, { storage });
    assert.equal(fakeDocument.documentElement.dataset.theme, "dark");
    assert.equal(storage.getItem("agrisense.theme"), "dark");
    const controller = new ThemeController(THEMES.light, storage);
    assert.equal(controller.toggle(), THEMES.dark);
    assert.equal(controller.toggle(), THEMES.light);
  } finally {
    if (previous === undefined) delete globalThis.document;
    else globalThis.document = previous;
  }
  assert.ok(preferredTheme() === THEMES.light || preferredTheme() === THEMES.dark);
});

test("inherited object names are never accepted as profiles", () => {
  for (const name of ["constructor", "toString", "hasOwnProperty", "__proto__", "valueOf"]) {
    assert.throws(() => new ProfileController(name), SourceError, `constructor accepted ${name}`);
    const controller = new ProfileController();
    assert.throws(() => controller.select(name), SourceError, `select accepted ${name}`);
    assert.equal(describeProfile(name), null);
    assert.equal(controller.profile, "MOCK", `${name} changed the active profile`);
    assert.equal(controller.generation, 0);
  }
  assert.throws(() => new ProfileController(null), SourceError);
  // undefined keeps the documented default.
  assert.equal(new ProfileController(undefined).profile, "MOCK");
});

test("a backend profile cannot be selected without a measured backend, and monitoring needs hardware", () => {
  const controller = new ProfileController();
  // Nothing measured yet: both backend profiles are unavailable, with distinct reasons.
  assert.match(controller.unavailableReason("SIMULATION"), /not reported a backend/);
  assert.throws(() => controller.select("SIMULATION"), (error) => error.code === "PROFILE_UNAVAILABLE");

  controller.setAvailability({ backends: { configured: true, authenticated: true, enrolledHardware: false } });
  assert.equal(controller.unavailableReason("SIMULATION"), null);
  assert.equal(controller.select("SIMULATION"), "SIMULATION");
  // Monitoring is still refused: no genuine enrolled hardware exists.
  assert.match(controller.unavailableReason("HARDWARE_MONITORING"), /enrolled hardware/);
  assert.throws(() => controller.select("HARDWARE_MONITORING"), (error) => error.code === "PROFILE_UNAVAILABLE");
  assert.equal(controller.profile, "SIMULATION");
});

test("a rejected selection issues no request and leaves state untouched", () => {
  const controller = new ProfileController();
  const seen = [];
  controller.subscribe((event) => seen.push(event));
  assert.throws(() => controller.select("constructor"));
  assert.throws(() => controller.select("SIMULATION"));
  assert.deepEqual(seen, []);
  assert.equal(controller.profile, "MOCK");
  assert.equal(controller.generation, 0);
  assert.equal(controller.is("MOCK"), true);
  assert.equal(controller.is("constructor"), false);
});
