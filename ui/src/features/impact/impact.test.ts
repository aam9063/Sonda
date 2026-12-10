// @vitest-environment jsdom
import { createElement } from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ImpactPanel } from "./impact";

const fetchImpact = vi.fn();

vi.mock("../../api/impact", () => ({
  fetchImpact: (target: string) => fetchImpact(target) as unknown,
}));

const REPORT = {
  target: "app/repositories/user_repository.py",
  direct: [
    { id: "app/services/user_service.py", ring: 2, distance: 1, coveringTests: [] },
  ],
  indirect: [{ id: "app/api/users.py", ring: 1, distance: 2, coveringTests: ["tests/test_users.py"] }],
  cochange: [{ id: "app/services/user_service.py", count: 3 }],
  ringCounts: { direct: 1, indirect: 1, cochange: 1 },
  reason: "",
};

describe("ImpactPanel", () => {
  beforeEach(() => {
    fetchImpact.mockReset();
  });

  it("asks for nothing until a node is selected", () => {
    render(createElement(ImpactPanel, { locale: "es", target: null }));

    expect(screen.getByTestId("impact-empty")).toBeDefined();
    expect(fetchImpact).not.toHaveBeenCalled();
  });

  it("lists dependents and marks the node without a covering test", async () => {
    fetchImpact.mockResolvedValue(REPORT);

    render(
      createElement(ImpactPanel, {
        locale: "es",
        target: "app/repositories/user_repository.py",
      }),
    );

    await waitFor(() => {
      expect(screen.getByTestId("impact-counts").textContent).toContain(
        "1 dependientes directos",
      );
    });
    const rows = screen.getAllByTestId("impact-row");
    expect(rows).toHaveLength(2);
    expect(rows[0]?.textContent ?? "").toContain("sin test que lo cubra");
    expect(rows[1]?.textContent ?? "").toContain("tests/test_users.py");
  });

  it("reports an unknown node with its reason", async () => {
    fetchImpact.mockResolvedValue({ ...REPORT, direct: [], indirect: [], ringCounts: {}, reason: "unknown node: x" });

    render(createElement(ImpactPanel, { locale: "es", target: "x" }));

    await waitFor(() => {
      expect(screen.getByText("unknown node: x")).toBeDefined();
    });
  });
});
