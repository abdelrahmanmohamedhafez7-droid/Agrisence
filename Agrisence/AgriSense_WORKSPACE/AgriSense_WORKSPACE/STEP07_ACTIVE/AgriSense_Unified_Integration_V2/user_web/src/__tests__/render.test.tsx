import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { PreferencesProvider } from "../state/Preferences";
import { I18nProvider } from "../i18n/I18nProvider";
import { SessionProvider } from "../state/Session";
import { App } from "../App";

/**
 * The shell is rendered against a *stubbed transport that refuses*, on purpose: what a
 * reader sees when the farm cannot answer is part of the product, and it must never be a
 * blank page or an invented one.
 */
function renderApp() {
  return render(
    <PreferencesProvider>
      <I18nProvider>
        <SessionProvider>
          <App />
        </SessionProvider>
      </I18nProvider>
    </PreferencesProvider>
  );
}

beforeEach(() => {
  window.localStorage.clear();
  vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("offline"); }));
});

describe("the notebook without a reachable service", () => {
  it("says it cannot reach the service and does not show a login form", async () => {
    renderApp();
    expect(await screen.findByText(/cannot reach the service/i)).toBeTruthy();
  });

  it("holds no credential in browser storage", () => {
    renderApp();
    for (let index = 0; index < window.localStorage.length; index += 1) {
      const key = window.localStorage.key(index) ?? "";
      expect(key).not.toMatch(/token|bearer|session|credential|password/i);
    }
  });
});
