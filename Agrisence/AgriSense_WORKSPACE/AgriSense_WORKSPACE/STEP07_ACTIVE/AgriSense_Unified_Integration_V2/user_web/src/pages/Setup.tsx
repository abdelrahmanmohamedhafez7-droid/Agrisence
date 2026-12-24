import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { api, boundActor } from "../api/client";
import type { Failure } from "../api/client";
import type { AccountView, CropOption, CropSessionView, FarmRecordView, PlotRecordView, TeamMemberView } from "../api/contract";
import { greenhouseFieldKey, teamRoleKey } from "../i18n/catalogue";
import type { MessageKey } from "../i18n/catalogue";
import { cropName } from "../i18n/crops";
import { useI18n } from "../i18n/I18nProvider";
import { readNumber } from "../i18n/number";
import { navigate } from "../app/router";
import { useSession } from "../state/Session";
import { CODE, ZONES, codeFor, hasMember, isPractice, mayDo, otherZones, sameName, zoneHere, zoneName } from "../state/places";
import { SETUP_KEY } from "../state/setupDraft";
import { useFarmZone } from "../state/farmZone";
import { SceneStage } from "../scene/SceneStage";
import { Button, FailurePanel, Field, Icons, PageHead, StatePanel } from "../components/ui";

/**
 * Farm setup.
 *
 * One path for a first farm and for every later change: the farm, one plot, and what grows
 * there now. Each step is saved on its own, and the farm's own list is read back after every
 * save, so going back edits what exists, a reload continues from the record, and a lost reply
 * never creates a second farm. The codes sensors use are made here and kept out of the way.
 *
 * What a page like this must not do: invent a reading, a crop or an earlier planting date.
 */
type Environment = "open_field" | "greenhouse";
type Step = "farm" | "plot" | "crop" | "done";
type Text = Record<string, string>;
/** `first` leads on to the next step; `whole` is the full path that starts at the farm. */
type Flow = { step: Step; first: boolean; whole: boolean; farm: string | null; plot: string | null; draft: Text; flags: Record<string, boolean>;
              /** An unsaved plot, kept while the reader goes back to the farm. */
              aside?: { draft: Text; flags: Record<string, boolean> } };

const NUMBERS = ["ventilation_capacity_m3_h", "window_area_sqm", "heat_load_kw", "roof_coverage_percent"] as const;
const FLAGS = ["wind_shield_installed", "roof_insulation_installed", "ventilation_controls_present"] as const;
const VENTS = ["ridge", "side", "roof", "fan", "none"] as const;
const WHY = ["harvested", "failed", "mistake"] as const;

function keptFlow(actor: string): Flow | null {
  try {
    const kept = JSON.parse(window.sessionStorage.getItem(SETUP_KEY) ?? "null") as (Flow & { actor: string }) | null;
    return kept && kept.actor === actor && kept.step !== "done" ? kept : null;
  } catch { return null; }
}

type Records = { farms: FarmRecordView[]; crops: CropOption[]; sessions: CropSessionView[] | null; account: AccountView | null };

export function SetupPage() {
  const { t } = useI18n();
  const { session, refresh, selectScope } = useSession();
  const actor = session?.actor.id ?? "";
  const [records, setRecords] = useState<Records | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [flow, setFlow] = useState<Flow | null>(() => keptFlow(actor));
  const [notice, setNotice] = useState<MessageKey | null>(null);
  const alive = useRef(true);
  const opened = useRef(false);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);

  const load = useCallback(async (): Promise<Records | null> => {
    const [farms, crops, sessions, account] = await Promise.all([api.farms(), api.crops(), api.cropSessions(), api.account()]);
    if (!alive.current) return null;
    if (farms.state !== "ok" || !Array.isArray(farms.data.farms)) {
      setFailure(farms.state === "ok" ? { state: "unavailable", detail: "" } : farms);
      return null;
    }
    const next: Records = {
      farms: farms.data.farms, crops: crops.state === "ok" ? crops.data.crops ?? [] : [],
      sessions: sessions.state === "ok" ? sessions.data.cropSessions ?? [] : null,
      account: account.state === "ok" ? account.data : null
    };
    setRecords(next);
    // A first visit starts at the first question, not at another introduction.
    if (!opened.current && !next.farms.some((farm) => !isPractice(farm.farm)) && mayDo(next.account, "membership:manage")) {
      setFlow((now) => now ?? { step: "farm", first: true, whole: true, farm: null, plot: null, flags: {}, draft: { label: "", zone: zoneHere() } });
    }
    opened.current = true;
    setFailure(null);
    return next;
  }, []);
  useEffect(() => { void load(); }, [load]);

  // What was typed survives a reload, for this account and this browser tab only.
  useEffect(() => {
    try {
      if (flow && flow.step !== "done") window.sessionStorage.setItem(SETUP_KEY, JSON.stringify({ ...flow, actor }));
      else window.sessionStorage.removeItem(SETUP_KEY);
    } catch { /* the page works without it */ }
  }, [flow, actor]);

  const go = (next: Flow | null) => { setNotice(null); setFlow(next); window.scrollTo?.({ top: 0 }); };
  const farmStep = (farm: FarmRecordView | null, first: boolean): Flow => ({
    step: "farm", first, whole: first, farm: farm?.farm ?? null, plot: null, flags: {},
    draft: { label: farm?.label ?? "", zone: farm?.timezone ?? zoneHere() }
  });
  const plotStep = (farm: string, plot: PlotRecordView | null, first: boolean, whole = false): Flow => ({
    step: "plot", first, whole, farm, plot: plot?.plot ?? null,
    draft: { label: plot?.label ?? "", environment: plot?.environment ?? "",
             ...Object.fromEntries(["ventilation_type", ...NUMBERS].map((key) => [key, plot?.characteristics?.[key] === undefined ? "" : String(plot.characteristics[key])])) },
    flags: Object.fromEntries(FLAGS.map((key) => [key, plot?.characteristics?.[key] === true]))
  });
  const cropStep = (farm: string, plot: string, first: boolean, whole = false): Flow => ({ step: "crop", first, whole, farm, plot, draft: { crop: "" }, flags: {} });

  if (!records) {
    return <><PageHead title={t("setup.title")} lede={t("setup.lede")} />
      {failure ? <FailurePanel failure={failure} onRetry={() => { setFailure(null); void load(); }} /> : <StatePanel kind="loading" />}</>;
  }

  if (flow) {
    return <Guide key={`${flow.step}:${flow.farm}:${flow.plot}`} flow={flow} records={records} load={load} go={go}
                  farmStep={farmStep} plotStep={plotStep} cropStep={cropStep}
                  selected={(farm, plot) => selectScope({ farm, plot })} refresh={refresh} actor={actor} />;
  }

  const mine = records.farms.filter((farm) => !isPractice(farm.farm));
  const practice = records.farms.some((farm) => isPractice(farm.farm));
  const mayAdd = mayDo(records.account, "membership:manage");

  if (!mine.length) {
    return (
      <section className="first">
        <div>
          <h1>{t(mayAdd ? "setup.start.title" : "setup.waiting.title")}</h1>
          <p className="welcome-lede">{t(mayAdd ? "setup.start.body" : "setup.waiting.body")}</p>
          {mayAdd
            ? <Button variant="primary" size="lg" data-action="setup-start" onClick={() => go(farmStep(null, true))}>
                {t("setup.start.action")}<span className="flip" aria-hidden="true"><Icons.arrow size={20} /></span></Button>
            : <Button onClick={() => void load()}>{t("common.reload")}</Button>}
        </div>
        <SceneStage view="hero" label={t("scene.label.farm")} className="first-scene" />
      </section>
    );
  }

  return (
    <div className="setup-page">
      <PageHead title={t("setup.title")} lede={t("setup.lede")}
                actions={mayAdd ? <Button variant="primary" data-action="add-farm" onClick={() => go(farmStep(null, true))}>{t("setup.add")}</Button> : undefined} />
      {failure ? <FailurePanel failure={failure} onRetry={() => void load()} /> : null}
      {notice ? <p className="notice notice--info" role="status"><Icons.check size={18} />{t(notice)}</p> : null}
      {records.sessions === null ? <p className="notice notice--warn" role="status"><Icons.alert size={18} />{t("setup.unread.crops")}</p> : null}
      {mine.map((farm) => (
        <FarmBlock key={farm.farm} farm={farm} records={records} load={load} say={setNotice}
                   edit={() => go(farmStep(farm, false))}
                   addPlot={() => go(plotStep(farm.farm, null, true, !farm.plots?.length))}
                   editPlot={(plot) => go(plotStep(farm.farm, plot, false))}
                   addCrop={(plot) => go(cropStep(farm.farm, plot.plot, false))}
                   open={(plot) => { selectScope({ farm: farm.farm, plot: plot.plot }); navigate("/overview"); }} />
      ))}
      {practice ? (
        <section className="block setup-farm" aria-labelledby="practice-title">
          <div className="block-head">
            <h2 id="practice-title"><Icons.flask size={22} />{t("setup.practice")}</h2>
            <Button size="sm" onClick={() => navigate("/simulation")}>{t("setup.practice.open")}</Button>
          </div>
          <p>{t("setup.practice.body")}</p>
        </section>
      ) : null}
    </div>
  );
}

/* ------------------------------------------------------------ the farms list */
function FarmBlock({ farm, records, load, say, edit, addPlot, editPlot, addCrop, open }: {
  farm: FarmRecordView; records: Records; load: () => Promise<Records | null>; say: (key: MessageKey | null) => void;
  edit: () => void; addPlot: () => void;
  editPlot: (plot: PlotRecordView) => void; addCrop: (plot: PlotRecordView) => void; open: (plot: PlotRecordView) => void;
}) {
  const { t, locale } = useI18n();
  const mayEdit = mayDo(records.account, "membership:manage");
  const mayPlot = farm.described && mayDo(records.account, "crops:write", farm.farm);
  const plots = farm.plots ?? [];
  const title = farm.label ?? t("setup.farm.noRecord");
  const mayCrop = plots.some((plot) => mayDo(records.account, "crops:write", farm.farm, plot.plot));
  return (
    <section className="block setup-farm" aria-label={title}>
      <div className="block-head">
        <div>
          <h2>{title}</h2>
          <p className="small">{farm.role
            ? t("setup.farmMeta", { where: zoneName(farm.timezone, locale) || "—", role: t(teamRoleKey(farm.role)) })
            : zoneName(farm.timezone, locale)}</p>
        </div>
        <div className="inline">
          {mayEdit ? <Button size="sm" onClick={edit}>{t("setup.edit")}</Button> : null}
          {mayPlot && plots.length ? <Button size="sm" data-action="add-plot" onClick={addPlot}>{t("setup.addPlot")}</Button> : null}
        </div>
      </div>
      {!farm.described ? <p>{t("setup.farm.noRecordBody")}</p> : null}
      {farm.described && !plots.length ? (
        mayPlot ? (
          <div className="next next--flat">
            <span className="next-icon" aria-hidden="true"><Icons.sprout size={26} /></span>
            <div className="next-text"><h3>{t("setup.unfinished", { farm: title })}</h3><p>{t("setup.unfinished.body")}</p></div>
            <Button variant="primary" data-action="add-plot" onClick={addPlot}>{t("setup.addPlot")}</Button>
          </div>
        ) : <p>{t("setup.noPlots")}</p>
      ) : null}
      {plots.length ? (
        <ul className="setup-plots">
          {plots.map((plot) => (
            <PlotRow key={plot.plot} farm={farm} plot={plot} records={records} load={load} say={say}
                     mayPlot={mayPlot} mayCrop={mayDo(records.account, "crops:write", farm.farm, plot.plot)}
                     edit={() => editPlot(plot)} addCrop={() => addCrop(plot)} open={() => open(plot)} />
          ))}
        </ul>
      ) : null}
      {farm.described && !mayPlot && !mayCrop ? <p className="small">{t("setup.limited")}</p> : null}
      {farm.described ? (
        <details className="explain">
          <summary>{t("setup.code")}</summary>
          <p>{t("setup.code.body")}</p>
          <dl className="codes">
            <div><dt>{title}</dt><dd><code dir="ltr">{farm.farm}</code></dd></div>
            {plots.map((plot) => <div key={plot.plot}><dt>{plot.label ?? plot.plot}</dt><dd><code dir="ltr">{plot.plot}</code></dd></div>)}
          </dl>
        </details>
      ) : null}
    </section>
  );
}

function PlotRow({ farm, plot, records, load, say, mayPlot, mayCrop, edit, addCrop, open }: {
  farm: FarmRecordView; plot: PlotRecordView; records: Records; load: () => Promise<Records | null>; say: (key: MessageKey | null) => void;
  mayPlot: boolean; mayCrop: boolean; edit: () => void; addCrop: () => void; open: () => void;
}) {
  const { t, locale, formatNumber } = useI18n();
  const [ending, setEnding] = useState<CropSessionView | null>(null);
  const [why, setWhy] = useState<string>("harvested");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<Failure | null>(null);
  const live = (records.sessions ?? []).filter((entry) => entry.farm === farm.farm && entry.plot === plot.plot && entry.status === "ACTIVE");
  const named = (id: string | null) => cropName(locale, id ?? "", records.crops.find((entry) => entry.id === id)?.label);
  // The farm's heading names its zone. Where it has no usable one, the date says so itself.
  const { when, bare, known } = useFarmZone(farm.timezone), day = known ? bare : when;
  const declared = Object.entries(plot.characteristics ?? {});
  const worth = (name: string, value: string | number | boolean) => (typeof value === "boolean" ? t(value ? "common.yes" : "common.no")
    : typeof value === "number" ? formatNumber(value)
      : name === "ventilation_type" && (VENTS as readonly string[]).includes(value) ? t(`setup.ventilation.${value}` as MessageKey) : value);
  const label = plot.label ?? plot.plot;

  const end = async (entry: CropSessionView) => {
    setBusy(true); setFailure(null);
    const result = await api.endCropSession(entry.cropSessionId, why);
    // The record decides: a lost reply may still have ended the season.
    const fresh = await load();
    const ended = result.state === "ok" || (fresh?.sessions ? !fresh.sessions.some((row) => row.cropSessionId === entry.cropSessionId && row.status === "ACTIVE") : false);
    setBusy(false);
    if (ended) { setEnding(null); say("setup.cropEnded"); } else setFailure(result);
  };

  return (
    <li>
      <span className="setup-icon" aria-hidden="true">{plot.environment === "greenhouse" ? <Icons.house size={26} /> : <Icons.field size={26} />}</span>
      <div className="setup-plot">
        <h3>{label}</h3>
        <p>{plot.environment ? t(`setup.environment.${plot.environment}`) : "—"}
          {records.sessions === null ? null : live.length
            ? live.map((entry) => <span key={entry.cropSessionId}> · {t("setup.crop.active", { crop: named(entry.crop) })}{" "}
              {entry.startedAt ? t("setup.crop.since", { when: day(entry.startedAt * 1000, { dateStyle: "medium" }) }) : null}</span>)
            : <> · {t("setup.crop.none")}</>}</p>
        {declared.length ? (
          <details className="explain">
            <summary>{t("setup.structure")}</summary>
            <dl className="codes">
              {declared.map(([name, value]) => {
                const key = greenhouseFieldKey(name);
                return <div key={name}><dt>{key ? t(key) : name}</dt><dd>{worth(name, value)}</dd></div>;
              })}
            </dl>
          </details>
        ) : null}
        {ending ? (
          <div className="setup-end" role="group" aria-label={t("setup.crop.endTitle", { crop: named(ending.crop) })}>
            <h4>{t("setup.crop.endTitle", { crop: named(ending.crop) })}</h4>
            <p>{t("setup.crop.endBody")}</p>
            <Field id={`why-${ending.cropSessionId}`} label={t("setup.crop.why")}>
              <select id={`why-${ending.cropSessionId}`} className="input" value={why} onChange={(event) => setWhy(event.target.value)}>
                {WHY.map((entry) => <option key={entry} value={entry}>{t(`setup.crop.why.${entry}`)}</option>)}
              </select>
            </Field>
            <div className="inline">
              <Button variant="danger" size="sm" disabled={busy} data-action="end-crop-yes" onClick={() => void end(ending)}>{t("setup.crop.endYes")}</Button>
              <Button size="sm" disabled={busy} onClick={() => setEnding(null)}>{t("setup.crop.endNo")}</Button>
            </div>
          </div>
        ) : null}
        {failure ? <FailurePanel failure={failure} /> : null}
      </div>
      <div className="inline setup-actions">
        <Button size="sm" variant="primary" data-action="open-plot" onClick={open}>{t("setup.open")}</Button>
        {mayPlot ? <Button size="sm" aria-label={t("setup.plot.edit", { plot: label })} onClick={edit}>{t("setup.edit")}</Button> : null}
        {mayCrop && records.sessions !== null && !live.length ? <Button size="sm" data-action="add-crop" onClick={addCrop}>{t("setup.crop.add")}</Button> : null}
        {mayCrop && !ending ? live.map((entry) => (
          <Button key={entry.cropSessionId} size="sm" data-action="end-crop" onClick={() => setEnding(entry)}>
            {live.length > 1 ? `${t("setup.crop.end")} · ${named(entry.crop)}` : t("setup.crop.end")}</Button>)) : null}
      </div>
    </li>
  );
}

/* --------------------------------------------------------------- the guide */
function Guide({ flow, records, load, go, farmStep, plotStep, cropStep, selected, refresh, actor }: {
  flow: Flow; records: Records; load: () => Promise<Records | null>; go: (next: Flow | null) => void;
  farmStep: (farm: FarmRecordView | null, first: boolean) => Flow;
  plotStep: (farm: string, plot: PlotRecordView | null, first: boolean, whole?: boolean) => Flow;
  cropStep: (farm: string, plot: string, first: boolean, whole?: boolean) => Flow;
  selected: (farm: string, plot: string) => void; refresh: () => Promise<void>; actor: string;
}) {
  const { t, locale, formatNumber } = useI18n();
  const [draft, setDraft] = useState<Text>(flow.draft);
  const [flags, setFlags] = useState(flow.flags);
  const [errors, setErrors] = useState<Record<string, MessageKey>>({});
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [changed, setChanged] = useState(false);
  const [team, setTeam] = useState<TeamMemberView[] | "unread" | null>(null);
  const heading = useRef<HTMLHeadingElement | null>(null);
  const form = useRef<HTMLFormElement | null>(null);
  /** One code for one new record, however often it is sent. */
  const code = useRef<string | null>(flow.draft.made ?? null);
  const farm = records.farms.find((entry) => entry.farm === flow.farm) ?? null;
  const plot = farm?.plots?.find((entry) => entry.plot === flow.plot) ?? null;
  const farmTitle = farm?.label ?? "";
  const plotTitle = plot?.label ?? plot?.plot ?? "";

  const mayJoin = mayDo(records.account, "membership:manage", "*");
  useEffect(() => { heading.current?.focus({ preventScroll: true }); }, []);
  // The record this step belongs to is gone, or was never this account's: start from the list.
  const lost = flow.step !== "farm" && (!farm || ((flow.step === "crop" || flow.step === "done") && !plot));
  useEffect(() => { if (lost) go(null); }, [lost]);   // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    // Only the main owner can be missing from a plot, and only they may read who belongs to it.
    if (flow.step !== "crop" || !flow.farm || !mayJoin) return;
    void api.team({ farm: flow.farm, plot: flow.plot }).then((result) =>
      setTeam(result.state === "ok" ? result.data.memberships ?? [] : "unread"));
  }, [flow.step, flow.farm, flow.plot, mayJoin]);

  const type = (key: string, value: string) => {
    const next = { ...draft, [key]: value };
    setDraft(next);
    setErrors((now) => { const rest = { ...now }; delete rest[key]; return rest; });
    keep(next, flags);
  };
  const keep = (next: Text, marks: Record<string, boolean>) => {
    try { window.sessionStorage.setItem(SETUP_KEY, JSON.stringify({ ...flow, draft: { ...next, ...(code.current ? { made: code.current } : {}) }, flags: marks, actor })); } catch { /* optional */ }
  };
  const stop = (found: Record<string, MessageKey>): boolean => {
    setErrors(found);
    const first = Object.keys(found)[0];
    if (!first) return false;
    window.setTimeout(() => {
      const field = form.current?.querySelector<HTMLElement>(`[name="${first}"]`);
      field?.closest("details")?.setAttribute("open", "");
      field?.focus();
    }, 0);
    return true;
  };

  /**
   * After a save that did not clearly succeed, read the record back. If what was typed is there,
   * the reply was lost, not the save. If somebody else changed it, the text stays for a second look.
   */
  const settle = async (result: { state: "ok" | Failure["state"]; detail?: string }, there: (fresh: Records) => boolean): Promise<boolean> => {
    if (result.state === "unauthenticated") { await refresh(); return false; }
    const fresh = await load();
    if (result.state === "ok" || (fresh && there(fresh))) return true;
    setBusy(false);
    if (result.state === "conflict") setChanged(true); else setFailure(result as Failure);
    return false;
  };

  const saveFarm = async (event: FormEvent) => {
    event.preventDefault();
    const label = (draft.label ?? "").trim();
    const typed = (draft.code ?? "").trim();
    const found: Record<string, MessageKey> = {};
    if (!label) found.label = "setup.error.name";
    else if (records.farms.some((entry) => entry.farm !== (flow.farm ?? code.current) && sameName(entry.label, label))) found.label = "setup.error.farmTwice";
    if (!draft.zone) found.zone = "setup.error.where";
    if (!farm && typed && !CODE.test(typed)) found.code = "setup.error.code";
    else if (!farm && typed && (isPractice(typed) || (typed !== code.current && records.farms.some((entry) => entry.farm === typed)))) found.code = "setup.error.codeTaken";
    if (stop(found)) return;
    if (!farm) code.current = typed || code.current || codeFor(label, "farm", records.farms.map((entry) => entry.farm));
    keep(draft, flags);
    const id = farm?.farm ?? code.current!;
    const seen = records.farms.find((entry) => entry.farm === id);
    setBusy(true); setFailure(null); setChanged(false);
    const result = await api.writeFarm(id, { label, timezoneName: draft.zone!, expectedRevision: seen?.revision ?? 0 });
    if (!await settle(result, (fresh) => fresh.farms.some((entry) => entry.farm === id && entry.label === label && entry.timezone === draft.zone))) return;
    // A first farm goes on to its plot. Going back and forward again edits the same records.
    if (!flow.first) { go(null); return; }
    const next = plotStep(id, seen?.plots?.find((entry) => entry.plot === flow.plot) ?? null, true, true);
    go(flow.aside ? { ...next, ...flow.aside } : next);
  };

  const savePlot = async (event: FormEvent) => {
    event.preventDefault();
    if (!farm) return;
    const label = (draft.label ?? "").trim();
    const typed = (draft.code ?? "").trim();
    const environment = draft.environment as Environment | "";
    const plots = farm.plots ?? [];
    const found: Record<string, MessageKey> = {};
    if (!label) found.label = "setup.error.name";
    else if (plots.some((entry) => entry.plot !== (flow.plot ?? code.current) && sameName(entry.label, label))) found.label = "setup.error.plotTwice";
    if (!environment) found.environment = "setup.error.type";
    if (!plot && typed && !CODE.test(typed)) found.code = "setup.error.code";
    else if (!plot && typed && typed !== code.current && plots.some((entry) => entry.plot === typed)) found.code = "setup.error.codeTaken";
    const characteristics: Record<string, string | number | boolean> = {};
    if (environment === "greenhouse") {
      for (const key of NUMBERS) {
        const value = readNumber(draft[key] ?? "");
        if (value === null) continue;
        if (Number.isNaN(value)) found[key] = "setup.error.number";
        else if (value < 0) found[key] = "setup.error.negative";
        else if (key === "roof_coverage_percent" && value > 100) found[key] = "setup.error.percent";
        else characteristics[key] = value;
      }
      for (const key of FLAGS) if (flags[key]) characteristics[key] = true;
      if (draft.ventilation_type) characteristics.ventilation_type = draft.ventilation_type;
    }
    if (stop(found) || !environment) return;
    if (!plot) code.current = typed || code.current || codeFor(label, "plot", plots.map((entry) => entry.plot));
    keep(draft, flags);
    const id = plot?.plot ?? code.current!;
    const seen = plots.find((entry) => entry.plot === id);
    setBusy(true); setFailure(null); setChanged(false);
    const result = await api.writePlot(farm.farm, id, { label, environment, characteristics, expectedRevision: seen?.revision ?? 0 });
    if (!await settle(result, (fresh) => fresh.farms.some((entry) => entry.farm === farm.farm
      && entry.plots.some((row) => row.plot === id && row.label === label && row.environment === environment)))) return;
    if (!flow.first) { go(null); return; }
    selected(farm.farm, id);
    const growing = (records.sessions ?? []).some((entry) => entry.farm === farm.farm && entry.plot === id && entry.status === "ACTIVE");
    go({ ...cropStep(farm.farm, id, true, flow.whole), ...(growing ? { step: "done" as const } : {}) });
  };

  const finish = () => { if (flow.farm && flow.plot) selected(flow.farm, flow.plot); go({ ...flow, step: "done", draft: {}, flags: {} }); };
  const alone = Array.isArray(team) && flow.farm !== null && flow.plot !== null && !hasMember(team, flow.farm, flow.plot);
  /** Somebody signed in to this farm is itself a member, so only the main owner can meet an empty plot. */
  const blocked = mayJoin && team === "unread";

  const saveCrop = async (event: FormEvent) => {
    event.preventDefault();
    if (!flow.farm || !flow.plot || !draft.crop) { finish(); return; }
    const place = { farm: flow.farm, plot: flow.plot };
    setBusy(true); setFailure(null);
    if (alone && mayJoin) {
      const joined = await api.declareMembership({ userId: actor, ...place, role: "OPERATOR" });
      const already = joined.state !== "ok" && "detail" in joined && /already exists/i.test(joined.detail ?? "");
      if (joined.state !== "ok" && !already) { setBusy(false); setFailure(joined); return; }
      setTeam([{ membershipId: null, userId: actor, username: null, farm: place.farm, plot: place.plot, role: "OPERATOR", grantedAt: null, revokedAt: null }]);
      await refresh();
      // Reading the account again can find another one; this page's next step is not theirs to take.
      if (boundActor() !== actor) return;
    }
    const result = await api.startCropSession({ ...place, crop: draft.crop });
    if (await settle(result, (fresh) => (fresh.sessions ?? []).some((entry) => entry.farm === place.farm && entry.plot === place.plot
      && entry.crop === draft.crop && entry.status === "ACTIVE"))) finish();
  };

  const error = (key: string) => (errors[key] ? t(errors[key]!) : undefined);
  const input = (key: string, extra: Record<string, unknown> = {}) => ({
    id: `setup-${key}`, name: key, className: "input", value: draft[key] ?? "", "aria-invalid": errors[key] ? true : undefined,
    onChange: (event: { target: { value: string } }) => type(key, event.target.value), ...extra
  });
  const head = (step: number, title: string, back: (() => void) | null) => (
    <header className="guide-head">
      {back ? <button type="button" className="link back" disabled={busy} onClick={back}><Icons.chevronStart size={18} />{t("setup.back")}</button> : null}
      {flow.whole ? <p className="step">{t("setup.step", { step: formatNumber(step) })}</p> : null}
      <h1 ref={heading} tabIndex={-1}>{title}</h1>
    </header>
  );
  const foot = (action: string, extra?: ReactNode) => (
    <div className="guide-end">
      <Button variant="primary" size="lg" type="submit" disabled={busy} data-action="setup-save">{busy ? t("setup.saving") : action}</Button>
      {extra}
      <Button size="lg" disabled={busy} onClick={() => go(null)}>{t("setup.cancel")}</Button>
    </div>
  );
  const trouble = (
    <>
      {changed ? <p className="notice notice--warn" role="alert"><Icons.alert size={18} />{t("setup.error.changed")}</p> : null}
      {failure ? <FailurePanel failure={failure} /> : null}
    </>
  );
  const ownCode = (kind: "farm" | "plot") => (
    <details className="explain">
      <summary>{t(kind === "farm" ? "setup.farm.code" : "setup.plot.code")}</summary>
      <Field id="setup-code" label={t("setup.code.label")} hint={t("setup.code.hint")} error={error("code")}>
        <input {...input("code", { dir: "ltr", maxLength: 64, autoCapitalize: "none", spellCheck: false, autoComplete: "off" })} />
      </Field>
    </details>
  );

  if (lost) return <StatePanel page kind="loading" />;

  if (flow.step === "farm") {
    return (
      <form className="guide" ref={form} noValidate onSubmit={(event) => void saveFarm(event)}>
        {head(1, farm ? t("setup.farm.edit", { farm: farmTitle }) : t("setup.farm.new"), null)}
        {trouble}
        <Field id="setup-label" label={t("setup.farm.label")} error={error("label")}>
          <input {...input("label", { maxLength: 120, autoComplete: "off", dir: "auto" })} />
        </Field>
        <Field id="setup-zone" label={t("setup.farm.where")} hint={t("setup.farm.whereHint")} error={error("zone")}>
          <select {...input("zone")}>
            <option value="">{t("setup.farm.wherePick")}</option>
            {ZONES.map(([zone]) => <option key={zone} value={zone}>{zoneName(zone, locale)}</option>)}
            <optgroup label={t("setup.farm.whereOther")}>
              {otherZones(draft.zone ?? "").map((zone) => <option key={zone} value={zone}>{zoneName(zone, locale)}</option>)}
            </optgroup>
          </select>
        </Field>
        {farm ? null : ownCode("farm")}
        {foot(flow.first ? t("setup.next") : t("common.save"))}
      </form>
    );
  }

  if (flow.step === "plot") {
    return (
      <form className="guide" ref={form} noValidate onSubmit={(event) => void savePlot(event)}>
        {head(2, plot ? t("setup.plot.edit", { plot: plotTitle }) : t("setup.plot.new", { farm: farmTitle }),
          flow.whole && mayJoin ? () => go({ ...farmStep(farm, true), plot: flow.plot,
            aside: { draft: { ...draft, ...(code.current ? { made: code.current } : {}) }, flags } }) : null)}
        {trouble}
        <Field id="setup-label" label={t("setup.plot.label")} error={error("label")}>
          <input {...input("label", { maxLength: 120, autoComplete: "off", dir: "auto" })} />
        </Field>
        <fieldset>
          <legend>{t("setup.plot.type")}</legend>
          <div className="types">
            {(["open_field", "greenhouse"] as const).map((entry) => {
              const IconComponent = entry === "greenhouse" ? Icons.house : Icons.field;
              return <button key={entry} type="button" name="environment" value={entry} aria-pressed={draft.environment === entry}
                             onClick={() => type("environment", entry)}><IconComponent size={24} />{t(`setup.environment.${entry}`)}</button>;
            })}
          </div>
          {errors.environment ? <p className="field-error" role="alert">{t(errors.environment)}</p> : null}
        </fieldset>
        {draft.environment === "greenhouse" ? (
          <details className="explain" open={plot && Object.keys(plot.characteristics ?? {}).length ? true : undefined}>
            <summary>{t("setup.greenhouse.structure")}</summary>
            <p>{t("setup.greenhouse.hint")}</p>
            <div className="asks">
              <Field id="setup-ventilation_type" label={t("setup.greenhouse.ventilationType")}>
                <select {...input("ventilation_type")}>
                  <option value="">—</option>
                  {VENTS.map((entry) => <option key={entry} value={entry}>{t(`setup.ventilation.${entry}`)}</option>)}
                </select>
              </Field>
              {NUMBERS.map((key) => (
                <Field key={key} id={`setup-${key}`} label={t(`setup.greenhouse.${key}`)} error={error(key)}>
                  <input {...input(key, { inputMode: "decimal", dir: "ltr", autoComplete: "off" })} />
                </Field>
              ))}
            </div>
            {FLAGS.map((key) => (
              <label className="check" key={key}>
                <input type="checkbox" checked={flags[key] ?? false}
                       onChange={(event) => { const next = { ...flags, [key]: event.target.checked }; setFlags(next); keep(draft, next); }} />
                <span>{t(`setup.greenhouse.${key}`)}</span>
              </label>
            ))}
          </details>
        ) : null}
        {plot ? null : ownCode("plot")}
        {foot(flow.first ? t("setup.next") : t("common.save"))}
      </form>
    );
  }

  if (flow.step === "crop") {
    const options = [...records.crops].map((crop) => ({ ...crop, name: cropName(locale, crop.id, crop.label) }))
      .sort((left, right) => left.name.localeCompare(right.name, locale));
    return (
      <form className="guide" ref={form} noValidate onSubmit={(event) => void saveCrop(event)}>
        {head(3, t("setup.crop.title", { plot: plotTitle }), flow.first ? () => go(plotStep(flow.farm!, plot, true, flow.whole)) : null)}
        {trouble}
        <p>{t("setup.crop.body")}</p>
        <Field id="setup-crop" label={t("setup.crop.label")} hint={draft.crop ? t("setup.crop.date") : undefined}>
          <select {...input("crop", { disabled: blocked })}>
            <option value="">{t("setup.crop.empty")}</option>
            {options.map((crop) => <option key={crop.id} value={crop.id} disabled={!crop.enabled}>
              {crop.name}{crop.enabled ? "" : ` (${t("setup.crop.disabled")})`}</option>)}
          </select>
        </Field>
        {blocked ? <p className="notice notice--warn"><Icons.alert size={18} />{t("setup.crop.memberUnread")}</p> : null}
        {draft.crop && alone && mayJoin ? <p className="notice notice--info"><Icons.info size={18} />{t("setup.crop.member")}</p> : null}
        {foot(draft.crop ? t("setup.crop.save") : t("setup.crop.skip"))}
      </form>
    );
  }

  const grows = (records.sessions ?? []).filter((entry) => entry.farm === flow.farm && entry.plot === flow.plot && entry.status === "ACTIVE");
  return (
    <div className="guide">
      <section className="verdict" data-tone="good">
        <span className="verdict-icon" aria-hidden="true"><Icons.check size={32} /></span>
        <div className="guide-head">
          <h1 ref={heading} tabIndex={-1}>{t("setup.done.title", { plot: plotTitle })}</h1>
          <p>{t("setup.done.selected")}</p>
          <dl className="facts">
            <div><dt>{t("common.farm")}</dt><dd>{farmTitle}</dd></div>
            <div><dt>{t("control.type")}</dt><dd>{plot?.environment ? t(`setup.environment.${plot.environment}`) : "—"}</dd></div>
            <div><dt>{t("common.crop")}</dt><dd>{grows.length ? grows.map((entry) => cropName(locale, entry.crop ?? "")).join(" · ") : t("setup.crop.none")}</dd></div>
          </dl>
          <p>{t("setup.done.readings")}</p>
          <div className="next-actions">
            <Button variant="primary" size="lg" data-action="setup-next" onClick={() => { go(null); navigate("/journeys"); }}>
              {t(grows.length ? "setup.done.monitor" : "setup.done.guide")}<span className="flip" aria-hidden="true"><Icons.arrow size={20} /></span></Button>
            <Button size="lg" onClick={() => { go(null); navigate("/overview"); }}>{t("setup.done.today")}</Button>
            <Button size="lg" onClick={() => go(null)}>{t("setup.done.list")}</Button>
          </div>
        </div>
      </section>
    </div>
  );
}
