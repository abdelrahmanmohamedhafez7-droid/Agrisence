/**
 * The one farm picture, on a page that acts on a single plot (UX-R5, UX-R6).
 *
 * It is given the same reading as the cards beside it and is told nothing by the buttons. Water
 * runs and a window stands open here when the farm says so, and not before.
 */
import { useI18n } from "../i18n/I18nProvider";
import { statusLabel } from "../i18n/status";
import type { Translator } from "../i18n/status";
import { SceneStage } from "../scene/SceneStage";
import type { SceneStageProps } from "../scene/SceneStage";
import type { PlotRecord } from "../state/plotRecord";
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

export function PlotScene({ record, environment }: { record: PlotRecord; environment: "open_field" | "greenhouse" }) {
  const { t } = useI18n();
  const { pumping, vents, water } = record;
  return (
    <SceneStage view={environment === "greenhouse" ? "house" : "field"} label={t(environment === "greenhouse" ? "scene.label.house" : "scene.label.field")} className="control-scene"
                vents={vents ? { a: vents.a.seen, b: vents.b.seen } : undefined} water={pumping === "running"}
                facts={sceneFacts(t, vents, pumping)} wait={!water} />
  );
}
