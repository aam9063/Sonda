/**
 * Contract for the mission surfaces (`POST /api/missions`, `POST /api/missions/{id}/approve`,
 * `POST /api/missions/{id}/discard` and the SSE stream `GET /api/missions/{id}/events`,
 * backed by pydantic `sonda.missions.Mission` and `MissionEvent`): snake_case in,
 * validated camelCase out. Unknown extra fields are ignored, because the engine
 * may extend the payloads without a coordinated release.
 */

import { API_BASE, request } from "./client";

export type MissionState =
  | "locating"
  | "impact"
  | "net"
  | "proposal"
  | "behavior_diff"
  | "receipt"
  | "stopped"
  | "discarded";

export type MissionStepName =
  | "locating"
  | "impact"
  | "net"
  | "proposal"
  | "behavior_diff"
  | "receipt";

export type MissionStepStatus = "pending" | "running" | "passed" | "failed" | "waiting_approval";

export type MissionUntil = "net" | "proposal" | "receipt";

export interface MissionStep {
  readonly name: MissionStepName;
  readonly state: MissionStepStatus;
  readonly detail: string;
  readonly runIds: readonly string[];
}

export type CaseOutcome = "passed" | "failed" | "skipped" | "missing";

/**
 * One test's outcome before and after the proposed change (S9). `requested`
 * is a heuristic that compares the test's file with the paths the model
 * proposed to edit, so the UI must present it as inferred, never confirmed.
 */
export interface BehaviorCase {
  readonly test: string;
  readonly before: CaseOutcome;
  readonly after: CaseOutcome;
  readonly requested: boolean;
}

export type BehaviorDiffRefusalSide = "before" | "after";

export type BehaviorDiffRefusalReason =
  | "empty_channel"
  | "presence_mismatch"
  | "outcome_mismatch"
  | "truncated_verbose";

/**
 * Why the engine refused the whole behaviour diff table instead of showing it:
 * each side is built from two independent evidence channels (the junit report
 * and the run's verbose stdout) and any disagreement refuses the table. The
 * refusal says which side failed to verify, why, and which tests are involved
 * (already redacted by the engine). A refusal raises the cost of forging the
 * table; it does not make it unforgeable, and the UI must not claim otherwise.
 */
export interface BehaviorDiffRefusal {
  readonly side: BehaviorDiffRefusalSide;
  readonly reason: BehaviorDiffRefusalReason;
  readonly tests: readonly string[];
}

export interface Mission {
  readonly id: string;
  readonly intent: string;
  readonly state: MissionState;
  readonly branch: string;
  readonly worktree: string;
  readonly stopReason: string | null;
  readonly steps: readonly MissionStep[];
  readonly receiptPath: string | null;
  readonly cases: readonly BehaviorCase[];
  /** Present only when the engine refused the whole table; null otherwise. */
  readonly casesRefusal: BehaviorDiffRefusal | null;
}

export interface MissionEvent {
  readonly missionId: string;
  readonly seq: number;
  readonly state: MissionState;
  readonly step: MissionStepName;
  readonly detail: string;
  readonly at: string;
}

export class MissionPayloadError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "MissionPayloadError";
  }
}

const MISSION_STATES: readonly MissionState[] = [
  "locating",
  "impact",
  "net",
  "proposal",
  "behavior_diff",
  "receipt",
  "stopped",
  "discarded",
];

const STEP_NAMES: readonly MissionStepName[] = [
  "locating",
  "impact",
  "net",
  "proposal",
  "behavior_diff",
  "receipt",
];

const STEP_STATUSES: readonly MissionStepStatus[] = [
  "pending",
  "running",
  "passed",
  "failed",
  "waiting_approval",
];

const UNTIL_VALUES: readonly MissionUntil[] = ["net", "proposal", "receipt"];

const CASE_OUTCOMES: readonly CaseOutcome[] = ["passed", "failed", "skipped", "missing"];

const REFUSAL_SIDES: readonly BehaviorDiffRefusalSide[] = ["before", "after"];

const REFUSAL_REASONS: readonly BehaviorDiffRefusalReason[] = [
  "empty_channel",
  "presence_mismatch",
  "outcome_mismatch",
  "truncated_verbose",
];

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function text(value: unknown, field: string): string {
  if (typeof value !== "string") {
    throw new MissionPayloadError(`${field} must be a string`);
  }
  return value;
}

function literal<T extends string>(
  value: unknown,
  field: string,
  allowed: readonly T[],
): T {
  if (typeof value === "string") {
    for (const candidate of allowed) {
      if (candidate === value) {
        return candidate;
      }
    }
  }
  throw new MissionPayloadError(
    `${field} must be one of ${allowed.join(", ")}, got ${String(value)}`,
  );
}

function optionalText(value: unknown, field: string): string | null {
  if (value === undefined || value === null) {
    return null;
  }
  return text(value, field);
}

function stringList(value: unknown, field: string): readonly string[] {
  if (value === undefined) {
    return [];
  }
  if (!Array.isArray(value)) {
    throw new MissionPayloadError(`${field} must be an array`);
  }
  return value.map((item, index) => text(item, `${field}[${String(index)}]`));
}

function parseStep(value: unknown, field: string): MissionStep {
  if (!isRecord(value)) {
    throw new MissionPayloadError(`${field} must be an object`);
  }
  return {
    name: literal(value["name"], `${field}.name`, STEP_NAMES),
    state: literal(value["state"], `${field}.state`, STEP_STATUSES),
    detail: value["detail"] === undefined ? "" : text(value["detail"], `${field}.detail`),
    runIds: stringList(value["run_ids"], `${field}.run_ids`),
  };
}

function parseCase(value: unknown, field: string): BehaviorCase {
  if (!isRecord(value)) {
    throw new MissionPayloadError(`${field} must be an object`);
  }
  const requested = value["requested"];
  if (typeof requested !== "boolean") {
    throw new MissionPayloadError(`${field}.requested must be a boolean`);
  }
  return {
    test: text(value["test"], `${field}.test`),
    before: literal(value["before"], `${field}.before`, CASE_OUTCOMES),
    after: literal(value["after"], `${field}.after`, CASE_OUTCOMES),
    requested,
  };
}

function parseCases(value: unknown, field: string): readonly BehaviorCase[] {
  if (!Array.isArray(value)) {
    throw new MissionPayloadError(`${field} must be an array`);
  }
  return value.map((item, index) => parseCase(item, `${field}[${String(index)}]`));
}

function parseCasesRefusal(value: unknown, field: string): BehaviorDiffRefusal {
  if (!isRecord(value)) {
    throw new MissionPayloadError(`${field} must be an object`);
  }
  return {
    side: literal(value["side"], `${field}.side`, REFUSAL_SIDES),
    reason: literal(value["reason"], `${field}.reason`, REFUSAL_REASONS),
    tests: stringList(value["tests"], `${field}.tests`),
  };
}

/** Validate the raw `Mission` JSON, throwing `MissionPayloadError` on any mismatch. */
export function parseMission(payload: unknown): Mission {
  if (!isRecord(payload)) {
    throw new MissionPayloadError("mission payload must be an object");
  }
  const steps = payload["steps"];
  if (!Array.isArray(steps)) {
    throw new MissionPayloadError("mission payload field \"steps\" must be an array");
  }
  return {
    id: text(payload["id"], "id"),
    intent: text(payload["intent"], "intent"),
    state: literal(payload["state"], "state", MISSION_STATES),
    branch: value_or_empty(payload["branch"], "branch"),
    worktree: value_or_empty(payload["worktree"], "worktree"),
    stopReason: optionalText(payload["stop_reason"], "stop_reason"),
    steps: steps.map((item, index) => parseStep(item, `steps[${String(index)}]`)),
    receiptPath: optionalText(payload["receipt_path"], "receipt_path"),
    cases:
      payload["cases"] === undefined
        ? []
        : parseCases(payload["cases"], "mission payload field \"cases\""),
    casesRefusal:
      payload["cases_refusal"] === undefined
        ? null
        : parseCasesRefusal(payload["cases_refusal"], "mission payload field \"cases_refusal\""),
  };
}

function value_or_empty(value: unknown, field: string): string {
  return value === undefined ? "" : text(value, field);
}

/** Validate the raw `MissionEvent` JSON of one SSE `data:` line. */
export function parseMissionEvent(payload: unknown): MissionEvent {
  if (!isRecord(payload)) {
    throw new MissionPayloadError("mission event payload must be an object");
  }
  const seq = payload["seq"];
  if (typeof seq !== "number") {
    throw new MissionPayloadError("mission event field \"seq\" must be a number");
  }
  return {
    missionId: text(payload["mission_id"], "mission_id"),
    seq,
    state: literal(payload["state"], "state", MISSION_STATES),
    step: literal(payload["step"], "step", STEP_NAMES),
    detail: payload["detail"] === undefined ? "" : text(payload["detail"], "detail"),
    at: payload["at"] === undefined ? "" : text(payload["at"], "at"),
  };
}

export function isMissionUntil(value: string): value is MissionUntil {
  return (UNTIL_VALUES as readonly string[]).includes(value);
}

/** Start a mission from one intent and walk it to `until` or the approval gate. */
export function startMission(intent: string, until: MissionUntil): Promise<Mission> {
  return request("/missions", parseMission, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ intent, until }),
  });
}

/** Cross the approval gate of a mission that waits at the proposal step (I-9). */
export function approveMission(missionId: string): Promise<Mission> {
  return request(`/missions/${encodeURIComponent(missionId)}/approve`, parseMission, {
    method: "POST",
  });
}

/** Leave a mission without applying anything and without a model. */
export function discardMission(missionId: string): Promise<Mission> {
  return request(`/missions/${encodeURIComponent(missionId)}/discard`, parseMission, {
    method: "POST",
  });
}

export interface MissionEventHandlers {
  onEvent: (event: MissionEvent) => void;
  onError?: (error: unknown) => void;
}

/**
 * Subscribe to the mission's SSE stream. The server sends one `data:` line per
 * `MissionEvent`, ignores its own keepalive comments, and closes the connection
 * when the mission settles. The returned function closes the stream.
 */
export function streamMissionEvents(
  missionId: string,
  handlers: MissionEventHandlers,
): () => void {
  const source = new EventSource(`${API_BASE}/missions/${encodeURIComponent(missionId)}/events`);
  source.onmessage = (message: MessageEvent<string>) => {
    try {
      const payload: unknown = JSON.parse(message.data);
      handlers.onEvent(parseMissionEvent(payload));
    } catch (error: unknown) {
      handlers.onError?.(error);
      source.close();
    }
  };
  source.onerror = () => {
    // While the browser reconnects the stream stays alive; a closed source is
    // a connection the board cannot recover from.
    if (source.readyState === EventSource.CLOSED) {
      handlers.onError?.(new Error(`the event stream of mission ${missionId} closed unexpectedly`));
    }
  };
  return () => {
    source.close();
  };
}
