// @vitest-environment jsdom
// Component tests use createElement instead of JSX so the file matches the
// existing "src/**/*.test.ts" include while running under jsdom.
import { createElement } from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { App } from "./App";

type RouteTest = (url: URL, method: string) => boolean;
interface Route {
  test: RouteTest;
  respond: () => unknown;
}

function toUrlString(input: RequestInfo | URL): string {
  if (typeof input === "string") {
    return input;
  }
  return input instanceof URL ? input.href : input.url;
}

function stubFetch(routes: Route[]): ReturnType<typeof vi.fn> {
  const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(toUrlString(input), "http://127.0.0.1");
    const method = (init?.method ?? "GET").toUpperCase();
    const route = routes.find((candidate) => candidate.test(url, method));
    if (route === undefined) {
      throw new Error(`unexpected request: ${method} ${toUrlString(input)}`);
    }
    return Promise.resolve({
      ok: true,
      status: 200,
      statusText: "OK",
      json: () => Promise.resolve(route.respond()),
    } as unknown as Response);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function mapNode(id: string, ring: number): Record<string, unknown> {
  return {
    id,
    path: id,
    lang: "python",
    ring,
    ring_claim_id: "",
    churn_90d: 0,
    owners: [],
    risk_score: 0,
  };
}

const mapPayload: unknown = {
  root: "repo",
  head_commit: "abc",
  nodes: [mapNode("a.py", 1), mapNode("b.py", 3)],
  edges: [],
};

function claimPayload(id: string, path: string, freshness: string): Record<string, unknown> {
  return {
    id,
    kind: "entry_point",
    statement: `${path} is an entry point`,
    tag: "confirmed",
    basis: "rule:cli-typer",
    anchors: [{ path, start_line: 1, end_line: 9, content_sha256: "x", commit: "abc" }],
    run_ids: [],
    freshness,
    created_at: "2026-02-01T00:00:00Z",
    verified_at: null,
  };
}

const mapRoute: Route = {
  test: (url) => url.pathname === "/api/map",
  respond: () => mapPayload,
};

const allClaimsRoute: Route = {
  test: (url) => url.pathname === "/api/claims" && url.search === "",
  respond: () => [claimPayload("c1", "a.py", "stale"), claimPayload("c2", "b.py", "fresh")],
};

const nodeClaimsRoute: Route = {
  test: (url) => url.pathname === "/api/claims" && url.search !== "",
  respond: () => [claimPayload("c1", "a.py", "stale")],
};

function renderApp(): void {
  render(createElement(App));
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("App wiring", () => {
  it("feeds the radar the stale node ids derived from claim freshness", async () => {
    stubFetch([mapRoute, allClaimsRoute]);

    renderApp();

    await screen.findAllByTestId("radar-node");
    await waitFor(() => {
      const halos = screen.getAllByTestId("radar-node-halo");
      expect(halos).toHaveLength(1);
      expect(halos[0]?.getAttribute("data-node-id")).toBe("a.py");
    });
  });

  it("loads the claims of the selected node into the evidence panel", async () => {
    stubFetch([mapRoute, allClaimsRoute, nodeClaimsRoute]);

    renderApp();
    const nodes = await screen.findAllByTestId("radar-node");
    fireEvent.click(nodes[0] ?? document.body);

    const claim = await screen.findByTestId("evidence-claim");
    expect(claim.textContent).toContain("a.py is an entry point");
    expect(screen.getByTestId("evidence-claim-tag").textContent).toContain("Confirmada");
  });

  it("switches between the radar and the table with the visible toggle", async () => {
    stubFetch([mapRoute, allClaimsRoute]);

    renderApp();
    await screen.findAllByTestId("radar-node");
    expect(screen.queryByTestId("table-view")).toBeNull();

    fireEvent.click(screen.getByTestId("view-table"));
    expect(screen.getByTestId("table-view")).not.toBeNull();
    expect(screen.queryByTestId("radar")).toBeNull();

    fireEvent.click(screen.getByTestId("view-radar"));
    expect(screen.getByTestId("radar")).not.toBeNull();
    expect(screen.queryByTestId("table-view")).toBeNull();
  });

  it("selects a node from the table and reflects it in the evidence panel", async () => {
    stubFetch([mapRoute, allClaimsRoute, nodeClaimsRoute]);

    renderApp();
    await screen.findAllByTestId("radar-node");

    fireEvent.click(screen.getByTestId("view-table"));
    const row = screen.getAllByTestId("table-row")[0];
    fireEvent.keyDown(row ?? document.body, { key: "Enter" });

    const claim = await screen.findByTestId("evidence-claim");
    expect(claim.textContent).toContain("a.py is an entry point");
  });

  it("renders the table empty message for a repository with no nodes", async () => {
    stubFetch([
      {
        ...mapRoute,
        respond: () => ({ root: "repo", head_commit: "abc", nodes: [], edges: [] }),
      },
      allClaimsRoute,
    ]);

    renderApp();
    fireEvent.click(screen.getByTestId("view-table"));

    expect(await screen.findByTestId("table-empty")).not.toBeNull();
  });
});

describe("App theme", () => {
  it("defaults to dark mode, applies the class and persists it", () => {
    stubFetch([mapRoute, allClaimsRoute]);
    localStorage.clear();

    renderApp();

    expect(document.documentElement.classList.contains("dark")).toBe(true);
    expect(screen.getByTestId("theme-toggle").getAttribute("aria-pressed")).toBe("true");
    expect(localStorage.getItem("sonda-theme")).toBe("dark");
  });

  it("switches to light mode on the toggle and keeps the choice", () => {
    stubFetch([mapRoute, allClaimsRoute]);

    renderApp();
    fireEvent.click(screen.getByTestId("theme-toggle"));

    expect(document.documentElement.classList.contains("dark")).toBe(false);
    expect(screen.getByTestId("theme-toggle").getAttribute("aria-pressed")).toBe("false");
    expect(localStorage.getItem("sonda-theme")).toBe("light");

    fireEvent.click(screen.getByTestId("theme-toggle"));
    expect(document.documentElement.classList.contains("dark")).toBe(true);
    expect(localStorage.getItem("sonda-theme")).toBe("dark");
  });

  it("starts in the theme stored from a previous visit", () => {
    stubFetch([mapRoute, allClaimsRoute]);
    localStorage.setItem("sonda-theme", "light");

    renderApp();

    expect(document.documentElement.classList.contains("dark")).toBe(false);
  });
});
