import { describe, expect, it } from "vitest";

import {
  buildLayout,
  CENTER,
  NODE_MAX_RADIUS,
  NODE_MIN_RADIUS,
  ringRadius,
} from "./layout";
import { parseRepositoryMap } from "./map";
import type { RadarMapEdge } from "./map";

function edge(src: string, dst: string): RadarMapEdge {
  return { src, dst, kind: "import", weight: 1 };
}

describe("buildLayout", () => {
  it("places every node at the radius of its ring", () => {
    const map = parseRepositoryMap({
      root: "repo",
      head_commit: "abc",
      nodes: [
        { id: "one", path: "one", lang: "py", ring: 1, churn_90d: 0, owners: [], risk_score: 0 },
        { id: "two", path: "two", lang: "py", ring: 2, churn_90d: 0, owners: [], risk_score: 0 },
        { id: "three", path: "three", lang: "py", ring: 3, churn_90d: 0, owners: [], risk_score: 0 },
        { id: "four", path: "four", lang: "py", ring: 4, churn_90d: 0, owners: [], risk_score: 0 },
      ],
      edges: [],
    });

    const layout = buildLayout(map);
    const radiusByRing = new Map(
      layout.rings.flatMap((ring) => ring.nodes.map((entry) => [entry.node.id, ring.ring])),
    );
    for (const ring of layout.rings) {
      for (const entry of ring.nodes) {
        const distance = Math.hypot(entry.x - CENTER, entry.y - CENTER);
        expect(distance).toBeCloseTo(ringRadius(ring.ring));
        expect(radiusByRing.get(entry.node.id)).toBe(entry.node.ring);
      }
    }
  });

  it("gives nodes of the same ring different positions", () => {
    const map = parseRepositoryMap({
      root: "repo",
      head_commit: "abc",
      nodes: [
        { id: "a", path: "a", lang: "py", ring: 2, churn_90d: 0, owners: [], risk_score: 0 },
        { id: "b", path: "b", lang: "py", ring: 2, churn_90d: 0, owners: [], risk_score: 0 },
      ],
      edges: [],
    });

    const layout = buildLayout(map);
    const ringTwo = layout.rings.find((ring) => ring.ring === 2)?.nodes ?? [];
    expect(ringTwo).toHaveLength(2);
    expect(ringTwo[0]?.x).not.toBe(ringTwo[1]?.x);
  });

  it("scales the node radius with its degree as the complexity proxy", () => {
    const map = parseRepositoryMap({
      root: "repo",
      head_commit: "abc",
      nodes: [
        { id: "hub", path: "hub", lang: "py", ring: 1, churn_90d: 0, owners: [], risk_score: 0 },
        { id: "leaf", path: "leaf", lang: "py", ring: 4, churn_90d: 0, owners: [], risk_score: 0 },
      ],
      edges: [edge("hub", "leaf"), edge("leaf", "hub")],
    });

    const layout = buildLayout(map);
    const hub = layout.byId.get("hub");
    const leaf = layout.byId.get("leaf");
    expect(hub?.degree).toBe(2);
    expect(leaf?.degree).toBe(2);
    expect(hub?.nodeRadius).toBe(leaf?.nodeRadius);
    expect(hub?.nodeRadius).toBeGreaterThan(NODE_MIN_RADIUS);
    expect(hub?.nodeRadius).toBeLessThanOrEqual(NODE_MAX_RADIUS);
  });

  it("raises brightness with churn relative to the busiest node", () => {
    const map = parseRepositoryMap({
      root: "repo",
      head_commit: "abc",
      nodes: [
        { id: "busy", path: "busy", lang: "py", ring: 1, churn_90d: 10, owners: [], risk_score: 0 },
        { id: "quiet", path: "quiet", lang: "py", ring: 1, churn_90d: 0, owners: [], risk_score: 0 },
      ],
      edges: [],
    });

    const layout = buildLayout(map);
    const busy = layout.byId.get("busy");
    const quiet = layout.byId.get("quiet");
    if (busy === undefined || quiet === undefined) {
      throw new Error("expected both nodes to be laid out");
    }
    expect(busy.opacity).toBeGreaterThan(quiet.opacity);
  });

  it("only draws links whose endpoints both exist", () => {
    const map = parseRepositoryMap({
      root: "repo",
      head_commit: "abc",
      nodes: [
        { id: "a", path: "a", lang: "py", ring: 1, churn_90d: 0, owners: [], risk_score: 0 },
        { id: "b", path: "b", lang: "py", ring: 3, churn_90d: 0, owners: [], risk_score: 0 },
      ],
      edges: [edge("a", "b"), edge("a", "ghost"), edge("ghost", "b")],
    });

    const layout = buildLayout(map);
    expect(layout.links).toHaveLength(1);
    expect(layout.links[0]?.src).toBe("a");
    expect(layout.links[0]?.dst).toBe("b");
  });
});
