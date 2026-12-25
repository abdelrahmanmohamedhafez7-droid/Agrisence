import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import type { KeyboardEvent } from "react";
import { useI18n } from "../i18n/I18nProvider";
import { usePreferences } from "../state/Preferences";
import { useTheme } from "../state/theme";
import { Icons } from "../components/ui";
import type { FarmScene, SceneState, SceneView, SceneWindow } from "./FarmScene";
import type { Rect, Zoom } from "./SceneCamera";
import { bindGestures } from "./sceneGestures";
import farmDay from "../assets/scene/farm-day.webp";
import farmDusk from "../assets/scene/farm-dusk.webp";
import benchDay from "../assets/scene/bench-day.webp";
import benchDusk from "../assets/scene/bench-dusk.webp";
import houseDay from "../assets/scene/house-day.webp";
import houseDusk from "../assets/scene/house-dusk.webp";
import fieldDay from "../assets/scene/field-day.webp";
import fieldDusk from "../assets/scene/field-dusk.webp";

const POSTER: Record<SceneView, { day: string; dusk: string }> = {
  hero: { day: farmDay, dusk: farmDusk }, bench: { day: benchDay, dusk: benchDusk },
  house: { day: houseDay, dusk: houseDusk }, field: { day: fieldDay, dusk: fieldDusk }
};

/**
 * Where the miniature farm lives on a page.
 *
 * The still picture is always there: it is what a reader sees first, and what stays when WebGL is
 * missing or the graphics context is lost. The live model is an addition that loads after the
 * page is usable, pauses when it is hidden or scrolled away, and gives everything back when it
 * leaves. Only one model is ever running. Where less motion is asked for it starts at rest, and
 * can still be turned and zoomed by hand.
 */
export type SceneMode = "still" | "loading" | "live";
type StillReason = "unsupported" | "lost";

/** This device could not keep up once, so later models start at rest instead of trying again. */
let tired = false;

let active: { scene: FarmScene; release: () => void } | null = null;

export function webglAvailable(): boolean {
  if (typeof WebGL2RenderingContext === "undefined") return false;
  try {
    const context = document.createElement("canvas").getContext("webgl2");
    context?.getExtension("WEBGL_lose_context")?.loseContext();
    return context !== null;
  } catch {
    return false;
  }
}

export type SceneStageProps = {
  view: SceneView;
  /** What the picture shows, for someone who cannot see it. */
  label: string;
  moisture?: number | null;
  /** Where the farm says each window is. Left out where the picture stands for no real window. */
  vents?: { a: SceneWindow; b: SceneWindow };
  water?: boolean;
  /** The same facts in words. The still picture cannot show them, so they are always written. */
  facts?: { id: string; icon: keyof typeof Icons; text: string; tone?: "on" | "unknown" }[];
  /** True while the page is still filling in. The picture is the last thing to start, never the first. */
  wait?: boolean;
  selected?: boolean;
  onPickBed?: () => void;
  className?: string;
};

/** One press of a zoom button. */
const STEP = 1.4;

/**
 * Fit the model into its own box. The buttons may lie in a row, in one column or in two; the
 * arrangement that leaves the farm largest is used, and a row when it makes no difference.
 *
 * The note about resting comes and goes, so it may not make the farm smaller. Where there is no room
 * beside the farm it is not shown; the play button says the same.
 */
function arrange(model: FarmScene, box: HTMLElement): void {
  const { clientWidth: width, clientHeight: height } = box;
  if (width < 2 || height < 2) return;
  const root = box.closest<HTMLElement>(".scene")!;
  const edge = box.getBoundingClientRect();
  const over = [...root.querySelectorAll(".scene-controls"), ...(root.parentElement?.querySelectorAll("[data-over-scene]") ?? [])];
  const covers = (more: Element[] = []): Rect[] => [...over, ...more].map((item) => item.getBoundingClientRect()).filter((item) => item.width > 0)
    .map((item) => ({ left: item.left - edge.left, top: item.top - edge.top, right: item.right - edge.left, bottom: item.bottom - edge.top }));
  // Buttons somebody may be about to press do not change places for a small gain.
  const was = root.dataset.controls;
  const gain = was ? 1.12 : 1.03;
  let best = { way: "row", size: 0, covers: [] as Rect[] };
  for (const way of [...new Set([was ?? "row", "row", "column", "columns"])]) {
    root.dataset.controls = way;
    const now = covers();
    if (way !== "row" && now[0] && (now[0].top < -1 || now[0].bottom > height + 1)) continue;
    const size = model.sizeIn(width, height, now);
    if (size > best.size * gain) best = { way, size, covers: now };
  }
  // Before the buttons are there, there is no place they keep.
  if (root.querySelector(".scene-controls")) root.dataset.controls = best.way;
  else delete root.dataset.controls;
  delete root.dataset.note;
  const note = root.querySelector(".scene-controls ~ .scene-note");
  if (note && model.sizeIn(width, height, covers([note])) < best.size * 0.97) root.dataset.note = "tight";
  else if (note) best.covers = covers([note]);
  model.resize(width, height, best.covers);
}

const CLOSED = { a: "closed", b: "closed" } as const;

export function SceneStage({ view, label, moisture = null, vents: told, water = false, facts,
                             wait = false, selected = false, onPickBed, className = "" }: SceneStageProps) {
  const { t, locale } = useI18n();
  const vents = told ?? CLOSED;
  const { reducedMotion, systemPrefersReducedMotion } = usePreferences();
  const { resolved } = useTheme();
  const still = reducedMotion || systemPrefersReducedMotion;
  const holder = useRef<HTMLDivElement | null>(null);
  const canvas = useRef<HTMLCanvasElement | null>(null);
  const scene = useRef<FarmScene | null>(null);
  const [mode, setMode] = useState<SceneMode>("still");
  const [reason, setReason] = useState<StillReason | null>(null);
  // What the reader pressed last. Until then the device's wish for less motion, and its pace, decide.
  const [asked, setAsked] = useState<"play" | "pause" | null>(null);
  const [resting, setResting] = useState(() => tired);
  const paused = asked ? asked === "pause" : still || resting;
  const pausedRef = useRef(paused);
  const calm = useRef(still);
  const [zoom, setZoom] = useState<Zoom | null>(null);
  const [aimed, setAimed] = useState<{ x: number; y: number; id: number } | null>(null);
  const fit = useRef<(() => void) | null>(null);
  const pickBed = useRef(onPickBed);
  pickBed.current = onPickBed;
  const visible = useRef(false);
  const waiting = useRef(wait);
  const start = useRef<(() => void) | null>(null);

  const state: SceneState = { view, dusk: resolved === "dark", moisture, vents, water, selected };
  const latest = useRef(state);
  latest.current = state;

  const settle = useCallback(() => {
    const current = scene.current;
    if (!current) return;
    if (visible.current && !document.hidden && !pausedRef.current) current.start();
    else current.stop();
  }, []);

  useEffect(() => { pausedRef.current = paused; settle(); }, [paused, settle]);

  // Asking for less motion is the later wish, so it also ends an earlier "play".
  useEffect(() => {
    calm.current = still;
    if (scene.current) scene.current.calm = still;
    if (still) setAsked((was) => (was === "play" ? null : was));
  }, [still]);

  useEffect(() => {
    if (!webglAvailable()) { setMode("still"); setReason("unsupported"); return undefined; }
    const node = canvas.current;
    const box = holder.current;
    if (!node || !box) return undefined;
    setReason(null);
    let gone = false;
    let resizer: ResizeObserver | null = null;
    let sampler = 0;

    const release = () => {
      const current = scene.current;
      scene.current = null;
      if (active?.scene === current) active = null;
      window.clearInterval(sampler);
      resizer?.disconnect();
      fit.current = null;
      current?.dispose();
    };
    const onLost = (event: Event) => {
      event.preventDefault();
      if (gone) return;
      release();
      setMode("still");
      setReason("lost");
    };
    node.addEventListener("webglcontextlost", onLost);
    const unbind = bindGestures(node, () => scene.current, ({ x, y }) => {
      const model = scene.current;
      if (!model) return;
      const edge = box.getBoundingClientRect();
      if (model.aim(x, y)) setAimed({ x: x - edge.left, y: y - edge.top, id: performance.now() });
      if (pickBed.current && model.pick(x, y) === "bed") pickBed.current();
    });
    document.addEventListener("visibilitychange", settle);

    const begin = async () => {
      setMode("loading");
      try {
        const { FarmScene: Model } = await import("./FarmScene");
        if (gone) return;
        active?.release();
        const model = new Model(node, latest.current);
        scene.current = model;
        active = { scene: model, release };
        model.calm = calm.current;
        model.onSlow = () => { tired = true; setResting(true); setAsked(null); };
        model.onZoom = setZoom;
        if (tired) model.lighten(2);
        const refit = () => arrange(model, box);
        fit.current = refit;
        resizer = new ResizeObserver(refit);
        resizer.observe(box);
        refit();
        setMode("live");
        settle();
        // Frame timing is written on the element so a reviewer can read it; it goes nowhere.
        sampler = window.setInterval(() => {
          const stats = model.stats();
          box.dataset.frames = String(stats.frames);
          box.dataset.frameMs = stats.averageMs.toFixed(1);
          box.dataset.frameWorstMs = stats.worstMs.toFixed(1);
          box.dataset.pixelRatio = String(stats.pixelRatio);
        }, 1000);
      } catch {
        if (!gone) { setMode("still"); setReason("lost"); }
      }
    };

    // Drawing the model for the first time can hold a slow device for a second, so whatever the
    // reader came to press is on the page, and answering, before that begins.
    let started = false;
    let pause = 0;
    const go = () => {
      if (started || gone || !visible.current || waiting.current) return;
      started = true;
      const idle = window.requestIdleCallback ?? ((run: () => void) => window.setTimeout(run, 120));
      pause = window.setTimeout(() => idle(() => { if (!gone) void begin(); }), 700);
    };
    start.current = go;
    const watcher = new IntersectionObserver((entries) => {
      visible.current = entries.some((entry) => entry.isIntersecting);
      go();
      settle();
    }, { threshold: 0.05 });
    watcher.observe(box);

    return () => {
      gone = true;
      start.current = null;
      window.clearTimeout(pause);
      watcher.disconnect();
      node.removeEventListener("webglcontextlost", onLost);
      document.removeEventListener("visibilitychange", settle);
      unbind();
      release();
    };
  }, [settle]);

  useEffect(() => { waiting.current = wait; if (!wait) start.current?.(); }, [wait]);

  useEffect(() => { scene.current?.update(latest.current); },
    [view, resolved, moisture, vents.a, vents.b, water, selected, mode]);

  // The buttons, the note and a label beside them take room that the model must leave free.
  useLayoutEffect(() => { fit.current?.(); }, [mode, view, locale, resting, paused]);

  const live = mode === "live";
  const poster = POSTER[view][resolved === "dark" ? "dusk" : "day"];
  const play = () => {
    // Starting it again is the reader's decision, so it is not stopped for being slow.
    if (paused) { tired = false; setResting(false); if (scene.current) scene.current.insisted = true; }
    setAsked(paused ? "play" : "pause");
  };
  const keys = (event: KeyboardEvent) => {
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    const model = scene.current;
    const way = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key];
    if (!model) return;
    if (way) { if (event.shiftKey) model.pan(-way[0]! * 60, -way[1]! * 40); else model.turn(way[0]! * 0.14, way[1]! * 0.07); }
    else if (event.key === "+" || event.key === "=") model.zoom(STEP);
    else if (event.key === "-") model.zoom(1 / STEP);
    else if (event.key === "0") model.reset();
    else return;
    event.preventDefault();
  };

  return (
    <div className={`scene ${className}`.trim()} data-scene={mode} data-still-reason={reason ?? undefined}
         data-window-a={told?.a} data-window-b={told?.b} data-water={water ? "true" : undefined}
         data-zoom={live ? (zoom?.level ?? 1).toFixed(2) : undefined}
         data-paused={paused ? "true" : undefined} data-resting={resting && paused ? "true" : undefined}>
      <div ref={holder} className="scene-box" role="img" aria-label={label}>
        <img className="scene-still" src={poster} alt="" aria-hidden="true" draggable={false} />
        <canvas ref={canvas} className="scene-canvas" aria-hidden="true" data-pickable={onPickBed ? "true" : undefined} />
        {live && aimed ? <span key={aimed.id} className="scene-aim" style={{ left: aimed.x, top: aimed.y }} aria-hidden="true"
                               onAnimationEnd={() => setAimed(null)} /> : null}
      </div>
      {live ? (
        <div className="scene-controls" onKeyDown={keys}>
          <div className="scene-zoom" role="group" aria-label={t("scene.zoom")}>
            <button type="button" data-action="zoom-in" onClick={() => scene.current?.zoom(STEP)} aria-disabled={zoom?.atMax ?? false}
                    aria-label={t("scene.zoomIn")} title={t("scene.zoomIn.hint")}><Icons.zoomIn size={18} /></button>
            <button type="button" data-action="zoom-out" onClick={() => scene.current?.zoom(1 / STEP)} aria-disabled={zoom?.atMin ?? true}
                    aria-label={t("scene.zoomOut")} title={t("scene.zoomOut")}><Icons.zoomOut size={18} /></button>
            <button type="button" data-action="zoom-reset" onClick={() => scene.current?.reset()}
                    aria-label={t("scene.reset")} title={t("scene.reset")}><Icons.wholeView size={18} /></button>
          </div>
          <div className="scene-tools" role="group" aria-label={t("scene.tools")}>
            <button type="button" onClick={() => scene.current?.turn(-0.28)} aria-label={t("scene.turnBack")}
                    title={t("scene.turnBack")}><Icons.chevronStart size={18} /></button>
            <button type="button" onClick={play}
                    aria-label={paused ? t("scene.play") : t("scene.pause")}
                    title={paused ? resting ? t("scene.resting") : t("scene.play") : t("scene.pause")}>
              {paused ? <Icons.play size={18} /> : <Icons.pause size={18} />}
            </button>
            <button type="button" onClick={() => scene.current?.turn(0.28)} aria-label={t("scene.turnForward")}
                    title={t("scene.turnForward")}><Icons.chevronEnd size={18} /></button>
          </div>
          <span className="sr-only" role="status">{zoom ? t("scene.zoom.now", { value: Math.round(zoom.level * 100) }) : ""}</span>
        </div>
      ) : null}
      {live && paused && resting ? <p className="scene-note">{t("scene.resting")}</p> : null}
      {/* The fixed picture is one drawing for every state, so it may not stand for a window. */}
      {mode === "still" && reason ? (
        <p className="scene-note">
          {t(reason === "lost" ? "scene.lost" : "scene.unsupported")}{" "}
          {told ? t("scene.stillWindows") : null}</p>
      ) : null}
      {facts?.length ? (
        <ul className="scene-facts">
          {facts.map((fact) => {
            const IconComponent = Icons[fact.icon];
            return <li key={fact.id} data-tone={fact.tone}><IconComponent size={16} />{fact.text}</li>;
          })}
        </ul>
      ) : null}
    </div>
  );
}
