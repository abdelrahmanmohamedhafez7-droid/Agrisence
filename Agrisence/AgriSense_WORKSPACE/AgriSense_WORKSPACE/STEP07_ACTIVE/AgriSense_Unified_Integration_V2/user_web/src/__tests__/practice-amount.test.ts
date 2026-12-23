import { describe, expect, it } from "vitest";
import type { PumpOperationView } from "../api/contract";
import { practiceAmount } from "../state/bench";

/** UX-R3 2B, with the times the real farm recorded: 17.082054 s at 105 ml a minute is 29.8936 ml. */
const run = { operationId: "sim-1", status: "awaiting_confirmation", flowMlPerMin: 105, reservedMl: 35, authorizedRunS: 20,
  startedAtUtc: "2026-12-23T09:41:50.318954+00:00", stoppedAtUtc: "2026-12-23T09:42:07.401008+00:00",
  updatedAtUtc: "2026-12-23T09:42:07.401008+00:00" } as unknown as PumpOperationView;

describe("the practice amount", () => {
  it("is the recorded pump time at the authorised flow, rounded down", () => {
    expect(practiceAmount(run)).toBe(29.8);
  });
  it("does not grow when the record is touched after the pump stopped", () => {
    expect(practiceAmount({ ...run, updatedAtUtc: "2026-12-23T09:42:17.962570+00:00" })).toBe(29.8);
  });
  it("never passes what the farm set aside", () => {
    expect(practiceAmount({ ...run, stoppedAtUtc: "2026-12-23T09:42:50.318954+00:00" })).toBe(35);
  });
  it.each([null, undefined, "", "not a time"])("claims nothing without a recorded stop (%s)", (stoppedAtUtc) => {
    expect(practiceAmount({ ...run, stoppedAtUtc })).toBeNull();
  });
  it.each(["simulated_running", "failed", "cancelled", "confirmed"])("works out nothing for a watering that is %s", (status) => {
    expect(practiceAmount({ ...run, status })).toBeNull();
  });
});
