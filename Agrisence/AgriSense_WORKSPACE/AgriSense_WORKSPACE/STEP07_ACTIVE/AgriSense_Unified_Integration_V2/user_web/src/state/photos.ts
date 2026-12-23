import type { CaptureHistoryRow, CaptureRequestView } from "../api/contract";

/**
 * Photo requests nobody has answered yet, newest first.
 *
 * The farm keeps saying a request waits after its photo is stored, so the stored photos say which
 * ones were answered.
 */
export function openRequests(requests: CaptureRequestView[], saved: CaptureHistoryRow[]): CaptureRequestView[] {
  const answered = new Set(saved.map((row) => row.requestId).filter(Boolean));
  return requests.filter((row) => row.state === "pending_consumer" && !answered.has(row.requestId))
    .sort((a, b) => String(b.requestedAtUtc ?? "").localeCompare(String(a.requestedAtUtc ?? "")));
}
