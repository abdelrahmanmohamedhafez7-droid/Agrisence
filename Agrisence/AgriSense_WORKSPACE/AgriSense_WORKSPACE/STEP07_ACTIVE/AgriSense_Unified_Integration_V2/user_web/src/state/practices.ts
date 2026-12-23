/**
 * The prepared practices of the simulation lab (UX-R6).
 *
 * Every number here is made up to be sent to the practice plot and is called that on the page.
 * What it means for the plot is the farm's answer and is not known here: a practice says what
 * will be asked, never what will come back.
 */
import { BENCH_DOSE_ML, soilBlock } from "./bench";

export type StepId = "soil" | "climate" | "water" | "windows" | "camera" | "alerts";
export type PracticeId = "normal" | "dry" | "heat" | "missing" | "stale" | "tank" | "camera" | "leaf" | "custom";
/** Air as [temperature °C, humidity %]: inside at each window, and outside. */
export type Air = { a: readonly [number, number]; b: readonly [number, number]; out: readonly [number, number] };
export type Practice = {
  id: PracticeId; steps: readonly StepId[]; moisture: number; tank: number;
  /** All soil numbers taken now, most of them left out, or all of them three days old. */
  soil: "whole" | "missing" | "stale";
  air: Air; needsPhoto?: true;
};

const MILD: Air = { a: [20, 60], b: [20, 60], out: [18, 55] };
const HOT: Air = { a: [33.5, 70], b: [36.5, 55], out: [25, 55] };
const plain = { moisture: 42, tank: 80, soil: "whole", air: MILD } as const;

export const PRACTICES: readonly Practice[] = [
  { ...plain, id: "normal", steps: ["soil", "water", "windows"] },
  { ...plain, id: "dry", moisture: 22, steps: ["soil", "water"] },
  { ...plain, id: "heat", air: HOT, steps: ["windows"] },
  { ...plain, id: "missing", soil: "missing", steps: ["soil", "climate"] },
  { ...plain, id: "stale", soil: "stale", steps: ["soil", "climate"] },
  { ...plain, id: "tank", moisture: 22, tank: 4, steps: ["water"] },
  { ...plain, id: "camera", steps: ["camera", "soil", "alerts"] },
  { ...plain, id: "leaf", steps: ["camera", "alerts"], needsPhoto: true },
  { ...plain, id: "custom", moisture: 22, air: HOT, steps: ["soil", "climate", "water", "windows", "camera", "alerts"] }
];
export const practiceOf = (id: PracticeId): Practice => PRACTICES.find((entry) => entry.id === id)!;

/** Steps that may add a record to the practice plot. The others only ask. */
export const RECORDS: readonly StepId[] = ["water", "windows", "alerts"];
export const recordsOf = (practice: Practice): StepId[] => practice.steps.filter((step) => RECORDS.includes(step));

const DAYS_OLD = 3;
export function practiceSoil({ moisture, soil }: Practice): Record<string, unknown> {
  const whole = soilBlock(moisture) as { timestamp: string; measurements: Record<string, number> };
  if (soil === "missing") return { ...whole, measurements: { ph: whole.measurements.ph!, soil_temperature: whole.measurements.soil_temperature! } };
  return soil === "stale" ? { ...whole, timestamp: new Date(Date.now() - DAYS_OLD * 86_400_000).toISOString() } : whole;
}
export const PRACTICE_FACTS = { doseMl: BENCH_DOSE_ML, daysOld: DAYS_OLD } as const;
