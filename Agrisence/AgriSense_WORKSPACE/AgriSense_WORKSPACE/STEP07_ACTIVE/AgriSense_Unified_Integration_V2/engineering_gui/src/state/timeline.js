/**
 * A client-side view of operation records.
 *
 * This is deliberately not a ledger. The backend exposes no authoritative
 * event stream, so the shell can only order records that carry timestamps and
 * must say so. Records with the same timestamp keep their arrival order and are
 * reported as tied; the UI never invents a total order.
 */
import { PROVENANCE } from "../domain/channels.js";

export const PROVENANCE_ORDER = Object.freeze({
  [PROVENANCE.SYNTHETIC]: 0,
  [PROVENANCE.FIXTURE]: 1,
  [PROVENANCE.UNVERIFIED]: 2,
  [PROVENANCE.DEVICE]: 3,
  [PROVENANCE.DERIVED]: 4
});

export function makeTimelineEntry({ id, at, kind, provenance = PROVENANCE.SYNTHETIC, label, sequenceHint = null }) {
  if (!at) throw new Error("timeline entries require a timestamp");
  return Object.freeze({ id, at, kind, provenance, label, sequenceHint });
}

/**
 * Orders entries by timestamp. Returns the ordering plus an explicit statement
 * of its limitation; ties are preserved in input order and reported.
 */
export function orderTimeline(entries) {
  const sorted = entries.map((entry, index) => ({ entry, index }))
    .sort((a, b) => {
      const delta = Date.parse(a.entry.at) - Date.parse(b.entry.at);
      if (delta !== 0) return delta;
      return a.index - b.index;
    })
    .map(({ entry }) => entry);
  const tied = [];
  for (let i = 1; i < sorted.length; i += 1) {
    if (sorted[i].at === sorted[i - 1].at) tied.push([sorted[i - 1].id, sorted[i].id]);
  }
  return Object.freeze({
    entries: Object.freeze(sorted),
    tied,
    limitation: "Ordering reflects timestamps on client-visible operation records only. Ingest-side, device-side and backend-internal events are not represented, so this is not a complete or authoritative event history."
  });
}

export function provenanceLabel(provenance) {
  switch (provenance) {
    case PROVENANCE.SYNTHETIC: return "synthetic fixture";
    case PROVENANCE.FIXTURE: return "fixture record";
    case PROVENANCE.UNVERIFIED: return "unverified";
    case PROVENANCE.DEVICE: return "device-reported";
    case PROVENANCE.DERIVED: return "derived";
    default: return "unclassified";
  }
}
