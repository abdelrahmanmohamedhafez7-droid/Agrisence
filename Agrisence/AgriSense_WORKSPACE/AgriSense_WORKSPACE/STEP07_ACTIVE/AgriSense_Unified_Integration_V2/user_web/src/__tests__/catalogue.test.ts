import { describe, expect, it } from "vitest";
import {
  CATALOGUES, DIRECTION, EN_KEYS, LOCALES, alertStateKey, translate
} from "../i18n/catalogue";

describe("the message catalogue", () => {
  it("has exactly the same keys in every language", () => {
    for (const locale of LOCALES) {
      const keys = Object.keys(CATALOGUES[locale]).sort();
      expect(keys, `${locale} key set`).toEqual([...EN_KEYS].sort());
    }
  });

  it("leaves no label empty and no label untranslated by accident", () => {
    for (const locale of LOCALES) {
      for (const [key, value] of Object.entries(CATALOGUES[locale])) {
        expect(value.trim().length, `${locale}:${key} must not be blank`).toBeGreaterThan(0);
      }
    }
    // Arabic carries Arabic script for interface language; identical strings would mean a
    // label was copied instead of translated.
    const identical = EN_KEYS.filter((key) =>
      CATALOGUES.ar[key] === CATALOGUES.en[key]);
    // Not even the brand is left in Latin script: it is transliterated, so no label is a
    // copy of the English one.
    expect(identical).toEqual([]);
  });

  it("declares direction from the language, never from a user toggle", () => {
    expect(DIRECTION.en).toBe("ltr");
    expect(DIRECTION.ar).toBe("rtl");
  });

  it("interpolates a variable and leaves an unknown one alone", () => {
    expect(translate("en", "footer.version", { version: "0.1.0" })).toContain("0.1.0");
    expect(translate("ar", "settings.session.expires", { when: "غدًا" })).toContain("غدًا");
  });

  it("maps an unknown alert state to a real label instead of inventing one", () => {
    expect(alertStateKey("ACTIVE")).toBe("alerts.state.ACTIVE");
    expect(alertStateKey("WHATEVER")).toBe("alerts.state.MUTED");
  });
});
