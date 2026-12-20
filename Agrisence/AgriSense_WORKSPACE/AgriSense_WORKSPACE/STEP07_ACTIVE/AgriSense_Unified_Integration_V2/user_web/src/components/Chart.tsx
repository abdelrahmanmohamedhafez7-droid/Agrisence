import { useId } from "react";

/**
 * A time-series chart drawn from accepted readings only.
 *
 * Three rules hold it together, and each is visible in the code:
 *
 * 1. **A gap is a gap.** Points whose spacing is more than twice the farm's own cadence are
 *    not joined: the line breaks, and the break is labelled. Joining them would draw a
 *    measurement the farm never made.
 * 2. **The axis is the data's own axis.** The window is the one that was asked for and the
 *    domain echoes; there is no padding, no smoothing and no projected endpoint.
 * 3. **The chart is not the only way to read it.** A `<table>` of the same points is
 *    available to a screen reader, and the figure carries a text summary of the range,
 *    the count and the gap.
 *
 * Motion is limited to a one-off stroke draw and is disabled under
 * `prefers-reduced-motion`.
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
  tone?: "air" | "humidity" | "light" | "co2" | "outdoor";
  height?: number;
  /** Words the interface already owns; the component never invents a sentence. */
  messages: {
    empty: string;
    summary: string;
    gap: string;
    tableCaption: string;
    time: string;
    value: string;
  };
};

const WIDTH = 720;
const PAD = { top: 14, right: 12, bottom: 22, left: 44 };

function formatValue(value: number, unit: string): string {
  const rounded = Math.abs(value) >= 100 ? Math.round(value) : Math.round(value * 10) / 10;
  return unit ? `${rounded} ${unit}` : String(rounded);
}

export function Chart({ points, start, end, unit, label, cadenceMs, tone = "air",
                        height = 180, messages }: ChartProps) {
  const titleId = useId();
  const descId = useId();

  const usable = points.filter((point) => point.t >= start && point.t <= end);
  const present = usable.filter((point): point is { t: number; v: number } =>
    point.v !== null && Number.isFinite(point.v));

  if (present.length === 0) {
    return (
      <p className="chart-empty" role="note">{messages.empty}</p>
    );
  }

  const values = present.map((point) => point.v);
  let min = Math.min(...values);
  let max = Math.max(...values);
  if (min === max) {
    // A flat line is a fact, not a reason to divide by zero. Give it a visible band.
    const span = Math.max(Math.abs(min) * 0.02, 0.5);
    min -= span;
    max += span;
  }

  const spanMs = Math.max(end - start, 1);
  const innerW = WIDTH - PAD.left - PAD.right;
  const innerH = height - PAD.top - PAD.bottom;
  const x = (t: number) => PAD.left + ((t - start) / spanMs) * innerW;
  const y = (v: number) => PAD.top + innerH - ((v - min) / (max - min)) * innerH;

  // Break the path where the farm went quiet: a break threshold is the cadence the domain
  // reported, doubled, and nothing else.
  const breakAt = cadenceMs === null ? null : cadenceMs * 2;
  const segments: { t: number; v: number }[][] = [];
  let current: { t: number; v: number }[] = [];
  let gaps: { from: number; to: number; seconds: number }[] = [];
  for (const point of present) {
    const previous = current.length ? current[current.length - 1] : null;
    if (previous && breakAt !== null && point.t - previous.t > breakAt) {
      if (current.length > 1) segments.push(current);
      else if (current.length === 1) segments.push(current);
      gaps.push({ from: previous.t, to: point.t,
                  seconds: Math.round((point.t - previous.t) / 1000) });
      current = [];
    }
    current.push(point);
  }
  if (current.length) segments.push(current);

  const largestGap = gaps.reduce((worst, gap) => (gap.seconds > worst ? gap.seconds : worst), 0);
  const summary = messages.summary
    .replace("{min}", formatValue(Math.min(...values), unit))
    .replace("{max}", formatValue(Math.max(...values), unit))
    .replace("{count}", String(present.length))
    .replace("{gap}", largestGap ? messages.gap.replace("{seconds}", String(largestGap)) : "");

  const showDots = present.length <= 96;
  const pathFor = (segment: { t: number; v: number }[]) => segment
    .map((point, index) => `${index === 0 ? "M" : "L"}${x(point.t).toFixed(1)},${y(point.v).toFixed(1)}`)
    .join(" ");

  return (
    <figure className="chart" data-tone={tone}>
      <svg viewBox={`0 0 ${WIDTH} ${height}`} role="img" aria-labelledby={`${titleId} ${descId}`}
           preserveAspectRatio="none" className="chart-svg">
        <title id={titleId}>{label}</title>
        <desc id={descId}>{summary}</desc>

        {[0, 0.5, 1].map((fraction) => {
          const value = min + (max - min) * (1 - fraction);
          const lineY = PAD.top + innerH * fraction;
          return (
            <g key={fraction}>
              <line className="chart-grid" x1={PAD.left} x2={WIDTH - PAD.right}
                    y1={lineY} y2={lineY} />
              <text className="chart-tick" x={PAD.left - 6} y={lineY + 4} textAnchor="end">
                {formatValue(value, "")}
              </text>
            </g>
          );
        })}

        {gaps.map((gap, index) => (
          <g key={`gap-${index}`}>
            <rect className="chart-gap" x={x(gap.from)} y={PAD.top}
                  width={Math.max(x(gap.to) - x(gap.from), 1)} height={innerH} />
          </g>
        ))}

        {segments.map((segment, index) => (
          <path key={`segment-${index}`} className="chart-line"
                d={pathFor(segment)} fill="none" strokeWidth="2" />
        ))}

        {showDots ? present.map((point) => (
          <circle key={`${point.t}`} className="chart-dot" cx={x(point.t)} cy={y(point.v)} r="2.5" />
        )) : null}

        <text className="chart-tick" x={PAD.left} y={height - 6} textAnchor="start">
          {new Date(start).toISOString().slice(11, 16)}
        </text>
        <text className="chart-tick" x={WIDTH - PAD.right} y={height - 6} textAnchor="end">
          {new Date(end).toISOString().slice(11, 16)}
        </text>
      </svg>

      <figcaption className="chart-foot">
        <span>{summary}</span>
        <details className="chart-table">
          <summary>{messages.tableCaption}</summary>
          <table>
            <caption className="visually-hidden">{label}</caption>
            <thead>
              <tr><th scope="col">{messages.time}</th><th scope="col">{messages.value}</th></tr>
            </thead>
            <tbody>
              {present.slice(-60).map((point) => (
                <tr key={point.t}>
                  <td>{new Date(point.t).toISOString().slice(11, 19)}</td>
                  <td>{formatValue(point.v, unit)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      </figcaption>
    </figure>
  );
}
