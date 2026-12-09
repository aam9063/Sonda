import { describe, expect, it } from "vitest";

import { MapPayloadError, parseRepositoryMap } from "./map";

describe("parseRepositoryMap", () => {
  it("maps the snake_case /api/map payload to camelCase fields", () => {
    const map = parseRepositoryMap({
      root: "repo",
      head_commit: "abc",
      nodes: [
        {
          id: "cli.py",
          path: "src/cli.py",
          lang: "python",
          ring: 1,
          ring_claim_id: "c1",
          churn_90d: 4,
          owners: ["aam9063"],
          risk_score: 0.5,
        },
      ],
      edges: [{ src: "cli.py", dst: "core.py", kind: "import", weight: 2 }],
    });

    expect(map.nodes).toHaveLength(1);
    const first = map.nodes[0];
    expect(first?.id).toBe("cli.py");
    expect(first?.ring).toBe(1);
    expect(first?.churn90d).toBe(4);
    expect(first?.riskScore).toBe(0.5);
    expect(first?.owners).toEqual(["aam9063"]);
    expect(map.edges[0]?.dst).toBe("core.py");
    expect(map.edges[0]?.weight).toBe(2);
  });

  it("applies the payload defaults for optional fields", () => {
    const map = parseRepositoryMap({
      root: "repo",
      head_commit: "abc",
      nodes: [{ id: "a", path: "a", lang: "py", ring: 4 }],
      edges: [{ src: "a", dst: "b", kind: "call" }],
    });

    expect(map.nodes[0]?.churn90d).toBe(0);
    expect(map.nodes[0]?.owners).toEqual([]);
    expect(map.nodes[0]?.riskScore).toBe(0);
    expect(map.edges[0]?.weight).toBe(1);
  });

  it("accepts an empty map", () => {
    const map = parseRepositoryMap({ root: "repo", head_commit: "abc", nodes: [], edges: [] });
    expect(map.nodes).toEqual([]);
    expect(map.edges).toEqual([]);
  });

  it.each([
    ["a non-object payload", "nope"],
    ["a missing nodes list", { root: "repo", head_commit: "abc", edges: [] }],
    ["an out-of-range ring", { nodes: [{ id: "a", path: "a", lang: "py", ring: 5 }], edges: [] }],
    ["a node without an id", { nodes: [{ path: "a", lang: "py", ring: 1 }], edges: [] }],
    ["a non-numeric churn", { nodes: [{ id: "a", path: "a", lang: "py", ring: 1, churn_90d: "x" }], edges: [] }],
  ])("rejects %s with MapPayloadError", (_name, payload) => {
    expect(() => parseRepositoryMap(payload)).toThrow(MapPayloadError);
  });
});
