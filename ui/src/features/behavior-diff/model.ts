/**
 * Pure behaviour-diff logic (S9): the verdict of one case, never colour alone.
 *
 * `unchanged` is green, `requested` amber and `unrequested` red. A case that
 * only exists after the change (`before === "missing"`) is a change, never an
 * unchanged case. The `requested` flag is a heuristic, so the UI copy must
 * present it as an inference, not as a fact.
 */

import type { BehaviorCase } from "../../api/missions";

export type CaseVerdict = "unchanged" | "requested" | "unrequested";

export function caseVerdict(behaviorCase: BehaviorCase): CaseVerdict {
  if (behaviorCase.before === behaviorCase.after) {
    return "unchanged";
  }
  return behaviorCase.requested ? "requested" : "unrequested";
}

/** The verdict of every case, in the order the engine sent them. */
export function caseVerdicts(cases: readonly BehaviorCase[]): CaseVerdict[] {
  return cases.map(caseVerdict);
}
