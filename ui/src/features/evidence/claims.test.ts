import { describe, expect, it } from "vitest";

import { ClaimPayloadError, parseClaims, parseVerifySummary } from "../../api/claims";
import { collectStaleNodeIds } from "./stale";

function claimPayload(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    id: "c1",
    kind: "entry_point",
    statement: "src/cli.py defines the sonda CLI",
    tag: "confirmed",
    basis: "rule:cli-typer",
    anchors: [
      { path: "src/cli.py", start_line: 12, end_line: 40, content_sha256: "x", commit: "abc" },
    ],
    run_ids: [],
    freshness: "fresh",
    created_at: "2026-02-01T00:00:00Z",
    verified_at: null,
    ...overrides,
  };
}

describe("parseClaims", () => {
  it("maps the snake_case /api/claims payload to camelCase fields", () => {
    const claims = parseClaims([claimPayload()]);

    expect(claims).toHaveLength(1);
    const first = claims[0];
    expect(first?.id).toBe("c1");
    expect(first?.statement).toBe("src/cli.py defines the sonda CLI");
    expect(first?.tag).toBe("confirmed");
    expect(first?.basis).toBe("rule:cli-typer");
    expect(first?.freshness).toBe("fresh");
    expect(first?.anchors[0]?.path).toBe("src/cli.py");
    expect(first?.anchors[0]?.startLine).toBe(12);
    expect(first?.anchors[0]?.endLine).toBe(40);
  });

  it("accepts claims without anchors", () => {
    const claims = parseClaims([claimPayload({ anchors: [] })]);
    expect(claims[0]?.anchors).toEqual([]);
  });

  it.each([
    ["a non-list payload", "nope"],
    ["a non-object claim", [42]],
    ["a claim without a statement", [claimPayload({ statement: undefined })]],
    ["an unknown tag", [claimPayload({ tag: "guessed" })]],
    ["an unknown freshness", [claimPayload({ freshness: "ancient" })]],
    ["an anchor without a path", [claimPayload({ anchors: [{ start_line: 1, end_line: 2 }] })]],
    ["a non-numeric anchor line", [claimPayload({ anchors: [{ path: "a", start_line: "x", end_line: 2 }] })]],
  ])("rejects %s with ClaimPayloadError", (_name, payload) => {
    expect(() => parseClaims(payload)).toThrow(ClaimPayloadError);
  });
});

describe("parseVerifySummary", () => {
  it("reads the freshness counts from the POST /api/verify response", () => {
    const summary = parseVerifySummary({
      report: { claims: [] },
      freshness_counts: { fresh: 3, stale: 2, missing: 1 },
    });
    expect(summary.freshnessCounts).toEqual({ fresh: 3, stale: 2, missing: 1 });
  });

  it.each([
    ["a non-object payload", "nope"],
    ["a non-numeric count", { freshness_counts: { fresh: "3", stale: 0, missing: 0 } }],
    ["a missing count", { freshness_counts: { fresh: 1, stale: 1 } }],
  ])("rejects %s with ClaimPayloadError", (_name, payload) => {
    expect(() => parseVerifySummary(payload)).toThrow(ClaimPayloadError);
  });
});

describe("collectStaleNodeIds", () => {
  it("collects the paths of nodes carrying at least one stale claim", () => {
    const claims = parseClaims([
      claimPayload({ id: "c1", freshness: "stale" }),
      claimPayload({
        id: "c2",
        freshness: "fresh",
        anchors: [{ path: "b.py", start_line: 1, end_line: 2, content_sha256: "", commit: "" }],
      }),
      claimPayload({
        id: "c3",
        freshness: "stale",
        anchors: [{ path: "c.py", start_line: 1, end_line: 2, content_sha256: "", commit: "" }],
      }),
    ]);
    const staleIds = collectStaleNodeIds(claims);

    expect([...staleIds].sort()).toEqual(["c.py", "src/cli.py"]);
  });

  it("returns an empty set when no claim is stale", () => {
    const staleIds = collectStaleNodeIds(parseClaims([claimPayload({ freshness: "missing" })]));
    expect(staleIds.size).toBe(0);
  });
});
