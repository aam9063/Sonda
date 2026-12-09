/**
 * Radial layout maths for the radar. Pure functions only: no D3 runtime, no
 * per-frame force simulation, the SVG renders once per map.
 */

import type { RadarMap, RadarMapEdge, RadarMapNode, Ring } from "./map";

/** SVG viewBox side; the radar is a square of this size. */
export const VIEW_SIZE = 640;

/** Center of every ring, in viewBox units. */
export const CENTER = VIEW_SIZE / 2;

/** Radius of each ring in viewBox units, indexed by ring minus one. */
export const RING_RADII: readonly [number, number, number, number] = [80, 150, 220, 290];

/** Smallest and largest node radius in viewBox units. */
export const NODE_MIN_RADIUS = 4;
export const NODE_MAX_RADIUS = 14;

/** Brightness floor: a node with zero churn stays visible. */
export const MIN_OPACITY = 0.45;

export interface PositionedNode {
  readonly node: RadarMapNode;
  readonly x: number;
  readonly y: number;
  /** Node radius in viewBox units: the complexity proxy is the node's degree. */
  readonly nodeRadius: number;
  /** Fill opacity: brightness encodes 90 day churn relative to the busiest node. */
  readonly opacity: number;
  /** Number of map edges touching the node. */
  readonly degree: number;
  /** Position of the node along its ring, used for arrow key navigation. */
  readonly order: number;
}

export interface PositionedLink {
  readonly src: string;
  readonly dst: string;
  readonly x1: number;
  readonly y1: number;
  readonly x2: number;
  readonly y2: number;
}

export interface RingNodes {
  readonly ring: Ring;
  readonly nodes: readonly PositionedNode[];
}

export interface RadarLayout {
  readonly rings: readonly RingNodes[];
  readonly byId: ReadonlyMap<string, PositionedNode>;
  readonly links: readonly PositionedLink[];
}

/** Radius of a ring in viewBox units. */
export function ringRadius(ring: Ring): number {
  switch (ring) {
    case 1:
      return RING_RADII[0];
    case 2:
      return RING_RADII[1];
    case 3:
      return RING_RADII[2];
    case 4:
      return RING_RADII[3];
  }
}

function degrees(edges: readonly RadarMapEdge[]): Map<string, number> {
  const counts = new Map<string, number>();
  for (const edge of edges) {
    counts.set(edge.src, (counts.get(edge.src) ?? 0) + 1);
    counts.set(edge.dst, (counts.get(edge.dst) ?? 0) + 1);
  }
  return counts;
}

function nodeRadius(degree: number): number {
  const spread = NODE_MAX_RADIUS - NODE_MIN_RADIUS;
  return NODE_MIN_RADIUS + Math.min(spread, degree * 2);
}

function opacity(churn90d: number, maxChurn: number): number {
  if (maxChurn <= 0) {
    return MIN_OPACITY;
  }
  return MIN_OPACITY + (1 - MIN_OPACITY) * (churn90d / maxChurn);
}

function position(ring: Ring, order: number, count: number): { x: number; y: number } {
  // Even spacing around the ring; every ring starts at a different angle so
  // neighbouring rings do not stack their nodes on one ray.
  const angle = (2 * Math.PI * order) / Math.max(count, 1) + ring * (Math.PI / 6);
  const radius = ringRadius(ring);
  return {
    x: CENTER + radius * Math.cos(angle),
    y: CENTER + radius * Math.sin(angle),
  };
}

/** Compute every node position, size, brightness and the drawable links of a map. */
export function buildLayout(map: RadarMap): RadarLayout {
  const degreeByNode = degrees(map.edges);
  const maxChurn = map.nodes.reduce((max, node) => Math.max(max, node.churn90d), 0);

  const byRing = new Map<Ring, RadarMapNode[]>();
  for (const node of map.nodes) {
    const bucket = byRing.get(node.ring) ?? [];
    bucket.push(node);
    byRing.set(node.ring, bucket);
  }

  const byId = new Map<string, PositionedNode>();
  const rings: RingNodes[] = [];
  for (const ring of [1, 2, 3, 4] as const) {
    const bucket = byRing.get(ring) ?? [];
    const positioned = bucket.map((node, order): PositionedNode => {
      const { x, y } = position(ring, order, bucket.length);
      return {
        node,
        x,
        y,
        nodeRadius: nodeRadius(degreeByNode.get(node.id) ?? 0),
        opacity: opacity(node.churn90d, maxChurn),
        degree: degreeByNode.get(node.id) ?? 0,
        order,
      };
    });
    for (const entry of positioned) {
      byId.set(entry.node.id, entry);
    }
    rings.push({ ring, nodes: positioned });
  }

  const links: PositionedLink[] = [];
  for (const edge of map.edges) {
    const src = byId.get(edge.src);
    const dst = byId.get(edge.dst);
    if (src === undefined || dst === undefined) {
      continue;
    }
    links.push({ src: edge.src, dst: edge.dst, x1: src.x, y1: src.y, x2: dst.x, y2: dst.y });
  }

  return { rings, byId, links };
}
