/**
 * Contract for `GET /api/claims` and `POST /api/verify` (pydantic `sonda.models.Claim`
 * and the API's `VerifyResponse`): the JSON uses snake_case and the parser keeps
 * components working with validated camelCase data only.
 */

import { request } from "./client";

export type ClaimTag = "confirmed" | "inferred" | "unverified";

export type ClaimFreshness = "fresh" | "stale" | "missing";

export interface ClaimAnchor {
  readonly path: string;
  readonly startLine: number;
  readonly endLine: number;
}

export interface Claim {
  readonly id: string;
  readonly kind: string;
  readonly statement: string;
  readonly tag: ClaimTag;
  readonly basis: string;
  readonly anchors: readonly ClaimAnchor[];
  readonly freshness: ClaimFreshness;
}

export class ClaimPayloadError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ClaimPayloadError";
  }
}

const TAGS: readonly ClaimTag[] = ["confirmed", "inferred", "unverified"];
const FRESHNESS_VALUES: readonly ClaimFreshness[] = ["fresh", "stale", "missing"];

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function requiredString(record: Record<string, unknown>, field: string): string {
  const value = record[field];
  if (typeof value !== "string") {
    throw new ClaimPayloadError(`claim payload field "${field}" must be a string`);
  }
  return value;
}

function requiredLiteral<T extends string>(
  record: Record<string, unknown>,
  field: string,
  allowed: readonly T[],
): T {
  const value = record[field];
  if (typeof value === "string") {
    for (const candidate of allowed) {
      if (candidate === value) {
        return candidate;
      }
    }
  }
  throw new ClaimPayloadError(
    `claim payload field "${field}" must be one of ${allowed.join(", ")}, got ${String(value)}`,
  );
}

function parseAnchor(payload: unknown): ClaimAnchor {
  if (!isRecord(payload)) {
    throw new ClaimPayloadError("claim payload anchor must be an object");
  }
  const path = requiredString(payload, "path");
  const startLine = payload.start_line;
  const endLine = payload.end_line;
  if (typeof startLine !== "number" || typeof endLine !== "number") {
    throw new ClaimPayloadError("claim payload anchor lines must be numbers");
  }
  return { path, startLine, endLine };
}

function parseAnchors(record: Record<string, unknown>): ClaimAnchor[] {
  const value = record.anchors;
  if (value === undefined) {
    return [];
  }
  if (!Array.isArray(value)) {
    throw new ClaimPayloadError("claim payload field \"anchors\" must be a list");
  }
  return value.map(parseAnchor);
}

function parseClaim(payload: unknown): Claim {
  if (!isRecord(payload)) {
    throw new ClaimPayloadError("claim payload must be an object");
  }
  return {
    id: requiredString(payload, "id"),
    kind: requiredString(payload, "kind"),
    statement: requiredString(payload, "statement"),
    tag: requiredLiteral(payload, "tag", TAGS),
    basis: requiredString(payload, "basis"),
    anchors: parseAnchors(payload),
    freshness: requiredLiteral(payload, "freshness", FRESHNESS_VALUES),
  };
}

/** Validate the raw `/api/claims` JSON into typed data, throwing `ClaimPayloadError` on any mismatch. */
export function parseClaims(payload: unknown): Claim[] {
  if (!Array.isArray(payload)) {
    throw new ClaimPayloadError("claim payload must be a list of claims");
  }
  return payload.map(parseClaim);
}

export interface VerifySummary {
  readonly freshnessCounts: Readonly<Record<ClaimFreshness, number>>;
}

/** Validate the raw `POST /api/verify` JSON into its freshness counts. */
export function parseVerifySummary(payload: unknown): VerifySummary {
  if (!isRecord(payload) || !isRecord(payload.freshness_counts)) {
    throw new ClaimPayloadError("verify payload must carry freshness_counts");
  }
  const counts = payload.freshness_counts;
  const freshnessCounts = {} as Record<ClaimFreshness, number>;
  for (const freshness of FRESHNESS_VALUES) {
    const value = counts[freshness];
    if (typeof value !== "number") {
      throw new ClaimPayloadError(`verify payload freshness_counts.${freshness} must be a number`);
    }
    freshnessCounts[freshness] = value;
  }
  return { freshnessCounts };
}

/** Re-run the verification and persist the new freshness of every claim (I-3). */
export function verifyClaims(): Promise<VerifySummary> {
  return request("/verify", parseVerifySummary, { method: "POST" });
}
