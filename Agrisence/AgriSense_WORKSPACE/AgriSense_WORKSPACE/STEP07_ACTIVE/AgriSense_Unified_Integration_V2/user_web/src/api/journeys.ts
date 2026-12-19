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
import { DEFAULT_GREENHOUSE, DEFAULT_OBSERVATIONS, JOURNEY_PRESETS } from "./contract";
import type { JourneyDeclaration, JourneyId } from "./contract";

export type BuiltJourney = Record<string, unknown>;

export function presetFor(id: JourneyId) {
  const preset = JOURNEY_PRESETS.find((entry) => entry.id === id);
  if (!preset) throw new Error(`unknown journey: ${String(id)}`);
  return preset;
}

function numberOrNull(value: unknown): number | null {
  if (value === null || value === undefined || value === "") return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

export function buildJourneyRequest(declaration: JourneyDeclaration,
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
    const declared = declaration.greenhouse ?? { ...DEFAULT_GREENHOUSE };
    body.greenhouse_capability = { ...declared };
  }

  if (preset.requiresObservations) {
    const declared = declaration.observations ?? { ...DEFAULT_OBSERVATIONS };
    const observations: Record<string, number> = {};
    for (const [key, value] of Object.entries(declared)) {
      const parsed = numberOrNull(value);
      if (parsed !== null) observations[key] = parsed;
    }
    body.greenhouse_observations = { ...observations, stage: declaration.stage };
  }

  return body;
}
