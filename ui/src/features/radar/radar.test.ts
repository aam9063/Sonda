// @vitest-environment jsdom
// Component tests use createElement instead of JSX so the file matches the
// existing "src/**/*.test.ts" include while running under jsdom.
import { createElement } from "react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Radar } from "./radar";
import type { RadarProps } from "./radar";

interface RawNode {
  id: string;
  path: string;
  lang: string;
  ring: number;
  ring_claim_id?: string;
  churn_90d?: number;
  owners?: string[];
  risk_score?: number;
}

interface RawEdge {
  src: string;
  dst: string;
  kind: string;
  weight?: number;
}

function rawNode(overrides: Partial<RawNode> & Pick<RawNode, "id" | "ring">): RawNode {
  return {
    path: overrides.id,
    lang: "python",
    ring_claim_id: "",
    churn_90d: 0,
    owners: [],
    risk_score: 0,
    ...overrides,
  };
}

function mapPayload(nodes: RawNode[], edges: RawEdge[] = []): unknown {
  return { root: "repo", head_commit: "abc123", nodes, edges };
}

function stubMapFetch(payload: unknown): void {
  vi.stubGlobal("fetch", vi.fn(() => ({
    ok: true,
    status: 200,
    statusText: "OK",
    json: () => Promise.resolve(payload),
  })));
}

function renderRadar(props: Omit<RadarProps, "locale"> = {}): void {
  render(createElement(Radar, { locale: "es", ...props }));
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("Radar", () => {
  it("renders rings 1 to 4 and the legend from a mocked map", async () => {
    stubMapFetch(
      mapPayload([rawNode({ id: "app.py", ring: 1 }), rawNode({ id: "core.py", ring: 3 })]),
    );
    renderRadar();

    expect(screen.getByTestId("radar")).not.toBeNull();
    expect(await screen.findByTestId("radar-ring-1")).not.toBeNull();
    for (const ring of [2, 3, 4]) {
      expect(screen.getByTestId(`radar-ring-${String(ring)}`)).not.toBeNull();
    }
    expect(screen.getByTestId("radar-legend")).not.toBeNull();
    expect(screen.getAllByTestId("radar-node")).toHaveLength(2);
  });

  it("marks a node above the risk threshold and names the risk in its accessible name", async () => {
    stubMapFetch(mapPayload([rawNode({ id: "hot.py", ring: 2, risk_score: 0.9 })]));
    renderRadar();

    const nodeEl = await screen.findByTestId("radar-node");
    expect(nodeEl.getAttribute("class")).toContain("fill-sonda-warning");
    expect(screen.getByRole("button", { name: /riesgo alto/ })).not.toBeNull();
  });

  it("keeps a node below the risk threshold out of the risk state", async () => {
    stubMapFetch(mapPayload([rawNode({ id: "calm.py", ring: 2, risk_score: 0.1 })]));
    renderRadar();

    const nodeEl = await screen.findByTestId("radar-node");
    expect(nodeEl.getAttribute("class")).not.toContain("fill-sonda-warning");
    expect(screen.queryByRole("button", { name: /riesgo alto/ })).toBeNull();
  });

  it("draws the dashed halo only on stale nodes", async () => {
    stubMapFetch(
      mapPayload([rawNode({ id: "old.py", ring: 1 }), rawNode({ id: "new.py", ring: 2 })]),
    );
    renderRadar({ staleNodeIds: new Set(["old.py"]) });

    const halos = await screen.findAllByTestId("radar-node-halo");
    expect(halos).toHaveLength(1);
    expect(halos[0]?.getAttribute("data-node-id")).toBe("old.py");
    expect(halos[0]?.getAttribute("stroke-dasharray")).not.toBeNull();
  });

  it("calls onSelect with the node id on click and on Enter", async () => {
    const onSelect = vi.fn();
    stubMapFetch(mapPayload([rawNode({ id: "one.py", ring: 1 })]));
    renderRadar({ onSelect });

    const nodeEl = await screen.findByTestId("radar-node");
    fireEvent.click(nodeEl);
    expect(onSelect).toHaveBeenCalledTimes(1);
    expect(onSelect).toHaveBeenCalledWith("one.py");

    fireEvent.keyDown(nodeEl, { key: "Enter" });
    expect(onSelect).toHaveBeenCalledTimes(2);
    expect(onSelect).toHaveBeenLastCalledWith("one.py");
  });

  it("moves focus with the arrow keys between nodes of the same ring", async () => {
    stubMapFetch(
      mapPayload([rawNode({ id: "a.py", ring: 2 }), rawNode({ id: "b.py", ring: 2 })]),
    );
    renderRadar();

    const nodes = await screen.findAllByTestId("radar-node");
    const first = nodes.find((element) => element.getAttribute("data-node-id") === "a.py");
    const second = nodes.find((element) => element.getAttribute("data-node-id") === "b.py");
    if (first === undefined || second === undefined) {
      throw new Error("expected both ring 2 nodes to render");
    }
    fireEvent.keyDown(first, { key: "ArrowRight" });
    expect(document.activeElement).toBe(second);

    fireEvent.keyDown(second, { key: "ArrowLeft" });
    expect(document.activeElement).toBe(first);
  });

  it("renders the sweep while reduced motion is not preferred", async () => {
    stubMapFetch(mapPayload([rawNode({ id: "one.py", ring: 1 })]));
    renderRadar();

    expect(await screen.findByTestId("radar-node")).not.toBeNull();
    expect(screen.getByTestId("radar-sweep")).not.toBeNull();
  });

  it("renders no sweep when prefers-reduced-motion is reduce", async () => {
    vi.stubGlobal("matchMedia", () => ({ matches: true }));
    stubMapFetch(mapPayload([rawNode({ id: "one.py", ring: 1 })]));
    renderRadar();

    await screen.findByTestId("radar-node");
    expect(screen.queryByTestId("radar-sweep")).toBeNull();
  });

  it("renders the rings and the empty message for a repository with no nodes", async () => {
    stubMapFetch(mapPayload([]));
    renderRadar();

    expect(await screen.findByTestId("radar-empty")).not.toBeNull();
    for (const ring of [1, 2, 3, 4]) {
      expect(screen.getByTestId(`radar-ring-${String(ring)}`)).not.toBeNull();
    }
  });

  it("renders an error message when the map request fails", async () => {
    vi.stubGlobal("fetch", vi.fn(() => ({
      ok: false,
      status: 500,
      statusText: "Internal Server Error",
    })));
    renderRadar();

    expect(await screen.findByTestId("radar-error")).not.toBeNull();
  });
});
