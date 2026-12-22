import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { Failure } from "../api/client";
import type {
  CaptureHistoryView, CaptureRequestView, CaptureSchedulesView, CropSessionView,
  DirectAnalysisView, InferenceView, UploadReceiptView
} from "../api/contract";
import { useI18n } from "../i18n/I18nProvider";
import { leafName } from "../i18n/crops";
import { useSession } from "../state/Session";
import { Button, Card, FailurePanel, Field, PageHead, Pill, StatePanel } from "../components/ui";

type CameraState = "idle" | "starting" | "live" | "denied" | "unsupported" | "error";
type FrameOrigin = "camera" | "file";

const MAX_BYTES = 8 * 1024 * 1024;
const ACCEPTED = ["image/jpeg", "image/png"];

/** A crop's own name, as the farm records it, in sentence case. */
function cropLabel(crop: string): string {
  const name = String(crop ?? "").trim();
  return name ? name.charAt(0).toUpperCase() + name.slice(1) : "";
}

/** A percentage from a probability, for the readable line only. */
function asPercent(value: number): string {
  return `${(value * 100).toFixed(1)}%`;
}

/**
 * Camera and plant health.
 *
 * Two paths, kept visibly apart because they are not the same act:
 *
 *  * **Direct analysis** sends a frame the operator supplies to the crop-specific prediction
 *    endpoint and shows the answer. Nothing durable is created, no capture request is
 *    consumed, and no camera is claimed to have taken the picture.
 *  * **Durable capture** admits the frame against a waiting request, stores it, and settles a
 *    registered inference job. That is the record the rest of the notebook reads.
 *
 * Neither path may imply that a physical camera produced a user-uploaded image, and neither
 * presents a confidence as a diagnosis. The crop is never chosen on this page: it is what the
 * selected plot is actually growing, read from the farm's own crop sessions.
 */
export function CameraPage() {
  const { t, locale, formatDateTime, formatNumber } = useI18n();
  const { scope } = useSession();
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const [state, setState] = useState<CameraState>("idle");
  const [frame, setFrame] = useState<Blob | null>(null);
  const [origin, setOrigin] = useState<FrameOrigin | null>(null);
  const [frameUrl, setFrameUrl] = useState<string | null>(null);
  const [frameProblem, setFrameProblem] = useState<string | null>(null);
  const [requests, setRequests] = useState<CaptureRequestView[] | null>(null);
  const [requestId, setRequestId] = useState<string>("");
  const [receipt, setReceipt] = useState<UploadReceiptView | null>(null);
  const [inference, setInference] = useState<InferenceView | null>(null);
  const [analysis, setAnalysis] = useState<DirectAnalysisView | null>(null);
  const [history, setHistory] = useState<CaptureHistoryView | null>(null);
  const [seasons, setSeasons] = useState<CropSessionView[] | null>(null);
  const [schedules, setSchedules] = useState<CaptureSchedulesView | null>(null);
  const [intervalMinutes, setIntervalMinutes] = useState("30");
  const [scheduleBusy, setScheduleBusy] = useState(false);
  const [scheduleNote, setScheduleNote] = useState<string | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [busy, setBusy] = useState(false);

  const concrete = scope !== null && scope.farm !== "*";
  const farm = concrete && scope ? scope.farm : null;
  const plot = concrete && scope && scope.plot ? scope.plot : null;

  const clearFrame = useCallback(() => {
    setFrame(null);
    setOrigin(null);
    setFrameUrl((current) => {
      if (current) URL.revokeObjectURL(current);
      return null;
    });
  }, []);

  const stop = useCallback(() => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    setState("idle");
  }, []);

  useEffect(() => {
    if (!concrete) return;
    let cancelled = false;
    const run = async () => {
      const [seasonResult, historyResult, requestResult] = await Promise.all([
        api.cropSessions(plot ? { farm: scope.farm, plot } : { farm: scope.farm }),
        api.captureHistory(scope, 20),
        api.captureRequests(scope)
      ]);
      if (cancelled) return;
      setSeasons(seasonResult.state === "ok" ? seasonResult.data.cropSessions : null);
      if (historyResult.state === "ok") setHistory(historyResult.data);
      if (requestResult.state === "ok") setRequests(requestResult.data.requests);
      const scheduleResult = await api.captureSchedules(scope);
      if (cancelled) return;
      if (scheduleResult.state === "ok"
          && Array.isArray(scheduleResult.data.schedules)) setSchedules(scheduleResult.data);
    };
    void run();
    return () => { cancelled = true; };
  }, [concrete, scope, plot]);

  useEffect(() => () => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
  }, []);

  const activeSeasons = (seasons ?? []).filter(
    (row) => String(row.status ?? "").toLowerCase() === "active");
  const activeCrops = [...new Set(activeSeasons
    .map((row) => String(row.crop ?? "").trim()).filter(Boolean))];

  const reload = useCallback(async () => {
    if (!concrete || !scope) return;
    const [seasonResult, historyResult, scheduleResult] = await Promise.all([
      api.cropSessions(plot ? { farm: scope.farm, plot } : { farm: scope.farm }),
      api.captureHistory(scope, 20),
      api.captureSchedules(scope)
    ]);
    if (seasonResult.state === "ok") setSeasons(seasonResult.data.cropSessions);
    if (historyResult.state === "ok") setHistory(historyResult.data);
    if (scheduleResult.state === "ok"
        && Array.isArray(scheduleResult.data.schedules)) setSchedules(scheduleResult.data);
  }, [concrete, scope, plot]);

  const saveSchedule = async () => {
    if (!scope || !concrete) return;
    setScheduleBusy(true);
    setFailure(null);
    setScheduleNote(null);
    const result = await api.saveCaptureSchedule(scope, Number(intervalMinutes));
    setScheduleBusy(false);
    if (result.state !== "ok") { setFailure(result); return; }
    setScheduleNote(t("camera.schedule.saved",
      { minutes: formatNumber(result.data.intervalMinutes) }));
    void reload();
  };

  const toggleSchedule = async (scheduleId: string, enabled: boolean) => {
    setScheduleBusy(true);
    setFailure(null);
    const result = await api.setCaptureScheduleEnabled(scheduleId, enabled);
    setScheduleBusy(false);
    if (result.state !== "ok") { setFailure(result); return; }
    void reload();
  };

  const openCamera = async () => {
    if (!navigator.mediaDevices?.getUserMedia) { setState("unsupported"); return; }
    setState("starting");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "environment" }, audio: false
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play().catch(() => undefined);
      }
      setState("live");
    } catch (error) {
      const name = error instanceof DOMException ? error.name : "";
      setState(name === "NotAllowedError" || name === "SecurityError" ? "denied" : "unsupported");
    }
  };

  const take = () => {
    const video = videoRef.current;
    if (!video || !video.videoWidth) return;
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext("2d")?.drawImage(video, 0, 0);
    canvas.toBlob((blob) => {
      if (!blob) return;
      if (frameUrl) URL.revokeObjectURL(frameUrl);
      setFrame(blob);
      setOrigin("camera");
      setFrameProblem(null);
      setAnalysis(null);
      setReceipt(null);
      setInference(null);
      setFrameUrl(URL.createObjectURL(blob));
      stop();
    }, "image/jpeg", 0.9);
  };

  const chooseFile = (file: File | null) => {
    setAnalysis(null);
    setReceipt(null);
    setInference(null);
    if (!file) { clearFrame(); setFrameProblem(null); return; }
    if (!ACCEPTED.includes(file.type)) {
      clearFrame();
      setFrameProblem(t("camera.file.type"));
      return;
    }
    if (file.size > MAX_BYTES) {
      clearFrame();
      setFrameProblem(t("camera.file.size", { mb: formatNumber(MAX_BYTES / (1024 * 1024)) }));
      return;
    }
    if (frameUrl) URL.revokeObjectURL(frameUrl);
    setFrameProblem(null);
    setFrame(file);
    setOrigin("file");
    setFrameUrl(URL.createObjectURL(file));
  };

  const analyseNow = async () => {
    if (!frame || !scope || !concrete) return;
    setBusy(true);
    setFailure(null);
    setAnalysis(null);
    const result = await api.analyseDirectly(frame, scope, "greenhouse");
    setBusy(false);
    if (result.state === "ok") setAnalysis(result.data);
    else setFailure(result);
  };

  const upload = async () => {
    if (!frame || !scope || !concrete) return;
    setBusy(true);
    setFailure(null);
    const result = await api.uploadCapture(frame, requestId || null, scope);
    if (result.state !== "ok") { setBusy(false); setFailure(result); return; }
    // The receipt is the evidence: a durable upload with the image's own digest. The
    // inference request that follows may well answer "unavailable", and that is what
    // the page will show.
    setReceipt(result.data);
    setInference(null);
    const inferred = await api.runInference(result.data.captureId);
    setBusy(false);
    setInference(inferred.state === "ok" ? inferred.data : null);
    if (inferred.state !== "ok") setFailure(inferred);
    void reload();
  };

  const confidenceLine = (value: number | null, unit: string | null): string => {
    if (value === null) return t("camera.confidence.none");
    if (unit === "percent") return `${formatNumber(value, { maximumFractionDigits: 2 })}%`;
    if (value <= 1) return asPercent(value);
    return formatNumber(value, { maximumFractionDigits: 2 });
  };

  if (!concrete) {
    return (
      <>
        <PageHead title={t("camera.title")} lede={t("camera.lede")} eyebrow={t("nav.group.work")} />
        <StatePanel kind="custom" title={t("camera.needScope.title")}
                    body={t("camera.needScope")} />
      </>
    );
  }

  return (
    <>
      <PageHead title={t("camera.title")} lede={t("camera.lede")} eyebrow={t("nav.group.work")} />

      <Card>
        <div className="card-head">
          <h2>{t("camera.crop.title")}</h2>
        </div>
        {seasons === null ? <p className="muted">{t("common.loading")}</p> : null}
        {seasons !== null && activeCrops.length === 0 ? (
          <StatePanel kind="unavailable" title={t("camera.crop.none.title")}
                      body={t("camera.crop.none.body")} />
        ) : null}
        {activeCrops.length > 0 ? (
          <div className="stack">
            <div className="inline">
              {activeCrops.map((crop) => (
                <Pill key={crop} tone="ok">{cropLabel(crop)}</Pill>
              ))}
            </div>
            <p className="card-sub">{t("camera.crop.body")}</p>
          </div>
        ) : null}
        {activeCrops.length > 1 ? (
          <p className="row-meta">{t("camera.crop.conflict")}</p>
        ) : null}
      </Card>

      <Card className="capture-schedule">
        <div className="card-head">
          <h2>{t("camera.schedule.title")}</h2>
          <Button size="sm" onClick={() => { void reload(); }}>{t("common.reload")}</Button>
        </div>
        <p className="card-sub">{t("camera.schedule.body")}</p>
        <div className="inline">
          <label className="row-meta" htmlFor="camera-interval">{t("camera.schedule.interval")}</label>
          <select id="camera-interval" className="input" value={intervalMinutes}
                  onChange={(event) => setIntervalMinutes(event.target.value)}>
            {["5", "15", "30", "60", "240"].map((minutes) => (
              <option key={minutes} value={minutes}>
                {t("camera.schedule.minutes", { minutes: formatNumber(Number(minutes)) })}
              </option>
            ))}
          </select>
          <Button variant="primary" disabled={scheduleBusy} data-action="save-schedule"
                  onClick={() => { void saveSchedule(); }}>
            {scheduleBusy ? t("common.sending") : t("camera.schedule.save")}
          </Button>
        </div>
        {scheduleNote ? <p className="row-meta" role="status">{scheduleNote}</p> : null}
        {schedules && schedules.schedules.length === 0 ? (
          <p className="row-meta">{t("camera.schedule.none")}</p>
        ) : null}
        {schedules && schedules.schedules.length > 0 ? (
          <ul className="list">
            {schedules.schedules.map((schedule) => (
              <li key={schedule.scheduleId} className="row-item">
                <span className="row-main">
                  <span className="row-title">
                    {schedule.intervalSeconds === 60
                      ? t("camera.schedule.everyMinute")
                      : schedule.intervalSeconds
                        ? t("camera.schedule.every",
                            { minutes: formatNumber(Math.round(schedule.intervalSeconds / 60)) })
                        : t("camera.schedule.intervalUnknown")}
                  </span>
                  <span className="row-meta">
                    {schedule.nextDueUtc
                      ? t("camera.schedule.nextDue", { at: formatDateTime(schedule.nextDueUtc) })
                      : t("camera.schedule.noDue")}
                  </span>
                </span>
                <span className="inline">
                  <Pill tone={schedule.enabled ? "ok" : "muted"}>
                    {schedule.enabled ? t("camera.schedule.enabled") : t("camera.schedule.disabled")}
                  </Pill>
                  <Button size="sm" disabled={scheduleBusy}
                          onClick={() => { void toggleSchedule(schedule.scheduleId,
                                                              !schedule.enabled); }}>
                    {schedule.enabled ? t("camera.schedule.disable") : t("camera.schedule.enable")}
                  </Button>
                </span>
              </li>
            ))}
          </ul>
        ) : null}
        {schedules && schedules.requests.length > 0 ? (
          <p className="row-meta">
            {t("camera.schedule.requests", {
              waiting: formatNumber(schedules.requests.filter(
                (row) => row.state === "pending_consumer").length),
              total: formatNumber(schedules.requests.length)
            })}
          </p>
        ) : null}
        {(() => {
          const worker = schedules?.workers[0];
          if (!worker) return <p className="row-meta">{t("camera.schedule.noWorker")}</p>;
          return (
            <p className="row-meta">
              {t("camera.schedule.worker", {
                at: formatDateTime(worker.lastHeartbeatUtc),
                completed: worker.jobsCompleted === null
                  ? t("common.unknown") : formatNumber(worker.jobsCompleted)
              })}
            </p>
          );
        })()}
        <p className="row-meta">{t("camera.schedule.noPhysical")}</p>
      </Card>

      <Card>
        <div className="camera-stage">
          {frameUrl ? <img src={frameUrl} alt={t("camera.previewAlt")} /> : null}
          {!frameUrl ? (
            <video ref={videoRef} playsInline muted aria-label={t("camera.previewAlt")} />
          ) : null}
          {state === "idle" && !frameUrl ? <p className="muted">{t("camera.idle")}</p> : null}
          {state === "starting" ? <span className="spinner" aria-hidden="true" /> : null}
        </div>

        {state === "denied" ? (
          <div style={{ marginBlockStart: "var(--space-4)" }}>
            <StatePanel kind="custom" title={t("camera.denied.title")}
                        body={t("camera.denied.body")} tone="denied" />
          </div>
        ) : null}
        {state === "unsupported" ? (
          <div style={{ marginBlockStart: "var(--space-4)" }}>
            <StatePanel kind="custom" title={t("camera.unsupported.title")}
                        body={t("camera.unsupported.body")} tone="unavailable" />
          </div>
        ) : null}

        {frame && origin ? (
          <p className="row-meta" style={{ marginBlockStart: "var(--space-3)" }}>
            {origin === "camera" ? t("camera.frame.camera") : t("camera.frame.file")}
          </p>
        ) : null}

        <div className="camera-controls">
          {state === "idle" && !frame ? (
            <Button variant="primary" onClick={() => { void openCamera(); }}>
              {t("camera.open")}
            </Button>
          ) : null}
          {state === "live" ? (
            <>
              <Button variant="primary" onClick={take}>{t("camera.capture")}</Button>
              <Button onClick={stop}>{t("camera.close")}</Button>
            </>
          ) : null}
          {state !== "live" ? (
            <label className="button-like" htmlFor="camera-file">
              <input id="camera-file" type="file" accept="image/jpeg,image/png"
                     className="sr-only"
                     onChange={(event) => chooseFile(event.target.files?.[0] ?? null)} />
              {t("camera.file.choose")}
            </label>
          ) : null}
          {frame ? (
            <Button onClick={() => { clearFrame(); setFrameProblem(null); }}>
              {t("camera.retake")}
            </Button>
          ) : null}
        </div>

        {frameProblem ? <p className="row-meta" role="alert">{frameProblem}</p> : null}

        {frame ? (
          <div className="stack" style={{ marginBlockStart: "var(--space-4)" }}>
            <div className="inline">
              <Button variant="primary" disabled={busy} data-action="analyse-directly"
                      onClick={() => { void analyseNow(); }}>
                {busy ? t("common.sending") : t("camera.direct.action")}
              </Button>
              <Button disabled={busy || !requestId} onClick={() => { void upload(); }}>
                {t("camera.upload")}
              </Button>
            </div>
            <p className="row-meta">{t("camera.direct.hint")}</p>
            <p className="row-meta">{t("camera.upload.hint")}</p>
          </div>
        ) : null}

        {failure ? (
          <div style={{ marginBlockStart: "var(--space-4)" }}>
            <FailurePanel failure={failure} onRetry={() => setFailure(null)} />
            {failure.state === "unavailable" && failure.detail ? (
              <p className="row-meta">{t("camera.model.blocker", { reason: failure.detail })}</p>
            ) : null}
            {failure.state === "invalid" && failure.detail ? (
              <p className="row-meta">{t("camera.invalid.detail", { reason: failure.detail })}</p>
            ) : null}
          </div>
        ) : null}
      </Card>

      {analysis ? (
        <Card className="analysis-result">
          <div className="card-head">
            <h2>{t("camera.direct.title")}</h2>
            <Pill tone="info">{t("camera.direct.badge")}</Pill>
          </div>
          <div className="inline">
            <Pill tone="muted">{cropLabel(analysis.crop)}</Pill>
            {analysis.modelVersion
              ? <span className="row-meta">{t("camera.model.version",
                  { version: analysis.modelVersion })}</span>
              : null}
          </div>
          {analysis.label ? (
            <p className="card-sub">{t("camera.direct.label", { label: leafName(locale, analysis.label) })}</p>
          ) : (
            <p className="card-sub">{t("camera.direct.nolabel")}</p>
          )}
          <p className="card-sub">
            {t("camera.direct.confidence", {
              value: confidenceLine(analysis.confidence, analysis.confidenceUnit)
            })}
          </p>
          <p className="row-meta">{t("camera.confidence.notAccuracy")}</p>
          <p className="row-meta">{t("camera.direct.noCapture")}</p>
          <p className="row-meta">{t("camera.analysis.note")}</p>
          {analysis.limitations.length ? (
            <ul className="list">
              {analysis.limitations.map((line) => (
                <li key={line} className="row-meta">{line}</li>
              ))}
            </ul>
          ) : null}
          {analysis.releaseStatus ? (
            <p className="row-meta">{t("camera.model.release", { status: analysis.releaseStatus })}</p>
          ) : null}
        </Card>
      ) : null}

      {receipt ? (
        <Card>
          <div className="card-head">
            <h2>{t("camera.sent")}</h2>
            <Pill tone="ok">{t("camera.sent.badge")}</Pill>
          </div>
          <p className="card-sub">{t("camera.sent.body")}</p>
          {receipt.image.byteLength !== null ? (
            <p className="row-meta">
              {t("camera.receipt.image", { bytes: formatNumber(receipt.image.byteLength) })}
              {receipt.image.width && receipt.image.height
                ? ` · ${formatNumber(receipt.image.width)}×${formatNumber(receipt.image.height)}`
                : ""}
            </p>
          ) : null}
          {inference ? (
            <div className="stack">
              <div className="inline">
                <Pill tone={inference.state === "UNAVAILABLE_OR_DEGRADED" ? "warn" : "info"}>
                  {inference.state === "UNAVAILABLE_OR_DEGRADED"
                    ? t("state.unavailable.title")
                    : t("camera.analysis.state")}
                </Pill>
                {inference.attempt !== null
                  ? <span className="row-meta">{t("camera.analysis.attempt",
                      { count: formatNumber(inference.attempt) })}</span>
                  : null}
              </div>
              {/* 200 from the inference route is not a diagnosis. When the runtime is
                  absent the page says so, and shows no label and no confidence. */}
              {inference.state === "UNAVAILABLE_OR_DEGRADED" ? (
                <p className="card-sub">{t("camera.analysis.unavailable")}</p>
              ) : null}
              {inference.label ? (
                <p className="card-sub">{t("camera.analysis.label", { label: leafName(locale, inference.label) })}</p>
              ) : null}
              {inference.confidence !== null ? (
                <p className="card-sub">{t("camera.analysis.confidence",
                  { value: confidenceLine(inference.confidence, "probability") })}</p>
              ) : null}
              <p className="row-meta">{t("camera.analysis.note")}</p>
            </div>
          ) : null}
        </Card>
      ) : null}

      <Card>
        <div className="card-head">
          <h2>{t("camera.requests.title")}</h2>
          <Button size="sm" onClick={() => { void reload(); }}>{t("common.reload")}</Button>
        </div>
        <Field id="camera-request" label={t("camera.request.label")}
               hint={t("camera.requests.empty")}>
          <select id="camera-request" className="input" value={requestId}
                  onChange={(event) => setRequestId(event.target.value)}>
            <option value="">{t("common.none")}</option>
            {(requests ?? []).map((request, index) => (
              <option key={request.requestId} value={request.requestId}>
                {formatDateTime(request.requestedAtUtc)} · {t("camera.request.number",
                  { number: formatNumber(index + 1) })}
              </option>
            ))}
          </select>
        </Field>
        {requests && requests.length > 0 ? (
          <ul className="list" style={{ marginBlockStart: "var(--space-4)" }}>
            {requests.map((request, index) => (
              <li key={request.requestId} className="row-item">
                <span className="row-main">
                  <span className="row-title">
                    {t("camera.request.number", { number: formatNumber(index + 1) })}
                  </span>
                  <span className="row-meta">{formatDateTime(request.requestedAtUtc)}</span>
                </span>
                <span className="inline">
                  <Pill tone="muted">{request.state === "pending_consumer"
                    ? t("camera.request.waiting")
                    : t("camera.request.other")}</Pill>
                </span>
              </li>
            ))}
          </ul>
        ) : requests ? (
          <StatePanel kind="custom" title={t("camera.requests.empty")} body="" />
        ) : null}
      </Card>

      <Card className="capture-history">
        <div className="card-head">
          <h2>{t("camera.history.title")}</h2>
          <Button size="sm" onClick={() => { void reload(); }}>{t("common.reload")}</Button>
        </div>
        {history === null ? <p className="muted">{t("common.loading")}</p> : null}
        {history !== null && history.captures.length === 0 ? (
          <StatePanel kind="empty" title={t("camera.history.empty")} body="" />
        ) : null}
        {history !== null && history.captures.length > 0 ? (
          <ul className="list">
            {history.captures.map((row) => (
              <li key={row.captureId} className="row-item">
                <span className="row-main">
                  <span className="row-title">
                    {row.label ? leafName(locale, row.label) : t("camera.history.noLabel")}
                  </span>
                  <span className="row-meta">
                    {formatDateTime(row.admittedAtUtc)}
                    {row.crop
                      ? ` · ${cropLabel(row.crop)}`
                      : ` · ${t("camera.history.unbound")}`}
                    {row.modelVersion
                      ? ` · ${t("camera.model.version", { version: row.modelVersion })}`
                      : ""}
                  </span>
                </span>
                <span className="inline">
                  {row.confidence !== null
                    ? <Pill tone="info">{t("camera.history.confidence",
                        { value: confidenceLine(row.confidence, row.confidenceUnit) })}</Pill>
                    : null}
                  <Pill tone={row.jobState === "SUCCEEDED" ? "ok" : "warn"}>
                    {row.jobState === "SUCCEEDED"
                      ? t("camera.history.settled")
                      : t("camera.history.degraded")}
                  </Pill>
                </span>
              </li>
            ))}
          </ul>
        ) : null}
        <p className="row-meta">{t("camera.history.body")}</p>
      </Card>
    </>
  );
}
