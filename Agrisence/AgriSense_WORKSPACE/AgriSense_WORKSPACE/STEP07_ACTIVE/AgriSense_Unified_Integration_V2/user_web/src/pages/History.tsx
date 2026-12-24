import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { JOURNEY_PRESETS } from "../api/contract";
import { useI18n } from "../i18n/I18nProvider";
import { INTL_LOCALE, alertFactKey } from "../i18n/catalogue";
import type { MessageKey } from "../i18n/catalogue";
import { cropName, leafName } from "../i18n/crops";
import { statusLabel } from "../i18n/status";
import { useSession } from "../state/Session";
import { readJourneysFor } from "../state/lastJourney";
import { isPractice, zoneName } from "../state/places";
import { dayOf, keepPeriod, periodIn } from "../state/period";
import { MOST_PHOTOS, gapsOf, plotOf, useRecords } from "../state/records";
import type { Gap, Records } from "../state/records";
import { CATEGORIES, timelineOf } from "../state/timeline";
import type { Category, Entry, Stage } from "../state/timeline";
import { FEATURES, SOURCE_LABEL, unitText } from "../components/Series";
import { PeriodForm } from "../components/PeriodForm";
import { StatusWord } from "../components/JourneyReading";
import { Button, Icons, PageHead, Pill, StatePanel } from "../components/ui";
import type { PillTone } from "../components/ui";
import { share, useScore } from "./Camera";
import { ChoosePlace } from "./Overview";
import { GAP_NAME, JOBS } from "./Reports";

/**
 * Everything recorded about one plot, in order. It is the same reading the report is written from,
 * arranged by time. Each entry says how far it got, where it came from and which season it is in;
 * a part that could not be read is named at the top and the rest stays.
 *
 * All of it comes from the farm except the crop answers, which only this browser tab holds. An
 * entry says which, and "nothing" is only said of a part that was read and is empty.
 */

const ICON: Record<Category, keyof typeof Icons> = {
  readings: "thermo", answers: "compass", seasons: "sprout", water: "droplet", windows: "wind", photos: "camera", alerts: "bell"
};
const TONE: Record<Stage, PillTone> = {
  noted: "muted", advice: "info", requested: "info", accepted: "info", running: "info", waiting: "warn", confirmed: "ok",
  uncertain: "warn", failed: "danger", cancelled: "muted", unknown: "warn", active: "danger", seen: "warn", solved: "ok"
};
/** What the farm was asked for to fill each kind. Answers were not asked of the farm. */
const PARTS: Record<Category, Gap["part"][]> = {
  readings: ["readings"], answers: [], seasons: ["seasons"], water: ["water"], windows: ["windowA", "windowB"], photos: ["photos"], alerts: ["alerts"]
};
const PAGE = 40;
/** A list left open in another tab is read again when its reader comes back, not before. */
const OLD_MS = 60_000;

export function HistoryPage() {
  const { scope, session } = useSession();
  if (!scope?.farm || scope.farm === "*" || !scope.plot) {
    return <ChoosePlace farm={scope?.farm && scope.farm !== "*" ? scope.farm : null} />;
  }
  const actor = session?.actor.id ?? null;
  return <History key={JSON.stringify([actor, scope.farm, scope.plot])} actor={actor} farm={scope.farm} plot={scope.plot} />;
}

function History({ actor, farm, plot }: { actor: string | null; farm: string; plot: string }) {
  const { t, locale } = useI18n();
  const { refresh } = useSession();
  const [period, setPeriod] = useState(() => periodIn(window.location.search));
  const [kind, setKind] = useState<Category | null>(null);
  const { records, reading, again } = useRecords(JSON.stringify([actor, farm, plot, period]), farm, plot, period, () => { void refresh(); });
  useEffect(() => { keepPeriod(period, null); }, [period]);
  const [zone, setZone] = useState<string>();
  useEffect(() => { if (records) setZone(records.zone); }, [records]);

  const readAt = records?.at;
  useEffect(() => {
    if (!readAt) return;
    const back = () => { if (document.visibilityState === "visible" && Date.now() - Date.parse(readAt) > OLD_MS) again(); };
    document.addEventListener("visibilitychange", back);
    return () => document.removeEventListener("visibilitychange", back);
  }, [readAt, again]);

  const plotRecord = records ? plotOf(records) : null;
  const place = records ? [...new Set([plotRecord?.label ?? plot,
    records.record.state === "ok" ? records.record.data?.label ?? farm : farm])].join(" · ") : null;
  return (
    <>
      <PageHead title={t("history.title")} lede={t("history.lede")} eyebrow={place ?? undefined} actions={
        <Button onClick={again} disabled={!records || reading}>{t("common.refresh")}</Button>} />
      <PeriodForm period={period} zone={zone} onChange={setPeriod} />
      <div className="seg history-kinds" role="group" aria-label={t("history.filter")}>
        <button type="button" aria-pressed={kind === null} onClick={() => setKind(null)}>{t("history.filter.all")}</button>
        {CATEGORIES.filter((entry) => entry !== "windows" || plotRecord?.environment !== "open_field").map((entry) => (
          <button key={entry} type="button" aria-pressed={kind === entry} onClick={() => setKind(entry)}>{t(`history.kind.${entry}`)}</button>
        ))}
      </div>
      {records ? <>
        {isPractice(farm) ? <p className="notice notice--info">{t("reports.doc.practice")}</p> : null}
        <p className="small" role="status">{reading ? t("history.checking") : t(records.zoneKnown ? "history.readAt" : "history.readAt.device", {
          at: new Intl.DateTimeFormat(INTL_LOCALE[locale], { dateStyle: "medium", timeStyle: "short", timeZone: records.zone }).format(new Date(records.at)), zone: `\u2068${zoneName(records.zone, locale)}\u2069` })}</p>
        <Timeline key={kind ?? "all"} records={records} kind={kind} actor={actor} />
      </> : <StatePanel kind="loading" title={t("reports.reading")} />}
    </>
  );
}

function Timeline({ records, kind, actor }: { records: Records; kind: Category | null; actor: string | null }) {
  const { t, locale, formatNumber } = useI18n();
  const [shown, setShown] = useState(PAGE);
  const entries = useMemo(() => timelineOf(records, { season: null, span: records.span, choices: [], narrowed: false },
    readJourneysFor({ actorId: actor, farm: records.farm, plot: records.plot })), [records, actor]);
  const list = kind ? entries.filter((entry) => entry.kind === kind) : entries;
  const gaps = gapsOf(records, records.span);
  const readTo = records.readings.state === "ok" ? records.readings.data.readTo : undefined;
  const format = (at: string | number, options: Intl.DateTimeFormatOptions) =>
    new Intl.DateTimeFormat(INTL_LOCALE[locale], { ...options, timeZone: records.zone }).format(new Date(at));
  const days: { day: string; entries: Entry[] }[] = [];
  for (const entry of list.slice(0, shown)) {
    const day = dayOf(Date.parse(entry.at), records.zone);
    if (days[days.length - 1]?.day !== day) days.push({ day, entries: [] });
    days[days.length - 1]!.entries.push(entry);
  }
  const windows = plotOf(records)?.environment !== "open_field" && (kind === null || kind === "windows");
  return (
    <>
      {gaps.length ? (
        <div className="notice notice--warn history-gaps" role="status"><Icons.alert size={18} />
          <div><strong>{t("history.missing")}</strong>
            <ul>{gaps.map((gap) => (
              <li key={`${gap.part}:${gap.why}`}>{gap.part === "readings" && gap.why === "cut"
                ? t("reports.gap.cutReadings", { part: t(GAP_NAME.readings), at: readTo ? format(readTo, { dateStyle: "medium", timeStyle: "short" }) : "—" })
                : t(`reports.gap.${gap.why}`, { part: t(GAP_NAME[gap.part]) })}</li>
            ))}</ul></div>
        </div>
      ) : null}
      {list.length ? (
        <>
          <p className="small">{t("history.count", { count: formatNumber(list.length) })}</p>
          {days.map(({ day, entries: of }) => (
            <section key={day} className="history-day">
              <h2>{format(of[0]!.at, { dateStyle: "full" })}</h2>
              <ol className="list history-list">
                {of.map((entry) => <Row key={entry.id} entry={entry} records={records} time={(at) => format(at, { timeStyle: "short" })} />)}
              </ol>
            </section>
          ))}
          {list.length > shown ? <Button onClick={() => setShown((value) => value + PAGE)}>{t("history.more")}</Button> : null}
        </>
      ) : <Nothing kind={kind} gaps={gaps} />}
      <ul className="small history-absent">
        {windows ? <li>{t("history.absent.windows")}</li> : null}
        {kind === null || kind === "photos" ? <li>{t("history.absent.photos", { count: formatNumber(MOST_PHOTOS) })}</li> : null}
        {kind === null || kind === "answers" ? <li data-tab-answers>{t("history.tab.note")}</li> : null}
      </ul>
    </>
  );
}

/** Why a list has no entries. A part that was refused, lost or cut short is never called empty. */
function Nothing({ kind, gaps }: { kind: Category | null; gaps: Gap[] }) {
  const { t } = useI18n();
  if (kind === "answers") return <StatePanel kind="empty" title={t("history.tab.empty.title")} body={t("history.tab.empty.body")} />;
  const why = gaps.filter((gap) => !kind || PARTS[kind].includes(gap.part)).map((gap) => gap.why);
  if (!why.length) return <StatePanel kind="empty" title={t("history.empty.title")} body={t("history.empty.body")} />;
  if (!kind) return <StatePanel kind="unavailable" title={t("history.partial.title")} body={t("history.partial.body")} />;
  const title = t(`history.kind.${kind}`);
  if (why.includes("unread")) return <StatePanel kind="unavailable" title={title} body={t("reports.unread")} />;
  if (why.includes("denied")) return <StatePanel kind="denied" title={title} body={t("reports.denied")} />;
  return <StatePanel kind="unavailable" title={title} body={t("history.cut.body")} />;
}

function Row({ entry, records, time }: { entry: Entry; records: Records; time: (at: string) => string }) {
  const { t, locale } = useI18n();
  const said = useSaid();
  const { title, detail, source } = said(entry, time);
  const IconComponent = Icons[ICON[entry.kind]];
  const season = records.seasons.state !== "ok" ? t("history.season.unread")
    : entry.season ? t("history.season", { crop: cropName(locale, entry.season.crop) }) : t("history.season.none");
  return (
    <li className="row-item history-item" data-kind={entry.kind} data-stage={entry.stage}>
      <span className="history-icon"><IconComponent size={20} /></span>
      <div className="row-main">
        <span className="row-title">{title}</span>
        {detail ? <span className="history-detail">{detail}</span> : null}
        <span className="row-meta"><time dateTime={entry.at}>{time(entry.at)}</time> · {source}{entry.kind === "seasons" ? "" : ` · ${season}`}</span>
      </div>
      <Pill tone={TONE[entry.stage]}>{t(`history.stage.${entry.stage}`)}</Pill>
    </li>
  );
}

/** The words of one entry: what it is, what is known about it, and where it came from. */
function useSaid(): (entry: Entry, time: (at: string) => string) => { title: string; detail: ReactNode; source: string } {
  const { t, locale, formatNumber } = useI18n();
  const score = useScore();
  const number = (value: number) => formatNumber(value, { maximumFractionDigits: 1 });
  return (entry, time) => {
    const farm = t("history.source.farm"), practice = t("history.source.practice");
    switch (entry.kind) {
      case "readings":
        return { title: t("history.readings.title", { count: formatNumber(entry.count) }), source: t(SOURCE_LABEL[entry.source]),
          detail: <>{`${time(entry.from)} – ${time(entry.at)}`}{entry.ranges.map((range) => {
            const known = FEATURES.find((row) => row.feature === range.feature);
            return <span key={`${range.feature}:${range.unit}`} className="history-range">{known ? t(known.label) : range.feature}: {t("reports.sensors.range",
              { low: number(range.low), high: number(range.high), unit: unitText(range.unit ?? known?.unit ?? "") })}</span>;
          })}</> };
      case "answers": {
        const { answer, binding } = entry.kept;
        const preset = JOURNEY_PRESETS.find((row) => row.environment === answer.environment && row.scenario === answer.scenario);
        return { title: preset ? t(preset.labelKey as MessageKey) : t("history.kind.answers"), detail: <StatusWord status={answer.decision} />,
          source: t(binding.example ? "history.source.example" : "history.source.tab") };
      }
      case "seasons":
        return { title: t(entry.what === "started" ? "history.season.started" : "history.season.ended", { crop: cropName(locale, entry.of.crop) }), detail: null, source: farm };
      case "water": {
        const { operation: row } = entry;
        const parts = ([["asked", row.requestedMl], ["allowed", row.doseMl], ["recorded", row.deliveredMl], ["uncertain", row.uncertainMl]] as const)
          .flatMap(([name, value]) => (typeof value === "number" ? [t(`history.water.${name}`, { value: number(value) })] : []));
        return { title: t("history.water.title"), detail: parts.join(locale === "ar" ? "، " : ", "), source: practice };
      }
      case "windows": {
        const window = t(entry.window === "a" ? "today.vents.a" : "today.vents.b");
        return { title: t(entry.what === "movement" ? `history.window.movement.${entry.position ?? "unknown"}` : `history.window.${entry.what}.${entry.position!}`, { window }),
          detail: null, source: practice };
      }
      case "photos": {
        const { photo } = entry;
        const value = share(photo.confidence, photo.confidenceUnit);
        const crop = photo.crop ? cropName(locale, photo.crop) : null;
        const result = !photo.label ? null : value === null ? t("history.photo.resultOnly", { label: leafName(locale, photo.label) })
          : t("history.photo.result", { label: leafName(locale, photo.label), score: score(value) });
        const job = photo.jobState && !photo.label ? t(JOBS.has(photo.jobState) ? `leaf.job.${photo.jobState}` as MessageKey : "leaf.job.unknown") : null;
        return { title: t("history.photo.title"), detail: [crop, result ?? job].filter(Boolean).join(" · "), source: farm };
      }
      case "alerts":
        return { title: t(`history.alert.${entry.what}`, { what: t(alertFactKey(entry.alert.factKind)) }), detail: statusLabel(t, entry.alert.severity), source: farm };
    }
  };
}
