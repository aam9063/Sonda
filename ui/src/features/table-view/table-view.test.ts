// @vitest-environment jsdom
// Component tests use createElement instead of JSX so the file matches the
// existing "src/**/*.test.ts" include while running under jsdom.
import { createElement } from "react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { TableView, ViewToggle } from "./table-view";
import type { TableViewNode, ViewName } from "./table-view";

function node(overrides: Partial<TableViewNode> & Pick<TableViewNode, "id">): TableViewNode {
  return {
    path: overrides.id,
    lang: "python",
    ring: 2,
    churn90d: 0,
    owners: [],
    riskScore: 0,
    ...overrides,
  };
}

function renderTable(
  props: Partial<{
    nodes: TableViewNode[];
    staleNodeIds: ReadonlySet<string>;
    selectedNodeId: string | null;
    onSelect: (nodeId: string) => void;
  }> = {},
): void {
  render(
    createElement(TableView, {
      locale: "es",
      nodes: props.nodes ?? [
        node({ id: "src/cli.py", ring: 1, churn90d: 4, owners: ["aam9063"], riskScore: 0.9 }),
        node({ id: "src/sonda/graph.py", ring: 3 }),
      ],
      staleNodeIds: props.staleNodeIds ?? new Set<string>(),
      selectedNodeId: props.selectedNodeId ?? null,
      onSelect: props.onSelect,
    }),
  );
}

afterEach(() => {
  cleanup();
});

describe("TableView", () => {
  it("renders one row per node with path, ring, language, churn, owners and risk", () => {
    renderTable();

    const rows = screen.getAllByTestId("table-row");
    expect(rows).toHaveLength(2);
    expect(rows[0]?.textContent).toContain("src/cli.py");
    expect(rows[0]?.textContent).toContain("Puertas");
    expect(rows[0]?.textContent).toContain("python");
    expect(rows[0]?.textContent).toContain("4");
    expect(rows[0]?.textContent).toContain("aam9063");
    expect(rows[1]?.textContent).toContain("src/sonda/graph.py");
    expect(rows[1]?.textContent).toContain("Dominio");
    expect(screen.getByTestId("table-view")).not.toBeNull();
  });

  it("names high risk with icon and text, never colour alone", () => {
    renderTable();

    const highRiskRow = screen.getAllByTestId("table-row")[0];
    expect(highRiskRow?.textContent).toContain("riesgo alto");
    expect(highRiskRow?.textContent).toContain("△");
  });

  it("shows the stale flag of every node with icon and text", () => {
    renderTable({ staleNodeIds: new Set(["src/cli.py"]) });

    const rows = screen.getAllByTestId("table-row");
    expect(rows[0]?.textContent).toContain("Caducada");
    expect(rows[1]?.textContent).toContain("Al día");
  });

  it("selects a node with Enter and with Space on a focused row", () => {
    const onSelect = vi.fn();
    renderTable({ onSelect });

    const row = screen.getAllByTestId("table-row")[0];
    fireEvent.keyDown(row ?? document.body, { key: "Enter" });
    expect(onSelect).toHaveBeenCalledWith("src/cli.py");
    fireEvent.keyDown(screen.getAllByTestId("table-row")[0] ?? document.body, { key: " " });
    expect(onSelect).toHaveBeenCalledTimes(2);
  });

  it("moves focus between rows with the arrow keys", () => {
    renderTable();

    const rows = screen.getAllByTestId("table-row");
    const first = rows[0];
    const second = rows[1];
    if (first === undefined || second === undefined) {
      throw new Error("expected two rows");
    }
    first.focus();
    fireEvent.keyDown(first, { key: "ArrowDown" });
    expect(document.activeElement).toBe(second);

    fireEvent.keyDown(second, { key: "ArrowUp" });
    expect(document.activeElement).toBe(first);
  });

  it("marks the selected row", () => {
    renderTable({ selectedNodeId: "src/cli.py" });

    const rows = screen.getAllByTestId("table-row");
    expect(rows[0]?.getAttribute("data-selected")).toBe("true");
    expect(rows[1]?.getAttribute("data-selected")).toBe("false");
  });

  it("renders an empty message instead of a table when the map has no nodes", () => {
    renderTable({ nodes: [] });

    expect(screen.getByTestId("table-empty")).not.toBeNull();
    expect(screen.queryByTestId("table-row")).toBeNull();
  });
});

describe("ViewToggle", () => {
  it("renders the radar and table choices with the pressed state", () => {
    render(
      createElement(ViewToggle, { locale: "es", value: "radar", onChange: () => undefined }),
    );
    expect(screen.getByTestId("table-view-toggle")).not.toBeNull();
    expect(screen.getByTestId("view-radar").getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByTestId("view-table").getAttribute("aria-pressed")).toBe("false");
  });

  it("switches views on click", () => {
    const onChange = vi.fn();
    render(createElement(ViewToggle, { locale: "es", value: "radar", onChange }));

    fireEvent.click(screen.getByTestId("view-table"));
    expect(onChange).toHaveBeenCalledWith("table" satisfies ViewName);
  });
});
