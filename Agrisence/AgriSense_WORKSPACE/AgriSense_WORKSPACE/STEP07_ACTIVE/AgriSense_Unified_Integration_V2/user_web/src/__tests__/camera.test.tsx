import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider, useSession } from "../state/Session";
import { CameraPage } from "../pages/Camera";

/**
 * UX-CP04-B, UX-R5 — camera and plant health, against a stubbed BFF that answers with the shapes the
 * farm serves. The controls are about the two paths staying distinguishable and about the page
 * never claiming more than it knows: the crop is the plot's, a file frame is not a camera
 * frame, a direct answer creates nothing durable, and a confidence is never an accuracy.
 */

const SCOPE = { farm: "farm-a", plot: "plot-1" };

const SESSION = {
  actor: { id: "usr-1", role: "OWNER" },
  scope: { farm: "farm-a", plot: "plot-1", global: false },
  memberships: [{ farm: "farm-a", plot: "plot-1" }],
  expiresAtUtc: new Date(Date.now() + 3600_000).toISOString()
};

const HISTORY = {
  scope: SCOPE,
  count: 2,
  physicalCaptureClaimed: false,
  captures: [
    { captureId: "capture:job-1", requestId: "cam-1", admittedAtUtc: "2026-12-17T08:00:00Z",
      receiptId: "rcpt-1", bytesSha256: "a".repeat(64), byteLength: 700, jobId: "infjob-1",
      jobState: "SUCCEEDED", reason: null, crop: "tomato", cropBindingState: "BOUND",
      modelVersion: "tomato-model-v1.0.0-integration",
      label: "Tomato___Septoria_leaf_spot", confidence: 0.57,
      confidenceUnit: "probability" },
    { captureId: "capture:legacy", requestId: null, admittedAtUtc: "2026-12-16T08:00:00Z",
      receiptId: "rcpt-0", bytesSha256: "c".repeat(64), byteLength: 700, jobId: "infjob-0",
      jobState: "UNAVAILABLE_OR_DEGRADED", reason: "CROP_IDENTITY_ABSENT",
      crop: null, cropBindingState: "UNBOUND", modelVersion: null, label: null,
      confidence: null, confidenceUnit: null }
  ]
};

const ANALYSIS = {
  kind: "direct", crop: "tomato", label: "Tomato___Septoria_leaf_spot",
  rawLabel: "Tomato___Septoria_leaf_spot", confidence: 0.5702,
  confidenceUnit: "probability", status: "classified",
  modelVersion: "tomato-model-v1.0.0-integration",
  releaseStatus: "validation_blocked_development_only", rule5: null,
  limitations: ["Experimental classification, not a confirmed diagnosis."],
  imageValidation: null, physicalCaptureClaimed: false, diagnosisConfirmed: false,
  durableCapture: false
};

const FARMS = { count: 1, farms: [{ farm: "farm-a", label: "Nile farm", described: true, plots: [
  { plot: "plot-1", label: "East house", environment: "greenhouse" }, { plot: "plot-2", label: "West house", environment: "greenhouse" }] }] };
const CROPS = { crops: [{ id: "tomato", label: "Tomato", enabled: true, leafCheck: true }, { id: "cucumber", label: "Cucumber", enabled: true, leafCheck: true },
  { id: "garlic", label: "Garlic", enabled: true, leafCheck: false }] };
const ACCOUNT = (permissions: string[]) => ({ userId: "usr-1", roles: ["OPERATOR"], scopes: [{ farm: "farm-a", plot: null, role: "OPERATOR", permissions }] });
const request = (requestId: string, minute: string) => ({ requestId, jobId: "j", state: "pending_consumer", consumerState: "UNAVAILABLE",
  requestedAtUtc: `2026-12-17T10:${minute}:00Z`, scope: SCOPE });
const season = (crop: string, plot = "plot-1") => ({ count: 1, cropSessions: [{ cropSessionId: "cs", farm: "farm-a", plot, crop, status: "ACTIVE" }] });

function stubBff(answers: {
  seasons?: unknown; history?: unknown; analysis?: unknown; analysisStatus?: number;
  session?: unknown; schedules?: unknown; requests?: unknown; code?: string; crops?: unknown; account?: unknown;
  upload?: [unknown, number]; inference?: [unknown, number]; hold?: (url: string) => Promise<void> | null;
} = {}) {
  const calls: { url: string; init?: RequestInit }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    calls.push({ url, init });
    const reply = (body: unknown, status = 200) =>
      new Response(JSON.stringify(body), {
        status, headers: { "Content-Type": "application/json" }
      });
    await answers.hold?.(url);
    if (url.includes("/api/bff/session")) return reply(answers.session ?? SESSION);
    if (url.includes("/api/bff/farms")) return reply(FARMS);
    if (url.includes("/api/bff/crops?")) return reply(answers.crops ?? CROPS);
    if (url.includes("/api/bff/account")) return reply(answers.account ?? ACCOUNT(["assets:read", "assets:write"]));
    if (url.endsWith("/inference")) return reply(...(answers.inference ?? [{ state: "UNAVAILABLE_OR_DEGRADED", reason: "MODEL_RUNTIME_UNAVAILABLE", label: null, confidence: null }, 200]));
    if (url.endsWith("/api/bff/captures") && init?.method === "POST") {
      return reply(...(answers.upload ?? [{ captureId: "capture:job-9", requestId: "cam-9", image: {} }, 200]));
    }
    if (url.includes("/api/bff/crop-sessions")) {
      return reply(answers.seasons ?? {
        count: 1,
        cropSessions: [{ cropSessionId: "cs-1", farm: "farm-a", plot: "plot-1",
                         crop: "tomato", status: "ACTIVE", startedAt: 1, endedAt: null,
                         revision: 1 }]
      });
    }
    if (url.includes("/api/bff/captures?")) return reply(answers.history ?? HISTORY);
    if (url.includes("/api/bff/capture-requests")) return reply(answers.requests ?? { requests: [] });
    if (url.includes("/api/bff/captures/schedules")) {
      if (init?.method === "POST") {
        const body = JSON.parse(String(init.body));
        return reply({ scheduleId: "camera-capture:farm-a:plot-1", revision: 2,
                       intervalMinutes: body.intervalMinutes, note: "a schedule produces a request" });
      }
      return reply(answers.schedules ?? {
        scope: SCOPE,
        schedules: [{ scheduleId: "camera-capture:farm-a:plot-1", farm: "farm-a",
                      plot: "plot-1", intervalSeconds: 1800,
                      nextDueUtc: "2026-12-17T10:30:00Z", enabled: true, mode: "automate",
                      revision: 1 }],
        requests: [{ requestId: "cam-1", jobId: "job-1", state: "pending_consumer",
                     consumerState: "UNAVAILABLE", requestedAtUtc: "2026-12-17T10:00:00Z" }],
        workers: [{ state: "running", lastHeartbeatUtc: "2026-12-17T10:05:00Z", cycles: 12,
                    jobsCompleted: 4, jobsFailed: 0 }],
        physicalCaptureClaimed: false, automaticPhysicalCapture: false
      });
    }
    if (url.includes("/api/bff/analysis/direct")) {
      if (answers.analysisStatus && answers.analysisStatus !== 200) {
        return reply({ code: answers.code ?? "ANALYSIS_UNAVAILABLE", crop: "tomato",
                       detail: answers.analysis }, answers.analysisStatus);
      }
      return reply(answers.analysis ?? ANALYSIS);
    }
    return reply({});
  }));
  return calls;
}

function Move() {
  const { selectScope } = useSession();
  return <button type="button" onClick={() => selectScope({ farm: "farm-a", plot: "plot-2" })}>move</button>;
}

function renderCamera(scope: { farm: string; plot: string | null } = SCOPE) {
  window.localStorage.setItem("agrisense.notebook.scope", JSON.stringify(scope));
  return render(
    <PreferencesProvider>
      <I18nProvider>
        <SessionProvider>
          <CameraPage /><Move />
        </SessionProvider>
      </I18nProvider>
    </PreferencesProvider>
  );
}

function chooseFile(name = "leaf.jpg", type = "image/jpeg") {
  const input = document.getElementById("camera-file") as HTMLInputElement;
  const file = new File([new Uint8Array([1, 2, 3, 4])], name, { type });
  fireEvent.change(input, { target: { files: [file] } });
  return file;
}

beforeEach(() => {
  window.localStorage.clear();
  // jsdom does not implement object URLs; the page only needs a string back.
  vi.stubGlobal("URL", Object.assign(URL, {
    createObjectURL: vi.fn(() => "blob:preview"),
    revokeObjectURL: vi.fn()
  }));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const send = () => screen.findByRole("button", { name: "Check this leaf" });

describe("camera and plant health", () => {
  it("shows the crop the plot is growing instead of asking the page to pick one", async () => {
    const calls = stubBff();
    renderCamera();
    expect(await screen.findByText("Tomato")).toBeTruthy();
    expect(await screen.findByText("East house · Nile farm")).toBeTruthy();
    const seasons = calls.find((call) => call.url.includes("/api/bff/crop-sessions"));
    expect(seasons?.url).toContain("farm=farm-a");
    expect(seasons?.url).toContain("plot=plot-1");
    expect(calls.every((call) => !call.url.includes("farm=*"))).toBe(true);
  });

  it("stops before a photo when the plot has no crop, two crops, or a crop without a model", async () => {
    for (const [seasons, says] of [
      [{ count: 0, cropSessions: [] }, /no crop season is open/i],
      [{ count: 2, cropSessions: [...season("tomato").cropSessions, ...season("cucumber").cropSessions] }, /more than one crop/i],
      [season("garlic"), /no photo check for garlic yet/i]
    ] as const) {
      const calls = stubBff({ seasons });
      renderCamera();
      expect(await screen.findByText(says)).toBeTruthy();
      expect(document.getElementById("camera-file")).toBeNull();
      expect(calls.some((call) => call.url.includes("/analysis/"))).toBe(false);
      cleanup();
    }
    stubBff({ seasons: season("garlic") });
    renderCamera();
    expect(await screen.findByText(/photos can be checked for tomato and cucumber/i)).toBeTruthy();
  });

  it("does not read a season of another plot as this plot's crop", async () => {
    stubBff({ seasons: season("tomato", "plot-2") });
    renderCamera();
    expect(await screen.findByText(/no crop season is open/i)).toBeTruthy();
  });

  it("labels an uploaded frame as a file, never as a camera capture", async () => {
    stubBff();
    renderCamera();
    await screen.findByText("Tomato");
    chooseFile();
    expect(await screen.findByText(/no farm camera took it/i)).toBeTruthy();
    expect(screen.queryByText(/taken just now/i)).toBeNull();
  });

  it("runs a quick check and says the photo was not kept", async () => {
    const calls = stubBff();
    renderCamera();
    await screen.findByText("Tomato");
    chooseFile();
    fireEvent.click(await send());

    expect(await screen.findByRole("heading", { name: "Closest match: Septoria leaf spot" })).toBeTruthy();
    expect(screen.getByText("Model score: 57.0%")).toBeTruthy();
    expect(screen.getByText(/not accuracy, and not a confirmed diagnosis/i)).toBeTruthy();
    expect(screen.getByText(/the photo was not kept/i)).toBeTruthy();
    // what the farm wrote for its own staff stays out of the page
    expect(document.body.textContent).not.toMatch(/validation_blocked|Experimental classification|v1\.0\.0|___/);

    const posted = calls.find((call) => call.url.includes("/api/bff/analysis/direct"));
    const body = posted?.init?.body as FormData;
    // the crop is the farm's decision, so the browser does not send one
    expect(body.get("crop_type")).toBeNull();
    expect(body.get("farm")).toBe("farm-a");
    expect(body.get("plot")).toBe("plot-1");
  });

  it("does not name a condition as the answer when the farm calls it unclear", async () => {
    stubBff({ analysis: { ...ANALYSIS, rule5: { details: { result_type: "inconclusive" } } } });
    renderCamera();
    await screen.findByText("Tomato");
    chooseFile();
    fireEvent.click(await send());
    expect(await screen.findByRole("heading", { name: /no clear answer/i })).toBeTruthy();
    expect(screen.getByText(/septoria leaf spot, but the model is not sure enough/i)).toBeTruthy();
  });

  it("says the model cannot run, shows no result and no text meant for the farm's staff", async () => {
    stubBff({ analysisStatus: 503,
              analysis: "Cucumber v1 needs ultralytics==8.4.192; install deployment "
                + "requirements. No classifier-only fallback is permitted." });
    renderCamera();
    await screen.findByText("Tomato");
    chooseFile();
    fireEvent.click(await send());
    expect(await screen.findByRole("heading", { name: /photo check is not available now/i })).toBeTruthy();
    expect(screen.getByText(/no result for this photo/i)).toBeTruthy();
    expect(screen.queryByText(/ultralytics/)).toBeNull();
    expect(screen.queryByText(/closest match|model score:/i)).toBeNull();
    expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
  });

  it("explains each refused picture in its own words", async () => {
    for (const [code, detail, says] of [
      ["IMAGE_INVALID", "Image too small to process reliably (minimum 96 pixels on each side)", /picture is too small/i],
      ["IMAGE_INVALID", "Image contains no usable content (uniform or near-uniform frame)", /shows no detail/i],
      ["IMAGE_INVALID", "The uploaded image cannot be decoded safely", /could not open the picture/i],
      ["CROP_SESSION_CHANGED", "CROP_SESSION_CHANGED: other", /crop on record has changed/i],
      ["SOMETHING_NEW", "SOMETHING_NEW: raw", /did not accept this photo/i]
    ] as const) {
      stubBff({ analysisStatus: 422, analysis: detail, code });
      renderCamera();
      await screen.findByText("Tomato");
      chooseFile();
      fireEvent.click(await send());
      expect(await screen.findByRole("heading", { name: says })).toBeTruthy();
      expect(document.body.textContent).not.toContain(detail);
      cleanup();
    }
  });

  it("refuses a file that is not a picture before anything is sent", async () => {
    const calls = stubBff();
    renderCamera();
    await screen.findByText("Tomato");
    chooseFile("notes.pdf", "application/pdf");
    expect((await screen.findByRole("alert")).textContent).toMatch(/only jpeg and png/i);
    expect(screen.queryByRole("button", { name: "Check this leaf" })).toBeNull();
    expect(calls.some((call) => call.init?.method === "POST")).toBe(false);
  });

  it("answers the newest open request, keeps the photo, and says when its check could not run", async () => {
    const requests = { requests: [request("cam-1", "00"), request("cam-8", "10"), request("cam-9", "20")] };
    const calls = stubBff({ requests });
    renderCamera();
    fireEvent.click(await screen.findByRole("button", { name: /photo request.*kept/i }));
    // cam-1 already has its photo in the saved list, so it is not offered again
    expect((await screen.findByLabelText("Request to answer") as HTMLSelectElement).options).toHaveLength(2);
    chooseFile();
    fireEvent.click(await screen.findByRole("button", { name: "Send the photo" }));

    expect(await screen.findByRole("heading", { name: /photo check is not available now/i })).toBeTruthy();
    expect(screen.getByText(/the photo is saved, and you can try the check again/i)).toBeTruthy();
    const steps = [...screen.getByRole("list", { name: "Progress of this photo" }).children].map((step) => step.getAttribute("data-state"));
    expect(steps).toEqual(["done", "stop", "next"]);
    const stored = calls.find((call) => call.url.endsWith("/api/bff/captures") && call.init?.method === "POST");
    expect((stored?.init?.body as FormData).get("request_id")).toBe("cam-9");
    expect(calls.filter((call) => call.url.endsWith("/inference")).map((call) => call.url)).toEqual(["/api/bff/captures/capture%3Ajob-9/inference"]);
    expect(calls.some((call) => call.url.includes("/analysis/"))).toBe(false);
  });

  it("shows a stored photo's own result, and never claims an accuracy", async () => {
    stubBff({ requests: { requests: [request("cam-9", "20")] },
              inference: [{ state: "SUCCEEDED", reason: null, label: "Tomato___healthy", confidence: 0.91 }, 200] });
    renderCamera();
    fireEvent.click(await screen.findByRole("button", { name: /photo request.*kept/i }));
    chooseFile();
    fireEvent.click(await screen.findByRole("button", { name: "Send the photo" }));
    expect(await screen.findByRole("heading", { name: "The model sees a healthy leaf" })).toBeTruthy();
    expect(screen.getByText("Model score: 91.0%")).toBeTruthy();
    expect(screen.getByText(/photo and this result are in the saved photos/i)).toBeTruthy();
  });

  it("does not claim a photo was kept when the request had expired or no answer came", async () => {
    for (const [upload, says] of [
      [[{ detail: { code: "CAPTURE_EXPIRED", detail: "CAPTURE_EXPIRED: at 2026" } }, 422], /time for this request has passed/i],
      [[{ detail: { code: "CAPTURE_CONFLICT", detail: "x" } }, 422], /already has another photo/i],
      [[{ detail: { code: "CAPTURE_REQUEST_UNKNOWN" } }, 404], /request is no longer there/i],
      [[{ detail: "gone" }, 502], /no answer came back/i]
    ] as [[unknown, number], RegExp][]) {
      const calls = stubBff({ requests: { requests: [request("cam-9", "20")] }, upload });
      renderCamera();
      fireEvent.click(await screen.findByRole("button", { name: /photo request.*kept/i }));
      chooseFile();
      fireEvent.click(await screen.findByRole("button", { name: "Send the photo" }));
      expect(await screen.findByRole("heading", { name: says })).toBeTruthy();
      expect(screen.queryByText("Photo saved")).toBeNull();
      expect(calls.some((call) => call.url.endsWith("/inference"))).toBe(false);
      cleanup();
    }
  });

  it("keeps a PNG away from a request, because the farm stores JPEG only", async () => {
    stubBff({ requests: { requests: [request("cam-9", "20")] } });
    renderCamera();
    fireEvent.click(await screen.findByRole("button", { name: /photo request.*kept/i }));
    chooseFile("leaf.png", "image/png");
    expect((await screen.findByRole("alert")).textContent).toMatch(/keeps jpeg photos only/i);
    expect((screen.getByRole("button", { name: "Send the photo" }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByRole("button", { name: /quick check/i }));
    expect((await send() as HTMLButtonElement).disabled).toBe(false);
  });

  it("drops the photo, the answer and a late answer when the plot changes", async () => {
    let release: () => void = () => undefined;
    const gate = new Promise<void>((done) => { release = done; });
    stubBff({ hold: (url) => (url.includes("/analysis/") ? gate : null),
              seasons: { count: 2, cropSessions: [...season("tomato").cropSessions, ...season("cucumber", "plot-2").cropSessions] } });
    renderCamera();
    await screen.findByText("Tomato");
    chooseFile();
    fireEvent.click(await send());
    expect(await screen.findByText(/model is looking at the leaf/i)).toBeTruthy();
    fireEvent.click(screen.getByText("move"));
    expect(await screen.findByText("Cucumber")).toBeTruthy();
    release();
    await new Promise((done) => setTimeout(done, 30));
    expect(screen.queryByAltText(/leaf photo you chose/i)).toBeNull();
    expect(screen.queryByText(/closest match/i)).toBeNull();
  });

  it("clears an answer as soon as another photo is chosen", async () => {
    stubBff();
    renderCamera();
    await screen.findByText("Tomato");
    chooseFile();
    fireEvent.click(await send());
    await screen.findByRole("heading", { name: /closest match/i });
    chooseFile("other.jpg");
    await waitFor(() => expect(screen.queryByRole("heading", { name: /closest match/i })).toBeNull());
  });

  it("lets an account that may only look see the saved photos, with no act offered", async () => {
    stubBff({ account: ACCOUNT(["assets:read"]) });
    renderCamera();
    expect(await screen.findByText(/can look at saved photos here, but not send one/i)).toBeTruthy();
    expect(await screen.findByText(/septoria leaf spot/i)).toBeTruthy();
    expect(document.getElementById("camera-file")).toBeNull();
    for (const name of [/check it again/i, /^save$/i, /^pause$/i]) expect(screen.queryByRole("button", { name })).toBeNull();
  });

  it("shows legacy captures without a crop and never back-fills it", async () => {
    stubBff();
    renderCamera();
    await screen.findByText(/septoria leaf spot/i);
    expect(screen.getByText("No result")).toBeTruthy();
    expect(screen.getByText(/no crop recorded/i)).toBeTruthy();
    // the farm refused that one for its crop, so another try is not offered
    expect(screen.queryByRole("button", { name: /check it again/i })).toBeNull();
  });

  it("names every state of a saved photo, and says when the list could not be read", async () => {
    const row = HISTORY.captures[1]!;
    const states = ["PENDING", "CLAIMED_OR_RUNNING", "RETRY_PENDING", "INCONCLUSIVE", "UNAVAILABLE_OR_DEGRADED", "TERMINAL_FAILURE", "SOMETHING_NEW"];
    stubBff({ history: { ...HISTORY, captures: states.map((jobState) => ({ ...row, captureId: jobState, jobState, reason: null })) } });
    renderCamera();
    for (const says of ["Waiting for its check", "Being checked", "Will be tried again", "No clear answer", "The model could not run", "Check failed", "State not known"]) {
      expect(await screen.findByText(says)).toBeTruthy();
    }
    cleanup();
    const inner = globalThis.fetch;
    vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => (String(input).includes("/captures?")
      ? new Response("{}", { status: 503 }) : inner(input, init))));
    renderCamera();
    expect(await screen.findByText(/saved photos could not be read now/i)).toBeTruthy();
    expect(screen.queryByText(/no photo has been saved/i)).toBeNull();
  });

  it("shows the regular requests, the scheduler's last sign of life, and that it takes no picture", async () => {
    const calls = stubBff({ requests: { requests: [request("cam-9", "20")] } });
    renderCamera();
    expect(await screen.findByText(/asks for a photo every 30 minutes/i)).toBeTruthy();
    expect(screen.getByText(/last active/i)).toBeTruthy();
    expect(await screen.findByText(/requests without a photo: 1/i)).toBeTruthy();
    expect(screen.getByText(/never takes a picture by itself/i)).toBeTruthy();
    expect(calls.some((call) => call.url.includes("/api/bff/captures/schedules?farm=farm-a"))).toBe(true);
  });

  it("saves an interval and pauses the requests by their own identity", async () => {
    const calls = stubBff();
    renderCamera();
    await screen.findByText(/asks for a photo every 30 minutes/i);
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText(/saved\. the farm will ask for a photo every 30 minutes/i)).toBeTruthy();
    const saved = calls.find((call) => call.url.includes("/api/bff/captures/schedules") && call.init?.method === "POST");
    expect(JSON.parse(String(saved?.init?.body))).toEqual({ farm: "farm-a", plot: "plot-1", intervalMinutes: 30 });

    fireEvent.click(screen.getByRole("button", { name: "Pause" }));
    await waitFor(() => {
      expect(calls.some((call) => call.url.includes("/api/bff/captures/schedules/camera-capture%3Afarm-a%3Aplot-1/enabled"))).toBe(true);
    });
  });

  it("asks for a plot instead of checking a leaf under a wildcard scope", async () => {
    const calls = stubBff({
      session: { actor: { id: "usr-owner", role: "OWNER" }, scope: { farm: "*", plot: null, global: true }, memberships: [],
                 expiresAtUtc: new Date(Date.now() + 3600_000).toISOString() }
    });
    renderCamera({ farm: "*", plot: null });
    expect(await screen.findByRole("button", { name: /east house/i })).toBeTruthy();
    expect(document.getElementById("camera-file")).toBeNull();
    for (const part of ["/api/bff/captures?", "/api/bff/analysis/direct", "farm=*"]) {
      expect(calls.some((call) => call.url.includes(part))).toBe(false);
    }
  });
});
