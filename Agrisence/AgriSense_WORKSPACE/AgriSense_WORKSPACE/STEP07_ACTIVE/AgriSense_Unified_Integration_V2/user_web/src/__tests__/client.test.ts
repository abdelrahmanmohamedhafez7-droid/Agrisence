import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api/client";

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
