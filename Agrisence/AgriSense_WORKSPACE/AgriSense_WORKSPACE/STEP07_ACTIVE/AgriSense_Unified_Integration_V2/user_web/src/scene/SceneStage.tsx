import { useCallback, useEffect, useRef, useState } from "react";
import { useI18n } from "../i18n/I18nProvider";
import { usePreferences } from "../state/Preferences";
import { useTheme } from "../state/theme";
import { Icons } from "../components/ui";
import type { FarmScene, SceneState, SceneView, SceneWindow } from "./FarmScene";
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
 * The still picture is always there: it is what a reader sees first, and what stays when
 * motion is reduced, WebGL is missing, or the graphics context is lost. The live model is an
 * addition that loads after the page is usable, pauses when it is hidden or scrolled away,
 * and gives everything back when it leaves. Only one model is ever running.
 */
export type SceneMode = "still" | "loading" | "live";
type StillReason = "reduced" | "unsupported" | "lost";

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

const CLOSED = { a: "closed", b: "closed" } as const;

export function SceneStage({ view, label, moisture = null, vents: told, water = false, facts,
                             wait = false, selected = false, onPickBed, className = "" }: SceneStageProps) {
  const { t } = useI18n();
  const vents = told ?? CLOSED;
  const { reducedMotion, systemPrefersReducedMotion } = usePreferences();
  const { resolved } = useTheme();
  const still = reducedMotion || systemPrefersReducedMotion;
  const holder = useRef<HTMLDivElement | null>(null);
  const canvas = useRef<HTMLCanvasElement | null>(null);
  const scene = useRef<FarmScene | null>(null);
  const [mode, setMode] = useState<SceneMode>("still");
  const [reason, setReason] = useState<StillReason | null>(null);
  const [paused, setPaused] = useState(() => tired);
  const pausedRef = useRef(paused);
  const [resting, setResting] = useState(() => tired);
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

  useEffect(() => {
    if (still) { setMode("still"); setReason("reduced"); return undefined; }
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
        model.onSlow = () => { tired = true; setResting(true); setPaused(true); };
        if (tired) model.lighten(2);
        const fit = () => model.resize(box.clientWidth, box.clientHeight);
        resizer = new ResizeObserver(fit);
        resizer.observe(box);
        fit();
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
      release();
    };
  }, [still, settle]);

  useEffect(() => { waiting.current = wait; if (!wait) start.current?.(); }, [wait]);

  useEffect(() => { scene.current?.update(latest.current); },
    [view, resolved, moisture, vents.a, vents.b, water, selected, mode]);

  // A sideways drag turns the model; a vertical one is left to the page (`touch-action: pan-y`),
  // so the picture can never hold the scroll.
  const drag = useRef<{ x: number; y: number; moved: number } | null>(null);
  const live = mode === "live";
  const poster = POSTER[view][resolved === "dark" ? "dusk" : "day"];
  const play = () => {
    // Starting it again is the reader's decision, so it is not stopped for being slow.
    if (paused) { tired = false; setResting(false); if (scene.current) scene.current.insisted = true; }
    setPaused(!paused);
  };

  return (
    <div className={`scene ${className}`.trim()} data-scene={mode} data-still-reason={reason ?? undefined}
         data-window-a={told?.a} data-window-b={told?.b} data-water={water ? "true" : undefined}
         data-paused={paused ? "true" : undefined} data-resting={resting && paused ? "true" : undefined}>
      <div ref={holder} className="scene-box" role="img" aria-label={label}>
        <img className="scene-still" src={poster} alt="" aria-hidden="true" draggable={false} />
        {/* A canvas whose context was given back cannot be reused, so a new attempt gets a new one. */}
        <canvas ref={canvas} key={still ? "still" : "live"} className="scene-canvas" aria-hidden="true"
                data-pickable={onPickBed ? "true" : undefined}
                onPointerDown={(event) => { drag.current = { x: event.clientX, y: event.clientY, moved: 0 }; }}
                onPointerMove={(event) => {
                  const from = drag.current;
                  if (!from || !live) return;
                  const dx = event.clientX - from.x;
                  const dy = event.clientY - from.y;
                  from.moved += Math.abs(dx) + Math.abs(dy);
                  from.x = event.clientX;
                  from.y = event.clientY;
                  scene.current?.turn(-dx * 0.006, event.pointerType === "mouse" ? -dy * 0.003 : 0);
                }}
                onPointerUp={(event) => {
                  const from = drag.current;
                  drag.current = null;
                  if (from && from.moved < 6 && onPickBed && live
                      && scene.current?.pick(event.clientX, event.clientY) === "bed") onPickBed();
                }}
                onPointerLeave={() => { drag.current = null; }}
                onPointerCancel={() => { drag.current = null; }} />
      </div>
      {live ? (
        <div className="scene-tools" role="group" aria-label={t("scene.tools")}>
          <button type="button" onClick={() => scene.current?.turn(-0.28)} aria-label={t("scene.turnBack")}
                  title={t("scene.turnBack")}><Icons.chevronStart size={18} /></button>
          <button type="button" onClick={play}
                  aria-label={paused ? t("scene.play") : t("scene.pause")}
                  title={paused ? t("scene.play") : t("scene.pause")}>
            {paused ? <Icons.play size={18} /> : <Icons.pause size={18} />}
          </button>
          <button type="button" onClick={() => scene.current?.turn(0.28)} aria-label={t("scene.turnForward")}
                  title={t("scene.turnForward")}><Icons.chevronEnd size={18} /></button>
        </div>
      ) : null}
      {live && paused && resting ? <p className="scene-note">{t("scene.resting")}</p> : null}
      {/* The fixed picture is one drawing for every state, so it may not stand for a window. */}
      {mode === "still" && reason && (reason !== "reduced" || told) ? (
        <p className="scene-note">
          {reason === "reduced" ? null : <>{t(reason === "lost" ? "scene.lost" : "scene.unsupported")}{" "}</>}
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
