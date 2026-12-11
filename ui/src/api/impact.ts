/**
 * Contract for `GET /api/impact` (`sonda.impact.ImpactReport`): snake_case in, validated
 * camelCase out, so components never read an unvalidated payload.
 */

import { request } from "./client";

export interface ImpactNode {
  readonly id: string;
  readonly ring: number;
  readonly distance: number;
  readonly coveringTests: readonly string[];
}

export interface CoChangePartner {
  readonly id: string;
  readonly count: number;
}

export interface ImpactReport {
  readonly target: string;
  readonly direct: readonly ImpactNode[];
  readonly indirect: readonly ImpactNode[];
  readonly cochange: readonly CoChangePartner[];
  readonly ringCounts: Readonly<Record<string, number>>;
  readonly reason: string;
}

export class ImpactPayloadError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ImpactPayloadError";
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function text(value: unknown, field: string): string {
  if (typeof value !== "string") {
    throw new ImpactPayloadError(`${field} must be a string`);
  }
  return value;
}

function number(value: unknown, field: string): number {
  if (typeof value !== "number") {
    throw new ImpactPayloadError(`${field} must be a number`);
  }
  return value;
}

function stringList(value: unknown, field: string): readonly string[] {
  if (!Array.isArray(value)) {
    throw new ImpactPayloadError(`${field} must be an array`);
  }
  return value.map((item, index) => text(item, `${field}[${String(index)}]`));
}

function parseNode(value: unknown, field: string): ImpactNode {
  if (!isRecord(value)) {
    throw new ImpactPayloadError(`${field} must be an object`);
  }
  return {
    id: text(value["id"], `${field}.id`),
    ring: number(value["ring"], `${field}.ring`),
    distance: number(value["distance"], `${field}.distance`),
    coveringTests: stringList(value["covering_tests"], `${field}.covering_tests`),
  };
}

function parsePartner(value: unknown, field: string): CoChangePartner {
  if (!isRecord(value)) {
    throw new ImpactPayloadError(`${field} must be an object`);
  }
  return {
    id: text(value["id"], `${field}.id`),
    count: number(value["count"], `${field}.count`),
  };
}

export function parseImpactReport(payload: unknown): ImpactReport {
  if (!isRecord(payload)) {
    throw new ImpactPayloadError("impact payload must be an object");
  }
  const direct = payload["direct"];
  const indirect = payload["indirect"];
  const cochange = payload["cochange"];
  if (!Array.isArray(direct) || !Array.isArray(indirect) || !Array.isArray(cochange)) {
    throw new ImpactPayloadError("direct, indirect and cochange must be arrays");
  }
  const counts = payload["ring_counts"];
  const ringCounts: Record<string, number> = {};
  if (isRecord(counts)) {
    for (const [key, value] of Object.entries(counts)) {
      ringCounts[key] = number(value, `ring_counts.${key}`);
    }
  }
  return {
    target: text(payload["target"], "target"),
    direct: direct.map((item, index) => parseNode(item, `direct[${String(index)}]`)),
    indirect: indirect.map((item, index) => parseNode(item, `indirect[${String(index)}]`)),
    cochange: cochange.map((item, index) => parsePartner(item, `cochange[${String(index)}]`)),
    ringCounts,
    reason: payload["reason"] === undefined ? "" : text(payload["reason"], "reason"),
  };
}

export function fetchImpact(target: string): Promise<ImpactReport> {
  return request(`/impact?target=${encodeURIComponent(target)}`, parseImpactReport);
}
