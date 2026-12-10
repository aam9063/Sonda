/**
 * Contract for `GET /api/trace` (`sonda.trace.TracePath`): snake_case in, validated
 * camelCase out. A hop is `inferred` when only dependency injection explains it.
 */

import { request } from "./client";

export type HopConfidence = "confirmed" | "inferred";

export interface TraceHop {
  readonly node: string;
  readonly edgeKind: string;
  readonly confidence: HopConfidence;
  readonly reason: string;
}

export interface TracePath {
  readonly entry: string;
  readonly hops: readonly TraceHop[];
  readonly reachesPersistence: boolean;
  readonly reason: string;
}

export class TracePayloadError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "TracePayloadError";
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function text(value: unknown, field: string): string {
  if (typeof value !== "string") {
    throw new TracePayloadError(`${field} must be a string`);
  }
  return value;
}

function confidence(value: unknown, field: string): HopConfidence {
  if (value === "confirmed" || value === "inferred") {
    return value;
  }
  throw new TracePayloadError(`${field} must be confirmed or inferred`);
}

function parseHop(value: unknown, field: string): TraceHop {
  if (!isRecord(value)) {
    throw new TracePayloadError(`${field} must be an object`);
  }
  return {
    node: text(value["node"], `${field}.node`),
    edgeKind: text(value["edge_kind"], `${field}.edge_kind`),
    confidence: confidence(value["confidence"], `${field}.confidence`),
    reason: value["reason"] === undefined ? "" : text(value["reason"], `${field}.reason`),
  };
}

export function parseTracePath(payload: unknown): TracePath {
  if (!isRecord(payload)) {
    throw new TracePayloadError("trace payload must be an object");
  }
  const hops = payload["hops"];
  if (!Array.isArray(hops)) {
    throw new TracePayloadError("hops must be an array");
  }
  const reaches = payload["reaches_persistence"];
  if (typeof reaches !== "boolean") {
    throw new TracePayloadError("reaches_persistence must be a boolean");
  }
  return {
    entry: text(payload["entry"], "entry"),
    hops: hops.map((item, index) => parseHop(item, `hops[${String(index)}]`)),
    reachesPersistence: reaches,
    reason: payload["reason"] === undefined ? "" : text(payload["reason"], "reason"),
  };
}

export function fetchTrace(entry: string): Promise<TracePath> {
  return request(`/trace?entry=${encodeURIComponent(entry)}`, parseTracePath);
}
