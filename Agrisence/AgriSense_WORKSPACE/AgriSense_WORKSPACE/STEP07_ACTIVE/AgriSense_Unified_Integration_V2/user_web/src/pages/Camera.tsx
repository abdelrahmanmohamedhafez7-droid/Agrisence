import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { Failure } from "../api/client";
import type { CaptureRequestView, InferenceView, UploadReceiptView } from "../api/contract";
import { useI18n } from "../i18n/I18nProvider";
import { useSession } from "../state/Session";
import { Button, Card, FailurePanel, Field, PageHead, Pill, StatePanel } from "../components/ui";

type CameraState = "idle" | "starting" | "live" | "denied" | "unsupported" | "error";

/**
 * The camera is the browser's, not the farm's: `getUserMedia` either yields a stream or it
 * does not, and both answers are shown. The notebook never substitutes an image, never
 * claims a picture it did not take, and sends the frame only when the grower asks.
 */
export function CameraPage() {
  const { t, formatDateTime, formatNumber } = useI18n();
  const { scope } = useSession();
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const [state, setState] = useState<CameraState>("idle");
  const [frame, setFrame] = useState<Blob | null>(null);
  const [frameUrl, setFrameUrl] = useState<string | null>(null);
  const [requests, setRequests] = useState<CaptureRequestView[] | null>(null);
  const [requestId, setRequestId] = useState<string>("");
  const [receipt, setReceipt] = useState<UploadReceiptView | null>(null);
  const [inference, setInference] = useState<InferenceView | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [busy, setBusy] = useState(false);

  const stop = useCallback(() => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    setState("idle");
  }, []);

  useEffect(() => () => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    if (frameUrl) URL.revokeObjectURL(frameUrl);
  }, [frameUrl]);

  const loadRequests = useCallback(async () => {
    if (!scope) return;
    const result = await api.captureRequests(scope);
    if (result.state === "ok") setRequests(result.data.requests);
    else setFailure(result);
  }, [scope]);

  useEffect(() => { void loadRequests(); }, [loadRequests]);

  const open = async () => {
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
      setFrameUrl(URL.createObjectURL(blob));
      stop();
    }, "image/jpeg", 0.9);
  };

  const upload = async () => {
    if (!frame || !scope) return;
    setBusy(true);
    setFailure(null);
    const result = await api.uploadCapture(frame, requestId || null, scope);
    setBusy(false);
    if (result.state === "ok") {
      // The receipt is the evidence: a durable upload with the image's own digest. The
      // inference request that follows may well answer "unavailable", and that is what the
      // page will show.
      setReceipt(result.data);
      setInference(null);
      void loadRequests();
      const inferred = await api.runInference(result.data.captureId);
      setInference(inferred.state === "ok" ? inferred.data : null);
      if (inferred.state !== "ok") setFailure(inferred);
    } else setFailure(result);
  };

  return (
    <>
      <PageHead title={t("camera.title")} lede={t("camera.lede")} eyebrow={t("nav.group.work")} />

      <Card>
        <div className="camera-stage">
          {frameUrl ? <img src={frameUrl} alt={t("camera.previewAlt")} /> : null}
          {!frameUrl ? <video ref={videoRef} playsInline muted aria-label={t("camera.previewAlt")} /> : null}
          {state === "idle" && !frameUrl ? <p className="muted">{t("camera.idle")}</p> : null}
          {state === "starting" ? <span className="spinner" aria-hidden="true" /> : null}
        </div>

        {state === "denied" ? (
          <div style={{ marginBlockStart: "var(--space-4)" }}>
            <StatePanel kind="custom" title={t("camera.denied.title")} body={t("camera.denied.body")} tone="denied" />
          </div>
        ) : null}
        {state === "unsupported" ? (
          <div style={{ marginBlockStart: "var(--space-4)" }}>
            <StatePanel kind="custom" title={t("camera.unsupported.title")} body={t("camera.unsupported.body")} tone="unavailable" />
          </div>
        ) : null}

        <div className="camera-controls">
          {state === "idle" && !frame ? (
            <Button variant="primary" onClick={() => { void open(); }}>{t("camera.open")}</Button>
          ) : null}
          {state === "live" ? (
            <>
              <Button variant="primary" onClick={take}>{t("camera.capture")}</Button>
              <Button onClick={stop}>{t("camera.close")}</Button>
            </>
          ) : null}
          {frame ? (
            <>
              <Button variant="primary" disabled={busy || !scope} onClick={() => { void upload(); }}>
                {busy ? t("common.sending") : t("camera.upload")}
              </Button>
              <Button onClick={() => { setFrame(null); if (frameUrl) URL.revokeObjectURL(frameUrl); setFrameUrl(null); }}>
                {t("camera.retake")}
              </Button>
            </>
          ) : null}
        </div>

        {failure ? <div style={{ marginBlockStart: "var(--space-4)" }}>
          <FailurePanel failure={failure} /></div> : null}

        {receipt ? (
          <div className="stack" style={{ marginBlockStart: "var(--space-4)" }}>
            <div className="inline">
              <Pill tone="ok">{t("camera.sent")}</Pill>
              <span className="row-meta">{t("camera.sent.receipt", { id: receipt.receiptId ?? "" })}</span>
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
                    ? <span className="row-meta">{t("camera.analysis.attempt", { count: formatNumber(inference.attempt) })}</span>
                    : null}
                </div>
                {/* 200 from the inference route is not a diagnosis. When the runtime is
                    absent the page says so, and shows no label and no confidence. */}
                {inference.state === "UNAVAILABLE_OR_DEGRADED" ? (
                  <p className="card-sub">{t("camera.analysis.unavailable")}</p>
                ) : null}
                {inference.label ? (
                  <p className="card-sub">{t("camera.analysis.label", { label: inference.label })}</p>
                ) : null}
                {inference.note ? <p className="row-meta">{t("camera.analysis.note")}</p> : null}
              </div>
            ) : null}
          </div>
        ) : null}
      </Card>

      <Card>
        <div className="card-head">
          <h2>{t("camera.requests.title")}</h2>
          <Button size="sm" onClick={() => { void loadRequests(); }}>{t("common.reload")}</Button>
        </div>
        <Field id="camera-request" label={t("common.scope")} hint={t("camera.requests.empty")}>
          <select id="camera-request" className="input" value={requestId}
                  onChange={(event) => setRequestId(event.target.value)}>
            <option value="">{t("common.none")}</option>
            {(requests ?? []).map((request) => (
              <option key={request.requestId} value={request.requestId}>
                {formatDateTime(request.requestedAtUtc)} · {request.requestId}
              </option>
            ))}
          </select>
        </Field>
        {requests && requests.length > 0 ? (
          <ul className="list" style={{ marginBlockStart: "var(--space-4)" }}>
            {requests.map((request) => (
              <li key={request.requestId} className="row-item">
                <span className="row-main">
                  <span className="row-title mono">{request.requestId}</span>
                  <span className="row-meta">{formatDateTime(request.requestedAtUtc)}</span>
                </span>
                <span className="inline">
                  <Pill tone="muted">{request.state ?? t("common.unknown")}</Pill>
                  {request.consumerState
                    ? <Pill tone="muted">{request.consumerState}</Pill>
                    : null}
                </span>
              </li>
            ))}
          </ul>
        ) : requests ? <StatePanel kind="custom" title={t("camera.requests.empty")} body="" /> : null}
      </Card>
    </>
  );
}
