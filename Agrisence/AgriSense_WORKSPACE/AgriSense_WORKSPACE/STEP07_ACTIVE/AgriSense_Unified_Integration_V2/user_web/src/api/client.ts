/**
 * Transport. One place maps transport facts to interface states, so no page ever has to
 * interpret a status code, and no page can show a raw service body.
 *
 *   401 -> unauthenticated   the session is gone; the shell sends you to sign in
 *   403 -> denied            signed in, but not in this scope
 *   404 -> notFound          absent and not-yours are the same answer, by design
 *   409 -> conflict          somebody changed the record first
 *   422 -> invalid           the declaration was refused, with the service's reason
 *   503 -> unavailable       the service says it cannot serve this
 *   502/504 -> degraded      a partial upstream answer
 *   network/abort -> disconnected
 */
export type Failure =
  | { state: "unauthenticated" }
  | { state: "denied"; detail: string }
  | { state: "notFound" }
  | { state: "conflict"; detail: string }
  | { state: "invalid"; detail: string }
  | { state: "unavailable"; detail: string }
  | { state: "degraded"; detail: string }
  | { state: "disconnected" }
  | { state: "error"; detail: string };

export type Result<T> = { state: "ok"; data: T } | Failure;

const BFF = "/api/bff";

function detailOf(body: unknown): string {
  if (typeof body === "string") return body;
  if (body && typeof body === "object") {
    const record = body as Record<string, unknown>;
    const detail = record.detail ?? record.message ?? record.reason;
    if (typeof detail === "string") return detail;
    if (detail && typeof detail === "object") {
      const nested = (detail as Record<string, unknown>).message
        ?? (detail as Record<string, unknown>).code;
      if (typeof nested === "string") return nested;
    }
  }
  return "";
}

async function call<T>(path: string, init: RequestInit = {}): Promise<Result<T>> {
  let response: Response;
  try {
    response = await fetch(`${BFF}${path}`, {
      ...init,
      // The session is an HttpOnly cookie the script cannot read, and the BFF rejects any
      // credential the script could have set. Sending cookies is the whole auth story.
      credentials: "same-origin",
      headers: {
        Accept: "application/json",
        // The BFF refuses any state-changing request that does not carry this header
        // (CP01-D). A cross-origin page cannot set it without a preflight, and the BFF
        // answers no preflight, so the header is a real CSRF control rather than a label.
        "x-notebook-request": "1",
        ...(init.body && !(init.body instanceof FormData)
          ? { "Content-Type": "application/json" } : {}),
        ...(init.headers ?? {})
      }
    });
  } catch {
    return { state: "disconnected" };
  }

  if (response.status === 204) return { state: "ok", data: undefined as T };

  const text = await response.text();
  let body: unknown = text;
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = text;
    }
  }

  if (response.ok) return { state: "ok", data: body as T };

  const detail = detailOf(body);
  switch (response.status) {
    case 401: return { state: "unauthenticated" };
    case 403: return { state: "denied", detail };
    case 404: return { state: "notFound" };
    case 409: return { state: "conflict", detail };
    case 422: return { state: "invalid", detail };
    case 503: return { state: "unavailable", detail };
    case 502:
    case 504: return { state: "degraded", detail };
    default: return { state: "error", detail };
  }
}

export type ScopeQuery = { farm: string; plot?: string | null };

function scopePath(path: string, scope: ScopeQuery | null): string {
  if (!scope) return path;
  const params = new URLSearchParams({ farm: scope.farm });
  if (scope.plot) params.set("plot", scope.plot);
  return `${path}?${params.toString()}`;
}

export const api = {
  session: () => call<import("./contract").SessionView>("/session"),
  login: (username: string, password: string) =>
    call<import("./contract").SessionView>("/session", {
      method: "POST",
      body: JSON.stringify({ username, password })
    }),
  logout: () => call<void>("/session", { method: "DELETE" }),
  context: () => call<import("./contract").ContextView>("/context"),

  captureRequests: (scope: ScopeQuery) =>
    call<{ requests: import("./contract").CaptureRequestView[] }>(
      scopePath("/capture-requests", scope)),
  capture: (captureId: string) =>
    call<import("./contract").CaptureView>(`/captures/${encodeURIComponent(captureId)}`),
  uploadCapture: (file: Blob, requestId: string | null, scope: ScopeQuery) => {
    const form = new FormData();
    form.set("file", file, "field-note.jpg");
    form.set("media_type", file.type || "image/jpeg");
    if (requestId) form.set("request_id", requestId);
    form.set("farm", scope.farm);
    if (scope.plot) form.set("plot", scope.plot);
    return call<import("./contract").CaptureView>("/captures", { method: "POST", body: form });
  },
  runInference: (captureId: string) =>
    call<import("./contract").InferenceView>(
      `/captures/${encodeURIComponent(captureId)}/inference`, { method: "POST" }),

  alerts: (scope: ScopeQuery, state?: string) => {
    const base = scopePath("/alerts", scope);
    return call<{ alerts: import("./contract").AlertView[] }>(
      state ? `${base}&state=${encodeURIComponent(state)}` : base);
  },
  alertSummary: (scope: ScopeQuery) =>
    call<import("./contract").AlertSummaryView>(scopePath("/alerts/summary", scope)),
  acknowledge: (alertId: string, version: number) =>
    call<import("./contract").AlertView>(
      `/alerts/${encodeURIComponent(alertId)}/acknowledge`,
      { method: "POST", body: JSON.stringify({ version }) }),
  resolve: (alertId: string, version: number) =>
    call<import("./contract").AlertView>(
      `/alerts/${encodeURIComponent(alertId)}/resolve`,
      { method: "POST", body: JSON.stringify({ version }) }),

  evaluateJourney: (body: unknown) =>
    call<import("./contract").JourneyAnswer>("/journeys", {
      method: "POST", body: JSON.stringify(body)
    })
};
