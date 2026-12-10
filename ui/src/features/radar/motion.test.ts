import { describe, expect, it } from "vitest";

import { prefersReducedMotion } from "./motion";

describe("prefersReducedMotion", () => {
  it("is true when the media query matches", () => {
    expect(prefersReducedMotion({ matchMedia: () => ({ matches: true }) })).toBe(true);
  });

  it("is false when the media query does not match", () => {
    expect(prefersReducedMotion({ matchMedia: () => ({ matches: false }) })).toBe(false);
  });

  it("is false when matchMedia is unavailable", () => {
    expect(prefersReducedMotion({})).toBe(false);
  });
});
