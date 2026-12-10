/**
 * Contract for `GET /api/map` (pydantic `sonda.graph.RepositoryMap`): the JSON
 * uses snake_case and optional fields carry engine defaults. Parsing lives
 * here so the component only sees validated camelCase data.
 */

export type Ring = 1 | 2 | 3 | 4;

export interface RadarMapNode {
  readonly id: string;
  readonly path: string;
  readonly lang: string;
  readonly ring: Ring;
  readonly churn90d: number;
  readonly owners: readonly string[];
  readonly riskScore: number;
}

export interface RadarMapEdge {
  readonly src: string;
  readonly dst: string;
  readonly kind: string;
  readonly weight: number;
}

export interface RadarMap {
  readonly nodes: readonly RadarMapNode[];
  readonly edges: readonly RadarMapEdge[];
}

export class MapPayloadError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "MapPayloadError";
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function requiredString(record: Record<string, unknown>, field: string): string {
  const value = record[field];
  if (typeof value !== "string") {
    throw new MapPayloadError(`map payload field "${field}" must be a string`);
  }
  return value;
}

function optionalNumber(record: Record<string, unknown>, field: string, fallback: number): number {
  const value = record[field];
  if (value === undefined) {
    return fallback;
  }
  if (typeof value !== "number" || Number.isNaN(value)) {
    throw new MapPayloadError(`map payload field "${field}" must be a number`);
  }
  return value;
}

function optionalStrings(record: Record<string, unknown>, field: string): readonly string[] {
  const value = record[field];
  if (value === undefined) {
    return [];
  }
  if (!Array.isArray(value)) {
    throw new MapPayloadError(`map payload field "${field}" must be a list of strings`);
  }
  const items: string[] = [];
  for (const item of value) {
    if (typeof item !== "string") {
      throw new MapPayloadError(`map payload field "${field}" must be a list of strings`);
    }
    items.push(item);
  }
  return items;
}

function parseRing(record: Record<string, unknown>): Ring {
  const value = record.ring;
  if (value === 1 || value === 2 || value === 3 || value === 4) {
    return value;
  }
  throw new MapPayloadError(
    `map payload field "ring" must be one of 1, 2, 3, 4, got ${String(value)}`,
  );
}

function parseNode(payload: unknown): RadarMapNode {
  if (!isRecord(payload)) {
    throw new MapPayloadError("map payload node must be an object");
  }
  return {
    id: requiredString(payload, "id"),
    path: requiredString(payload, "path"),
    lang: requiredString(payload, "lang"),
    ring: parseRing(payload),
    churn90d: optionalNumber(payload, "churn_90d", 0),
    owners: optionalStrings(payload, "owners"),
    riskScore: optionalNumber(payload, "risk_score", 0),
  };
}

function parseEdge(payload: unknown): RadarMapEdge {
  if (!isRecord(payload)) {
    throw new MapPayloadError("map payload edge must be an object");
  }
  return {
    src: requiredString(payload, "src"),
    dst: requiredString(payload, "dst"),
    kind: requiredString(payload, "kind"),
    weight: optionalNumber(payload, "weight", 1),
  };
}

function parseList<T>(payload: unknown, what: string, parseItem: (item: unknown) => T): T[] {
  if (!Array.isArray(payload)) {
    throw new MapPayloadError(`map payload "${what}" must be a list`);
  }
  return payload.map(parseItem);
}

/** Validate the raw `/api/map` JSON into typed data, throwing `MapPayloadError` on any mismatch. */
export function parseRepositoryMap(payload: unknown): RadarMap {
  if (!isRecord(payload)) {
    throw new MapPayloadError("map payload must be an object");
  }
  return {
    nodes: parseList(payload.nodes, "nodes", parseNode),
    edges: parseList(payload.edges, "edges", parseEdge),
  };
}
