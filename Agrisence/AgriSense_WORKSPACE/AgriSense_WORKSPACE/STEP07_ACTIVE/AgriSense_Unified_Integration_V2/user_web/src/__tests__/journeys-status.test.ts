import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { STATUS_LABEL } from "../pages/Journeys";
import { CATALOGUES } from "../i18n/catalogue";

/**
 * UX-CP05-D/F — every status the farm actually returned, in the grower's language.
 *
 * The list below is not written by hand: it is read from the live six-journey evidence file, so
 * a status the backend starts returning after this test was written fails the build instead of
 * reaching a screen as an internal code.
 */
type Evidence = {
  journeys: Record<string, { projection: { rules: { status: string }[];
    models: { source: string; status: string }[]; status: string | null;
    ventilation: { status: string | null; rule3_status: string | null } | null } | null }>;
  variants: Record<string, { projection: { rules: { status: string }[];
    models: { source: string; status: string }[]; status: string | null;
    ventilation: { status: string | null; rule3_status: string | null } | null } | null }>;
  status_words: string[];
};

const evidence: Evidence = JSON.parse(readFileSync(
  join(__dirname, "../../../docs/M3/central_integration/evidence/m4b05/ux/cp05/journey-evidence.json"),
  "utf8"));

function statusesInRoom(room: Evidence["journeys"][string]): string[] {
  const projection = room?.projection;
  if (!projection) return [];
  return [
    projection.status,
    ...projection.rules.map((rule) => rule.status),
    ...projection.models.map((model) => model.status),
    projection.ventilation?.status ?? null,
    projection.ventilation?.rule3_status ?? null
  ].filter((word): word is string => typeof word === "string" && word.length > 0);
}

describe("journey statuses (UX-CP05-D)", () => {
  it("covers every status the six journeys and their variants returned", () => {
    const observed = new Set<string>(evidence.status_words);
    for (const room of Object.values(evidence.journeys)) {
      for (const word of statusesInRoom(room)) observed.add(word);
    }
    for (const room of Object.values(evidence.variants)) {
      for (const word of statusesInRoom(room)) observed.add(word);
    }
    const missing = [...observed].filter((word) => !(word in STATUS_LABEL));
    expect(missing).toEqual([]);
  });

  it("has both languages for every status it can show", () => {
    for (const key of Object.values(STATUS_LABEL)) {
      expect(CATALOGUES.en[key], key).toBeTruthy();
      expect(CATALOGUES.ar[key], key).toBeTruthy();
    }
  });

  it("answered all six canonical journeys", () => {
    expect(Object.keys(evidence.journeys)).toHaveLength(6);
    for (const [name, room] of Object.entries(evidence.journeys)) {
      expect(room.projection, name).not.toBeNull();
    }
  });
});
