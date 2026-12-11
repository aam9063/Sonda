// @vitest-environment jsdom
import { createElement } from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { FlightTrace } from "./trace";

const fetchTrace = vi.fn();

vi.mock("../../api/trace", () => ({
  fetchTrace: (entry: string) => fetchTrace(entry) as unknown,
}));

const PATH = {
  entry: "GET /users/",
  hops: [
    { node: "app/api/users.py", edgeKind: "start", confidence: "confirmed", reason: "entry point" },
    {
      node: "app/services/user_service.py",
      edgeKind: "import",
      confidence: "inferred",
      reason: "reached through dependency injection: Depends(get_user_service)",
    },
    { node: "app/repositories/user_repository.py", edgeKind: "import", confidence: "confirmed", reason: "" },
  ],
  reachesPersistence: true,
  reason: "",
};

describe("FlightTrace", () => {
  beforeEach(() => {
    fetchTrace.mockReset();
  });

  it("does not fetch without an entry", () => {
    render(createElement(FlightTrace, { entry: null, locale: "es" }));

    expect(screen.getByTestId("trace-empty")).toBeDefined();
    expect(fetchTrace).not.toHaveBeenCalled();
  });

  it("draws inferred hops separately and says it reaches persistence", async () => {
    fetchTrace.mockResolvedValue(PATH);

    render(createElement(FlightTrace, { entry: "GET /users/", locale: "es" }));

    await waitFor(() => {
      expect(screen.getByTestId("trace-reaches")).toBeDefined();
    });
    const inferred = screen.getAllByTestId("trace-hop-inferred");
    expect(inferred).toHaveLength(1);
    expect(inferred[0]?.getAttribute("data-confidence")).toBe("inferred");
    expect(inferred[0]?.textContent ?? "").toContain("salto inferido");
    expect(screen.getAllByTestId("trace-hop")).toHaveLength(2);
  });

  it("shows the reason when the path dead-ends", async () => {
    fetchTrace.mockResolvedValue({ ...PATH, hops: [], reachesPersistence: false, reason: "no path to persistence from this entry" });

    render(createElement(FlightTrace, { entry: "GET /nope", locale: "es" }));

    await waitFor(() => {
      expect(screen.getByText("no path to persistence from this entry")).toBeDefined();
    });
  });
});
