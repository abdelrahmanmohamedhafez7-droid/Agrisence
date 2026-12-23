/**
 * The one farm picture, on a page that acts on a single plot (UX-R5).
 *
 * It reads the plot's record itself and is told nothing by the buttons around it: `pulse` only asks
 * it to read again. Water runs and a window stands open here when the farm says so, and not before.
 */
import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { IrrigationStatusView, VentilationStatusView } from "../api/contract";
import { useI18n } from "../i18n/I18nProvider";
import { statusLabel } from "../i18n/status";
import type { Translator } from "../i18n/status";
import { SceneStage } from "../scene/SceneStage";
import type { SceneStageProps } from "../scene/SceneStage";
import { useReads } from "../state/live";
import { pumpFact, pumpOpen, windowFact, windowMoving } from "../state/plotFacts";
import type { PumpFact, WindowFact } from "../state/plotFacts";

/** What the picture shows, in words. `vents` is null where the plot has no roof windows. */
export function sceneFacts(t: Translator, vents: { a: WindowFact; b: WindowFact } | null, pumping: PumpFact): SceneStageProps["facts"] {
  return [
    ...(vents ? (["a", "b"] as const).map((id) => ({
      id, icon: "wind" as const, tone: vents[id].seen === "unknown" ? "unknown" as const : vents[id].seen === "open" ? "on" as const : undefined,
      text: `${t(id === "a" ? "today.vents.a" : "today.vents.b")}: ${vents[id].seen === "unknown" ? t("today.vents.unknown") : statusLabel(t, vents[id].seen)}` })) : []),
    ...(pumping === "running" ? [{ id: "water", icon: "droplet" as const, tone: "on" as const, text: t("today.scene.water") }]
      : pumping === "lost" || pumping === "overdue" ? [{ id: "water", icon: "droplet" as const, tone: "unknown" as const, text: t("today.scene.waterLost") }] : [])
  ];
}

type Plot = { irrigation: IrrigationStatusView; ventA: VentilationStatusView; ventB: VentilationStatusView };

export function PlotScene({ id, farm, plot, environment, pulse }: {
  /** The account and the place. Nothing read under another one is ever drawn. */
  id: string; farm: string; plot: string; environment: "open_field" | "greenhouse"; pulse: number;
}) {
  const { t } = useI18n();
  const place = { farm, plot };
  const roof = environment === "greenhouse";
  const [active, setActive] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const pace = { id: "", every: active ? 5_000 : 15_000, within: 8_000 };
  const { slots, check } = useReads<Plot>(id, {
    irrigation: { ...pace, read: (signal) => api.irrigationStatus(place, signal) },
    ventA: roof ? { ...pace, read: (signal) => api.ventilationStatus(place, "a", signal) } : null,
    ventB: roof ? { ...pace, read: (signal) => api.ventilationStatus(place, "b", signal) } : null
  });
  const busy = pumpOpen(slots.irrigation?.data) || windowMoving(slots.ventA?.data) || windowMoving(slots.ventB?.data);
  useEffect(() => { setActive(busy); }, [busy]);
  // An answer grows old while nobody presses anything, and an old one may not keep the water running.
  useEffect(() => {
    const timer = window.setInterval(() => { if (!document.hidden) setNow(Date.now()); }, busy ? 1_000 : 15_000);
    return () => window.clearInterval(timer);
  }, [busy]);
  const last = useRef(pulse);
  useEffect(() => { if (last.current !== pulse) { last.current = pulse; check(); } }, [pulse, check]);

  const time = Math.max(now, slots.irrigation?.readAt ?? 0, slots.ventA?.readAt ?? 0, slots.ventB?.readAt ?? 0);
  const pumping = pumpFact(slots.irrigation, time);
  const vents = roof ? { a: windowFact(slots.ventA, time), b: windowFact(slots.ventB, time) } : null;
  return (
    <SceneStage view={roof ? "house" : "field"} label={t(roof ? "scene.label.house" : "scene.label.field")} className="control-scene"
                vents={vents ? { a: vents.a.seen, b: vents.b.seen } : undefined} water={pumping === "running"}
                facts={sceneFacts(t, vents, pumping)} wait={!slots.irrigation} />
  );
}
