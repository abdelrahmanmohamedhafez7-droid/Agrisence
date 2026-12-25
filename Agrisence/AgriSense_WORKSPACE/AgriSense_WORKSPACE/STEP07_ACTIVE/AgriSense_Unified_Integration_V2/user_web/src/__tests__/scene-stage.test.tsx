/**
 * The one host of the 3D farm: its buttons, hands, keys, motion, and that every page uses it.
 * The model itself is replaced here; `scene-camera.test.ts` tests the real one.
 */
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { I18nProvider } from "../i18n/I18nProvider";
import { PreferencesProvider } from "../state/Preferences";
import { bindGestures } from "../scene/sceneGestures";

const made: Record<string, ReturnType<typeof vi.fn> & unknown>[] = [];
vi.mock("../scene/FarmScene", () => ({
  FarmScene: class {
    calm = false; insisted = false; whole = true; onSlow: (() => void) | null = null; onZoom: ((zoom: unknown) => void) | null = null;
    turn = vi.fn(); zoom = vi.fn(); reset = vi.fn(); pan = vi.fn(); carry = vi.fn(); grip = vi.fn(); aim = vi.fn(() => true);
    under = vi.fn(() => null); pick = vi.fn(() => "bed"); start = vi.fn(); stop = vi.fn(); update = vi.fn(); resize = vi.fn();
    sizeIn = vi.fn(() => 1); lighten = vi.fn(); dispose = vi.fn(); stats = () => ({ frames: 0, averageMs: 0, worstMs: 0, pixelRatio: 1 });
    constructor() { made.push(this as never); }
  }
}));

let less = false;
beforeEach(() => {
  made.length = 0;
  less = false;
  localStorage.clear();
  vi.stubGlobal("WebGL2RenderingContext", class {});
  HTMLCanvasElement.prototype.getContext = (() => ({ getExtension: () => null })) as never;
  vi.stubGlobal("matchMedia", (query: string) => ({ matches: less && /reduced-motion/.test(query), media: query, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} }));
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} unobserve() {} });
  vi.stubGlobal("IntersectionObserver", class { constructor(private run: (e: unknown[]) => void) {} observe() { this.run([{ isIntersecting: true }]); } disconnect() {} });
  vi.stubGlobal("requestIdleCallback", (run: () => void) => { run(); return 1; });
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(600);
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(300);
  vi.useFakeTimers({ shouldAdvanceTime: true });
});
afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

async function show(language: "en" | "ar" = "en", onPickBed?: () => void) {
  localStorage.setItem("agrisense.notebook.locale", language);
  const { SceneStage } = await import("../scene/SceneStage");
  const page = render(<PreferencesProvider><I18nProvider><SceneStage view="house" label="farm" onPickBed={onPickBed} /></I18nProvider></PreferencesProvider>);
  await act(async () => { await vi.advanceTimersByTimeAsync(900); });
  await vi.waitFor(() => expect(page.container.querySelector("[data-scene=live]")).not.toBeNull());
  return { ...page, model: made.at(-1)!, root: page.container.querySelector<HTMLElement>(".scene")!, canvas: page.container.querySelector("canvas")! };
}

describe("buttons", () => {
  it.each([["en", "Zoom in", "Zoom out", "Show the whole farm"], ["ar", "كبّر", "صغّر", "اعرض المزرعة كلها"]] as const)(
    "%s: zoom in, zoom out and the whole view have names and hints, beside the three that were there", async (language, near, far, whole) => {
      const { model, container } = await show(language);
      fireEvent.click(screen.getByRole("button", { name: near }));
      fireEvent.click(screen.getByRole("button", { name: far }));
      fireEvent.click(screen.getByRole("button", { name: whole }));
      const steps = model.zoom!.mock.calls.map(([factor]) => factor as number);
      expect(steps[0]).toBeGreaterThan(1);
      expect(steps[0]! * steps[1]!).toBeCloseTo(1);
      expect(model.reset).toHaveBeenCalledTimes(1);
      expect(container.querySelectorAll(".scene-tools button")).toHaveLength(3);
      for (const button of container.querySelectorAll(".scene-controls button")) expect(button.getAttribute("title")).toBeTruthy();
    });

  it("says the zoom, and marks a button that has nothing left to do without taking the focus from it", async () => {
    const { model, root } = await show();
    const near = screen.getByRole("button", { name: "Zoom in" });
    near.focus();
    act(() => (model.onZoom as unknown as (zoom: object) => void)({ level: 6, atMin: false, atMax: true }));
    expect(near.getAttribute("aria-disabled")).toBe("true");
    expect(document.activeElement).toBe(near);
    expect(screen.getByRole("status").textContent).toBe("Zoom: 600%");
    expect(root.dataset.zoom).toBe("6.00");
  });

  it("answers the keyboard", async () => {
    const { model, container } = await show();
    const bar = container.querySelector(".scene-controls button")!;
    for (const key of ["+", "-", "0", "ArrowLeft"]) fireEvent.keyDown(bar, { key });
    fireEvent.keyDown(bar, { key: "ArrowRight", shiftKey: true });
    expect(model.zoom).toHaveBeenCalledTimes(2);
    expect(model.reset).toHaveBeenCalledTimes(1);
    expect(model.turn).toHaveBeenCalledTimes(1);
    expect(model.pan).toHaveBeenCalledTimes(1);
    expect(fireEvent.keyDown(bar, { key: "Tab" })).toBe(true);
  });
});

describe("motion", () => {
  it("runs by itself, and a pause stays through any use of the model", async () => {
    const { model, canvas, root } = await show();
    expect(model.start).toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Pause the motion" }));
    expect(root.dataset.paused).toBe("true");
    model.start!.mockClear();
    fireEvent.click(screen.getByRole("button", { name: "Zoom in" }));
    fireEvent.click(screen.getByRole("button", { name: "Turn the model left" }));
    fireEvent.pointerDown(canvas, { pointerId: 1, clientX: 10, clientY: 10 });
    fireEvent.pointerUp(canvas, { pointerId: 1, clientX: 10, clientY: 10 });
    fireEvent.click(screen.getByRole("button", { name: "Show the whole farm" }));
    expect(model.start).not.toHaveBeenCalled();
    expect(root.dataset.paused).toBe("true");
    fireEvent.click(screen.getByRole("button", { name: "Play the motion" }));
    expect(model.start).toHaveBeenCalledTimes(1);
  });

  it("a slow device rests it, the play button says why, and a press starts it for good", async () => {
    const { model, root } = await show();
    act(() => (model.onSlow as unknown as () => void)());
    expect(root.dataset.resting).toBe("true");
    const play = screen.getByRole("button", { name: "Play the motion" });
    expect(play.getAttribute("title")).toMatch(/resting/);
    model.start!.mockClear();
    fireEvent.click(play);
    expect(model.start).toHaveBeenCalledTimes(1);
    expect(model.insisted).toBe(true);
    expect(root.dataset.resting).toBeUndefined();
  });

  it("with less motion asked for, it is at rest and can still be used by hand", async () => {
    less = true;
    const { model, root } = await show();
    expect(root.dataset.paused).toBe("true");
    expect(model.start).not.toHaveBeenCalled();
    expect(model.calm).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: "Zoom in" }));
    expect(model.zoom).toHaveBeenCalledTimes(1);
  });
});

describe("hands on the picture", () => {
  const hand = () => ({ turn: vi.fn(), pan: vi.fn(), zoom: vi.fn(), carry: vi.fn(), grip: vi.fn(), under: vi.fn(() => "point" as never), whole: true });
  function bind() {
    const node = document.createElement("div");
    document.body.append(node);
    const model = hand();
    const tap = vi.fn();
    const off = bindGestures(node, () => model, tap);
    return { node, model, tap, off };
  }
  const point = (id: number, x: number, y: number, more: object = {}) => ({ pointerId: id, clientX: x, clientY: y, pointerType: "touch", ...more });

  it("a press chooses a point and still opens the soil bed", async () => {
    const pickBed = vi.fn();
    const { model, canvas } = await show("en", pickBed);
    fireEvent.pointerDown(canvas, { pointerId: 1, clientX: 30, clientY: 40 });
    fireEvent.pointerUp(canvas, { pointerId: 1, clientX: 31, clientY: 40 });
    expect(model.aim).toHaveBeenCalledWith(31, 40);
    expect(pickBed).toHaveBeenCalledTimes(1);
  });

  it("a drag turns, with Shift or the right button it moves, and neither is a press", () => {
    const { node, model, tap } = bind();
    for (const more of [{}, { shiftKey: true }, { button: 2 }]) {
      fireEvent.pointerDown(node, point(1, 0, 0, { pointerType: "mouse", ...more }));
      fireEvent.pointerMove(node, point(1, 40, 0, { pointerType: "mouse" }));
      fireEvent.pointerUp(node, point(1, 40, 0, { pointerType: "mouse" }));
    }
    expect(model.turn).toHaveBeenCalledTimes(1);
    expect(model.pan).toHaveBeenCalledTimes(2);
    expect(tap).not.toHaveBeenCalled();
    expect(model.grip.mock.calls.map(([on]) => on)).toEqual([true, false, true, false, true, false]);
  });

  it("two fingers zoom to the point between them and move with them; the finger left over does not jump", () => {
    const { node, model, tap } = bind();
    fireEvent.pointerDown(node, point(1, 100, 100));
    fireEvent.pointerDown(node, point(2, 200, 100));
    expect(model.under).toHaveBeenCalledWith(150, 100);
    fireEvent.pointerMove(node, point(2, 300, 100));
    expect(model.zoom).toHaveBeenLastCalledWith(2, "point");
    expect(model.carry).toHaveBeenLastCalledWith(50, 0);
    fireEvent.pointerUp(node, point(2, 300, 100));
    fireEvent.pointerMove(node, point(1, 101, 100));
    expect(Math.abs(model.turn.mock.lastCall![0])).toBeLessThan(0.01);
    fireEvent.pointerUp(node, point(1, 101, 100));
    expect(tap).not.toHaveBeenCalled();
    expect(model.grip).toHaveBeenLastCalledWith(false);
  });

  it("the page's own pinch is held back, and one finger is left to the page", () => {
    const { node } = bind();
    const touch = (count: number) => { const event = new Event("touchmove", { cancelable: true, bubbles: true }); Object.defineProperty(event, "touches", { value: Array(count) }); node.dispatchEvent(event); return event.defaultPrevented; };
    expect(touch(1)).toBe(false);
    expect(touch(2)).toBe(true);
  });

  it("a wheel zooms to the pointer, and leaves the page its scroll at the whole view", () => {
    const { node, model } = bind();
    // Nothing to zoom out of: the page scrolls.
    expect(fireEvent.wheel(node, { deltaY: 100, clientX: 5, clientY: 5 })).toBe(true);
    expect(model.zoom).not.toHaveBeenCalled();
    expect(fireEvent.wheel(node, { deltaY: -100, clientX: 5, clientY: 5 })).toBe(false);
    expect(model.zoom.mock.lastCall![0]).toBeGreaterThan(1);
    expect(model.zoom.mock.lastCall![1]).toBe("point");
    model.whole = false;
    expect(fireEvent.wheel(node, { deltaY: 100, clientX: 5, clientY: 5 })).toBe(false);
    expect(model.zoom.mock.lastCall![0]).toBeLessThan(1);
    expect(fireEvent.wheel(node, { deltaX: 90, deltaY: 1 })).toBe(true);
  });

  it("a scroll that began outside the picture is not caught by it", () => {
    const { node, model } = bind();
    fireEvent.scroll(window);
    expect(fireEvent.wheel(node, { deltaY: -100 })).toBe(true);
    expect(model.zoom).not.toHaveBeenCalled();
  });

  it("gives everything back", () => {
    const { node, model, off } = bind();
    off();
    fireEvent.wheel(node, { deltaY: -100 });
    fireEvent.pointerDown(node, point(1, 0, 0));
    expect(model.zoom).not.toHaveBeenCalled();
    expect(model.grip).not.toHaveBeenCalled();
  });
});

describe("one scene for the whole application", () => {
  const src = join(__dirname, "..");
  const files = readdirSync(src, { recursive: true, encoding: "utf8" }).map((name) => name.replaceAll("\\", "/")).filter((name) => /\.tsx?$/.test(name) && !name.startsWith("__tests__"));
  const having = (what: RegExp) => files.filter((name) => what.test(readFileSync(join(src, name), "utf8"))).sort();

  it("only one file draws with three.js, only one host starts it, and every page goes through that host", () => {
    expect(having(/new WebGLRenderer/)).toEqual(["scene/FarmScene.ts"]);
    expect(having(/import\("[./]*FarmScene"\)/)).toEqual(["scene/SceneStage.tsx"]);
    expect(having(/<canvas/)).toEqual(["scene/SceneStage.tsx"]);
    expect(having(/<SceneStage/)).toEqual(["components/PlotScene.tsx", "components/SoilSample.tsx", "pages/Journeys.tsx", "pages/Login.tsx", "pages/Overview.tsx", "pages/Setup.tsx"]);
  });
});
