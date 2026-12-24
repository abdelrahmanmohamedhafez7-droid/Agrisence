/**
 * The camera of the 3D farm, against the real geometry of the real model. Only the drawing itself is
 * replaced, because a test has no graphics.
 */
import { PerspectiveCamera, Vector3 } from "three";
import { describe, expect, it, vi } from "vitest";

vi.mock("three", async (original) => {
  const three = await original<typeof import("three")>();
  class WebGLRenderer {
    shadowMap = {}; ratio = 1;
    setPixelRatio(value: number) { this.ratio = value; }
    getPixelRatio() { return this.ratio; }
    setSize() {} render() {} dispose() {} forceContextLoss() {}
  }
  return { ...three, WebGLRenderer };
});
HTMLCanvasElement.prototype.getContext = (() => null) as never;

import { FarmScene } from "../scene/FarmScene";
import type { SceneView } from "../scene/FarmScene";
import type { Rect, SceneCamera } from "../scene/SceneCamera";

const STATE = { dusk: false, moisture: null, vents: { a: "closed", b: "closed" }, water: false, selected: false } as const;
type Inside = { view: SceneCamera; camera: PerspectiveCamera; eachPoint(visit: (x: number, y: number, z: number) => void): void };

const models = new Map<SceneView, { model: FarmScene; inside: Inside; points: Vector3[] }>();
function farm(view: SceneView) {
  const model = new FarmScene(document.createElement("canvas"), { ...STATE, view });
  const inside = model as unknown as Inside;
  let points = models.get("hero")?.points;
  if (!points) {
    const seen = new Map<string, Vector3>();
    inside.eachPoint((x, y, z) => { seen.set(`${x.toFixed(2)},${y.toFixed(2)},${z.toFixed(2)}`, new Vector3(x, y, z)); });
    points = [...seen.values()];
    models.set("hero", { model, inside, points });
  }
  return { model, view: inside.view, camera: inside.camera, points };
}
/** Real sizes of the boxes in the application, on a desk and on a phone, with their buttons. */
const BOXES: [string, SceneView, number, number, Rect[]][] = [
  ["sign-in", "hero", 782, 666, [{ left: 490, top: 610, right: 770, bottom: 654 }]],
  ["sign-in form, phone", "hero", 358, 152, [{ left: 254, top: 20, right: 350, bottom: 152 }]],
  ["my farm today, greenhouse", "house", 611, 252, [{ left: 503, top: 12, right: 599, bottom: 144 }]],
  ["my farm today, field", "field", 611, 337, [{ left: 555, top: 40, right: 599, bottom: 325 }]],
  ["place choice, phone", "field", 358, 219, [{ left: 78, top: 175, right: 350, bottom: 219 }]],
  ["irrigation", "field", 1061, 304, [{ left: 777, top: 248, right: 1049, bottom: 292 }]],
  ["simulation", "bench", 567, 468, [{ left: 12, top: 12, right: 170, bottom: 56 }, { left: 283, top: 412, right: 555, bottom: 456 }]],
  ["very narrow", "house", 280, 400, [{ left: 4, top: 356, right: 276, bottom: 400 }]]
];


/** Where the outermost points of the model are, in pixels, and how deep. */
function seen(view: SceneCamera, points: Vector3[], width: number, height: number) {
  const box = { left: Infinity, top: Infinity, right: -Infinity, bottom: -Infinity, first: Infinity, last: 0, over: [] as { x: number; y: number }[] };
  for (const point of points) {
    const at = view.seenAt(point);
    const [x, y] = [((at.x + 1) / 2) * width, ((1 - at.y) / 2) * height];
    box.left = Math.min(box.left, x); box.right = Math.max(box.right, x);
    box.top = Math.min(box.top, y); box.bottom = Math.max(box.bottom, y);
    box.first = Math.min(box.first, at.depth); box.last = Math.max(box.last, at.depth);
    box.over.push({ x, y });
  }
  return box;
}
const run = (view: SceneCamera, seconds: number, moving = true, each?: () => void) => {
  for (let index = 0; index < seconds * 30; index += 1) { view.step(1 / 30, moving); each?.(); }
};
const BED = new Vector3(-3.5, 0.58, 1.1);
const CORNER = new Vector3(6.9, 0, 3.8);

describe("the whole farm in every box", () => {
  it.each(BOXES)("%s: every point is in the picture and free of the buttons, for the whole motion", (_, kind, width, height, covers) => {
    const { view, points, camera } = farm(kind);
    view.layout(width, height, covers);
    let largest = 0;
    let index = 0;
    run(view, 17, true, () => {
      if ((index += 1) % 12) return;
      const at = seen(view, points, width, height);
      expect(at.left).toBeGreaterThanOrEqual(0);
      expect(at.top).toBeGreaterThanOrEqual(0);
      expect(at.right).toBeLessThanOrEqual(width);
      expect(at.bottom).toBeLessThanOrEqual(height);
      expect(at.over.filter(({ x, y }) => covers.some((c) => x > c.left && x < c.right && y > c.top && y < c.bottom))).toEqual([]);
      expect(camera.near).toBeLessThan(at.first);
      expect(camera.far).toBeGreaterThan(at.last);
      largest = Math.max(largest, (at.right - at.left) / width, (at.bottom - at.top) / height);
    });
    // Not lost in its box either.
    expect(largest).toBeGreaterThan(0.55);
  });

  it("shows all of it at every angle somebody can turn it to", () => {
    const { view, points } = farm("house");
    view.layout(611, 252, []);
    for (const [azimuth, polar] of [[-2, 0], [4, 0], [0, -2], [-2, 4], [4, 0]] as const) {
      view.turn(azimuth, polar);
      run(view, 2);
      const at = seen(view, points, 611, 252);
      expect([at.left >= 0, at.top >= 0, at.right <= 611, at.bottom <= 252]).toEqual([true, true, true, true]);
    }
  });

  it("fits again when its box changes, and keeps its proportions", () => {
    const { view, camera, points } = farm("hero");
    for (const [width, height] of [[1200, 300], [300, 300], [320, 700]] as const) {
      view.layout(width, height, []);
      expect(camera.aspect).toBeCloseTo(width / height);
      const at = seen(view, points, width, height);
      expect([at.left >= 0, at.top >= 0, at.right <= width, at.bottom <= height]).toEqual([true, true, true, true]);
    }
  });
});

describe("motion", () => {
  it("moves the farm far enough to be seen in a small box within two seconds, without a touch", () => {
    const { view } = farm("house");
    view.layout(358, 177, []);
    const x = () => ((view.seenAt(CORNER).x + 1) / 2) * 358;
    const from = x();
    run(view, 2);
    expect(Math.abs(x() - from)).toBeGreaterThan(15);
  });

  it("has no jump from one frame to the next, and turns back", () => {
    const { view } = farm("house");
    view.layout(611, 252, []);
    const way: number[] = [];
    run(view, 32, true, () => way.push(((view.seenAt(CORNER).x + 1) / 2) * 611));
    expect(Math.max(...way.slice(1).map((x, index) => Math.abs(x - way[index]!)))).toBeLessThan(2);
    expect(Math.max(...way) - Math.min(...way)).toBeGreaterThan(40);
  });

  it("stands back while somebody uses the model, and goes on after", () => {
    const { view } = farm("house");
    view.layout(611, 252, []);
    run(view, 1);
    const x = () => view.seenAt(CORNER).x;
    view.grip(true);
    run(view, 6);
    const held = x();
    run(view, 2);
    expect(x()).toBeCloseTo(held, 4);
    view.grip(false);
    run(view, 1);
    expect(x()).toBeCloseTo(held, 4);
    run(view, 4);
    expect(Math.abs(x() - held)).toBeGreaterThan(0.03);
  });

  it("does nothing by itself at rest", () => {
    const { view } = farm("house");
    view.layout(611, 252, []);
    const was = view.seenAt(CORNER).x;
    run(view, 5, false);
    expect(view.seenAt(CORNER).x).toBeCloseTo(was, 6);
  });
});

describe("zoom", () => {
  it.each([["the bed in the greenhouse", BED], ["the far corner of the field", CORNER], ["the top of a palm", new Vector3(-5.6, 3.3, -3.9)]])(
    "a wheel keeps %s where it is in the picture, and comes nearer", (_, point) => {
      const { view } = farm("house");
      view.layout(1061, 246, []);
      const was = view.seenAt(point);
      for (let index = 0; index < 4; index += 1) { view.zoom(1.2, point); run(view, 0.2); }
      run(view, 2);
      const now = view.seenAt(point);
      expect(now.x).toBeCloseTo(was.x, 2);
      expect(now.y).toBeCloseTo(was.y, 2);
      expect(was.depth / now.depth).toBeGreaterThan(1.9);
    });

  it("goes to the chosen point with the buttons, keeps it over many presses, and to another one later", () => {
    const { view } = farm("house");
    view.layout(611, 252, []);
    for (const point of [CORNER, BED]) {
      view.aim(point);
      for (let index = 0; index < 5; index += 1) { view.zoom(1.4); run(view, 0.1); }
      run(view, 6);
      const at = view.seenAt(point);
      expect(Math.abs(at.x)).toBeLessThanOrEqual(0.51);
      expect(Math.abs(at.y)).toBeLessThanOrEqual(0.51);
      expect(view.zoomed().level).toBeGreaterThan(2.5);
      view.zoom(0.5); run(view, 1);
    }
  });

  it("does not move the picture when a point is chosen, at the whole view or nearer", () => {
    const { view } = farm("house");
    view.layout(611, 252, []);
    for (const before of [1, 2]) {
      view.zoom(before); run(view, 3, false);
      const was = view.seenAt(CORNER);
      view.aim(BED);
      view.step(1 / 1000, false);
      expect(view.seenAt(CORNER).x).toBeCloseTo(was.x, 2);
      expect(view.seenAt(CORNER).y).toBeCloseTo(was.y, 2);
    }
  });

  it("counts every one of several quick presses and changes smoothly", () => {
    const { view } = farm("house");
    view.layout(611, 252, []);
    view.zoom(1.4); view.zoom(1.4); view.zoom(1.4);
    expect(view.zoomed().level).toBeCloseTo(1.4 ** 3, 1);
    const depths: number[] = [];
    run(view, 3, true, () => depths.push(view.seenAt(BED).depth));
    expect(Math.max(...depths.slice(1).map((depth, index) => Math.abs(depth / depths[index]! - 1)))).toBeLessThan(0.3);
  });

  it("stops outside the model at the nearest, whatever is chosen and however it is turned", () => {
    const { view, camera, points } = farm("house");
    view.layout(1061, 246, []);
    let step = 0;
    for (const point of [BED, CORNER, new Vector3(4, 0.2, 0), new Vector3(-6.5, 1.7, 0), new Vector3(2, 0.2, -3)]) {
      view.reset(); run(view, 3);
      view.aim(point);
      for (let index = 0; index < 30; index += 1) view.zoom(1.4);
      expect(view.zoomed().atMax).toBe(true);
      expect(view.zoomed().level).toBeLessThanOrEqual(6.01);
      for (const turn of [0.9, -1.8, 0.9]) {
        view.turn(turn, turn);
        run(view, 1.5, true, () => {
          expect(view.clearance()).toBeGreaterThan(0.45);
          const at = view.seenAt(point);
          expect(Math.abs(at.x)).toBeLessThan(1);
          expect(Math.abs(at.y)).toBeLessThan(1);
          if ((step += 1) % 5) return;
          const cut = points.filter((p) => { const { x, y, depth } = view.seenAt(p); return Math.abs(x) < 1 && Math.abs(y) < 1 && ((depth > 0 && depth < camera.near) || depth > camera.far); });
          expect(cut).toEqual([]);
        });
      }
      expect(points.some((p) => { const at = view.seenAt(p); return at.depth > camera.near && Math.abs(at.x) < 1 && Math.abs(at.y) < 1; })).toBe(true);
    }
  });

  it("never goes farther out than the whole farm", () => {
    const { view } = farm("house");
    view.layout(611, 252, []);
    const was = view.seenAt(BED).depth;
    for (let index = 0; index < 20; index += 1) view.zoom(0.5);
    run(view, 3, false);
    expect(view.zoomed()).toEqual({ level: 1, atMin: true, atMax: false });
    expect(view.seenAt(BED).depth).toBeCloseTo(was, 2);
  });

  it("comes back to the exact whole view with Reset, after zoom, move and turn", () => {
    const { view, points } = farm("field");
    view.layout(358, 219, []);
    const was = [BED, CORNER].map((point) => view.seenAt(point));
    view.aim(CORNER); view.zoom(3); run(view, 1, false);
    view.pan(0.8, 0.4); view.turn(0.7, -0.2); view.carry(0.2, 0.1); run(view, 1, false);
    view.reset();
    run(view, 4, false);
    [BED, CORNER].forEach((point, index) => {
      expect(view.seenAt(point).x).toBeCloseTo(was[index]!.x, 2);
      expect(view.seenAt(point).y).toBeCloseTo(was[index]!.y, 2);
    });
    const at = seen(view, points, 358, 219);
    expect([at.left >= 0, at.top >= 0, at.right <= 358, at.bottom <= 219]).toEqual([true, true, true, true]);
  });

  it("is the whole farm again after two fingers closed all the way, however they moved", () => {
    const { view, points } = farm("field");
    view.layout(358, 219, []);
    view.zoom(3, CORNER); view.carry(-0.3, 0.2); run(view, 1);
    for (let index = 0; index < 12; index += 1) { view.zoom(0.8, CORNER); view.carry(0.05, 0.03); view.step(1 / 30, true); }
    run(view, 3, false);
    expect(view.zoomed()).toEqual({ level: 1, atMin: true, atMax: false });
    const at = seen(view, points, 358, 219);
    expect([at.left >= 0, at.top >= 0, at.right <= 358, at.bottom <= 219]).toEqual([true, true, true, true]);
  });

  it("moves sideways by hand and cannot lose the farm", () => {
    const { view, points } = farm("house");
    view.layout(611, 252, []);
    view.zoom(2.5); run(view, 2, false);
    const was = view.seenAt(BED).x;
    view.pan(0.3, 0); run(view, 1, false);
    expect(view.seenAt(BED).x - was).toBeCloseTo(0.3, 1);
    for (let index = 0; index < 60; index += 1) view.pan(1, 1);
    run(view, 2, false);
    expect(points.some((p) => { const at = view.seenAt(p); return Math.abs(at.x) < 1 && Math.abs(at.y) < 1; })).toBe(true);
  });
});
