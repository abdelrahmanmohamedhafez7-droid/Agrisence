/**
 * One reading of one plot's pump and roof windows, for a page that acts on it (UX-R6).
 *
 * The picture, the cards and the buttons are all given this one reading, so they cannot disagree
 * and are never of a different age. An act does not change it by itself: the farm's answer to the
 * act is put in, the plot is read again at once, and what an answer leaves open is unknown until
 * that reading arrives.
 */
import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { IrrigationStatusView, PumpOperationView, VentilationStatusView, VentOperationView } from "../api/contract";
import { useReads } from "./live";
import type { Slot } from "./live";
import { pumpFact, pumpOpen, windowFact, windowMoving } from "./plotFacts";
import type { PumpFact, WindowFact } from "./plotFacts";

type Plot = { irrigation: IrrigationStatusView; ventA: VentilationStatusView; ventB: VentilationStatusView };
export type WindowId = "a" | "b";
const PART = { a: "ventA", b: "ventB" } as const;

export type PlotRecord = {
  water: Slot<IrrigationStatusView> | undefined;
  windows: Record<WindowId, Slot<VentilationStatusView> | undefined>;
  pumping: PumpFact;
  /** Null where the plot has no roof windows. */
  vents: Record<WindowId, WindowFact> | null;
  /** The oldest answer on screen, so everything shown is at least this new. Null while one is missing. */
  readAt: number | null;
  /** The newest check did not bring everything. */
  missed: boolean;
  checking: boolean;
  /** How many checks a person asked for have ended. */
  checked: number;
  check: () => void;
  /** The farm's own answer to a step, or null when it gave none. Then the plot is read again. */
  tellPump: (operation: PumpOperationView | null) => void;
  /** A step on the pump got no answer: what was read before it no longer holds. */
  losePump: () => void;
  tellWindow: (id: WindowId, operation: VentOperationView | null) => void;
};

const OVER = new Set(["cancelled", "failed", "expired"]);

/** `id` is the account and the place. Nothing read under another one is ever returned. */
export function usePlotRecord(id: string, farm: string, plot: string, roof: boolean): PlotRecord {
  const place = { farm, plot };
  const [active, setActive] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const pace = { id: "", every: active ? 5_000 : 15_000, within: 8_000 };
  const { slots, check, checking, checked, amend, doubt } = useReads<Plot>(id, {
    irrigation: { ...pace, read: (signal) => api.irrigationStatus(place, signal) },
    ventA: roof ? { ...pace, read: (signal) => api.ventilationStatus(place, "a", signal) } : null,
    ventB: roof ? { ...pace, read: (signal) => api.ventilationStatus(place, "b", signal) } : null
  });
  const busy = pumpOpen(slots.irrigation?.data) || windowMoving(slots.ventA?.data) || windowMoving(slots.ventB?.data);
  useEffect(() => { setActive(busy); }, [busy]);
  // An answer grows old while nobody presses anything, and an old one may not keep the water running.
  useEffect(() => {
    const tick = () => { if (!document.hidden) setNow(Date.now()); };
    const timer = window.setInterval(tick, busy ? 1_000 : 15_000);
    // What was read before the tab was left is already old when somebody comes back to it.
    document.addEventListener("visibilitychange", tick);
    return () => { window.clearInterval(timer); document.removeEventListener("visibilitychange", tick); };
  }, [busy]);

  const tellPump = useCallback((operation: PumpOperationView | null) => {
    if (!operation) doubt("irrigation");
    else amend("irrigation", (data) => ({ ...data, lastOperation: operation, readAtUtc: typeof operation.updatedAtUtc === "string" ? operation.updatedAtUtc : data.readAtUtc,
      history: (data.history ?? []).map((row) => (row.operationId === operation.operationId ? operation : row)) }));
    check();
  }, [amend, check, doubt]);
  const losePump = useCallback(() => { doubt("irrigation"); }, [doubt]);
  const tellWindow = useCallback((window: WindowId, operation: VentOperationView | null) => {
    // A confirmed movement has a new position that only the window's own record can tell.
    if (!operation || operation.status === "confirmed") doubt(PART[window]);
    else amend(PART[window], (data) => ({ ...data, activeOperation: OVER.has(operation.status ?? "") ? null : operation }));
    check();
  }, [amend, check, doubt]);

  const parts = roof ? [slots.irrigation, slots.ventA, slots.ventB] : [slots.irrigation];
  const time = Math.max(now, ...parts.map((slot) => slot?.readAt ?? 0));
  return {
    water: slots.irrigation, windows: { a: slots.ventA, b: slots.ventB },
    pumping: pumpFact(slots.irrigation, time),
    vents: roof ? { a: windowFact(slots.ventA, time), b: windowFact(slots.ventB, time) } : null,
    readAt: parts.every((slot) => slot?.readAt) ? Math.min(...parts.map((slot) => slot!.readAt!)) : null,
    missed: parts.some((slot) => slot?.failure), checking, checked, check, tellPump, losePump, tellWindow
  };
}
