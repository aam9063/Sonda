/**
 * Pure behaviour-diff logic (S9): the verdict of one case, never colour alone.
 *
 * `unchanged` is green, `requested` amber and `unrequested` red. A case that
 * only exists after the change (`before === "missing"`) is a change, never an
 * unchanged case. The `requested` flag is a heuristic, so the UI copy must
 * present it as an inference, not as a fact.
 */

import type { BehaviorCase, BehaviorDiffRefusal } from "../../api/missions";

export type CaseVerdict = "unchanged" | "requested" | "unrequested";

/** What the diff section shows: a refusal beats the cases, then the empty state. */
export type DiffState = "refused" | "empty" | "table";

/**
 * The mapping the section renders from: a refusal is present beats the cases
 * (the engine refused the whole table, so no row may be shown), a refusal
 * absent with empty cases is the honest empty state, and anything else is the
 * table.
 */
export function diffState(
  cases: readonly BehaviorCase[],
  refusal: BehaviorDiffRefusal | null,
): DiffState {
  if (refusal !== null) {
    return "refused";
  }
  return cases.length === 0 ? "empty" : "table";
}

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
