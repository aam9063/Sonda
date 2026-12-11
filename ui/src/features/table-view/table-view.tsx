import { useRef } from "react";
import type { JSX, KeyboardEvent as ReactKeyboardEvent } from "react";

import { translate } from "../../i18n";
import type { Locale, TranslationKey } from "../../i18n";

export type ViewName = "radar" | "table";

export type TableViewRing = 1 | 2 | 3 | 4;

/**
 * One row of the accessible table: structurally the same payload as the
 * radar's map node, so the shell can feed both views from one request.
 */
export interface TableViewNode {
  readonly id: string;
  readonly path: string;
  readonly lang: string;
  readonly ring: TableViewRing;
  readonly churn90d: number;
  readonly owners: readonly string[];
  readonly riskScore: number;
}

const RISK_HIGH_THRESHOLD = 0.7;

/** The columns, in order, with the width percent that keeps the table inside its card. */
const COLUMNS: readonly { key: TranslationKey; width: string }[] = [
  { key: "table.column.path", width: "36%" },
  { key: "table.column.ring", width: "8%" },
  { key: "table.column.language", width: "14%" },
  { key: "table.column.churn", width: "12%" },
  { key: "table.column.owners", width: "12%" },
  { key: "table.column.risk", width: "8%" },
  { key: "table.column.stale", width: "10%" },
];

const CELL_CLASSES = "truncate whitespace-nowrap px-1.5 py-1.5 align-middle";
const HEADER_CLASSES =
  "truncate whitespace-nowrap border-b border-slate-300 px-1.5 py-1.5 text-left align-bottom font-mono text-[11px] font-normal text-slate-500 dark:border-sonda-line dark:text-sonda-muted";

const RING_KEYS: Record<TableViewRing, TranslationKey> = {
  1: "radar.ring.1",
  2: "radar.ring.2",
  3: "radar.ring.3",
  4: "radar.ring.4",
};

/** Anything that can take keyboard focus, satisfied by table row elements. */
interface Focusable {
  focus(options?: FocusOptions): void;
}

export interface ViewToggleProps {
  locale: Locale;
  value: ViewName;
  onChange: (view: ViewName) => void;
}

export function ViewToggle({ locale, value, onChange }: ViewToggleProps): JSX.Element {
  const labels: Record<ViewName, TranslationKey> = {
    radar: "view.radar",
    table: "view.table",
  };
  return (
    <div
      aria-label={translate(locale, "view.label")}
      className="flex gap-2"
      data-testid="table-view-toggle"
      role="group"
    >
      {(["radar", "table"] as const).map((name) => (
        <button
          key={name}
          aria-pressed={value === name}
          className="rounded-full border border-slate-300 px-3 py-1.5 text-sm text-slate-700 transition-colors hover:border-sonda-accent hover:text-sonda-green-700 aria-pressed:border-sonda-accent aria-pressed:text-sonda-green-700 dark:border-sonda-line dark:text-slate-100 dark:hover:text-sonda-green-300 dark:aria-pressed:text-sonda-green-300"
          data-testid={`view-${name}`}
          onClick={() => {
            onChange(name);
          }}
          type="button"
        >
          {translate(locale, labels[name])}
        </button>
      ))}
    </div>
  );
}

export interface TableViewProps {
  locale: Locale;
  nodes: readonly TableViewNode[];
  /** Node ids whose claims are currently stale. */
  staleNodeIds?: ReadonlySet<string>;
  selectedNodeId?: string | null;
  /** Same selection contract as the radar: the node id of the activated row. */
  onSelect?: (nodeId: string) => void;
}

export function TableView({
  locale,
  nodes,
  staleNodeIds,
  selectedNodeId,
  onSelect,
}: TableViewProps): JSX.Element {
  const focusables = useRef(new Map<string, Focusable>());

  function handleKeyDown(event: ReactKeyboardEvent, nodeId: string, index: number): void {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      onSelect?.(nodeId);
      return;
    }
    const delta =
      event.key === "ArrowDown" ? 1 : event.key === "ArrowUp" ? -1 : 0;
    if (delta === 0) {
      return;
    }
    event.preventDefault();
    const next = nodes[index + delta];
    if (next !== undefined) {
      focusables.current.get(next.id)?.focus();
    }
  }

  if (nodes.length === 0) {
    return (
      <section aria-label={translate(locale, "table.title")} data-testid="table-view">
        <p className="text-sm text-slate-600 dark:text-slate-100" data-testid="table-empty">
          {translate(locale, "table.empty")}
        </p>
      </section>
    );
  }

  return (
    <section aria-label={translate(locale, "table.title")} className="w-full" data-testid="table-view">
      <table className="w-full table-fixed border-collapse text-sm">
        <caption className="sr-only">{translate(locale, "table.title")}</caption>
        <colgroup>
          {COLUMNS.map((column) => (
            <col key={column.key} style={{ width: column.width }} />
          ))}
        </colgroup>
        <thead>
          <tr>
            {COLUMNS.map((column) => (
              <th
                className={HEADER_CLASSES}
                key={column.key}
                scope="col"
                title={translate(locale, column.key)}
              >
                {translate(locale, column.key)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {nodes.map((node, index) => {
            const stale = staleNodeIds?.has(node.id) ?? false;
            const highRisk = node.riskScore >= RISK_HIGH_THRESHOLD;
            const selected = selectedNodeId === node.id;
            const ring = translate(locale, RING_KEYS[node.ring]);
            return (
              <tr
                className={
                  selected
                    ? "cursor-pointer bg-sonda-green-50 outline-none focus-visible:bg-sonda-green-100 dark:bg-sonda-green-950/40 dark:focus-visible:bg-sonda-green-900/40"
                    : "cursor-pointer outline-none focus-visible:bg-slate-100 dark:focus-visible:bg-sonda-surface"
                }
                data-node-id={node.id}
                data-selected={selected ? "true" : "false"}
                data-testid="table-row"
                key={node.id}
                onKeyDown={(event) => {
                  handleKeyDown(event, node.id, index);
                }}
                ref={(element) => {
                  if (element === null) {
                    focusables.current.delete(node.id);
                    return;
                  }
                  focusables.current.set(node.id, element);
                }}
                tabIndex={0}
              >
                <td className={`${CELL_CLASSES} font-mono text-xs`} title={node.path}>
                  {node.path}
                </td>
                <td className={CELL_CLASSES} title={ring}>
                  <span className="sr-only">{ring}</span>
                  <span
                    aria-hidden="true"
                    className="inline-flex h-5 w-5 items-center justify-center rounded-md border border-slate-200 font-mono text-xs text-slate-600 dark:border-sonda-line dark:text-slate-100"
                  >
                    {node.ring}
                  </span>
                </td>
                <td className={`${CELL_CLASSES} font-mono`} title={node.lang}>
                  {node.lang}
                </td>
                <td className={`${CELL_CLASSES} text-right font-mono`}>{String(node.churn90d)}</td>
                <td className={CELL_CLASSES} title={node.owners.join(", ")}>
                  {node.owners.join(", ")}
                </td>
                <td className={`${CELL_CLASSES} text-right font-mono`}>
                  {node.riskScore.toFixed(2)}
                  {highRisk ? (
                    <span className="ml-1 text-amber-700 dark:text-amber-300">
                      <span aria-hidden="true">△</span>
                      <span className="sr-only">{translate(locale, "radar.node.risk-high")}</span>
                    </span>
                  ) : null}
                </td>
                <td className={CELL_CLASSES}>
                  {stale ? (
                    <span className="text-amber-700 dark:text-amber-300">
                      <span aria-hidden="true">△</span> {translate(locale, "table.stale.yes")}
                    </span>
                  ) : (
                    <span className="text-slate-500 dark:text-slate-100">
                      <span aria-hidden="true">●</span> {translate(locale, "table.stale.no")}
                    </span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}
