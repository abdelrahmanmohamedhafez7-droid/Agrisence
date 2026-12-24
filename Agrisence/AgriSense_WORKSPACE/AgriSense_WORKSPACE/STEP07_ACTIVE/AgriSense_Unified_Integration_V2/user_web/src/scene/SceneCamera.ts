/**
 * The camera of the miniature farm: what is shown, from where, and how it moves.
 *
 * It holds no drawing code. It is given the outer points of the real model and the size of the
 * box it is shown in, and it answers with a camera.
 *
 * - **Whole view.** The distance is worked out, never chosen: for the angles the model passes
 *   through while it moves, every outer point lies inside the free part of the box. What covers
 *   the box (buttons, a label) is given as rectangles and is kept free.
 * - **Zoom.** The camera travels towards one point of the model, the focus. The picture is not
 *   scaled. It stops outside a hull drawn around the model, so it can never enter it.
 * - **Motion.** A slow turn from side to side. It stands back while somebody uses the model.
 */
import { MathUtils, Vector3 } from "three";
import type { PerspectiveCamera } from "three";

/** `focus` is where the buttons zoom to as long as the reader has chosen no point. */
export type SceneHome = { azimuth: number; polar: number; focus: readonly [number, number, number] };
/** A rectangle in the box, in pixels from its top left corner. */
export type Rect = { left: number; top: number; right: number; bottom: number };
export type Zoom = { level: number; atMin: boolean; atMax: boolean };

/** How far the model turns to each side by itself, in radians, and how long one full sway takes. */
export const SWAY = 0.32;
export const SWAY_SECONDS = 15;
/** The model stands still this long after the last touch, then moves off gently. */
export const REST_SECONDS = 2.5;
export const MAX_ZOOM = 6;
/** Nearest the camera comes to the hull around the model. The near plane is always closer. */
const CLEARANCE = 0.5;
const NEAREST_PLANE = 0.2;
const TURN = { azimuth: 0.85, up: 0.3, down: 0.14 };
const GAP = 8;

type Free = { left: number; right: number; bottom: number; top: number };
type Frame = { right: Vector3; up: Vector3; back: Vector3 };

/** Directions spread evenly over a sphere, for measuring the model from all sides. */
function around(count: number): Vector3[] {
  const golden = Math.PI * (3 - Math.sqrt(5));
  return Array.from({ length: count }, (_, index) => {
    const y = 1 - (2 * (index + 0.5)) / count;
    const ring = Math.sqrt(1 - y * y);
    return new Vector3(Math.cos(golden * index) * ring, y, Math.sin(golden * index) * ring);
  });
}

function frameAt(azimuth: number, polar: number): Frame {
  const [sa, ca, sp, cp] = [Math.sin(azimuth), Math.cos(azimuth), Math.sin(polar), Math.cos(polar)];
  return { right: new Vector3(ca, 0, -sa), up: new Vector3(-sa * cp, sp, -ca * cp), back: new Vector3(sa * sp, cp, ca * sp) };
}

const inFrame = (point: Vector3, frame: Frame) => new Vector3(point.dot(frame.right), point.dot(frame.up), point.dot(frame.back));
const outOf = (point: Vector3, frame: Frame) => new Vector3()
  .addScaledVector(frame.right, point.x).addScaledVector(frame.up, point.y).addScaledVector(frame.back, point.z);

export class SceneCamera {
  /** Called when the zoom the reader asked for changes. */
  onZoom: ((zoom: Zoom) => void) | null = null;

  private readonly outer: Vector3[] = [];
  private readonly planes: { normal: Vector3; reach: number }[] = [];
  private readonly low = new Vector3(-1, -1, -1);
  private readonly high = new Vector3(1, 1, 1);
  /** The upright axis the model turns about: the middle of the ground. */
  private readonly axis = new Vector3();

  private width = 1;
  private height = 1;
  private covers: Rect[] = [];
  private free: Free = { left: -1, right: 1, bottom: -1, top: 1 };

  private home: SceneHome;
  private readonly orbit = { azimuth: 0, polar: 0 };
  private azimuth: number;
  private polar: number;

  /** 1 is the whole view; smaller is nearer. */
  private near = 1;
  private nearGoal = 1;
  private nearLimit = 1 / MAX_ZOOM;
  /** 0: the whole view decides. 1: the focus is held at `pin`, a place in the picture (-1 to 1). */
  private held = 0;
  private panned = false;
  private readonly pin = { x: 0, y: 0 };
  private readonly pinGoal = { x: 0, y: 0 };
  private readonly focus = new Vector3();
  private readonly focusGoal = new Vector3();
  private chosen = false;

  private swing = 0;
  private pace = 0;
  private rest = 0;
  private busy = false;
  private told = "";
  private known: { key: string; at: Vector3 } | null = null;

  constructor(private readonly camera: PerspectiveCamera, home: SceneHome) {
    this.home = home;
    this.azimuth = home.azimuth;
    this.polar = home.polar;
    this.unchoose();
    this.focus.copy(this.focusGoal);
  }

  /* ------------------------------------------------------------- the model */

  /** Measure the model. `each` is called with every point of it. */
  measure(each: (visit: (x: number, y: number, z: number) => void) => void): void {
    const directions = around(200);
    const reach = new Float64Array(directions.length).fill(-Infinity);
    const found = directions.map(() => new Vector3());
    each((x, y, z) => {
      for (let index = 0; index < directions.length; index += 1) {
        const direction = directions[index]!;
        const far = direction.x * x + direction.y * y + direction.z * z;
        if (far > reach[index]!) { reach[index] = far; found[index]!.set(x, y, z); }
      }
    });
    this.outer.length = 0;
    this.planes.length = 0;
    const seen = new Set<string>();
    this.low.setScalar(Infinity);
    this.high.setScalar(-Infinity);
    found.forEach((point, index) => {
      this.planes.push({ normal: directions[index]!, reach: reach[index]! });
      const key = point.toArray().map((value) => value.toFixed(3)).join();
      if (seen.has(key)) return;
      seen.add(key);
      this.outer.push(point);
      this.low.min(point);
      this.high.max(point);
    });
    this.known = null;
    this.axis.set((this.low.x + this.high.x) / 2, 0, (this.low.z + this.high.z) / 2);
    this.arrange();
  }

  /** The box the model is shown in, and what lies over it. */
  layout(width: number, height: number, covers: Rect[] = this.covers): void {
    this.width = width;
    this.height = height;
    this.covers = covers;
    this.camera.aspect = width / height;
    this.arrange();
    this.place();
  }

  /** How large the model would be in a box like this, for comparing one arrangement with another. */
  sizeIn(width: number, height: number, covers: Rect[]): number {
    const [was, aspect, free] = [{ width: this.width, height: this.height, covers: this.covers }, this.camera.aspect, this.free];
    Object.assign(this, { width, height, covers });
    this.camera.aspect = width / height;
    this.arrange();
    const size = height / this.fit(this.home.azimuth, this.home.polar, this.free).z;
    Object.assign(this, was, { free });
    this.camera.aspect = aspect;
    return size;
  }

  look(home: SceneHome): void {
    if (home === this.home) return;
    this.home = home;
    this.orbit.azimuth = 0;
    this.orbit.polar = 0;
    this.nearGoal = 1;
    this.panned = false;
    this.unchoose();
    this.arrange();
    this.tell();
  }

  /* --------------------------------------------------------- what is asked */

  turn(azimuth: number, polar = 0): void {
    this.touched();
    this.orbit.azimuth = MathUtils.clamp(this.orbit.azimuth + azimuth, -TURN.azimuth, TURN.azimuth);
    this.orbit.polar = MathUtils.clamp(this.orbit.polar + polar, -TURN.up, TURN.down);
  }

  /** The reader pointed at a place on the model: later zooming goes there. The view stays as it is. */
  aim(point: Vector3): void {
    this.touched();
    this.anchor(point);
    this.chosen = true;
    this.pinGoal.x = MathUtils.clamp(this.pin.x, -0.5, 0.5);
    this.pinGoal.y = MathUtils.clamp(this.pin.y, -0.5, 0.5);
  }

  /**
   * Zoom by a factor, above 1 to come nearer. With a point, that point stays exactly where it is in
   * the picture, as a wheel or two fingers expect. Without one it goes to the chosen point, and to
   * the middle of the view's own subject when none was chosen.
   */
  zoom(factor: number, point: Vector3 | null = null): void {
    this.touched();
    const steady = point !== null;
    this.anchor(point ?? this.focusGoal);
    if (steady) {
      this.chosen = true;
      this.pinGoal.x = this.pin.x;
      this.pinGoal.y = this.pin.y;
    } else {
      const edge = this.chosen ? 0.5 : 0;
      this.pinGoal.x = MathUtils.clamp(this.pin.x, -edge, edge);
      this.pinGoal.y = MathUtils.clamp(this.pin.y, -edge, edge);
    }
    this.nearGoal = MathUtils.clamp(this.nearGoal / factor, this.nearLimit, 1);
    if (this.nearGoal > 0.995) { this.nearGoal = 1; this.panned = false; }
    this.tell();
  }

  /** Two fingers move as well as spread: the point under them goes where they go. */
  carry(x: number, y: number): void {
    this.touched();
    // Fingers that have closed to the whole view still tremble. That must not push the farm aside.
    if (this.nearGoal === 1) return;
    this.pin.x = this.pinGoal.x = MathUtils.clamp(this.pin.x + x, -0.95, 0.95);
    this.pin.y = this.pinGoal.y = MathUtils.clamp(this.pin.y + y, -0.95, 0.95);
  }

  /** Move the view sideways by a part of the picture (2 is its whole width or height). */
  pan(x: number, y: number): void {
    this.touched();
    if (!this.panned) { this.anchor(this.focusGoal); this.pinGoal.x = this.pin.x; this.pinGoal.y = this.pin.y; }
    this.panned = true;
    this.chosen = true;
    const { tanX, tanY } = this.lens();
    const depth = this.near * this.wholeDepth(this.focus);
    this.focusGoal.add(outOf(new Vector3(-x * tanX * depth, -y * tanY * depth, 0), frameAt(this.azimuth + this.sway(), this.polar)));
    // The middle of the view stays on the farm, so it cannot be lost.
    this.focusGoal.clamp(this.low, this.high);
    this.tell();
  }

  /** The whole model again, from its own side, with no chosen point. */
  reset(): void {
    this.touched();
    this.orbit.azimuth = 0;
    this.orbit.polar = 0;
    this.nearGoal = 1;
    this.panned = false;
    this.unchoose();
    this.tell();
  }

  /** While a finger or a button is down, the model does not move by itself. */
  grip(on: boolean): void { this.busy = on; this.touched(); }

  private touched(): void { this.rest = REST_SECONDS; }

  /* ----------------------------------------------------------- every frame */

  /**
   * One step. `moving`: the model may move by itself. `delta` 0 puts everything at its goal.
   * Returns true once nothing is left to do but that motion.
   */
  step(delta: number, moving: boolean): boolean {
    const ease = (rate: number) => (delta === 0 ? 1 : 1 - Math.exp(-delta * rate));
    if (moving && delta > 0) {
      this.rest = Math.max(0, this.rest - delta);
      const pace = this.busy || this.rest > 0 ? 0 : 1;
      this.pace = MathUtils.lerp(this.pace, pace, ease(pace ? 1.6 : 12));
      this.swing += delta * this.pace * ((Math.PI * 2) / SWAY_SECONDS);
    }
    const hold = this.nearGoal < 1 || this.panned;
    const calm = ease(8);
    this.azimuth = MathUtils.lerp(this.azimuth, this.home.azimuth + this.orbit.azimuth, calm);
    this.polar = MathUtils.lerp(this.polar, this.home.polar + this.orbit.polar, calm);
    this.near = Math.exp(MathUtils.lerp(Math.log(this.near), Math.log(this.nearGoal), calm));
    this.held = hold ? this.held : MathUtils.lerp(this.held, 0, calm);
    if (hold) {
      this.pin.x = MathUtils.lerp(this.pin.x, this.pinGoal.x, ease(6));
      this.pin.y = MathUtils.lerp(this.pin.y, this.pinGoal.y, ease(6));
    }
    this.focus.lerp(this.focusGoal, ease(14));
    this.place();
    // Asked for more than the hull allows: the wish follows, so the next step outwards is felt at once.
    this.nearGoal = Math.max(this.nearGoal, this.nearLimit);
    const settled = Math.abs(this.azimuth - this.home.azimuth - this.orbit.azimuth) < 1e-3
      && Math.abs(this.polar - this.home.polar - this.orbit.polar) < 1e-3
      && Math.abs(this.near / this.nearGoal - 1) < 2e-3 && (hold || this.held < 2e-3)
      && (!hold || Math.abs(this.pin.x - this.pinGoal.x) + Math.abs(this.pin.y - this.pinGoal.y) < 2e-3)
      && this.focus.distanceTo(this.focusGoal) < 2e-3;
    if (settled && !hold) {
      this.near = 1;
      this.held = 0;
    }
    return settled;
  }

  zoomed(): Zoom {
    return { level: 1 / this.nearGoal, atMin: this.nearGoal === 1 && !this.panned, atMax: this.nearGoal <= this.nearLimit * 1.01 };
  }

  /** Somebody is using the model, or just was. */
  get handled(): boolean { return this.busy || this.rest > 0; }

  /** Where a point of the model is in the picture, -1 to 1 each way. */
  seenAt(point: Vector3): { x: number; y: number; depth: number } {
    const view = point.clone().applyMatrix4(this.camera.matrixWorldInverse);
    const depth = -view.z;
    const { tanX, tanY } = this.lens();
    return { x: view.x / (depth * tanX), y: view.y / (depth * tanY), depth };
  }

  /** How far the camera is outside the hull around the model. Never negative. */
  clearance(): number {
    return Math.max(...this.planes.map((plane) => plane.normal.dot(this.camera.position) - plane.reach));
  }

  /* -------------------------------------------------------------- geometry */

  private sway(): number { return Math.sin(this.swing) * SWAY; }

  private lens() {
    const tanY = Math.tan(MathUtils.degToRad(this.camera.fov / 2));
    return { tanX: tanY * this.camera.aspect, tanY };
  }

  private unchoose(): void {
    this.chosen = false;
    this.focusGoal.set(...this.home.focus);
  }

  /**
   * Take a point as the new focus without moving the camera: it is held where it is seen now, at
   * the distance it has now. A zoom that is still under way goes on from there.
   */
  private anchor(point: Vector3): void {
    const at = this.seenAt(point);
    const near = at.depth / this.wholeDepth(point);
    this.nearGoal = MathUtils.clamp(this.nearGoal * (near / this.near), this.nearLimit, 1);
    if (this.nearGoal > 0.999) this.nearGoal = 1;
    this.near = near;
    this.held = 1;
    this.pin.x = at.x;
    this.pin.y = at.y;
    this.focus.copy(point);
    this.focusGoal.copy(point);
    // How near this point may be seen is not the same as for the one before.
    this.place();
  }

  /** How far a point is from the camera in the whole view. */
  private wholeDepth(point: Vector3): number {
    const frame = frameAt(this.azimuth + this.sway(), this.polar);
    return this.whole(this.azimuth, this.polar, this.free).z - point.clone().sub(this.axis).dot(frame.back);
  }

  /** The free part of the box: whole, or without a strip or a column where something covers it. */
  private arrange(): void {
    if (!this.outer.length) return;
    const margin = Math.max(6, Math.min(this.width, this.height) * 0.035);
    const full = { left: margin, top: margin, right: this.width - margin, bottom: this.height - margin };
    let choices = [full];
    for (const cover of this.covers) {
      choices = choices.flatMap((free) => {
        if (cover.left >= free.right || cover.right <= free.left || cover.top >= free.bottom || cover.bottom <= free.top) return [free];
        const above = (cover.top + cover.bottom) / 2 < this.height / 2;
        const before = (cover.left + cover.right) / 2 < this.width / 2;
        return [above ? { ...free, top: cover.bottom + GAP } : { ...free, bottom: cover.top - GAP },
                before ? { ...free, left: cover.right + GAP } : { ...free, right: cover.left - GAP }];
      });
    }
    let best = Infinity;
    this.free = { left: -1, right: 1, bottom: -1, top: 1 };
    for (const choice of choices) {
      if (choice.right - choice.left < 40 || choice.bottom - choice.top < 40) continue;
      const free = { left: (2 * choice.left) / this.width - 1, right: (2 * choice.right) / this.width - 1,
                     bottom: 1 - (2 * choice.bottom) / this.height, top: 1 - (2 * choice.top) / this.height };
      const { z } = this.fit(this.home.azimuth, this.home.polar, free);
      if (z < best - 1e-6) { best = z; this.free = free; }
    }
  }

  /**
   * The camera that shows every outer point inside `free`, over the whole width of the sway, seen
   * from the axis of the model in the camera's own directions. Exact, not a search: each side of
   * the free part asks for a distance, and the farther one wins.
   */
  private whole(azimuth: number, polar: number, free: Free): Vector3 {
    const key = [azimuth, polar, this.camera.aspect, free.left, free.right, free.bottom, free.top].join();
    if (this.known?.key !== key) this.known = { key, at: this.fit(azimuth, polar, free) };
    return this.known.at;
  }

  private fit(azimuth: number, polar: number, free: Free): Vector3 {
    const { tanX, tanY } = this.lens();
    let [right, left, top, bottom, middleRight, middleLeft] = Array(6).fill(-Infinity) as number[] as [number, number, number, number, number, number];
    const point = new Vector3();
    for (let index = -3; index <= 3; index += 1) {
      const frame = frameAt(azimuth + (SWAY * index) / 3, polar);
      for (const outer of this.outer) {
        point.copy(outer).sub(this.axis);
        const [x, y, z] = [point.dot(frame.right), point.dot(frame.up), point.dot(frame.back)];
        right = Math.max(right, x + free.right * tanX * z);
        left = Math.max(left, -x - free.left * tanX * z);
        top = Math.max(top, y + free.top * tanY * z);
        bottom = Math.max(bottom, -y - free.bottom * tanY * z);
        middleRight = Math.max(middleRight, x + tanX * z);
        middleLeft = Math.max(middleLeft, -x + tanX * z);
      }
    }
    const z = Math.max((right + left) / ((free.right - free.left) * tanX), (top + bottom) / ((free.top - free.bottom) * tanY)) * 1.005;
    // Where there is room to spare, the model sits in the middle of the box, not of the free part.
    const x = MathUtils.clamp((middleRight - middleLeft) / 2, right - free.right * tanX * z, -free.left * tanX * z - left);
    const y = ((top - free.top * tanY * z) + (-free.bottom * tanY * z - bottom)) / 2;
    return new Vector3(x, y, z);
  }

  private place(): void {
    const { tanX, tanY } = this.lens();
    const frame = frameAt(this.azimuth + this.sway(), this.polar);
    const whole = this.whole(this.azimuth, this.polar, this.free);
    const spot = inFrame(this.focus.clone().sub(this.axis), frame);
    const depth = whole.z - spot.z;
    const x = MathUtils.lerp((spot.x - whole.x) / (depth * tanX), this.pin.x, this.held);
    const y = MathUtils.lerp((spot.y - whole.y) / (depth * tanY), this.pin.y, this.held);
    const ray = outOf(new Vector3(-x * tanX, -y * tanY, 1), frame);
    // As near as wished, but never past the hull around the model.
    let limit = depth / MAX_ZOOM;
    let leaves = Infinity;
    for (const plane of this.planes) {
      const rise = plane.normal.dot(ray);
      if (rise > 1e-6) leaves = Math.min(leaves, (plane.reach + CLEARANCE - plane.normal.dot(this.focus)) / rise);
    }
    if (Number.isFinite(leaves)) limit = Math.max(limit, leaves);
    this.nearLimit = Math.min(1, limit / depth);
    this.camera.position.copy(this.focus).addScaledVector(ray, Math.max(this.near * depth, Math.min(depth, limit)));
    this.camera.up.set(0, 1, 0);
    this.camera.lookAt(this.camera.position.clone().sub(frame.back));
    this.camera.updateMatrixWorld();
    // The planes follow the model, so nothing is cut at any angle or distance.
    let [first, last] = [Infinity, 0];
    for (const outer of this.outer) {
      const deep = this.camera.position.clone().sub(outer).dot(frame.back);
      first = Math.min(first, deep);
      last = Math.max(last, deep);
    }
    this.camera.near = Math.max(NEAREST_PLANE, first - 1);
    this.camera.far = Math.max(this.camera.near + 1, last + 2);
    this.camera.updateProjectionMatrix();
  }

  private tell(): void {
    const zoom = this.zoomed();
    const key = `${zoom.level.toFixed(3)}${zoom.atMin}${zoom.atMax}`;
    if (key === this.told) return;
    this.told = key;
    this.onZoom?.(zoom);
  }
}
