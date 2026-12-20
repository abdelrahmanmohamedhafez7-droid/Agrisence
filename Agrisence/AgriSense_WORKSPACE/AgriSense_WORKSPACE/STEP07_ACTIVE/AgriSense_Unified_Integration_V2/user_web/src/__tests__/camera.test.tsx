import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider } from "../state/Session";
import { CameraPage } from "../pages/Camera";

/**
 * UX-CP04-B — camera and plant health, against a stubbed BFF that answers with the shapes the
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

function stubBff(answers: {
  seasons?: unknown; history?: unknown; analysis?: unknown; analysisStatus?: number;
  session?: unknown; schedules?: unknown;
} = {}) {
  const calls: { url: string; init?: RequestInit }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    calls.push({ url, init });
    const reply = (body: unknown, status = 200) =>
      new Response(JSON.stringify(body), {
        status, headers: { "Content-Type": "application/json" }
      });
    if (url.includes("/api/bff/session")) return reply(answers.session ?? SESSION);
    if (url.includes("/api/bff/crop-sessions")) {
      return reply(answers.seasons ?? {
        count: 1,
        cropSessions: [{ cropSessionId: "cs-1", farm: "farm-a", plot: "plot-1",
                         crop: "tomato", status: "ACTIVE", startedAt: 1, endedAt: null,
                         revision: 1 }]
      });
    }
    if (url.includes("/api/bff/captures?")) return reply(answers.history ?? HISTORY);
    if (url.includes("/api/bff/capture-requests")) return reply({ requests: [] });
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
        return reply({ code: "ANALYSIS_UNAVAILABLE", crop: "tomato",
                       detail: answers.analysis }, answers.analysisStatus);
      }
      return reply(answers.analysis ?? ANALYSIS);
    }
    return reply({});
  }));
  return calls;
}

function renderCamera(scope: { farm: string; plot: string | null } = SCOPE) {
  window.localStorage.setItem("agrisense.notebook.scope", JSON.stringify(scope));
  return render(
    <PreferencesProvider>
      <I18nProvider>
        <SessionProvider>
          <CameraPage />
        </SessionProvider>
      </I18nProvider>
    </PreferencesProvider>
  );
}

function chooseFile(name = "leaf.jpg") {
  const input = document.getElementById("camera-file") as HTMLInputElement;
  const file = new File([new Uint8Array([1, 2, 3, 4])], name, { type: "image/jpeg" });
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

describe("camera and plant health", () => {
  it("shows the crop the plot is growing instead of asking the page to pick one", async () => {
    const calls = stubBff();
    renderCamera();
    expect(await screen.findByText("Tomato")).toBeTruthy();
    // the crop came from the plot's own season, read with the selected scope
    const seasons = calls.find((call) => call.url.includes("/api/bff/crop-sessions"));
    expect(seasons?.url).toContain("farm=farm-a");
    expect(seasons?.url).toContain("plot=plot-1");
    // and the page never asks for a wildcard scope
    expect(calls.every((call) => !call.url.includes("farm=*"))).toBe(true);
  });

  it("says there is no crop season rather than analysing for a crop nobody planted", async () => {
    stubBff({ seasons: { count: 0, cropSessions: [] } });
    renderCamera();
    expect(await screen.findByText(/no crop season is open/i)).toBeTruthy();
  });

  it("labels an uploaded frame as a file, never as a camera capture", async () => {
    stubBff();
    renderCamera();
    await screen.findByText("Tomato");
    chooseFile();
    expect(await screen.findByText(/no camera was involved/i)).toBeTruthy();
    expect(screen.queryByText(/camera just now/i)).toBeNull();
  });

  it("runs a direct analysis and says nothing durable was created", async () => {
    const calls = stubBff();
    renderCamera();
    await screen.findByText("Tomato");
    chooseFile();
    fireEvent.click(await screen.findByRole("button", { name: /analyse now/i }));

    expect(await screen.findByText(/most likely class/i)).toBeTruthy();
    expect(screen.getAllByText(/57\.0%/).length).toBeGreaterThan(0);
    expect(screen.getByText(/not accuracy, not a confirmed diagnosis/i)).toBeTruthy();
    expect(screen.getByText(/nothing durable was created/i)).toBeTruthy();

    const posted = calls.find((call) => call.url.includes("/api/bff/analysis/direct"));
    expect(posted).toBeTruthy();
    const body = posted?.init?.body as FormData;
    // the crop is the farm's decision, so the browser does not send one
    expect(body.get("crop_type")).toBeNull();
    expect(body.get("farm")).toBe("farm-a");
    expect(body.get("plot")).toBe("plot-1");
  });

  it("reports the model's own blocker when an analysis cannot run", async () => {
    stubBff({ analysisStatus: 503,
              analysis: "Cucumber v1 needs ultralytics==8.4.192; install deployment "
                + "requirements. No classifier-only fallback is permitted." });
    renderCamera();
    await screen.findByText("Tomato");
    chooseFile();
    fireEvent.click(await screen.findByRole("button", { name: /analyse now/i }));
    expect(await screen.findByText(/could not run here/i)).toBeTruthy();
    expect(screen.getByText(/ultralytics==8\.4\.192/)).toBeTruthy();
  });

  it("shows legacy captures as unbound and never back-fills their crop", async () => {
    stubBff();
    renderCamera();
    await screen.findByText("Tomato___Septoria_leaf_spot");
    expect(await screen.findByText(/no label recorded/i)).toBeTruthy();
    const unbound = screen.getAllByText(/no crop recorded/i);
    expect(unbound.length).toBeGreaterThan(0);
    // the legacy row carries no confidence, because the farm reported none
    await waitFor(() => {
      expect(screen.queryByText(/^Confidence not reported$/)).toBeNull();
    });
  });

  it("shows the schedule, its worker evidence, and that it produces a request not a picture",
     async () => {
    const calls = stubBff();
    renderCamera();
    expect(await screen.findByText(/Every 30 minutes/)).toBeTruthy();
    expect(screen.getByText(/last reported at/i)).toBeTruthy();
    expect(screen.getByText(/still waiting for a frame/)).toBeTruthy();
    expect(screen.getByText(/produces a request, not a picture/i)).toBeTruthy();
    expect(calls.some((call) => call.url.includes("/api/bff/captures/schedules?farm=farm-a"))).toBe(true);
  });

  it("saves an interval and disables the schedule by its own identity", async () => {
    const calls = stubBff();
    renderCamera();
    await screen.findByText(/Every 30 minutes/);
    fireEvent.click(screen.getByRole("button", { name: /save schedule/i }));
    expect(await screen.findByText(/Saved: a request will be produced every/i)).toBeTruthy();
    const saved = calls.find((call) => call.url.includes("/api/bff/captures/schedules")
      && call.init?.method === "POST");
    expect(JSON.parse(String(saved?.init?.body))).toEqual(
      { farm: "farm-a", plot: "plot-1", intervalMinutes: 30 });

    fireEvent.click(screen.getByRole("button", { name: /disable/i }));
    await waitFor(() => {
      expect(calls.some((call) => call.url.includes(
        "/api/bff/captures/schedules/camera-capture%3Afarm-a%3Aplot-1/enabled"))).toBe(true);
    });
  });

  it("asks for a concrete farm instead of analysing under a wildcard scope", async () => {
    const calls = stubBff({
      session: { actor: { id: "usr-owner", role: "OWNER" },
                 scope: { farm: "*", plot: null, global: true },
                 memberships: [],
                 expiresAtUtc: new Date(Date.now() + 3600_000).toISOString() }
    });
    renderCamera({ farm: "*", plot: null });
    expect(await screen.findByText(/choose a farm and plot/i)).toBeTruthy();
    expect(calls.some((call) => call.url.includes("/api/bff/captures?"))).toBe(false);
    expect(calls.some((call) => call.url.includes("/api/bff/analysis/direct"))).toBe(false);
    expect(calls.some((call) => call.url.includes("farm=*"))).toBe(false);
  });
});
