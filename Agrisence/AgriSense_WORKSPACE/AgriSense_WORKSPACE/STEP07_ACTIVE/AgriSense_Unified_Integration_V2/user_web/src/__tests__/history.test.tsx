import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { api } from "../api/client";
import type { ObservationPoint } from "../api/contract";
import { Chart } from "../components/Chart";
import { I18nProvider } from "../i18n/I18nProvider";
import { changeOf, orderReadings, readingsOf } from "../state/history";

/** UX-R3 B: the chart and its table say what was recorded, and nothing else. */
const BASE = Date.parse("2026-12-14T08:00:00Z");
const row = (minute: number, value: number | null, more: Partial<ObservationPoint> = {}): ObservationPoint => ({
  observationId: `o-${minute}-${more.sequence ?? 0}`, observedAtUtc: new Date(BASE + minute * 60_000).toISOString(), receivedAtUtc: null, sequence: minute,
  origin: "field_sensor", values: value === null ? {} : { Tair: value }, units: { Tair: "°C" }, provenance: { Tair: "field_sensor" }, ...more } as ObservationPoint);
const chart = (rows: ObservationPoint[], more: Partial<Parameters<typeof Chart>[0]> = {}) => {
  const readings = readingsOf(orderReadings(rows), "Tair", "°C");
  return <I18nProvider><Chart points={readings} start={BASE - 3_600_000} end={BASE + 2 * 3_600_000} unit={readings.at(-1)?.unit ?? "°C"} label="Air temperature"
    timeZone="Africa/Cairo" cadenceMs={300_000} emptyText="nothing" {...more} /></I18nProvider>;
};
const lines = () => [...document.querySelectorAll(".chart-line")].map((path) => path.getAttribute("d")!);
const table = () => { fireEvent(document.querySelector("details")!, new Event("toggle")); return screen.getByRole("table"); };
const openTable = () => { document.querySelector("details")!.open = true; return table(); };

beforeEach(() => window.localStorage.setItem("agrisense.notebook.locale", "en"));
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("putting readings in order", () => {
  it("draws time forwards, once per instant, whatever order the rows came in", () => {
    render(chart([row(10, 22), row(0, 20), row(5, 21), row(5, 21, { observationId: "again" })]));
    const xs = lines()[0]!.match(/[ML]([\d.]+)/g)!.map((part) => Number(part.slice(1)));
    expect(xs).toHaveLength(3);
    expect([...xs].sort((a, b) => a - b)).toEqual(xs);
  });
  it("keeps the row recorded last when one instant was recorded twice", () => {
    expect(orderReadings([row(5, 21, { sequence: 9 }), row(5, 99, { sequence: 3 })]).map((point) => point.values.Tair)).toEqual([21]);
  });
  it("keeps a real zero and leaves a missing value out", () => {
    render(chart([row(0, 0), row(5, null), row(10, 0)]));
    const rows = within(openTable()).getAllByRole("row").slice(1);
    expect(rows).toHaveLength(2);
    expect(rows[0]!.textContent).toContain("0 °C");
  });
});

describe("what one line may join", () => {
  it("breaks where the farm went quiet, and the table says so", () => {
    render(chart([row(0, 20), row(5, 21), row(50, 22), row(55, 23)]));
    expect(lines()).toHaveLength(2);
    expect(within(openTable()).getByText("No readings for 45 minutes")).toBeTruthy();
  });
  it("never draws a value in another unit on this axis", () => {
    const old = { units: { Tair: "°F" } };
    render(chart([row(0, 68, old), row(5, 69, old), row(10, 21), row(15, 22)]));
    expect(document.querySelector(".chart-foot")!.textContent).toMatch(/Lowest 21 °C, highest 22 °C/);
    expect(document.querySelector(".chart-foot")!.textContent).toMatch(/another unit.*2/);
    expect(openTable().textContent).toContain("68 °F");
  });
  it("does not join a demonstration value to a sensor's", () => {
    const demo = { origin: "synthetic_demo" } as Partial<ObservationPoint>;
    render(chart([row(0, 20, demo), row(5, 21, demo), row(10, 22), row(15, 23)]));
    expect(lines()).toHaveLength(2);
    expect(openTable().textContent).toContain("Demonstration data (synthetic)");
  });
});

describe("reading the chart", () => {
  it("keeps the chosen reading when a new one arrives", () => {
    const first = [row(0, 20), row(5, 21), row(10, 22)];
    const view = render(chart(first));
    fireEvent.change(screen.getByRole("slider"), { target: { value: "1" } });
    expect(document.querySelector(".chart-read")!.textContent).toContain("21 °C");
    view.rerender(chart([...first, row(15, 23)], { start: BASE - 3_540_000, end: BASE + 7_260_000 }));
    expect(document.querySelector(".chart-read")!.textContent).toContain("21 °C");
  });
  it("marks where a new day begins on the farm, not in UTC", () => {
    render(chart([row(12 * 60, 20), row(12 * 60 + 5, 21)], { start: BASE, end: BASE + 86_400_000 }));
    // Midnight in Cairo is 22:00 UTC: fourteen of the twenty-four hours in.
    const at = Number(document.querySelector(".chart-day")!.getAttribute("x1"));
    expect(document.querySelectorAll(".chart-day")).toHaveLength(1);
    expect((at - 52) / (720 - 52 - 18)).toBeCloseTo(14 / 24, 2);
    expect(document.querySelector(".chart-foot")!.textContent).toMatch(/Egypt/);
  });
});

describe("comparing two readings", () => {
  const of = (rows: ObservationPoint[]) => changeOf(readingsOf(rows, "Tair", "°C"));
  it("compares with the reading from about an hour before", () => {
    expect(of([row(0, 20), row(30, 30), row(60, 21.5)])).toEqual({ by: 1.5, since: BASE });
  });
  it.each([
    ["nothing was recorded then", [row(0, 20), row(120, 21)]],
    ["the unit changed", [row(0, 68, { units: { Tair: "°F" } }), row(60, 21)]],
    ["the source changed", [row(0, 20, { origin: "synthetic_demo" }), row(60, 21)]],
    ["there is one reading", [row(60, 21)]]
  ])("says nothing when %s", (_, rows) => { expect(of(rows as ObservationPoint[])).toBeNull(); });
});

describe("a range longer than one answer", () => {
  const serve = (total: number) => {
    const all = Array.from({ length: total }, (_, index) => row(index, 20 + (index % 5), { sequence: index }));
    vi.stubGlobal("fetch", vi.fn(async (input: string) => {
      const url = new URL(input, "http://x");
      const from = url.searchParams.get("start");
      const points = all.filter((point) => !from || point.observedAtUtc >= from).slice(0, 2000);
      const ageSeconds = (total * 60_000 - (Date.parse(points.at(-1)!.observedAtUtc) - BASE)) / 1000;
      return new Response(JSON.stringify({ points, count: points.length, window: { startUtc: all[0]!.observedAtUtc, endUtc: all.at(-1)!.observedAtUtc },
        freshness: { state: ageSeconds > 600 ? "STALE" : "FRESH", ageSeconds, expectedIntervalSeconds: 300, ageReadings: 0 }, irregular: false, largestGapSeconds: 60 }));
    }));
  };
  it("takes the age from the newest row, not from the last row of the first answer", async () => {
    serve(2500);
    const result = await api.observations({ farm: "farm-a", plot: "plot-1" }, 168);
    expect(result.state === "ok" && [result.data.points.length, result.data.freshness.state]).toEqual([2500, "FRESH"]);
    expect(result.state === "ok" && result.data.readTo).toBeUndefined();
  });
  it("says so when the newest rows could not be read", async () => {
    serve(12_000);
    const result = await api.observations({ farm: "farm-a", plot: "plot-1" }, 168);
    if (result.state !== "ok") throw new Error("no answer");
    expect(result.data.readTo).toBe(result.data.points.at(-1)!.observedAtUtc);
  });
});
