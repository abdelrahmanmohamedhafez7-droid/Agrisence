import type { ObservationPoint } from "../api/contract";
import type { MessageKey } from "../i18n/catalogue";
import { useI18n } from "../i18n/I18nProvider";
import { sourceOf } from "../state/history";
import type { Reading, Source } from "../state/history";

/**
 * The measured values, as the farm names them, with a word for each and the look of its line. The
 * unit is used when a reading does not carry its own; the farm never confirmed one for the vents.
 */
export const FEATURES: { feature: string; label: MessageKey; unit: string; kind: string }[] = [
  { feature: "Tair", label: "dash.metric.air", unit: "°C", kind: "air" },
  { feature: "Rhair", label: "dash.metric.humidity", unit: "%RH", kind: "humidity" },
  { feature: "CO2air", label: "dash.metric.co2", unit: "ppm", kind: "co2" },
  { feature: "Iglob", label: "dash.metric.light", unit: "W/m²", kind: "light" },
  { feature: "Tout", label: "dash.metric.outdoorTemp", unit: "°C", kind: "air" },
  { feature: "Rhout", label: "dash.metric.outdoorHumidity", unit: "%RH", kind: "humidity" },
  { feature: "Windsp", label: "dash.metric.wind", unit: "m/s", kind: "co2" },
  { feature: "Rain", label: "dash.metric.rain", unit: "mm", kind: "humidity" },
  { feature: "VentLee", label: "dash.metric.ventLee", unit: "", kind: "light" },
  { feature: "Ventwind", label: "dash.metric.ventWind", unit: "", kind: "light" }
];
export const SOURCE_LABEL: Record<Source, MessageKey> = {
  field: "dash.source.field", synthetic: "dash.source.synthetic", external: "dash.source.external", unspecified: "dash.source.unspecified"
};
/** Written left to right in both languages: a unit is a symbol, not a word. */
export const unitText = (unit: string) => (unit ? `\u2066${unit}\u2069` : "");
/** A value without a unit leaves no space where one would stand. */
const tidy = (text: string) => text.replace(/ +(?=[,،]|$)/g, "");

export type Series = { id: string; feature: string; kind: string; label: MessageKey | null; unit: string; source: Source; readings: Reading[] };

/** One series for one value, one unit and one source: example data never shares a line with a sensor's. */
export function seriesOf(points: readonly ObservationPoint[]): Series[] {
  const all = new Map<string, Series>();
  for (const point of points) {
    for (const [feature, v] of Object.entries(point.values ?? {})) {
      if (typeof v !== "number" || !Number.isFinite(v)) continue;
      const known = FEATURES.find((entry) => entry.feature === feature);
      const unit = point.units?.[feature] ?? known?.unit ?? "";
      const source = sourceOf({ ...point, provenance: point.provenance ?? {} }, feature);
      const id = `${feature}|${unit}|${source}`;
      const series = all.get(id) ?? { id, feature, kind: known?.kind ?? "air", label: known?.label ?? null, unit, source, readings: [] };
      series.readings.push({ t: Date.parse(point.observedAtUtc), v, unit, source });
      all.set(id, series);
    }
  }
  const order = (entry: Series) => { const at = FEATURES.findIndex((row) => row.feature === entry.feature); return at < 0 ? FEATURES.length : at; };
  return [...all.values()].sort((one, two) => order(one) - order(two) || one.id.localeCompare(two.id));
}

const WIDTH = 640, HEIGHT = 96, PAD = 6;

/**
 * The line of one series, broken where the farm sent nothing. A month of readings has more points
 * than the paper has dots, so each column keeps its first, lowest, highest and last reading: no
 * peak is lost and nothing is averaged.
 */
export function pathOf(readings: readonly Reading[], start: number, end: number, usual: number): string {
  let low = Infinity, high = -Infinity;
  for (const { v } of readings) { low = Math.min(low, v); high = Math.max(high, v); }
  const x = (at: number) => PAD + ((at - start) / Math.max(1, end - start)) * (WIDTH - PAD * 2);
  const y = (value: number) => (high === low ? HEIGHT / 2 : HEIGHT - PAD - ((value - low) / (high - low)) * (HEIGHT - PAD * 2));
  let path = "";
  let column: Reading[] = [];
  let joined = false;
  const flush = () => {
    if (!column.length) return;
    let least = column[0]!, most = column[0]!;
    for (const entry of column) { if (entry.v < least.v) least = entry; if (entry.v > most.v) most = entry; }
    const keep = [...new Set([column[0]!, least, most, column[column.length - 1]!])].sort((one, two) => one.t - two.t);
    for (const entry of keep) {
      // A lone reading is a dot: a zero-length line with round ends.
      path += `${joined ? "L" : "M"}${x(entry.t).toFixed(1)},${y(entry.v).toFixed(1)}${joined ? "" : " h0.01"} `;
      joined = true;
    }
    column = [];
  };
  let before: Reading | null = null;
  for (const reading of readings) {
    if (before && reading.t - before.t > usual) { flush(); joined = false; }
    else if (column.length && Math.floor(x(reading.t)) !== Math.floor(x(column[0]!.t))) flush();
    column.push(reading);
    before = reading;
  }
  flush();
  return path;
}

/** Each series with its range, its newest value, its source, and its own line on its own scale. */
export function SeriesTable({ series, span, usual, when }: {
  series: Series[]; span: { from: string; to: string }; usual: number; when: (value: string) => string;
}) {
  const { t, formatNumber } = useI18n();
  const start = Date.parse(span.from), end = Date.parse(span.to);
  const number = (value: number) => formatNumber(value, { maximumFractionDigits: 1 });
  const rows = series.map((entry) => {
    const values = entry.readings.map((reading) => reading.v);
    return { ...entry, name: entry.label ? t(entry.label) : entry.feature, last: entry.readings[entry.readings.length - 1]!,
             low: values.reduce((one, two) => Math.min(one, two)), high: values.reduce((one, two) => Math.max(one, two)) };
  });
  return (
    <>
      <table className="report-table">
        <thead><tr><th>{t("reports.sensors.what")}</th><th>{t("reports.sensors.lowhigh")}</th><th>{t("reports.sensors.newest")}</th>
          <th>{t("reports.sensors.count")}</th><th>{t("reports.sensors.source")}</th></tr></thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id}>
              <th scope="row">{row.name}</th>
              <td>{tidy(t("reports.sensors.range", { low: number(row.low), high: number(row.high), unit: unitText(row.unit) }))}</td>
              <td>{tidy(t("reports.sensors.newestAt", { value: number(row.last.v), unit: unitText(row.unit), at: when(new Date(row.last.t).toISOString()) }))}</td>
              <td>{formatNumber(row.readings.length)}</td>
              <td>{t(SOURCE_LABEL[row.source])}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="report-charts">
        {rows.map((row) => (
          <figure key={row.id} className="report-figure">
            <figcaption><strong>{row.name}</strong> {unitText(row.unit)}{row.source === "field" ? "" : ` · ${t(SOURCE_LABEL[row.source])}`}</figcaption>
            {/* Time runs left to right in both languages, as on every chart of the notebook. */}
            <div className="report-axis" dir="ltr">
              <span className="report-scale" aria-hidden="true"><span>{number(row.high)}</span>{row.high === row.low ? null : <span>{number(row.low)}</span>}</span>
              <svg className="report-chart" viewBox={`0 0 ${WIDTH} ${HEIGHT}`} preserveAspectRatio="none" role="img" aria-label={t("reports.sensors.aria",
                { name: row.name, low: number(row.low), high: number(row.high), unit: row.unit, from: when(span.from), to: when(span.to) })}>
                <path data-line={row.kind} d={pathOf(row.readings, start, end, usual)} fill="none" vectorEffect="non-scaling-stroke" />
              </svg>
              <span className="report-times" aria-hidden="true"><bdi>{when(span.from)}</bdi><bdi>{when(span.to)}</bdi></span>
            </div>
          </figure>
        ))}
      </div>
    </>
  );
}
