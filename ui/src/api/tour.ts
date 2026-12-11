/**
 * Contract for `GET /api/tour` (the API's `TourStop` over pydantic
 * `sonda.models.Claim`): the JSON uses snake_case and the parser keeps
 * components working with validated camelCase data only. The claims of a stop
 * are validated through the shared claim contract.
 */

import { request } from "./client";
import { parseClaims } from "./claims";
import type { Claim } from "./claims";

export type TourStopId = "entry-points" | "state" | "tests" | "maintainer" | "hottest";

export interface TourStop {
  readonly id: TourStopId;
  readonly title: string;
  readonly text: string;
  readonly nodeId: string;
  readonly claims: readonly Claim[];
}

export class TourPayloadError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "TourPayloadError";
  }
}

const STOP_IDS: readonly TourStopId[] = ["entry-points", "state", "tests", "maintainer", "hottest"];

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function parseStop(payload: unknown): TourStop {
  if (!isRecord(payload)) {
    throw new TourPayloadError("tour payload stop must be an object");
  }
  const stopId = STOP_IDS.find((candidate) => candidate === payload["id"]);
  if (stopId === undefined) {
    throw new TourPayloadError(`tour payload stop id must be one of ${STOP_IDS.join(", ")}`);
  }
  const title = payload["title"];
  const text = payload["text"];
  if (typeof title !== "string" || typeof text !== "string") {
    throw new TourPayloadError('tour payload fields "title" and "text" must be strings');
  }
  const nodeId = payload["node_id"] ?? "";
  if (typeof nodeId !== "string") {
    throw new TourPayloadError('tour payload field "node_id" must be a string');
  }
  return {
    id: stopId,
    title,
    text,
    nodeId,
    claims: parseClaims(payload["claims"] ?? []),
  };
}

/** Validate the raw `/api/tour` JSON into typed stops, throwing on any mismatch. */
export function parseTour(payload: unknown): TourStop[] {
  if (!Array.isArray(payload)) {
    throw new TourPayloadError("tour payload must be a list of stops");
  }
  const stops = payload.map(parseStop);
  const seen = new Set<TourStopId>();
  for (const stop of stops) {
    if (seen.has(stop.id)) {
      throw new TourPayloadError(`tour payload repeats stop ${stop.id}`);
    }
    seen.add(stop.id);
  }
  return stops;
}

/** The five first-day stops, each backed only by confirmed, fresh evidence. */
export function fetchTour(): Promise<TourStop[]> {
  return request("/tour", parseTour);
}
