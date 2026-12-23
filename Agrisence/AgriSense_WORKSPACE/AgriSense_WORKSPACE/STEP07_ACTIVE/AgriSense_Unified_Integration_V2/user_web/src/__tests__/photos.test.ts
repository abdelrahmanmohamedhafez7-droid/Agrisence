import { describe, expect, it } from "vitest";
import type { CaptureHistoryRow, CaptureRequestView } from "../api/contract";
import { openRequests } from "../state/photos";

const ask = (requestId: string, at: string, state = "pending_consumer") => ({ requestId, state, requestedAtUtc: at }) as CaptureRequestView;

describe("photo requests", () => {
  it("leaves out a request whose photo is stored, although the farm still lists it as waiting", () => {
    const open = openRequests([ask("a", "2026-12-17T08:00:00Z"), ask("b", "2026-12-17T09:00:00Z"), ask("c", "2026-12-17T10:00:00Z"), ask("d", "2026-12-17T11:00:00Z", "done")],
      [{ requestId: "b" }, { requestId: null }] as CaptureHistoryRow[]);
    expect(open.map((row) => row.requestId)).toEqual(["c", "a"]);
  });
});
