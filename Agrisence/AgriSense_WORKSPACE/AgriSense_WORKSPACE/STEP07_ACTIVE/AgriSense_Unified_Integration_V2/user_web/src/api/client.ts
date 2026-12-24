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
  | { state: "conflict"; detail: string; code?: string }
  | { state: "invalid"; detail: string; code?: string }
  | { state: "unavailable"; detail: string; code?: string }
  | { state: "degraded"; detail: string; code?: string }
  | { state: "disconnected" }
  | { state: "error"; detail: string };

export type Result<T> = { state: "ok"; data: T } | Failure;

const BFF = "/api/bff";

/** The most rows the farm returns for one history read. */
const OBSERVATION_PAGE = 2000;

/** Further pages of one range: the farm's longest range, 31 days, of readings every five minutes. */
const MORE_PAGES = 4;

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

/** The service's own word for a refusal. It is read to choose a sentence and is never shown. */
function codeOf(body: unknown): { code?: string } {
  const record = body && typeof body === "object" ? body as Record<string, unknown> : {};
  const inner = record.detail && typeof record.detail === "object" ? record.detail as Record<string, unknown> : {};
  const code = record.code ?? inner.code;
  return typeof code === "string" ? { code } : {};
}

/**
 * Whose page this is. The cookie belongs to the browser: another tab may have signed in as somebody
 * else, or the session may have ended. Every answer names the account it was given to, so one that
 * was given to another account is never handed to this page, and the page is told to look again.
 * A request that changes something also says whose page it comes from, so that the bridge can refuse
 * it before the farm hears of it. It is not a permission; the farm decides those.
 */
let page: { actor: string; changed: () => void } | null = null;
export function bindActor(actor: string | null, changed: () => void = () => undefined): void {
  page = actor === null ? null : { actor, changed };
}
export const boundActor = (): string | null => page?.actor ?? null;

const expecting = (actor: string | null | undefined): Record<string, string> => (actor ? { "x-notebook-expected-actor": actor } : {});

/** This tab shows another account, or nobody, since the request was made. Whatever the answer, the work it belonged to stops here. */
const left = (asked: { actor: string } | null): boolean => asked !== null && asked.actor !== page?.actor;

async function call<T>(path: string, init: RequestInit = {}): Promise<Result<T>> {
  let response: Response;
  let text: string;
  const asked = path === "/session" ? null : page;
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
        ...(init.method && init.method !== "GET" ? expecting(asked?.actor) : {}),
        ...(init.headers ?? {})
      }
    });
    text = response.status === 204 ? "" : await response.text();
  } catch {
    return left(asked) ? { state: "unauthenticated" } : { state: "disconnected" };
  }
  if (left(asked)) return { state: "unauthenticated" };

  const given = response.headers?.get("x-notebook-actor");
  if (asked && ((given && given !== asked.actor) || response.status === 401)) {
    if (asked === page) asked.changed();
    return { state: "unauthenticated" };
  }
  if (response.status === 204) return { state: "ok", data: undefined as T };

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
    case 409: return { state: "conflict", detail, ...codeOf(body) };
    case 422: return { state: "invalid", detail, ...codeOf(body) };
    case 503: return { state: "unavailable", detail, ...codeOf(body) };
    case 502:
    case 504: return { state: "degraded", detail, ...codeOf(body) };
    default: return { state: "error", detail };
  }
}

export type ScopeQuery = { farm: string; plot?: string | null };

function scopePath(path: string, scope: ScopeQuery | null): string {
  if (!scope) return path;
  // `*` is the authority's spelling of the global lane, not a farm a browser may name.
  // A global principal asks for nothing in particular: the BFF then sends no filter at
  // all, which is the one request the backend reads as "every scope I may see".
  if (scope.farm === "*") return path;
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
  /** The page is cleared before it asks, so it says here whose session it means to end. */
  logout: (actor: string | null = null) => call<void>("/session", { method: "DELETE", headers: expecting(actor) }),
  context: () => call<import("./contract").ContextView>("/context"),
  account: () => call<import("./contract").AccountView>("/account"),
  changePassword: (currentPassword: string, newPassword: string) =>
    call<import("./contract").PasswordChangeResult>("/account/password", {
      method: "POST",
      body: JSON.stringify({ currentPassword, newPassword })
    }),

  // UX-CP05-A: the team of one scope, and the creation of one account in it.
  team: (scope: { farm: string; plot?: string | null }) => {
    const params = new URLSearchParams({ farm: scope.farm });
    if (scope.plot) params.set("plot", scope.plot);
    return call<import("./contract").TeamView>(`/team?${params.toString()}`);
  },
  createAccount: (body: {
    username: string; password: string; role: string; farm: string; plot?: string | null;
  }) => call<import("./contract").AccountCreatedView>("/team/accounts", {
    method: "POST", body: JSON.stringify(body)
  }),
  // UX-CP05-C: the two control pages. Every mutation here is the software-only
  // simulation lane; none of these calls can move water or air.
  irrigationProfiles: () =>
    call<{ mode: string | null; approvalStatus: string | null; verified: boolean;
           productionActuationEnabled: boolean;
           profiles: import("./contract").SimulationProfileView[] }>("/irrigation/profiles"),
  cropProfile: (crop: string, environment: "open_field" | "greenhouse") =>
    call<import("./contract").CropProfileView>(
      `/crop-profile?${new URLSearchParams({ crop, environment })}`),
  irrigationAdvice: (body: Record<string, unknown>) =>
    call<import("./contract").IrrigationAdviceView>("/irrigation/advice", {
      method: "POST", body: JSON.stringify(body)
    }),
  irrigationSimulate: (body: Record<string, unknown>) =>
    call<import("./contract").PumpStepView>("/irrigation/simulation", {
      method: "POST", body: JSON.stringify(body)
    }),
  irrigationStep: (body: Record<string, unknown>) =>
    call<import("./contract").PumpStepView>("/irrigation/simulation/transition", {
      method: "POST", body: JSON.stringify(body)
    }),
  ventilationEvaluate: (body: Record<string, unknown>) =>
    call<import("./contract").VentEvaluateView>("/ventilation/evaluate", {
      method: "POST", body: JSON.stringify(body)
    }),
  ventilationInitialize: (body: Record<string, unknown>) =>
    call<{ status: string | null; window: string; reportedState: string | null;
           stateVersion: number | null; initializedAt: string | null }>(
      "/ventilation/initialize", { method: "POST", body: JSON.stringify(body) }),
  ventilationSimulate: (body: Record<string, unknown>) =>
    call<{ status: string | null; operation: import("./contract").VentOperationView | null;
           simulated: boolean }>("/ventilation/simulation", {
      method: "POST", body: JSON.stringify(body)
    }),
  ventilationStep: (body: Record<string, unknown>) =>
    call<{ status: string | null; operation: import("./contract").VentOperationView | null;
           simulated: boolean }>("/ventilation/simulation/transition", {
      method: "POST", body: JSON.stringify(body)
    }),
  farms: (signal?: AbortSignal) => call<{ count: number; farms: import("./contract").FarmRecordView[] }>("/farms", { signal }),
  writeFarm: (farm: string, body: {
    label: string; timezoneName?: string; expectedRevision?: number | null
  }) => call<import("./contract").FarmRecordView>(`/farms/${encodeURIComponent(farm)}`, {
    method: "PUT", body: JSON.stringify(body)
  }),
  writePlot: (farm: string, plot: string, body: {
    label?: string;
    environment: "open_field" | "greenhouse";
    characteristics?: Record<string, string | number | boolean>;
    expectedRevision?: number | null;
  }) => call<import("./contract").PlotRecordView & { farm: string }>(
    `/farms/${encodeURIComponent(farm)}/plots/${encodeURIComponent(plot)}`,
    { method: "PUT", body: JSON.stringify(body) }),
  /** With a kind of place, each crop also says whether the farm can check it there. */
  crops: (environment?: "open_field" | "greenhouse") =>
    call<{ crops: import("./contract").CropOption[] }>(environment ? `/crops?environment=${environment}` : "/crops"),
  cropSessions: (scope?: { farm?: string; plot?: string }, signal?: AbortSignal) => {
    const params = new URLSearchParams();
    if (scope?.farm) params.set("farm", scope.farm);
    if (scope?.plot) params.set("plot", scope.plot);
    const text = params.toString();
    return call<{ count: number; cropSessions: import("./contract").CropSessionView[] }>(
      `/crop-sessions${text ? `?${text}` : ""}`, { signal });
  },
  /** UX-CP05-B: give one existing account a membership in one concrete scope. */
  declareMembership: (body: {
    userId: string; farm: string; plot?: string | null; role: "OWNER" | "OPERATOR" | "VIEWER";
  }) => call<{ membershipId: string | null; userId: string; farm: string;
               plot: string | null; role: string }>("/memberships", {
    method: "POST", body: JSON.stringify(body)
  }),
  startCropSession: (body: { farm: string; plot: string; crop: string }) =>
    call<import("./contract").CropSessionView>("/crop-sessions", {
      method: "POST", body: JSON.stringify(body)
    }),
  endCropSession: (cropSessionId: string, reason: string) =>
    call<{ cropSessionId: string; status: string | null; endedAt: number | null }>(
      `/crop-sessions/${encodeURIComponent(cropSessionId)}/close`, {
        method: "POST", body: JSON.stringify({ reason })
      }),

  captureRequests: (scope: ScopeQuery, signal?: AbortSignal) =>
    call<{ requests: import("./contract").CaptureRequestView[] }>(
      scopePath("/capture-requests", scope), { signal }),
  capture: (captureId: string) =>
    call<import("./contract").CaptureView>(`/captures/${encodeURIComponent(captureId)}`),
  uploadCapture: (file: Blob, requestId: string | null, scope: ScopeQuery) => {
    const form = new FormData();
    form.set("file", file, "field-note.jpg");
    form.set("media_type", file.type || "image/jpeg");
    if (requestId) form.set("request_id", requestId);
    // The scope is the page's selection, and the BFF is the only place it is applied.
    // G03 requires a `request_id`; a frame with no pending request is refused by the farm
    // and this page shows that refusal rather than inventing an id.
    if (scope.farm !== "*") form.set("farm", scope.farm);
    if (scope.plot && scope.farm !== "*") form.set("plot", scope.plot);
    return call<import("./contract").UploadReceiptView>("/captures", { method: "POST", body: form });
  },
  /**
   * Score one frame without recording it (UX-CP05 P0).
   *
   * The crop and the environment come from the plot's own records, not from this call: the
   * laboratory can upload a frame, and the farm decides what it is a picture of.
   */
  analyseDirect: (file: Blob, scope: ScopeQuery) => {
    const form = new FormData();
    form.set("file", file, "bench-frame.jpg");
    form.set("farm", scope.farm);
    if (scope.plot) form.set("plot", scope.plot);
    return call<import("./contract").DirectAnalysisView>("/analysis/direct",
      { method: "POST", body: form });
  },
  captureSchedules: (scope: ScopeQuery) => {
    const params = new URLSearchParams();
    if (scope.farm !== "*") params.set("farm", scope.farm);
    if (scope.plot && scope.farm !== "*") params.set("plot", scope.plot);
    return call<import("./contract").CaptureSchedulesView>(
      `/captures/schedules?${params.toString()}`);
  },
  saveCaptureSchedule: (scope: ScopeQuery, intervalMinutes: number) =>
    call<{ scheduleId: string; revision: number | null; intervalMinutes: number; note: string }>(
      "/captures/schedules", {
        method: "POST",
        body: JSON.stringify({ farm: scope.farm, plot: scope.plot ?? null,
                               intervalMinutes })
      }),
  setCaptureScheduleEnabled: (scheduleId: string, enabled: boolean) =>
    call<{ scheduleId: string; enabled: boolean; revision: number | null; note: string }>(
      `/captures/schedules/${encodeURIComponent(scheduleId)}/enabled`, {
        method: "POST", body: JSON.stringify({ enabled })
      }),
  captureHistory: (scope: ScopeQuery, limit = 20) => {
    const params = new URLSearchParams();
    if (scope.farm !== "*") params.set("farm", scope.farm);
    if (scope.plot && scope.farm !== "*") params.set("plot", scope.plot);
    params.set("limit", String(limit));
    return call<import("./contract").CaptureHistoryView>(`/captures?${params.toString()}`);
  },
  runInference: (captureId: string) =>
    call<import("./contract").InferenceView>(
      `/captures/${encodeURIComponent(captureId)}/inference`, { method: "POST" }),

  alerts: (scope: ScopeQuery, state?: string) => {
    const base = scopePath("/alerts", scope);
    return call<{ alerts: import("./contract").AlertView[] }>(
      state ? `${base}&state=${encodeURIComponent(state)}` : base);
  },
  syncAlerts: (scope: ScopeQuery) =>
    call<import("./contract").AlertSyncView>("/alerts/sync", {
      method: "POST",
      body: JSON.stringify(scope.farm === "*"
        ? { farm: scope.farm }
        : { farm: scope.farm, ...(scope.plot ? { plot: scope.plot } : {}) })
    }),
  alertSummary: (scope: ScopeQuery, signal?: AbortSignal) =>
    call<import("./contract").AlertSummaryView>(scopePath("/alerts/summary", scope), { signal }),
  acknowledge: (alertId: string, version: number | null) =>
    call<import("./contract").AlertView>(
      `/alerts/${encodeURIComponent(alertId)}/acknowledge`,
      { method: "POST", body: JSON.stringify(version === null ? {} : { version }) }),
  resolve: (alertId: string, version: number | null) =>
    call<import("./contract").AlertView>(
      `/alerts/${encodeURIComponent(alertId)}/resolve`,
      { method: "POST", body: JSON.stringify(version === null ? {} : { version }) }),

  /**
   * The whole window, not its first page.
   *
   * The farm answers oldest-first and stops at its row limit, so a week from a farm that
   * reports every five minutes would end days ago and its last row would look like "now".
   * The remaining rows are asked for from the last instant received, through the same route.
   */
  observations: async (scope: { farm: string; plot: string }, range: number | { from: string; to: string }, signal?: AbortSignal):
    Promise<Result<import("./contract").ObservationHistoryView>> => {
    type View = import("./contract").ObservationHistoryView;
    const place = { farm: scope.farm, plot: scope.plot };
    const read = (extra: Record<string, string>) =>
      call<View>(`/observations?${new URLSearchParams({ ...place, ...extra })}`, { signal });
    const first = await read({ ...(typeof range === "number" ? { hours: String(range) } : { start: range.from, end: range.to }),
                               limit: String(OBSERVATION_PAGE) });
    if (first.state !== "ok") return first;
    let view = first.data;
    let page = view;
    for (let round = 0; round < MORE_PAGES; round += 1) {
      const last = page.points?.[page.points.length - 1];
      const end = view.window?.endUtc;
      if (!last || !end || page.points.length < OBSERVATION_PAGE) break;
      const next = await read({ start: last.observedAtUtc, end, limit: String(OBSERVATION_PAGE) });
      // A week that could only be read in part is not shown as a week.
      if (next.state !== "ok") return next;
      page = next.data;
      const known = new Set(view.points.map((point) => point.observationId));
      const points = [...view.points,
                      ...page.points.filter((point) => !known.has(point.observationId))];
      if (points.length === view.points.length) break;
      // The age is about the newest row, and that one is on the last page.
      view = { ...view, points, count: points.length, freshness: page.freshness ?? view.freshness,
               irregular: view.irregular || page.irregular,
               largestGapSeconds: Math.max(view.largestGapSeconds ?? 0, page.largestGapSeconds ?? 0)
                 || null };
    }
    // Still full after the last page: newer rows exist that were not read, so this is not "now".
    if (page.points?.length >= OBSERVATION_PAGE) {
      view = { ...view, readTo: page.points[page.points.length - 1]!.observedAtUtc };
    }
    return { state: "ok", data: view };
  },
  /** `rows`: how many of the newest waterings to list, when a page needs more than a screenful. */
  irrigationStatus: (scope: { farm: string; plot: string }, signal?: AbortSignal, rows?: number) => {
    const params = new URLSearchParams({ farm: scope.farm, plot: scope.plot, ...(rows ? { rows: String(rows) } : {}) });
    return call<import("./contract").IrrigationStatusView>(`/irrigation/status?${params}`, { signal });
  },
  ventilationStatus: (scope: { farm: string; plot: string }, window?: string | null, signal?: AbortSignal) => {
    const params = new URLSearchParams({ farm: scope.farm, plot: scope.plot });
    if (window) params.set("window", window);
    return call<import("./contract").VentilationStatusView>(`/ventilation/status?${params}`, { signal });
  },

  evaluateJourney: (body: unknown) =>
    call<import("./contract").JourneyAnswer>("/journeys", {
      method: "POST", body: JSON.stringify(body)
    })
};
