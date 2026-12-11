// Contract tests for the tour API payload: snake_case in, validated camelCase
// out, unknown extra fields ignored, wrong shapes refused.
import { describe, expect, it } from "vitest";

import { parseTour } from "./tour";

const CLAIM = {
  id: "app/main.py:13-15",
  kind: "entry_point",
  statement: "/health is served by app.main.app",
  tag: "confirmed",
  basis: "rule:fastapi",
  anchors: [{ path: "app/main.py", start_line: 13, end_line: 15 }],
  freshness: "fresh",
};

const STOPS = [
  { id: "entry-points", title: "Entry points", text: "Where requests enter.", node_id: "", claims: [CLAIM] },
  { id: "state", title: "Where state lives", text: "How persistence is reached.", node_id: "", claims: [] },
  { id: "tests", title: "How tests run", text: "Where the suite lives.", node_id: "", claims: [] },
  { id: "maintainer", title: "Who maintains it", text: "The owners of the zones.", node_id: "", claims: [] },
  { id: "hottest", title: "The hottest zone", text: "It changed a lot.", node_id: "app/main.py", claims: [] },
];

describe("parseTour", () => {
  it("converts the snake_case payload to camelCase", () => {
    const stops = parseTour(STOPS);
    expect(stops.map((stop) => stop.id)).toEqual([
      "entry-points",
      "state",
      "tests",
      "maintainer",
      "hottest",
    ]);
    expect(stops[0]?.title).toBe("Entry points");
    expect(stops[0]?.nodeId).toBe("");
    expect(stops[4]?.nodeId).toBe("app/main.py");
    expect(stops[4]?.claims).toEqual([]);
  });

  it("parses the claims of a stop through the shared claim contract", () => {
    const stops = parseTour(STOPS);
    const claim = stops[0]?.claims[0];
    expect(claim?.statement).toBe("/health is served by app.main.app");
    expect(claim?.tag).toBe("confirmed");
    expect(claim?.anchors[0]?.startLine).toBe(13);
  });

  it("ignores unknown extra fields the engine may add", () => {
    const stops = parseTour([{ ...STOPS[0], future_field: 7 }, ...STOPS.slice(1)]);
    expect(stops[0]?.id).toBe("entry-points");
  });

  it("refuses a payload that is not a list", () => {
    expect(() => parseTour({ stops: STOPS })).toThrow();
  });

  it("refuses an unknown stop id", () => {
    expect(() => parseTour([{ ...STOPS[0], id: "gossip" }, ...STOPS.slice(1)])).toThrow();
  });

  it("refuses a stop without a title", () => {
    const bad = { ...STOPS[0], title: 42 };
    expect(() => parseTour([bad, ...STOPS.slice(1)])).toThrow();
  });

  it("refuses a stop whose claims are not a list", () => {
    const bad = { ...STOPS[0], claims: "none" };
    expect(() => parseTour([bad, ...STOPS.slice(1)])).toThrow();
  });

  it("refuses a duplicate stop id", () => {
    expect(() => parseTour([STOPS[0], STOPS[0], ...STOPS.slice(1)])).toThrow();
  });
});
