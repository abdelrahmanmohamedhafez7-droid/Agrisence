/**
 * Plant health: one leaf photo, for one of two different purposes.
 *
 *  - A quick check asks the farm's model about the photo and keeps nothing.
 *  - A photo for a request is stored by the farm against that request, and then checked.
 *
 * The page never says a farm camera took a picture, and never turns a model score into an accuracy
 * or a diagnosis. The crop is the one in season on the plot; the farm reads it again on every check.
 * Everything here belongs to one account on one plot: another plot is another page, so nothing that
 * was chosen, sent or answered carries over.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import type { ReactNode, RefObject } from "react";
import { api } from "../api/client";
import type { Failure } from "../api/client";
import type {
  AccountView, CaptureHistoryRow, CaptureHistoryView, CaptureRequestView, CaptureSchedulesView, CropOption, CropSessionView,
  DirectAnalysisView, FarmRecordView
} from "../api/contract";
import { navigate } from "../app/router";
import { Button, Card, FailurePanel, Field, Icons, PageHead, Pill, StatePanel } from "../components/ui";
import type { PillTone } from "../components/ui";
import { INTL_LOCALE } from "../i18n/catalogue";
import type { MessageKey } from "../i18n/catalogue";
import { cropName, leafName } from "../i18n/crops";
import { useI18n } from "../i18n/I18nProvider";
import { useReads } from "../state/live";
import { openRequests } from "../state/photos";
import { useFarmZone } from "../state/farmZone";
import type { When } from "../state/farmZone";
import { mayDo } from "../state/places";
import { useSession } from "../state/Session";
import { ChoosePlace } from "./Overview";

type Way = "quick" | "request";
type Lens = "off" | "opening" | "live" | "denied" | "none";
type Photo = { blob: Blob; url: string; from: "camera" | "file"; width: number | null; height: number | null };

/** What the farm's model said, or why there is nothing to say. */
type Outcome =
  | { kind: "answer"; label: string | null; score: number | null; unclear: boolean; crop: string | null; kept: boolean;
      analysis: DirectAnalysisView | null }
  | { kind: "stop"; title: MessageKey; body: MessageKey; tone: "care" | "stop"; again: "send" | "check" | null };
type Track = { captureId: string; outcome: Outcome | null };

const MAX_BYTES = 8 * 1024 * 1024;
/** The farm refuses a picture with a shorter side than this. Saying so here saves a journey. */
const MIN_SIDE = 96;
const EVERY = ["5", "15", "30", "60", "240", "1440"] as const;
const KNOWN_EVERY = new Set<string>(["1", ...EVERY]);
const JOB_TONE: Record<string, PillTone> = {
  PENDING: "info", CLAIMED_OR_RUNNING: "info", RETRY_PENDING: "info", SUCCEEDED: "ok", INCONCLUSIVE: "warn",
  UNAVAILABLE_OR_DEGRADED: "warn", TERMINAL_FAILURE: "danger"
};
const WAITING = new Set(["PENDING", "CLAIMED_OR_RUNNING", "RETRY_PENDING"]);
/** States the farm accepts another check for. */
const MAY_CHECK = new Set(["PENDING", "RETRY_PENDING", "UNAVAILABLE_OR_DEGRADED"]);
const CROP_REASON = /^(CROP_|MODEL_NOT_APPROVED)/;

const stop = (name: string, body: MessageKey, tone: "care" | "stop", again: "send" | "check" | null = null): Outcome =>
  ({ kind: "stop", title: `leaf.stop.${name}.title` as MessageKey, body, tone, again });

/** Why a photo got no answer, by the step that was refused. The farm's own words are never shown. */
function refused(failure: Failure, step: "quick" | "upload" | "check"): Outcome {
  const code = "code" in failure ? failure.code ?? "" : "";
  const said = "detail" in failure ? failure.detail : "";
  if (CROP_REASON.test(code)) return stop("crop", "leaf.stop.crop.body", "stop");
  if (code === "JPEG_MIN_SIDE_TOO_SMALL" || (code === "IMAGE_INVALID" && /too small/i.test(said))) return stop("small", "leaf.stop.small.body", "care");
  if (code === "IMAGE_INVALID" && /uniform|usable content/i.test(said)) return stop("plain", "leaf.stop.plain.body", "care");
  if (code === "MEDIA_TYPE_NOT_ACCEPTED") return stop("jpeg", "leaf.photo.jpeg", "care");
  if (code === "IMAGE_INVALID" || code.startsWith("JPEG_")) return stop("broken", "leaf.stop.broken.body", "care");
  if (code === "CAPTURE_EXPIRED") return stop("expired", step === "check" ? "leaf.stop.expiredKept.body" : "leaf.stop.expired.body", "care");
  if (code === "CAPTURE_CONFLICT") return stop("answered", "leaf.stop.answered.body", "care");
  if (code === "LEASE_HELD") return stop("busy", "leaf.stop.busy.body", "care");
  if (step === "upload" && (code === "CAPTURE_REQUEST_UNKNOWN" || failure.state === "notFound")) return stop("unknown", "leaf.stop.unknown.body", "care");
  if (failure.state === "unavailable" && step === "quick") return stop("model", "leaf.stop.model.body", "care", "send");
  if (failure.state === "invalid") return stop("refused", "leaf.stop.refused.body", "stop");
  return stop("lost", step === "quick" ? "leaf.stop.lost.quick" : step === "upload" ? "leaf.stop.lost.upload" : "leaf.stop.lost.check",
    "care", step === "check" ? "check" : "send");
}

type Job = { state: string | null; reason: string | null; label: string | null; score: number | null; crop: string | null };

/** What the state of a stored photo's check means for a reader. */
function settled(job: Job): Outcome {
  if (job.state === "SUCCEEDED" || job.state === "INCONCLUSIVE") {
    return { kind: "answer", label: job.label, score: job.score, unclear: job.state === "INCONCLUSIVE" || !job.label,
             crop: job.crop, kept: true, analysis: null };
  }
  if (job.state === "UNAVAILABLE_OR_DEGRADED") {
    return CROP_REASON.test(job.reason ?? "") ? stop("crop", "leaf.stop.crop.body", "stop")
      : stop("model", "leaf.stop.model.kept", "care", "check");
  }
  if (job.state === "TERMINAL_FAILURE") return stop("failed", "leaf.stop.failed.body", "stop");
  return stop("wait", "leaf.stop.wait.body", "care");
}

type Reads = {
  farms: { farms: FarmRecordView[] }; seasons: { cropSessions: CropSessionView[] }; account: AccountView;
  crops: { crops: CropOption[] }; saved: CaptureHistoryView; requests: { requests: CaptureRequestView[] }; plan: CaptureSchedulesView;
};

export function CameraPage() {
  const { session, scope } = useSession();
  if (!scope || scope.farm === "*" || !scope.plot || scope.plot === "*") return <ChoosePlace farm={scope && scope.farm !== "*" ? scope.farm : null} />;
  const key = `${session?.actor.id}::${scope.farm}::${scope.plot}`;
  return <LeafPage key={key} id={key} farm={scope.farm} plot={scope.plot} />;
}

function LeafPage({ id, farm, plot }: { id: string; farm: string; plot: string }) {
  const { t, locale } = useI18n();
  const [waiting, setWaiting] = useState(false);
  const [environment, setEnvironment] = useState<"greenhouse" | "open_field" | null>(null);
  const scope = { farm, plot };
  const reads = useReads<Reads>(id, {
    farms: { id: "farms", every: 300_000, within: 15_000, read: () => api.farms() },
    seasons: { id: "seasons", every: 120_000, within: 15_000, read: () => api.cropSessions(scope) },
    account: { id: "account", every: 300_000, within: 15_000, read: () => api.account() },
    crops: environment ? { id: environment, every: 600_000, within: 20_000, read: () => api.crops(environment) } : null,
    saved: { id: "saved", every: waiting ? 8_000 : 60_000, within: 15_000, read: () => api.captureHistory(scope, 50) },
    requests: { id: "requests", every: 60_000, within: 15_000, read: (signal) => api.captureRequests(scope, signal) },
    plan: { id: "plan", every: 60_000, within: 15_000, read: () => api.captureSchedules(scope) }
  });
  const { farms, seasons, account, crops, saved, requests, plan } = reads.slots;

  const record = farms?.data?.farms?.find((entry) => entry.farm === farm);
  const ground = record?.plots?.find((entry) => entry.plot === plot);
  const { when } = useFarmZone(farms ? record?.timezone ?? null : undefined);
  const kind = ground?.environment === "greenhouse" || ground?.environment === "open_field" ? ground.environment : null;
  useEffect(() => { setEnvironment(kind); }, [kind]);

  const rows = saved?.data?.captures ?? [];
  const running = rows.some((row) => WAITING.has(row.jobState ?? ""));
  useEffect(() => { setWaiting(running); }, [running]);

  const growing = [...new Set((seasons?.data?.cropSessions ?? []).filter((row) => row.farm === farm && row.plot === plot
    && String(row.status ?? "").toUpperCase() === "ACTIVE").map((row) => String(row.crop ?? "").trim()).filter(Boolean))];
  const crop = growing.length === 1 ? growing[0]! : null;
  const checked = (crops?.data?.crops ?? []).filter((row) => row.leafCheck);
  const noModel = crop !== null && crops?.data?.crops?.find((row) => row.id === crop)?.leafCheck === false;
  // Without an answer about this account the page offers the act, and the farm decides.
  const readOnly = account?.data?.scopes ? !mayDo(account.data, "assets:write", farm, plot) : false;

  const open = openRequests(requests?.data?.requests ?? [], rows);

  const setup = <Button variant="primary" onClick={() => navigate("/setup")}>{t("control.setup")}</Button>;
  let body: ReactNode;
  if (!seasons) body = <StatePanel kind="loading" />;
  else if (!seasons.data) {
    body = seasons.failure?.state === "denied" || seasons.failure?.state === "unauthenticated"
      ? <FailurePanel failure={seasons.failure} />
      : <StatePanel kind="custom" tone="unavailable" title={ground?.label ?? plot} body={t("leaf.crop.unread")}
                    actions={<Button onClick={reads.check}>{t("common.retry")}</Button>} />;
  } else if (growing.length === 0) {
    body = <StatePanel kind="custom" title={t("leaf.crop.none.title")} body={t("leaf.crop.none.body")} actions={setup} />;
  } else if (growing.length > 1) {
    body = <StatePanel kind="custom" title={t("leaf.crop.many.title")} body={t("leaf.crop.many.body")} actions={setup} />;
  } else if (noModel) {
    const list = checked.map((row) => cropName(locale, row.id, row.label));
    body = <StatePanel kind="custom" tone="unavailable" title={t("leaf.crop.noModel.title", { crop: cropName(locale, crop) })}
      body={list.length ? t("leaf.crop.noModel.body", { list: new Intl.ListFormat(INTL_LOCALE[locale]).format(list) }) : t("leaf.crop.noModel.plain")} />;
  } else if (readOnly) {
    body = <p className="notice notice--info"><Icons.lock size={18} /><span>{t("leaf.readOnly")}</span></p>;
  } else {
    // Another crop is another question: an answer about the old one does not stay.
    body = <LeafCheck key={crop} farm={farm} plot={plot} crop={crop!} open={open} rows={rows} when={when} onStored={reads.check} />;
  }

  return (
    <>
      <PageHead title={t("leaf.title")} lede={t("leaf.lede")} eyebrow={t("nav.group.work")} />
      <dl className="facts place-facts">
        <div><dt>{t("control.plot")}</dt><dd>{[ground?.label ?? plot, record?.label ?? farm].join(" · ")}</dd></div>
        <div><dt>{t("leaf.place.crop")}</dt>
          <dd>{growing.length ? growing.map((entry) => cropName(locale, entry)).join(" · ") : "—"}</dd></div>
      </dl>
      {body}
      <SavedPhotos slot={saved} when={when} readOnly={readOnly} onChecked={reads.check} />
      <PhotoPlan slot={plan} when={when} farm={farm} plot={plot} open={requests?.data && saved?.data ? open.length : null}
                 readOnly={readOnly} onSaved={reads.check} />
    </>
  );
}

/** False once the page is gone, so a late reply has nowhere to land. */
function useAlive() {
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  return alive;
}

export function useScore() {
  const { t, formatNumber } = useI18n();
  return useCallback((score: number | null): string => (score === null ? t("leaf.result.noScore")
    : formatNumber(score, { style: "percent", minimumFractionDigits: 1, maximumFractionDigits: 1 })), [t, formatNumber]);
}

/** A share between 0 and 1, whichever way the farm wrote it. Anything else is not a score. */
export function share(value: number | null | undefined, unit: string | null): number | null {
  if (typeof value !== "number" || !Number.isFinite(value)) return null;
  const part = unit === "percent" ? value / 100 : value;
  return part >= 0 && part <= 1 ? part : null;
}

/* ------------------------------------------------------------------ the photo and its answer */

function LeafCheck({ farm, plot, crop, open, rows, when, onStored }: {
  farm: string; plot: string; crop: string; open: CaptureRequestView[]; rows: CaptureHistoryRow[]; when: When; onStored: () => void;
}) {
  const { t, formatNumber } = useI18n();
  const alive = useAlive();
  const video = useRef<HTMLVideoElement | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const heading = useRef<HTMLHeadingElement | null>(null);
  const picker = useRef<HTMLInputElement | null>(null);
  /** Counts what was asked. An answer to an earlier photo or purpose is dropped. */
  const turn = useRef(0);
  const [way, setWay] = useState<Way>("quick");
  const [requestId, setRequestId] = useState<string | null>(null);
  const [lens, setLens] = useState<Lens>("off");
  const [photo, setPhoto] = useState<Photo | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState<"quick" | "upload" | "check" | null>(null);
  const [quick, setQuick] = useState<Outcome | null>(null);
  const [track, setTrack] = useState<Track | null>(null);

  // The chosen request, or the newest one while none was chosen or the chosen one is gone.
  const target = track ? null : open.find((row) => row.requestId === requestId) ?? open[0] ?? null;

  const closeLens = useCallback(() => {
    stream.current?.getTracks().forEach((entry) => entry.stop());
    stream.current = null;
  }, []);
  useEffect(() => closeLens, [closeLens]);
  const url = photo?.url;
  useEffect(() => () => { if (url) URL.revokeObjectURL(url); }, [url]);

  const forget = () => { turn.current += 1; setBusy(null); setQuick(null); setTrack(null); setProblem(null); };
  const setNewPhoto = (blob: Blob | null, from: "camera" | "file") => {
    forget();
    setPhoto(blob ? { blob, url: URL.createObjectURL(blob), from, width: null, height: null } : null);
  };
  const choose = (file: File | null) => {
    // Closing the file window without a choice is not a choice.
    if (!file) return;
    closeLens(); setLens("off");
    const bad = file.type !== "image/jpeg" && file.type !== "image/png" ? t("leaf.photo.type")
      : file.size > MAX_BYTES ? t("leaf.photo.big", { mb: formatNumber(MAX_BYTES / (1024 * 1024)) }) : null;
    setNewPhoto(bad ? null : file, "file");
    setProblem(bad);
  };
  const seen = (width: number, height: number) => {
    if (width && height && Math.min(width, height) < MIN_SIDE) {
      setPhoto(null); setProblem(t("leaf.photo.tiny", { side: formatNumber(MIN_SIDE) }));
    } else setPhoto((now) => (now ? { ...now, width, height } : now));
  };

  const openLens = async () => {
    if (!navigator.mediaDevices?.getUserMedia) { setLens("none"); return; }
    setNewPhoto(null, "camera");
    setLens("opening");
    try {
      const given = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" }, audio: false });
      if (!alive.current) { given.getTracks().forEach((entry) => entry.stop()); return; }
      closeLens();
      stream.current = given;
      if (video.current) { video.current.srcObject = given; await video.current.play().catch(() => undefined); }
      if (alive.current) setLens("live");
    } catch (error) {
      const name = error instanceof DOMException ? error.name : "";
      if (alive.current) setLens(name === "NotAllowedError" || name === "SecurityError" ? "denied" : "none");
    }
  };
  const take = () => {
    const view = video.current;
    if (!view?.videoWidth) return;
    const canvas = document.createElement("canvas");
    canvas.width = view.videoWidth;
    canvas.height = view.videoHeight;
    canvas.getContext("2d")?.drawImage(view, 0, 0);
    canvas.toBlob((blob) => {
      if (!blob || !alive.current) return;
      closeLens(); setLens("off");
      setNewPhoto(blob, "camera");
    }, "image/jpeg", 0.92);
  };

  const check = async (captureId: string) => {
    const mine = ++turn.current;
    setBusy("check");
    setTrack({ captureId, outcome: null });
    const result = await api.runInference(captureId);
    if (!alive.current || mine !== turn.current) return;
    setBusy(null);
    setTrack({ captureId, outcome: result.state === "ok"
      ? settled({ state: result.data.state, reason: result.data.reason, label: result.data.label, score: share(result.data.confidence, "probability"), crop })
      : refused(result, "check") });
    onStored();
  };
  const send = async () => {
    if (!photo) return;
    const mine = ++turn.current;
    setQuick(null); setTrack(null);
    if (way === "quick") {
      setBusy("quick");
      const result = await api.analyseDirect(photo.blob, { farm, plot });
      if (!alive.current || mine !== turn.current) return;
      setBusy(null);
      if (result.state !== "ok") { setQuick(refused(result, "quick")); return; }
      const rule = result.data.rule5 as { details?: { result_type?: string } } | null;
      setQuick({ kind: "answer", label: result.data.label, score: share(result.data.confidence, result.data.confidenceUnit),
                 unclear: !result.data.label || result.data.status === "inconclusive" || rule?.details?.result_type === "inconclusive",
                 crop: result.data.crop, kept: false, analysis: result.data });
      return;
    }
    if (!target) return;
    setBusy("upload");
    const stored = await api.uploadCapture(photo.blob, target.requestId, { farm, plot });
    if (!alive.current || mine !== turn.current) { if (alive.current) onStored(); return; }
    if (stored.state !== "ok") { setBusy(null); setQuick(refused(stored, "upload")); onStored(); return; }
    await check(stored.data.captureId);
  };

  // A stored photo's check can finish later than the answer to the act: its own record then speaks.
  const row = track ? rows.find((entry) => entry.captureId === track.captureId) : undefined;
  const later = row && !busy && (row.jobState === "SUCCEEDED" || row.jobState === "INCONCLUSIVE" || row.jobState === "TERMINAL_FAILURE")
    ? settled({ state: row.jobState, reason: row.reason, label: row.label, score: share(row.confidence, row.confidenceUnit), crop: row.crop }) : null;
  const outcome = track ? later ?? track.outcome : quick;
  const arrived = outcome ? `${track?.captureId ?? "quick"}:${outcome.kind}` : "";
  useEffect(() => { if (arrived) heading.current?.focus(); }, [arrived]);

  const change = (next: Way) => { if (next !== way) { forget(); setWay(next); } };
  const jpegOnly = way === "request" && photo !== null && photo.blob.type === "image/png";
  const started = busy !== null || outcome !== null;

  return (
    <section className="leaf" aria-label={t("leaf.photo")}>
      <div className="leaf-stage" data-busy={busy ? "true" : undefined}>
        {photo ? (
          <img src={photo.url} alt={t("leaf.photo.alt")} onLoad={(event) => seen(event.currentTarget.naturalWidth, event.currentTarget.naturalHeight)}
               onError={() => { setPhoto(null); setProblem(t("leaf.photo.broken")); }} />
        ) : (
          <>
            <video ref={video} playsInline muted hidden={lens !== "live"} aria-label={t("leaf.photo.live")} />
            {lens === "live" ? null : (
              <div className="leaf-empty">
                {lens === "opening" ? <span className="spinner" aria-hidden="true" /> : <Icons.leaf size={56} />}
                <p>{lens === "opening" ? t("leaf.photo.opening") : t("leaf.photo.tips")}</p>
              </div>
            )}
          </>
        )}
        {busy ? <span className="leaf-scan" aria-hidden="true" /> : null}
      </div>

      <div className="leaf-side">
        <fieldset className="leaf-way" disabled={busy !== null}>
          <legend>{t("leaf.way")}</legend>
          <div className="types">
            <button type="button" aria-pressed={way === "quick"} onClick={() => change("quick")}>
              <b>{t("leaf.way.quick")}</b><span>{t("leaf.way.quick.body")}</span></button>
            <button type="button" aria-pressed={way === "request"} disabled={!open.length && way !== "request"} onClick={() => change("request")}>
              <b>{t("leaf.way.request")}</b><span>{t(open.length || way === "request" ? "leaf.way.request.body" : "leaf.way.none")}</span></button>
          </div>
        </fieldset>
        {way === "request" && !started ? (target ? (
          <Field id="leaf-request" label={t("leaf.request.label")} hint={t("leaf.request.short")}>
            <select id="leaf-request" className="input" value={target.requestId} onChange={(event) => setRequestId(event.target.value)}>
              {open.slice(0, 8).map((entry, index) => (
                <option key={entry.requestId} value={entry.requestId}>
                  {index ? when(entry.requestedAtUtc) : t("leaf.request.newest", { when: when(entry.requestedAtUtc) })}
                </option>
              ))}
            </select>
          </Field>
        ) : <p className="small">{t("leaf.way.none")}</p>) : null}

        {photo ? (
          <p className="small" role="status">
            {t(photo.from === "camera" ? "leaf.photo.fromCamera" : "leaf.photo.fromFile")}
            {photo.width && photo.height ? <> <bdi>{t("leaf.photo.size", { width: formatNumber(photo.width), height: formatNumber(photo.height) })}</bdi></> : null}
          </p>
        ) : null}
        {lens === "denied" || lens === "none" ? (
          <p className="notice notice--warn" role="alert"><Icons.camera size={18} />
            <span>{t(lens === "denied" ? "leaf.photo.denied" : "leaf.photo.noCamera")}</span></p>
        ) : null}
        {problem || jpegOnly ? (
          <p className="notice notice--warn" role="alert"><Icons.alert size={18} /><span>{problem ?? t("leaf.photo.jpeg")}</span></p>
        ) : null}

        <div className="leaf-acts">
          {photo && !outcome ? (
            <Button variant="primary" size="lg" data-action="send-leaf" disabled={busy !== null || jpegOnly || (way === "request" && !target)}
                    onClick={() => { void send(); }}>
              {busy ? <span className="spinner" aria-hidden="true" /> : null}
              {t(way === "quick" ? "leaf.send.quick" : "leaf.send.request")}
            </Button>
          ) : null}
          {lens === "live" ? (
            <>
              <Button variant="primary" size="lg" onClick={take}>{t("leaf.photo.take")}</Button>
              <Button onClick={() => { closeLens(); setLens("off"); }}>{t("leaf.photo.close")}</Button>
            </>
          ) : null}
          <input id="camera-file" ref={picker} className="sr-only" type="file" accept="image/jpeg,image/png" tabIndex={-1} aria-hidden="true"
                 onChange={(event) => { choose(event.target.files?.[0] ?? null); event.target.value = ""; }} />
          {lens !== "live" ? (
            <Button variant={photo ? "default" : "primary"} size={photo ? "md" : "lg"}
                    disabled={busy !== null || lens === "opening"} onClick={() => picker.current?.click()}>
              {t(outcome?.kind === "answer" ? "leaf.result.again" : photo ? "leaf.photo.other" : "camera.file.choose")}
            </Button>
          ) : null}
          {!photo && (lens === "off" || lens === "denied" || lens === "none") ? (
            <Button size="lg" onClick={() => { void openLens(); }}><Icons.camera size={20} />{t("leaf.photo.open")}</Button>
          ) : null}
        </div>
        <p className="small leaf-now" role="status" aria-live="polite">
          {busy ? t(busy === "quick" ? "leaf.sending.quick" : busy === "upload" ? "leaf.sending.upload" : "leaf.sending.check") : ""}
        </p>
      </div>

      {track || busy === "upload" ? <TrackLine saved={track !== null} busy={busy} outcome={outcome} /> : null}
      {outcome ? (
        <Result outcome={outcome} heading={heading} onAgain={outcome.kind === "stop" && outcome.again
          ? () => { if (outcome.again === "check" && track) void check(track.captureId); else void send(); } : null} />
      ) : null}
    </section>
  );
}

function TrackLine({ saved, busy, outcome }: { saved: boolean; busy: string | null; outcome: Outcome | null }) {
  const { t } = useI18n();
  const done = outcome?.kind === "answer";
  const steps: [MessageKey, "done" | "now" | "stop" | "next"][] = [
    ["leaf.track.saved", saved ? "done" : "now"],
    ["leaf.track.check", !saved ? "next" : busy === "check" ? "now" : done ? "done" : outcome?.kind === "stop" && outcome.title !== "leaf.stop.wait.title"
      && outcome.title !== "leaf.stop.busy.title" ? "stop" : "now"],
    ["leaf.track.result", done ? "done" : "next"]
  ];
  return (
    <ol className="track" aria-label={t("leaf.track")}>
      {steps.map(([key, state]) => (
        <li key={key} data-state={state} aria-current={state === "now" ? "step" : undefined}>
          <span className="track-dot" aria-hidden="true">{state === "done" ? <Icons.check size={16} /> : state === "stop" ? <Icons.close size={16} /> : null}</span>
          {t(key)}
        </li>
      ))}
    </ol>
  );
}

function Result({ outcome, heading, onAgain }: {
  outcome: Outcome; heading: RefObject<HTMLHeadingElement>; onAgain: (() => void) | null;
}) {
  const { t, locale } = useI18n();
  const score = useScore();
  if (outcome.kind === "stop") {
    return (
      <div className="verdict" data-tone={outcome.tone}>
        <span className="verdict-icon" aria-hidden="true"><Icons.alert size={30} /></span>
        <div className="guide-head">
          <h2 ref={heading} tabIndex={-1}>{t(outcome.title)}</h2>
          <p>{t(outcome.body)}</p>
          {onAgain ? <div className="leaf-acts"><Button variant="primary" onClick={onAgain}>{t("leaf.stop.again")}</Button></div> : null}
        </div>
      </div>
    );
  }
  const { label, analysis } = outcome;
  const healthy = !outcome.unclear && /healthy$/i.test(label ?? "");
  const named = label ? leafName(locale, label) : "";
  const notes = (analysis?.rule5 as { details?: { guidance_reviewed?: boolean } } | null)?.details?.guidance_reviewed === true;
  const TitleIcon = outcome.unclear ? Icons.eye : Icons.leaf;
  return (
    <div className="verdict" data-tone={healthy ? "good" : "care"}>
      <span className="verdict-icon" aria-hidden="true"><TitleIcon size={30} /></span>
      <div className="guide-head">
        <h2 ref={heading} tabIndex={-1}>{outcome.unclear ? t("leaf.result.unclear") : healthy ? t("leaf.result.healthy") : t("leaf.result.match", { label: named })}</h2>
        {outcome.unclear && label ? <p>{t("leaf.result.unclear.match", { label: named })}</p> : null}
        <p>{t(outcome.unclear ? "leaf.result.unclear.body" : healthy ? "leaf.result.healthy.body" : "leaf.result.match.body")}</p>
      </div>
      <div className="score">
        <span>{outcome.score === null ? t("leaf.result.noScore") : t("leaf.result.score", { value: score(outcome.score) })}</span>
        {outcome.score === null ? null : <span className="score-bar" aria-hidden="true"><i style={{ inlineSize: `${outcome.score * 100}%` }} /></span>}
      </div>
      <div className="leaf-notes">
        {outcome.score === null ? null : <p>{t("leaf.result.scoreMeans")}</p>}
        <p>{t(outcome.kept ? "leaf.result.kept" : "leaf.result.notKept")}</p>
        <details className="explain">
          <summary>{t("leaf.result.limits")}</summary>
          <ul className="why">
            {outcome.crop ? <li>{t("leaf.result.limit.crop", { crop: cropName(locale, outcome.crop) })}</li> : null}
            {/* Every model the farm holds is marked by its own registry as not yet validated. */}
            {!analysis || /development|pending|blocked/i.test(analysis.releaseStatus ?? "") ? <li>{t("leaf.result.limit.release")}</li> : null}
            <li>{t("leaf.result.limit.act")}</li>
            {notes ? null : <li>{t("leaf.result.limit.notes")}</li>}
          </ul>
        </details>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ what the farm keeps */

function SavedPhotos({ slot, when, readOnly, onChecked }: {
  slot: { data: CaptureHistoryView | null; failure: Failure | null; readAt: number | null } | undefined; when: When; readOnly: boolean; onChecked: () => void;
}) {
  const { t, locale } = useI18n();
  const score = useScore();
  const alive = useAlive();
  const [busy, setBusy] = useState<string | null>(null);
  const [said, setSaid] = useState<{ id: string; key: MessageKey } | null>(null);
  const rows = slot?.data?.captures ?? [];
  const again = async (captureId: string) => {
    setBusy(captureId); setSaid(null);
    const result = await api.runInference(captureId);
    if (!alive.current) return;
    setBusy(null);
    const outcome = result.state === "ok" ? settled({ state: result.data.state, reason: result.data.reason, label: result.data.label,
      score: null, crop: null }) : refused(result, "check");
    if (outcome.kind === "stop") setSaid({ id: captureId, key: outcome.body });
    onChecked();
  };
  return (
    <Card className="block leaf-saved" aria-labelledby="leaf-saved">
      <div className="block-head"><h2 id="leaf-saved"><Icons.camera size={22} />{t("leaf.saved.title")}</h2></div>
      <p className="small">{t("leaf.saved.body")}</p>
      {!slot ? <StatePanel kind="loading" /> : null}
      {slot?.failure ? (
        <p className="notice notice--warn" role="status"><Icons.info size={18} /><span>{slot.data && slot.readAt
          ? t("leaf.saved.stale", { when: when(slot.readAt) }) : t("leaf.saved.unread")}</span></p>
      ) : null}
      {slot?.data && !rows.length ? <p className="absent">{t("leaf.saved.empty")}</p> : null}
      {rows.length ? (
        <ul className="list">
          {rows.map((row) => {
            const state = row.jobState && JOB_TONE[row.jobState] ? row.jobState : "unknown";
            const value = share(row.confidence, row.confidenceUnit);
            return (
              <li key={row.captureId} className="row-item">
                <span className="row-main">
                  <span className="row-title">{row.label ? leafName(locale, row.label) : t("leaf.saved.none")}</span>
                  <span className="row-meta">
                    {[when(row.admittedAtUtc), row.crop ? cropName(locale, row.crop) : t("leaf.saved.noCrop"),
                      value === null ? null : t("leaf.saved.score", { value: score(value) })].filter(Boolean).join(" · ")}
                  </span>
                  {said?.id === row.captureId ? <span className="row-meta" role="status">{t(said.key)}</span> : null}
                </span>
                <span className="inline">
                  <Pill tone={JOB_TONE[state] ?? "muted"}>{t(`leaf.job.${state}` as MessageKey)}</Pill>
                  {!readOnly && MAY_CHECK.has(state) && !CROP_REASON.test(row.reason ?? "") ? (
                    <Button size="sm" disabled={busy !== null} onClick={() => { void again(row.captureId); }}>
                      {t(busy === row.captureId ? "leaf.saved.checking" : "leaf.saved.check")}</Button>
                  ) : null}
                </span>
              </li>
            );
          })}
        </ul>
      ) : null}
    </Card>
  );
}

function PhotoPlan({ slot, when, farm, plot, open, readOnly, onSaved }: {
  slot: { data: CaptureSchedulesView | null; failure: Failure | null } | undefined; when: When; farm: string; plot: string;
  open: number | null; readOnly: boolean; onSaved: () => void;
}) {
  const { t, formatNumber } = useI18n();
  const alive = useAlive();
  const [minutes, setMinutes] = useState("30");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ text: string; bad: boolean } | null>(null);
  const every = (value: number) => t(KNOWN_EVERY.has(String(value)) ? `leaf.every.${value}` as MessageKey : "leaf.every.other", { minutes: formatNumber(value) });
  const plans = slot?.data?.schedules ?? [];
  const beat = slot?.data?.workers?.[0]?.lastHeartbeatUtc ?? null;
  const act = async (ask: () => Promise<{ state: string }>, done: string | null) => {
    setBusy(true); setNote(null);
    const result = await ask();
    if (!alive.current) return;
    setBusy(false);
    setNote(result.state === "ok" ? (done ? { text: done, bad: false } : null) : { text: t("leaf.plan.failed"), bad: true });
    onSaved();
  };
  return (
    <Card className="block leaf-plan" aria-labelledby="leaf-plan">
      <div className="block-head"><h2 id="leaf-plan"><Icons.bell size={22} />{t("leaf.plan.title")}</h2></div>
      <p className="small">{t("leaf.plan.body")}</p>
      {!slot ? <StatePanel kind="loading" /> : null}
      {slot && !slot.data ? <p className="absent">{t("leaf.plan.unread")}</p> : null}
      {slot?.data && !plans.length ? <p className="absent">{t("leaf.plan.none")}</p> : null}
      {plans.length ? (
        <ul className="list">
          {plans.map((plan) => (
            <li key={plan.scheduleId} className="row-item">
              <span className="row-main">
                <span className="row-title">{plan.intervalSeconds ? t("leaf.plan.every", { every: every(Math.round(plan.intervalSeconds / 60)) }) : t("leaf.plan.everyUnknown")}</span>
                <span className="row-meta">{!plan.enabled ? t("leaf.plan.off") : plan.nextDueUtc
                  ? t("leaf.plan.next", { at: when(plan.nextDueUtc) }) : t("leaf.plan.noNext")}</span>
              </span>
              <span className="inline">
                <Pill tone={plan.enabled ? "ok" : "muted"}>{t(plan.enabled ? "leaf.plan.on" : "leaf.plan.paused")}</Pill>
                {readOnly ? null : (
                  <Button size="sm" disabled={busy} onClick={() => { void act(() => api.setCaptureScheduleEnabled(plan.scheduleId, !plan.enabled), null); }}>
                    {t(plan.enabled ? "leaf.plan.pause" : "leaf.plan.resume")}</Button>
                )}
              </span>
            </li>
          ))}
        </ul>
      ) : null}
      {slot?.data && !readOnly ? (
        <div className="leaf-every">
          <Field id="leaf-every" label={t("leaf.plan.label")}>
            <select id="leaf-every" className="input" value={minutes} onChange={(event) => setMinutes(event.target.value)}>
              {EVERY.map((value) => <option key={value} value={value}>{every(Number(value))}</option>)}
            </select>
          </Field>
          <Button disabled={busy} onClick={() => { void act(() => api.saveCaptureSchedule({ farm, plot }, Number(minutes)), t("leaf.plan.saved", { every: every(Number(minutes)) })); }}>
            {t("leaf.plan.save")}</Button>
        </div>
      ) : null}
      {note ? <p className={note.bad ? "field-error" : "small"} role={note.bad ? "alert" : "status"}>{note.text}</p> : null}
      {slot?.data ? (
        <p className="small">{open ? `${t("leaf.plan.open", { count: formatNumber(open) })}. ` : ""}
          {beat ? t("leaf.plan.worker", { at: when(beat) }) : t("leaf.plan.noWorker")}</p>
      ) : null}
    </Card>
  );
}
