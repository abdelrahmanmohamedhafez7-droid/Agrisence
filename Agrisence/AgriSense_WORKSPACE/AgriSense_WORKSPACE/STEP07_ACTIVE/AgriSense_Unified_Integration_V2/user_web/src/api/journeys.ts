/**
 * The journey request builder.
 *
 * This is a *contract mirror*, not a copy of any rule: it assembles the declaration the
 * workflow service accepts (`WorkflowRequest`, `extra="forbid"`), so the notebook cannot
 * send a field the service would 422 on and cannot silently decide a journey's outcome.
 *
 * Two rules are load-bearing and come from the contract itself:
 *   - a recommendation journey must not carry a crop (the service refuses that pair);
 *   - a blank number is omitted, never sent as zero.
 */
import { JOURNEY_PRESETS } from "./contract";
import type { JourneyDeclaration, JourneyId } from "./contract";

export type BuiltJourney = Record<string, unknown>;

export function presetFor(id: JourneyId) {
  const preset = JOURNEY_PRESETS.find((entry) => entry.id === id);
  if (!preset) throw new Error(`unknown journey: ${String(id)}`);
  return preset;
}

/** The declared capability, in its declared types, with blanks dropped. */
export function declaredCapability(declared: Record<string, unknown> | null | undefined):
  Record<string, string | number | boolean> {
  const capability: Record<string, string | number | boolean> = {};
  for (const [key, raw] of Object.entries(declared ?? {})) {
    if (raw === null || raw === undefined || raw === "") continue;
    if (typeof raw === "boolean") { capability[key] = raw; continue; }
    if (typeof raw === "string") { capability[key] = raw; continue; }
    const parsed = numberOrNull(raw);
    if (parsed !== null) capability[key] = parsed;
  }
  return capability;
}

function numberOrNull(value: unknown): number | null {
  if (value === null || value === undefined || value === "") return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

/** The page's inputs: the greenhouse and the readings are whatever was declared, blanks included. */
export type JourneyInputs = Omit<JourneyDeclaration, "greenhouse" | "observations"> & {
  greenhouse?: Record<string, unknown> | null;
  observations?: Record<string, unknown> | null;
};

export function buildJourneyRequest(declaration: JourneyInputs,
                                    scope: { farm: string; plot?: string | null }): BuiltJourney {
  const preset = presetFor(declaration.journey);
  const crop = declaration.crop?.trim() ? declaration.crop.trim() : null;
  if (preset.requiresCrop && !crop) throw new Error("CROP_REQUIRED");
  if (!scope.farm) throw new Error("SCOPE_REQUIRED");

  const body: BuiltJourney = { environment: preset.environment, scenario: preset.scenario };
  if (preset.requiresCrop) body.crop = crop;
  body.farm = scope.farm;
  if (scope.plot) body.plot = scope.plot;
  if (declaration.stage) body.stage = declaration.stage;

  if (preset.requiresSoil) {
    const soil: Record<string, number> = {};
    for (const [key, value] of Object.entries(declaration.soil ?? {})) {
      const parsed = numberOrNull(value);
      if (parsed !== null) soil[key] = parsed;
    }
    body.soil = soil;
  }

  if (preset.requiresGreenhouse) {
    // Only what the grower declared. This used to fall back to a hard-coded 12 000 m³/h,
    // 40 m², 90 % roof and 18 kW block — numbers nobody measured, sent as assumptions the
    // farm would treat as the grower's own. An undeclared greenhouse is now an error that
    // points at the plot's record instead of a plausible-looking guess.
    const capability = declaredCapability(declaration.greenhouse);
    if (Object.keys(capability).length === 0) throw new Error("GREENHOUSE_NOT_DECLARED");
    body.greenhouse_capability = capability;
  }

  if (preset.requiresObservations) {
    const observations: Record<string, number> = {};
    for (const [key, value] of Object.entries(declaration.observations ?? {})) {
      const parsed = numberOrNull(value);
      if (parsed !== null) observations[key] = parsed;
    }
    if (Object.keys(observations).length === 0) throw new Error("OBSERVATIONS_REQUIRED");
    body.greenhouse_observations = { ...observations, stage: declaration.stage };
  }

  return body;
}
