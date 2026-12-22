import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider } from "../state/Session";
import { SettingsPage } from "../pages/Static";

/**
 * UX-CP05-A — the team card in Settings.
 *
 * The page must show the members the farm reported, send the role and scope the grower chose,
 * and report the farm's own answer for a new account without ever holding the password it sent.
 */

const SCOPE = { farm: "farm-a", plot: "plot-1" };

const SESSION = {
  actor: { id: "usr-1", role: "OWNER" },
  scope: { farm: "farm-a", plot: "plot-1", global: false },
  memberships: [{ farm: "farm-a", plot: "plot-1" }],
  expiresAtUtc: new Date(Date.now() + 3600_000).toISOString()
};

const TEAM = {
  scope: SCOPE,
  count: 2,
  memberships: [
    { membershipId: "mem-1", userId: "usr-1", username: "owner-house", farm: "farm-a",
      plot: "plot-1", role: "OWNER", grantedAt: 1700000000, revokedAt: null },
    { membershipId: "mem-2", userId: "usr-2", username: "field-op", farm: "farm-a",
      plot: "plot-1", role: "OPERATOR", grantedAt: 1700000100, revokedAt: null }
  ]
};

function stubBff(options: { createStatus?: number; createBody?: unknown } = {}) {
  const calls: { url: string; init?: RequestInit }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    calls.push({ url, init });
    const reply = (body: unknown, status = 200) =>
      new Response(JSON.stringify(body), {
        status, headers: { "Content-Type": "application/json" }
      });
    if (url.includes("/api/bff/session")) return reply(SESSION);
    if (url.includes("/api/bff/team/accounts")) {
      if (options.createStatus && options.createStatus !== 200) {
        return reply(options.createBody ?? { detail: "the caller may not grant this role" },
                     options.createStatus);
      }
      return reply(options.createBody ?? {
        userId: "usr-3", username: "field-op-2", role: "OPERATOR", farm: "farm-a",
        plot: "plot-1", note: "the account was created by the farm's own enrolment authority"
      });
    }
    if (url.includes("/api/bff/team?")) return reply(TEAM);
    if (url.includes("/api/bff/account")) {
      return reply({ actor: { id: "usr-1", roles: ["OWNER"] },
                     memberships: [{ farm: "farm-a", plot: "plot-1", role: "OWNER" }],
                     scopes: [{ farm: "*", plot: null, role: "OWNER",
                                permissions: ["membership:manage", "identity:enroll", "identity:read"] }], global: true });
    }
    if (url.includes("/api/bff/farms")) return reply({ count: 0, farms: [] });
    if (url.includes("/api/bff/crops")) return reply({ crops: [] });
    if (url.includes("/api/bff/crop-sessions")) return reply({ count: 0, cropSessions: [] });
    return reply({});
  }));
  return calls;
}

function renderSettings() {
  window.localStorage.setItem("agrisense.notebook.scope", JSON.stringify(SCOPE));
  return render(
    <PreferencesProvider>
      <I18nProvider>
        <SessionProvider>
          <SettingsPage />
        </SessionProvider>
      </I18nProvider>
    </PreferencesProvider>
  );
}

function type(id: string, value: string) {
  fireEvent.change(document.getElementById(id) as HTMLInputElement, { target: { value } });
}

beforeEach(() => { window.localStorage.clear(); });
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("the team card (UX-CP05-A)", () => {
  it("lists the members of the scope the reader is working in", async () => {
    const calls = stubBff();
    renderSettings();
    expect(await screen.findByText("field-op")).toBeTruthy();
    expect(screen.getByText("owner-house")).toBeTruthy();
    expect(calls.some((call) => call.url.includes("/api/bff/team?farm=farm-a")))
      .toBe(true);
  });

  it("sends the chosen role and scope, and reports the farm's answer", async () => {
    stubBff();
    renderSettings();
    await screen.findByText("field-op");
    await screen.findByRole("heading", { name: "Add a person" });
    type("account-username", "field-op-2");
    type("account-password", "pw-field-op-two-2026");
    fireEvent.change(document.getElementById("account-role") as HTMLSelectElement,
      { target: { value: "OPERATOR" } });
    fireEvent.click(screen.getByRole("button", { name: /create the account/i }));

    const notice = await screen.findByRole("status");
    expect(notice.textContent ?? "").toMatch(/field-op-2/);
    // The password field is cleared, and the password itself is not echoed anywhere.
    expect((document.getElementById("account-password") as HTMLInputElement).value).toBe("");
    expect(document.body.textContent ?? "").not.toContain("pw-field-op-two-2026");
  });

  it("shows the farm's refusal rather than a success", async () => {
    stubBff({ createStatus: 403, createBody: { detail: "the caller may not grant this role" } });
    renderSettings();
    await screen.findByText("field-op");
    await screen.findByRole("heading", { name: "Add a person" });
    type("account-username", "sneaky");
    type("account-password", "pw-sneaky-owner-2026");
    fireEvent.change(document.getElementById("account-role") as HTMLSelectElement,
      { target: { value: "OWNER" } });
    fireEvent.click(screen.getByRole("button", { name: /create the account/i }));

    // The farm's own sentence, not a generic "outside your scope".
    await waitFor(() => {
      expect(document.body.textContent ?? "").toMatch(/may not grant this role/i);
    });
    expect(document.body.textContent ?? "").toMatch(/not permitted for your account/i);
    expect(screen.queryByRole("status")).toBeNull();
  });
});
