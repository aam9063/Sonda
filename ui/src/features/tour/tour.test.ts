// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createElement } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Tour } from "./tour";

const fetchTour = vi.fn();

vi.mock("../../api/tour", () => ({
  fetchTour: () => fetchTour() as unknown,
}));

const CLAIM = {
  id: "app/main.py:13-15",
  kind: "entry_point",
  statement: "/health is served by app.main.app",
  tag: "confirmed",
  basis: "rule:fastapi",
  anchors: [{ path: "app/main.py", startLine: 13, endLine: 15 }],
  freshness: "fresh",
};

const STOPS = [
  {
    id: "entry-points",
    title: "Entry points",
    text: "Where requests enter.",
    nodeId: "",
    claims: [CLAIM],
  },
  { id: "state", title: "Where state lives", text: "How persistence is reached.", nodeId: "", claims: [] },
  { id: "tests", title: "How tests run", text: "Where the suite lives.", nodeId: "", claims: [] },
  { id: "maintainer", title: "Who maintains it", text: "The owners of the zones.", nodeId: "", claims: [] },
  { id: "hottest", title: "The hottest zone", text: "It changed a lot.", nodeId: "app/main.py", claims: [] },
];

function renderTour(): void {
  render(createElement(Tour, { locale: "es", onClose: () => undefined }));
}

describe("Tour", () => {
  afterEach(() => {
    cleanup();
  });

  beforeEach(() => {
    fetchTour.mockReset();
    fetchTour.mockResolvedValue(STOPS);
  });

  it("opens on the first stop with its confirmed evidence", async () => {
    renderTour();

    await waitFor(() => {
      expect(screen.getByTestId("tour-stop-entry-points")).toBeDefined();
    });
    expect(screen.getByTestId("tour")).toBeDefined();
    expect(screen.getByText("Entry points")).toBeDefined();
    expect(screen.getByText("/health is served by app.main.app")).toBeDefined();
    expect(screen.getByText("Confirmada")).toBeDefined();
    expect(screen.getByText("Fresca")).toBeDefined();
  });

  it("walks the five stops with next and returns with previous", async () => {
    renderTour();

    await waitFor(() => {
      expect(screen.getByTestId("tour-stop-entry-points")).toBeDefined();
    });
    for (const id of ["state", "tests", "maintainer", "hottest"]) {
      fireEvent.click(screen.getByTestId("tour-next"));
      expect(screen.getByTestId(`tour-stop-${id}`)).toBeDefined();
    }
    expect(screen.getByTestId("tour-prev")).toBeDefined();
    fireEvent.click(screen.getByTestId("tour-prev"));
    expect(screen.getByTestId("tour-stop-maintainer")).toBeDefined();
  });

  it("closes through the close control", async () => {
    let closed = false;
    render(createElement(Tour, { locale: "es", onClose: () => { closed = true; } }));

    await waitFor(() => {
      expect(screen.getByTestId("tour")).toBeDefined();
    });
    fireEvent.click(screen.getByTestId("tour-close"));
    expect(closed).toBe(true);
  });

  it("closes on Escape", async () => {
    let closed = false;
    render(createElement(Tour, { locale: "es", onClose: () => { closed = true; } }));

    await waitFor(() => {
      expect(screen.getByTestId("tour")).toBeDefined();
    });
    fireEvent.keyDown(screen.getByTestId("tour"), { key: "Escape" });
    expect(closed).toBe(true);
  });

  it("shows an error state when the tour payload fails", async () => {
    fetchTour.mockRejectedValue(new Error("bad payload"));
    renderTour();

    await waitFor(() => {
      expect(screen.getByTestId("tour-error")).toBeDefined();
    });
  });
});
