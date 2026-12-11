import { useEffect, useMemo, useRef, useState } from "react";
import type { JSX, KeyboardEvent as ReactKeyboardEvent } from "react";

import { request } from "../../api/client";
import { translate } from "../../i18n";
import type { Locale, TranslationKey } from "../../i18n";
import {
  CENTER,
  MIN_OPACITY,
  RING_RADII,
  VIEW_SIZE,
  buildLayout,
  ringRadius,
} from "./layout";
import type { PositionedNode } from "./layout";
import { parseRepositoryMap } from "./map";
import type { RadarMap, RadarMapNode, Ring } from "./map";
import { prefersReducedMotion } from "./motion";

export const RISK_HIGH_THRESHOLD = 0.7;

const RING_LABEL_KEYS: Record<Ring, TranslationKey> = {
  1: "radar.ring.1",
  2: "radar.ring.2",
  3: "radar.ring.3",
  4: "radar.ring.4",
};

/** Anything that can take keyboard focus, satisfied by SVG circle elements. */
interface Focusable {
  focus(options?: FocusOptions): void;
}

export interface RadarProps {
  locale: Locale;
  /**
   * Map supplied by the shell; when the prop is present (even null while the
   * shell loads) the radar never fetches and the shell owns the messaging.
   */
  map?: RadarMap | null;
  /** Called when a node is selected by click or by keyboard activation. */
  onSelect?: (nodeId: string) => void;
  /** Node ids whose claims are currently stale; they get the dashed halo. */
  staleNodeIds?: ReadonlySet<string>;
}

function isHighRisk(node: RadarMapNode): boolean {
  return node.riskScore >= RISK_HIGH_THRESHOLD;
}

function churnText(locale: Locale, churn90d: number): string {
  return translate(locale, "radar.node.churn").replace("{count}", String(churn90d));
}

function accessibleName(locale: Locale, node: RadarMapNode, stale: boolean): string {
  const parts: string[] = [node.path, translate(locale, RING_LABEL_KEYS[node.ring])];
  if (node.churn90d > 0) {
    parts.push(churnText(locale, node.churn90d));
  }
  if (isHighRisk(node)) {
    parts.push(translate(locale, "radar.node.risk-high"));
  }
  if (stale) {
    parts.push(translate(locale, "radar.node.stale"));
  }
  return parts.join(", ");
}

function nodeClassName(highRisk: boolean): string {
  const base =
    "cursor-pointer outline-none focus-visible:stroke-sonda-accent stroke-slate-700 dark:stroke-slate-100";
  return highRisk ? `${base} fill-sonda-warning` : `${base} fill-sonda-accent`;
}

export function Radar({ locale, map, onSelect, staleNodeIds }: RadarProps): JSX.Element {
  const [ownMap, setOwnMap] = useState<RadarMap | null>(null);
  const [failed, setFailed] = useState(false);
  const reducedMotion = useMemo(() => prefersReducedMotion(window), []);
  const focusables = useRef(new Map<string, Focusable>());

  useEffect(() => {
    if (map !== undefined) {
      return;
    }
    let active = true;
    void request("/map", parseRepositoryMap).then(
      (payload) => {
        if (active) {
          setOwnMap(payload);
        }
      },
      () => {
        if (active) {
          setFailed(true);
        }
      },
    );
    return () => {
      active = false;
    };
  }, [map]);

  const resolvedMap = map !== undefined ? map : ownMap;

  const layout = useMemo(
    () => (resolvedMap === null ? null : buildLayout(resolvedMap)),
    [resolvedMap],
  );

  const isStale = (nodeId: string): boolean => staleNodeIds?.has(nodeId) ?? false;

  function handleKeyDown(
    event: ReactKeyboardEvent,
    ringNodes: readonly PositionedNode[],
    order: number,
    nodeId: string,
  ): void {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      onSelect?.(nodeId);
      return;
    }
    const delta =
      event.key === "ArrowRight" || event.key === "ArrowDown"
        ? 1
        : event.key === "ArrowLeft" || event.key === "ArrowUp"
          ? -1
          : 0;
    if (delta === 0 || ringNodes.length === 0) {
      return;
    }
    event.preventDefault();
    const nextOrder = (order + delta + ringNodes.length) % ringNodes.length;
    const next = ringNodes[nextOrder];
    if (next !== undefined) {
      focusables.current.get(next.node.id)?.focus();
    }
  }

  return (
    <section
      aria-label={translate(locale, "radar.title")}
      className="flex w-full flex-col items-center gap-4"
      data-testid="radar"
    >
      <svg
        aria-label={translate(locale, "radar.title")}
        className="w-full max-w-2xl"
        role="img"
        viewBox={`0 0 ${String(VIEW_SIZE)} ${String(VIEW_SIZE)}`}
      >
        {reducedMotion ? null : (
          <g
            aria-label={translate(locale, "radar.scanning")}
            data-testid="radar-sweep"
            role="img"
            style={{
              animation: "radar-sweep 1.6s ease-out 1 both",
              transformBox: "view-box",
              transformOrigin: `${String(CENTER)}px ${String(CENTER)}px`,
            }}
          >
            <line
              className="stroke-sonda-accent"
              strokeLinecap="round"
              strokeWidth={2}
              x1={CENTER}
              x2={CENTER}
              y1={CENTER}
              y2={CENTER - RING_RADII[3]}
            />
          </g>
        )}
        {(layout?.links ?? []).map((link) => (
          <line
            className="stroke-slate-400 dark:stroke-slate-500"
            key={`${link.src}->${link.dst}`}
            opacity={0.25}
            strokeWidth={1}
            x1={link.x1}
            x2={link.x2}
            y1={link.y1}
            y2={link.y2}
          />
        ))}
        {([1, 2, 3, 4] as const).map((ring) => (
          <circle
            className="fill-none stroke-slate-300 dark:stroke-slate-700"
            cx={CENTER}
            cy={CENTER}
            data-testid={`radar-ring-${String(ring)}`}
            key={ring}
            r={ringRadius(ring)}
            strokeWidth={1}
          />
        ))}
        {([1, 2, 3, 4] as const).map((ring) => (
          <text
            className="pointer-events-none fill-slate-600 font-mono text-[12px] dark:fill-sonda-muted"
            key={ring}
            textAnchor="middle"
            x={CENTER}
            y={CENTER - ringRadius(ring) - 8}
          >
            {translate(locale, RING_LABEL_KEYS[ring])}
          </text>
        ))}
        {layout === null
          ? null
          : layout.rings.flatMap((ring) =>
              ring.nodes.map((entry) => (
                <g key={entry.node.id}>
                  {isStale(entry.node.id) ? (
                    <circle
                      className="fill-none stroke-sonda-warning"
                      cx={entry.x}
                      cy={entry.y}
                      data-node-id={entry.node.id}
                      data-testid="radar-node-halo"
                      r={entry.nodeRadius + 4}
                      strokeDasharray="4 3"
                      strokeWidth={1.5}
                    />
                  ) : null}
                  <circle
                    aria-label={accessibleName(locale, entry.node, isStale(entry.node.id))}
                    className={nodeClassName(isHighRisk(entry.node))}
                    cx={entry.x}
                    cy={entry.y}
                    data-node-id={entry.node.id}
                    data-testid="radar-node"
                    onClick={() => {
                      onSelect?.(entry.node.id);
                    }}
                    onKeyDown={(event) => {
                      handleKeyDown(event, ring.nodes, entry.order, entry.node.id);
                    }}
                    opacity={entry.opacity}
                    r={entry.nodeRadius}
                    ref={(element) => {
                      if (element === null) {
                        focusables.current.delete(entry.node.id);
                        return;
                      }
                      focusables.current.set(entry.node.id, element);
                    }}
                    role="button"
                    strokeWidth={1}
                    tabIndex={0}
                  />
                </g>
              )),
            )}
      </svg>
      {resolvedMap !== null && resolvedMap.nodes.length === 0 ? (
        <p className="text-sm text-slate-600 dark:text-slate-100" data-testid="radar-empty">
          {translate(locale, "radar.empty")}
        </p>
      ) : null}
      {failed ? (
        <p className="text-sm text-sonda-unrequested" data-testid="radar-error">
          {translate(locale, "radar.error")}
        </p>
      ) : null}
      <ul
        aria-label={translate(locale, "radar.title")}
        className="flex flex-wrap justify-center gap-x-6 gap-y-2 text-xs text-slate-700 dark:text-slate-100"
        data-testid="radar-legend"
      >
        <li className="flex items-center gap-1.5">
          <svg aria-hidden="true" className="h-4 w-4" viewBox="0 0 16 16">
            <circle cx={8} cy={8} className="fill-sonda-accent" r={5} />
            <circle cx={8} cy={8} className="fill-sonda-accent" r={2} />
          </svg>
          <span>{translate(locale, "radar.legend.size")}</span>
        </li>
        <li className="flex items-center gap-1.5">
          <svg aria-hidden="true" className="h-4 w-4" viewBox="0 0 16 16">
            <circle cx={8} cy={8} className="fill-sonda-accent" opacity={1} r={4} />
            <circle cx={8} cy={8} className="fill-sonda-accent" opacity={MIN_OPACITY} r={4} />
          </svg>
          <span>{translate(locale, "radar.legend.churn")}</span>
        </li>
        <li className="flex items-center gap-1.5">
          <svg aria-hidden="true" className="h-4 w-4" viewBox="0 0 16 16">
            <circle cx={8} cy={8} className="fill-sonda-warning" r={4} />
          </svg>
          <span>{translate(locale, "radar.legend.risk")}</span>
        </li>
        <li className="flex items-center gap-1.5">
          <svg aria-hidden="true" className="h-4 w-4" viewBox="0 0 16 16">
            <circle
              className="fill-none stroke-sonda-warning"
              cx={8}
              cy={8}
              r={5}
              strokeDasharray="3 2"
            />
          </svg>
          <span>{translate(locale, "radar.legend.stale")}</span>
        </li>
      </ul>
    </section>
  );
}
