// @vitest-environment jsdom
// Component tests use createElement instead of JSX so the file matches the
// existing "src/**/*.test.ts" include while running under jsdom.
import { createElement } from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { EvidencePanel } from "./evidence";
import type { EvidencePanelProps } from "./evidence";

type RouteTest = (url: URL, method: string) => boolean;
interface Route {
  test: RouteTest;
  respond: () => unknown;
}

interface Deferred {
  promise: Promise<unknown>;
  resolve: (payload: unknown) => void;
  reject: (error: unknown) => void;
}

function deferred(): Deferred {
  let resolve!: (payload: unknown) => void;
  let reject!: (error: unknown) => void;
  const promise = new Promise<unknown>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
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

function anchorPayload(path: string, start = 1, end = 9): Record<string, unknown> {
  return { path, start_line: start, end_line: end, content_sha256: "x", commit: "abc" };
}

function claimPayload(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    id: "c1",
    kind: "entry_point",
    statement: "src/cli.py defines the sonda CLI",
    tag: "confirmed",
    basis: "rule:cli-typer",
    anchors: [anchorPayload("src/cli.py", 12, 40)],
    run_ids: [],
    freshness: "fresh",
    created_at: "2026-02-01T00:00:00Z",
    verified_at: null,
    ...overrides,
  };
}

const claimsRoute: Route = {
  test: (url, method) => method === "GET" && url.pathname === "/api/claims" && url.search === "",
  respond: () => [claimPayload()],
};

const nodeClaimsRoute = (respond: () => unknown): Route => ({
  test: (url, method) => method === "GET" && url.pathname === "/api/claims" && url.search !== "",
  respond,
});

const verifyRoute: Route = {
  test: (url, method) => method === "POST" && url.pathname === "/api/verify",
  respond: () => ({ report: { claims: [] }, freshness_counts: { fresh: 1, stale: 0, missing: 0 } }),
};

function renderPanel(props: Partial<EvidencePanelProps> = {}): void {
  render(createElement(EvidencePanel, { locale: "es", nodePath: "src/cli.py", ...props }));
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("EvidencePanel", () => {
  it("renders each claim with statement, tag as icon plus text, and anchor", async () => {
    stubFetch([nodeClaimsRoute(() => [claimPayload()])]);
    renderPanel();

    const rows = await screen.findAllByTestId("evidence-claim");
    expect(rows).toHaveLength(1);
    expect(rows[0]?.textContent).toContain("src/cli.py defines the sonda CLI");

    const tag = screen.getByTestId("evidence-claim-tag");
    expect(tag.textContent).toContain("Confirmada");
    expect(tag.textContent).toContain("✓");

    const anchor = screen.getByTestId("evidence-claim-anchor");
    expect(anchor.textContent).toBe("src/cli.py:12-40");
  });

  it("always shows the freshness of a claim with icon and text", async () => {
    stubFetch([
      nodeClaimsRoute(() => [claimPayload({ id: "c2", freshness: "stale", tag: "inferred" })]),
    ]);
    renderPanel();

    const freshness = await screen.findByTestId("evidence-claim-freshness");
    expect(freshness.textContent).toContain("Caducada");
    expect(freshness.textContent).toContain("△");
    expect(screen.getByTestId("evidence-claim-tag").textContent).toContain("Inferida");
  });

  it("shows a neutral empty message for a node without claims", async () => {
    stubFetch([nodeClaimsRoute(() => [])]);
    renderPanel();

    expect(await screen.findByTestId("evidence-empty")).not.toBeNull();
    expect(screen.queryByTestId("evidence-error")).toBeNull();
    expect(screen.queryByTestId("evidence-claim")).toBeNull();
  });

  it("asks for a node selection instead of looking like an error", () => {
    stubFetch([claimsRoute]);
    renderPanel({ nodePath: null });

    expect(screen.getByTestId("evidence-no-selection")).not.toBeNull();
    expect(screen.queryByTestId("evidence-reverify")).toBeNull();
  });

  it("shows an error message when the claims request fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.resolve({ ok: false, status: 500, statusText: "Internal Server Error" } as unknown as Response)),
    );
    renderPanel();

    expect(await screen.findByTestId("evidence-error")).not.toBeNull();
  });

  it("posts to /api/verify on Re-verificar and refreshes the claims", async () => {
    const fetchMock = stubFetch([
      verifyRoute,
      nodeClaimsRoute(
        (() => {
          let calls = 0;
          return () => {
            calls += 1;
            return calls === 1 ? [claimPayload({ freshness: "stale", tag: "inferred" })] : [claimPayload()];
          };
        })(),
      ),
    ]);
    const onVerified = vi.fn();
    renderPanel({ onVerified });

    await screen.findByTestId("evidence-claim");
    fireEvent.click(screen.getByTestId("evidence-reverify"));

    await waitFor(() => {
      expect(onVerified).toHaveBeenCalledTimes(1);
    });
    const verifyCall = fetchMock.mock.calls.find((call) => toUrlString(call[0] as RequestInfo | URL).endsWith("/api/verify"));
    expect(verifyCall).not.toBeNull();
    expect((verifyCall?.[1] as RequestInit | undefined)?.method).toBe("POST");
    expect(fetchMock.mock.calls.filter((call) => toUrlString(call[0] as RequestInfo | URL).includes("/api/claims"))).toHaveLength(2);
    expect(screen.getByTestId("evidence-outcome").textContent).toContain(
      "Sin afirmaciones caducadas en este nodo",
    );
  });

  it("reports how many claims ended stale after the re-verify", async () => {
    stubFetch([
      verifyRoute,
      nodeClaimsRoute(() => [
        claimPayload({ id: "c1", freshness: "stale", tag: "inferred" }),
        claimPayload({
          id: "c2",
          statement: "src/cli.py also serves the UI",
          tag: "inferred",
          basis: "rule:static",
          freshness: "stale",
          anchors: [anchorPayload("src/cli.py", 44, 60)],
        }),
      ]),
    ]);
    renderPanel();

    await screen.findAllByTestId("evidence-claim");
    fireEvent.click(screen.getByTestId("evidence-reverify"));

    await waitFor(() => {
      expect(screen.getByTestId("evidence-outcome").textContent).toContain(
        "2 afirmaciones caducadas en este nodo",
      );
    });
  });

  it("disables the button while the verification is in flight and says so", async () => {
    const gate = deferred();
    stubFetch([
      { ...verifyRoute, respond: () => gate.promise },
      nodeClaimsRoute(() => [claimPayload()]),
    ]);
    renderPanel();

    await screen.findByTestId("evidence-claim");
    fireEvent.click(screen.getByTestId("evidence-reverify"));

    const button = screen.getByTestId("evidence-reverify");
    expect(button).toHaveProperty("disabled", true);
    expect(button.textContent).toContain("Verificando");

    gate.resolve({ report: { claims: [] }, freshness_counts: { fresh: 1, stale: 0, missing: 0 } });
    await waitFor(() => {
      expect(screen.getByTestId("evidence-reverify")).toHaveProperty("disabled", false);
    });
    expect(screen.getByTestId("evidence-reverify").textContent).toContain("Re-verificar");
  });

  it("reports a failure without refreshing the list when verify fails", async () => {
    const fetchMock = stubFetch([
      {
        test: verifyRoute.test,
        respond: () => {
          throw new Error("no ledger");
        },
      },
      nodeClaimsRoute(() => [claimPayload()]),
    ]);
    renderPanel();

    await screen.findByTestId("evidence-claim");
    fireEvent.click(screen.getByTestId("evidence-reverify"));

    await waitFor(() => {
      expect(screen.getByTestId("evidence-outcome").textContent).toContain(
        "No se pudo verificar",
      );
    });
    expect(fetchMock.mock.calls.filter((call) => toUrlString(call[0] as RequestInfo | URL).includes("/api/claims"))).toHaveLength(1);
    expect(screen.queryByTestId("evidence-claim")).not.toBeNull();
  });
});
