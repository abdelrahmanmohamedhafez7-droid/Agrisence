/**
 * Mouse, trackpad and fingers on the picture, turned into what `FarmScene` understands.
 *
 * The page keeps its scroll: one finger moving up or down is never taken, and a wheel is taken only
 * when there is something to zoom and the scroll did not begin outside the picture.
 */
import type { Vector3 } from "three";
import type { FarmScene } from "./FarmScene";

type Hand = Pick<FarmScene, "turn" | "pan" | "zoom" | "carry" | "under" | "grip"> & { readonly whole: boolean };
type Spot = { x: number; y: number };

/** A pause this long ends one scroll or wheel movement, in ms. */
const PAUSE = 250;

export function bindGestures(node: HTMLElement, hand: () => Hand | null, onTap: (at: Spot) => void): () => void {
  const down = new Map<number, Spot>();
  let moved = 0;
  let panning = false;
  let pinch: { spread: number; middle: Spot; point: Vector3 | null } | null = null;
  let scrolledAt = -Infinity;
  let wheel: { at: number; x: number; y: number; point: Vector3 | null } | null = null;

  const pair = () => {
    const [a, b] = [...down.values()] as [Spot, Spot];
    return { spread: Math.max(12, Math.hypot(a.x - b.x, a.y - b.y)), middle: { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 } };
  };

  const onDown = (event: PointerEvent) => {
    const scene = hand();
    if (!scene) return;
    down.set(event.pointerId, { x: event.clientX, y: event.clientY });
    scene.grip(true);
    if (down.size === 1) {
      moved = 0;
      panning = event.button === 2 || event.shiftKey;
      if (event.pointerType === "mouse") node.setPointerCapture?.(event.pointerId);
    }
    if (down.size === 2) {
      const { spread, middle } = pair();
      pinch = { spread, middle, point: scene.under(middle.x, middle.y) };
      // Two fingers are never a tap.
      moved = Infinity;
    }
  };

  const onMove = (event: PointerEvent) => {
    const from = down.get(event.pointerId);
    const scene = hand();
    if (!from || !scene) return;
    const [dx, dy] = [event.clientX - from.x, event.clientY - from.y];
    from.x = event.clientX;
    from.y = event.clientY;
    if (down.size === 2 && pinch) {
      const { spread, middle } = pair();
      scene.zoom(spread / pinch.spread, pinch.point);
      scene.carry(middle.x - pinch.middle.x, middle.y - pinch.middle.y);
      pinch.spread = spread;
      pinch.middle = middle;
      return;
    }
    if (down.size !== 1) return;
    moved += Math.abs(dx) + Math.abs(dy);
    if (panning) scene.pan(dx, dy);
    else scene.turn(-dx * 0.006, event.pointerType === "mouse" ? -dy * 0.003 : 0);
  };

  const end = (event: PointerEvent, tap: boolean) => {
    if (!down.delete(event.pointerId)) return;
    if (down.size < 2) pinch = null;
    if (down.size) return;
    hand()?.grip(false);
    if (tap && !panning && moved < (event.pointerType === "touch" ? 12 : 6)) onTap({ x: event.clientX, y: event.clientY });
  };
  const onUp = (event: PointerEvent) => end(event, true);
  const onCancel = (event: PointerEvent) => end(event, false);

  const onWheel = (event: WheelEvent) => {
    const scene = hand();
    if (!scene || Math.abs(event.deltaX) > Math.abs(event.deltaY) || event.deltaY === 0) return;
    const now = performance.now();
    const going = wheel !== null && now - wheel.at < PAUSE;
    // Spreading two fingers on a trackpad arrives as a wheel with Ctrl. That is always meant for the picture.
    if (!event.ctrlKey && !going && (now - scrolledAt < PAUSE || (event.deltaY > 0 && scene.whole))) return;
    event.preventDefault();
    if (!wheel || !going || Math.hypot(event.clientX - wheel.x, event.clientY - wheel.y) > 6) {
      wheel = { at: now, x: event.clientX, y: event.clientY, point: scene.under(event.clientX, event.clientY) };
    }
    wheel.at = now;
    const step = event.deltaY * (event.deltaMode === 1 ? 33 : event.deltaMode === 2 ? 300 : 1);
    scene.zoom(Math.exp(event.ctrlKey ? -clamp(step, 40) * 0.01 : -clamp(step, 150) * 0.002), wheel.point);
  };
  const onScroll = () => { scrolledAt = performance.now(); };
  /** The browser's own pinch would enlarge the whole page. */
  const onTouch = (event: TouchEvent) => { if (event.touches.length > 1 && event.cancelable) event.preventDefault(); };
  const onMenu = (event: Event) => { if (panning && moved >= 6) event.preventDefault(); };

  const listen: [keyof HTMLElementEventMap, (event: never) => void, AddEventListenerOptions?][] = [
    ["pointerdown", onDown], ["pointermove", onMove], ["pointerup", onUp], ["pointercancel", onCancel], ["lostpointercapture", onCancel],
    ["wheel", onWheel, { passive: false }], ["touchstart", onTouch, { passive: false }], ["touchmove", onTouch, { passive: false }],
    ["contextmenu", onMenu]
  ];
  for (const [name, run, options] of listen) node.addEventListener(name, run as EventListener, options);
  window.addEventListener("scroll", onScroll, { passive: true, capture: true });
  return () => {
    for (const [name, run, options] of listen) node.removeEventListener(name, run as EventListener, options);
    window.removeEventListener("scroll", onScroll, { capture: true });
  };
}

const clamp = (value: number, most: number) => Math.max(-most, Math.min(most, value));
