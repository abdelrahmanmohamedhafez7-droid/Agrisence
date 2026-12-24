import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { act, cleanup, render } from "@testing-library/react";
import { readFileSync } from "node:fs";
import { I18nProvider, useI18n } from "../i18n/I18nProvider";
import type { Locale } from "../i18n/catalogue";

/** The tab names the page in the reader's language, from the first render on (UX-R8). */
const AR = "دفتر الحقل من أجري\u200cسنس", EN = "AgriSense Field Notebook";
const PAGE = /<title>(.*)<\/title>/.exec(readFileSync("index.html", "utf8"))![1]!;
let choose: (locale: Locale) => void;
function Hands() { choose = useI18n().setLocale; return null; }
const load = () => { cleanup(); document.title = PAGE; render(<I18nProvider><Hands /></I18nProvider>); };

beforeEach(() => { window.localStorage.clear(); });
afterEach(cleanup);

describe("the title of the tab", () => {
  it("is Arabic for an Arabic reader and English for an English one", () => {
    window.localStorage.setItem("agrisense.notebook.locale", "ar"); load();
    expect(document.title).toBe(AR); expect(document.documentElement.lang).toBe("ar");
    window.localStorage.setItem("agrisense.notebook.locale", "en"); load();
    expect(document.title).toBe(EN); expect(PAGE).toBe(EN);
  });

  it("follows the language at once, and is the same after a reload", () => {
    window.localStorage.setItem("agrisense.notebook.locale", "en"); load();
    act(() => choose("ar")); expect(document.title).toBe(AR);
    load(); expect(document.title).toBe(AR);
    act(() => choose("en")); expect(document.title).toBe(EN);
    load(); expect(document.title).toBe(EN);
  });
});
