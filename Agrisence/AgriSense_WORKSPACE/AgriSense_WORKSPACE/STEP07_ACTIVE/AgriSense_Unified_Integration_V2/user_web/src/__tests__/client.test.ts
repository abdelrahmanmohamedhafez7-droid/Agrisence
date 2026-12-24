import { afterEach, describe, expect, it, vi } from "vitest";
import { api, bindActor } from "../api/client";

/** Every transport fact maps to exactly one interface state, and none of them leaks a body. */
function mockFetch(status: number, body: unknown = null) {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(
    body === null ? null : JSON.stringify(body),
    { status, headers: { "Content-Type": "application/json" } })));
}

afterEach(() => { vi.unstubAllGlobals(); });

describe("the client's state mapping", () => {
  const cases: [number, string][] = [
    [401, "unauthenticated"], [403, "denied"], [404, "notFound"], [409, "conflict"],
    [422, "invalid"], [503, "unavailable"], [502, "degraded"], [504, "degraded"],
    [500, "error"]
  ];

  for (const [status, state] of cases) {
    it(`maps HTTP ${status} to ${state}`, async () => {
      mockFetch(status, { detail: "the service said so" });
      const result = await api.session();
      expect(result.state).toBe(state);
    });
  }

  it("maps a transport failure to disconnected, not to an empty answer", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("network down"); }));
    expect((await api.session()).state).toBe("disconnected");
  });

  it("returns the body on success", async () => {
    mockFetch(200, { actor: { id: "usr-1", role: "OWNER" } });
    const result = await api.session();
    expect(result.state).toBe("ok");
    if (result.state === "ok") expect(result.data.actor.id).toBe("usr-1");
  });

  it("never addresses the backend: every request is same-origin /api/bff", async () => {
    const spy = vi.fn(async () => new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", spy);
    await api.captureRequests({ farm: "farm-a", plot: "plot-1" });
    await api.alerts({ farm: "farm-a" });
    await api.evaluateJourney({});
    for (const call of spy.mock.calls) {
      const [url, init] = call as unknown as [string, RequestInit];
      expect(url.startsWith("/api/bff/")).toBe(true);
      expect(url).not.toContain("/api/v1");
      expect(init.credentials).toBe("same-origin");
      const headers = JSON.stringify(init.headers ?? {});
      expect(headers).not.toMatch(/authorization/i);
      expect(headers).toMatch(/x-notebook-request/);
    }
  });

  it("scopes list calls explicitly, because the service refuses to guess", async () => {
    const spy = vi.fn(async () => new Response("{}", { status: 200 }));
    vi.stubGlobal("fetch", spy);
    await api.captureRequests({ farm: "farm-a", plot: "plot-1" });
    const firstCall = spy.mock.calls.at(0) as unknown as [string, RequestInit] | undefined;
    expect(firstCall?.[0]).toBe("/api/bff/capture-requests?farm=farm-a&plot=plot-1");
  });
});

describe("a request of a page that was replaced (UX-R8)", () => {
  afterEach(() => bindActor(null));
  const named = (init?: RequestInit) => (init?.headers as Record<string, string>)["x-notebook-expected-actor"];

  it("says whose page it is on everything that changes something, and on nothing else", async () => {
    const seen: (string | undefined)[] = [];
    vi.stubGlobal("fetch", vi.fn(async (_: string, init?: RequestInit) => { seen.push(named(init)); return new Response("{}", { status: 200 }); }));
    bindActor("usr-1");
    await api.farms(); await api.irrigationStep({}); await api.uploadCapture(new Blob(["x"]), "r-1", { farm: "f", plot: "p" });
    await api.writeFarm("f", { label: "F", timezoneName: "UTC" }); await api.logout("usr-1"); await api.login("u", "p");
    expect(seen).toEqual([undefined, "usr-1", "usr-1", "usr-1", "usr-1", undefined]);
  });

  for (const [what, end] of [["an answer that says yes", () => new Response("{}", { status: 200, headers: { "x-notebook-actor": "usr-1" } })],
    ["a lost answer", () => { throw new TypeError("network down"); }]] as [string, () => Response][]) {
    for (const next of ["usr-2", null]) {
      it(`gives ${what} to nobody once the page belongs to ${next ?? "no account"}, so its next step is not taken`, async () => {
        let go = () => {}; const asked = vi.fn();
        vi.stubGlobal("fetch", vi.fn(async () => { await new Promise<void>((done) => { go = done; }); return end(); }));
        bindActor("usr-1", asked);
        const result = api.irrigationStep({}); await Promise.resolve();
        bindActor(next); go();
        expect((await result).state).toBe("unauthenticated"); expect(asked).not.toHaveBeenCalled();
      });
    }
  }
});
