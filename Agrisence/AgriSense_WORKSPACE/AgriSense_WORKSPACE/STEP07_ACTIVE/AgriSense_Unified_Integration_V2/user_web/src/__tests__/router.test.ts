import { describe, expect, it } from "vitest";
import { ROUTES, normalise } from "../app/router";

describe("the router", () => {
  it("answers every declared route with itself", () => {
    for (const route of ROUTES) expect(normalise(route)).toBe(route);
  });

  it("sends an unknown or bare path to the overview, not to a blank screen", () => {
    expect(normalise("/")).toBe("/overview");
    expect(normalise("/nope")).toBe("/overview");
    expect(normalise("/camera/")).toBe("/camera");
  });
});
