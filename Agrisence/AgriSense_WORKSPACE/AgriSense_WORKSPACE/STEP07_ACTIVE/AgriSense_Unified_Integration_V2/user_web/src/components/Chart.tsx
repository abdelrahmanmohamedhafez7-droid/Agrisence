import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { useI18n } from "../i18n/I18nProvider";
import { INTL_LOCALE } from "../i18n/catalogue";

/**
 * A time-series chart drawn from accepted readings only.
 *
 * Three rules hold it together, and each is visible in the code:
 *
 * 1. **A gap is a gap.** Points whose spacing is more than twice the farm's own cadence are
 *    not joined: the line breaks, and the break is labelled. Joining them would draw a
 *    measurement the farm never made.
 * 2. **The axis is the data's own axis.** The window is the one that was asked for and the
 *    domain echoes; there is no smoothing and no projected endpoint.
 * 3. **The chart is not the only way to read it.** Every point is reachable with a labelled
 *    slider (keyboard, touch or mouse) and in a table, and the range is written as a sentence.
 *
 * Time runs left to right in both languages, as an axis; the slider follows the same way.
 */
export type ChartPoint = { t: number; v: number | null };

export type ChartProps = {
  points: ChartPoint[];
  /** The window the farm answered for, in epoch milliseconds. */
  start: number;
  end: number;
  unit: string;
  label: string;
  /** Expected spacing between readings, in milliseconds — the break threshold. */
  cadenceMs: number | null;
  /** The place's own timezone; the reader's is used, and named, when the farm has none. */
  timeZone?: string | null;
  tone?: "air" | "humidity" | "light" | "co2" | "outdoor";
  height?: number;
  emptyText: string;
};

const PAD = { top: 18, right: 18, bottom: 30, left: 52 };

export function useDuration(): (seconds: number | null) => string {
  const { t, formatNumber } = useI18n();
  return (seconds) => {
    if (seconds === null) return "—";
    if (seconds < 120) return t("dur.seconds", { count: formatNumber(Math.round(seconds)) });
    if (seconds < 7200) return t("dur.minutes", { count: formatNumber(Math.round(seconds / 60)) });
    if (seconds < 172800) return t("dur.hours", { count: formatNumber(Math.round(seconds / 3600)) });
    return t("dur.days", { count: formatNumber(Math.round(seconds / 86400)) });
  };
}

/** A zone the browser knows, or its own: a misspelt record must not blank the chart. */
export function usableZone(zone: string | null | undefined): string {
  const own = Intl.DateTimeFormat().resolvedOptions().timeZone;
  if (!zone) return own;
  try { new Intl.DateTimeFormat("en", { timeZone: zone }); return zone; } catch { return own; }
}

/** Round steps an eye can count, never a stretched or padded claim about the data. */
function ticks(min: number, max: number): number[] {
  const raw = (max - min) / 3;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * power).find((value) => value >= raw) ?? raw;
  const out: number[] = [];
  for (let value = Math.floor(min / step) * step; value < max + step * 0.999; value += step) {
    out.push(Number(value.toFixed(6)));
  }
  return out;
}

export function Chart({ points, start, end, unit, label, cadenceMs, timeZone, tone = "air",
                        height = 260, emptyText }: ChartProps) {
  const { t, locale, formatNumber } = useI18n();
  const duration = useDuration();
  const titleId = useId();
  const descId = useId();
  const sliderId = useId();
  const [width, setWidth] = useState(720);
  const [picked, setPicked] = useState<number | null>(null);
  const [tableOpen, setTableOpen] = useState(false);

  const present = useMemo(() => points.filter((point): point is { t: number; v: number } =>
    point.t >= start && point.t <= end && point.v !== null && Number.isFinite(point.v)),
  [points, start, end]);

  useEffect(() => { setPicked(null); }, [label, start]);

  // Drawn at the size it is shown, so its text is never stretched. The callback follows the
  // element itself: measured before the first paint, and again whenever a new one takes its place.
  const shell = useRef<HTMLDivElement | null>(null);
  const observer = useRef<ResizeObserver | null>(null);
  const box = useCallback((node: HTMLDivElement | null) => {
    observer.current?.disconnect();
    observer.current = null;
    shell.current = node;
    if (!node) return;
    const measure = () => { if (node.clientWidth > 0) setWidth(node.clientWidth); };
    measure();
    if (typeof ResizeObserver === "undefined") return;
    observer.current = new ResizeObserver(measure);
    observer.current.observe(node);
  }, []);

  const zone = usableZone(timeZone);
  const days = end - start > 26 * 3_600_000;
  const clock = useMemo(() => new Intl.DateTimeFormat(INTL_LOCALE[locale],
    { hour: "2-digit", minute: "2-digit", timeZone: zone }), [locale, zone]);
  const calendar = useMemo(() => new Intl.DateTimeFormat(INTL_LOCALE[locale],
    { day: "numeric", month: "short", timeZone: zone }), [locale, zone]);
  const full = (time: number) =>
    `${calendar.format(time)}${locale === "ar" ? "،" : ","} ${clock.format(time)}`;

  if (present.length === 0) return <p className="chart-empty" role="note">{emptyText}</p>;

  const say = (value: number) => `${formatNumber(value, {
    maximumFractionDigits: Math.abs(value) >= 100 ? 0 : 1 })}${unit ? ` ${unit}` : ""}`;

  const values = present.map((point) => point.v);
  const low = Math.min(...values);
  const high = Math.max(...values);
  // A flat line is a fact, not a reason to divide by zero. Give it a visible band.
  const spread = high === low ? Math.max(Math.abs(low) * 0.02, 0.5) : 0;
  const scale = ticks(low - spread, high + spread);
  const min = scale[0]!;
  const max = scale[scale.length - 1]!;

  const spanMs = Math.max(end - start, 1);
  const innerW = Math.max(width - PAD.left - PAD.right, 40);
  const innerH = height - PAD.top - PAD.bottom;
  const x = (time: number) => PAD.left + ((time - start) / spanMs) * innerW;
  const y = (value: number) => PAD.top + innerH - ((value - min) / (max - min)) * innerH;

  // Break the path where the farm went quiet: the threshold is the cadence the domain
  // reported, doubled, and nothing else.
  const breakAt = cadenceMs === null ? null : cadenceMs * 2;
  const segments: { t: number; v: number }[][] = [];
  const gaps: { from: number; to: number }[] = [];
  let current: { t: number; v: number }[] = [];
  for (const point of present) {
    const previous = current[current.length - 1];
    if (previous && breakAt !== null && point.t - previous.t > breakAt) {
      segments.push(current);
      gaps.push({ from: previous.t, to: point.t });
      current = [];
    }
    current.push(point);
  }
  if (current.length) segments.push(current);
  const longest = gaps.reduce((worst, gap) => Math.max(worst, gap.to - gap.from), 0);

  const line = (segment: { t: number; v: number }[]) => segment
    .map((point, index) => `${index ? "L" : "M"}${x(point.t).toFixed(1)},${y(point.v).toFixed(1)}`)
    .join("");
  const area = (segment: { t: number; v: number }[]) => `${line(segment)}L${
    x(segment[segment.length - 1]!.t).toFixed(1)},${PAD.top + innerH}L${
    x(segment[0]!.t).toFixed(1)},${PAD.top + innerH}Z`;

  // Over several days a tick is a whole day, so no date is written twice.
  const wholeDays = Math.round(spanMs / 86_400_000);
  const columns = days
    ? (innerW / wholeDays > 58 ? wholeDays : Math.max(1, Math.floor(wholeDays / 2)))
    : Math.max(2, Math.min(6, Math.floor(innerW / 110)));
  const times = Array.from({ length: columns + 1 }, (_, index) => start + (spanMs * index) / columns);

  const index = Math.min(picked ?? present.length - 1, present.length - 1);
  const shown = present[index]!;
  const nearest = (clientX: number) => {
    const area = shell.current?.getBoundingClientRect();
    if (!area) return;
    const at = start + ((clientX - area.left - PAD.left) / innerW) * spanMs;
    let best = 0;
    for (let i = 1; i < present.length; i += 1) {
      if (Math.abs(present[i]!.t - at) < Math.abs(present[best]!.t - at)) best = i;
    }
    setPicked(best);
  };

  const sentence = [
    t("chart.range", { min: say(low), max: say(high), count: formatNumber(present.length) }),
    gaps.length ? t("chart.gaps", { count: formatNumber(gaps.length),
                                    duration: duration(longest / 1000) }) : "",
    t("chart.times", { zone: zone.replace(/_/g, " ") })
  ].filter(Boolean).join(" ");

  return (
    <figure className="chart" data-tone={tone}>
      <p className="chart-read">
        <strong><bdi>{say(shown.v)}</bdi></strong> <span>{full(shown.t)}</span>
      </p>
      <div ref={box} className="chart-box" dir="ltr">
        <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img"
             aria-labelledby={`${titleId} ${descId}`} className="chart-svg" style={{ blockSize: height }}
             onPointerMove={(event) => nearest(event.clientX)}
             onPointerDown={(event) => nearest(event.clientX)}>
          <title id={titleId}>{label}</title>
          <desc id={descId}>{sentence}</desc>

          {scale.map((value) => (
            <g key={value}>
              <line className="chart-grid" x1={PAD.left} x2={width - PAD.right} y1={y(value)} y2={y(value)} />
              <text className="chart-tick" x={PAD.left - 10} y={y(value) + 4} textAnchor="end">
                {formatNumber(value, { maximumFractionDigits: 1 })}
              </text>
            </g>
          ))}

          {gaps.map((gap) => {
            const wide = x(gap.to) - x(gap.from);
            return (
              <g key={gap.from}>
                <rect className="chart-gap" x={x(gap.from)} y={PAD.top} width={Math.max(wide, 1)} height={innerH} />
                {wide > 90 ? (
                  <text className="chart-tick" x={x(gap.from) + wide / 2} y={PAD.top + 16} textAnchor="middle">
                    {t("chart.gapLabel")}
                  </text>
                ) : null}
              </g>
            );
          })}

          {segments.map((segment) => (
            <g key={segment[0]!.t}>
              {segment.length > 1 ? <path className="chart-area" d={area(segment)} /> : null}
              {segment.length > 1 ? <path className="chart-line" d={line(segment)} />
                : <circle className="chart-lone" cx={x(segment[0]!.t)} cy={y(segment[0]!.v)} r="3" />}
            </g>
          ))}

          <line className="chart-cursor" x1={x(shown.t)} x2={x(shown.t)} y1={PAD.top} y2={PAD.top + innerH} />
          <circle className="chart-dot" cx={x(shown.t)} cy={y(shown.v)} r="6" />

          {times.map((time, position) => (
            <text key={time} className="chart-tick" x={x(time)} y={height - 8}
                  textAnchor={position === 0 ? "start" : position === columns ? "end" : "middle"}>
              {days ? calendar.format(time) : clock.format(time)}
            </text>
          ))}
        </svg>
      </div>

      <label className="sr-only" htmlFor={sliderId}>{t("chart.move")}</label>
      <input id={sliderId} className="range range--chart" type="range" dir="ltr" min={0}
             max={present.length - 1} step={1} value={index}
             aria-valuetext={`${say(shown.v)}, ${full(shown.t)}`}
             style={{ marginInlineStart: PAD.left - 11, inlineSize: `calc(100% - ${PAD.left + PAD.right - 22}px)` }}
             onChange={(event) => setPicked(Number(event.target.value))} />

      <figcaption className="chart-foot">{sentence}</figcaption>
      <details className="chart-table" onToggle={(event) => setTableOpen(event.currentTarget.open)}>
        <summary>{t("chart.showTable")}</summary>
        {tableOpen ? (
          <div className="chart-scroll" tabIndex={0} role="region"
               aria-label={t("chart.table", { label, count: formatNumber(present.length) })}>
            <table>
              <caption>{t("chart.table", { label, count: formatNumber(present.length) })}</caption>
              <thead>
                <tr><th scope="col">{t("dash.chart.time")}</th><th scope="col">{t("dash.chart.value")}</th></tr>
              </thead>
              <tbody>
                {[...present].reverse().map((point) => (
                  <tr key={point.t}><td>{full(point.t)}</td><td><bdi>{say(point.v)}</bdi></td></tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </details>
    </figure>
  );
}
