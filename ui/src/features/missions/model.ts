/**
 * Pure mission-board logic: the SSE event stream reduced into the six live
 * step states, the terminal and activity checks, and the editor link.
 */

import type {
  MissionEvent,
  MissionState,
  MissionStepName,
  MissionStepStatus,
} from "../../api/missions";

export const MISSION_STEPS: readonly MissionStepName[] = [
  "locating",
  "impact",
  "net",
  "proposal",
  "behavior_diff",
  "receipt",
];

export type StepStates = Readonly<Record<MissionStepName, MissionStepStatus>>;

/** Every step starts pending: the board shows only what the events say. */
export function initialStepStates(): StepStates {
  const states = {} as Record<MissionStepName, MissionStepStatus>;
  for (const name of MISSION_STEPS) {
    states[name] = "pending";
  }
  return states;
}

function withStep(
  steps: StepStates,
  name: MissionStepName,
  state: MissionStepStatus,
): StepStates {
  if (steps[name] === state) {
    return steps;
  }
  return { ...steps, [name]: state };
}

/**
 * Fold one event into the step states. The engine's event contract:
 * `state === step` is the begin and finish pair of a step (running, then
 * passed), `("net", "proposal")` opens the approval gate, `stopped` fails the
 * named step and `discarded` resets the step it interrupted.
 */
export function applyEvent(steps: StepStates, event: MissionEvent): StepStates {
  if (event.state === "stopped") {
    return withStep(steps, event.step, "failed");
  }
  if (event.state === "discarded") {
    return withStep(steps, event.step, "pending");
  }
  if (event.state === event.step) {
    const current = steps[event.step];
    if (current === "running") {
      return withStep(steps, event.step, "passed");
    }
    if (current === "pending" || current === "waiting_approval") {
      return withStep(steps, event.step, "running");
    }
    return steps;
  }
  if (event.state === "net" && event.step === "proposal") {
    return withStep(steps, event.step, "waiting_approval");
  }
  return withStep(steps, event.step, "passed");
}

/** The mission state of the highest seq, or null when nothing was announced. */
export function latestMissionState(events: readonly MissionEvent[]): MissionState | null {
  let last: MissionEvent | undefined;
  for (const event of events) {
    if (last === undefined || event.seq > last.seq) {
      last = event;
    }
  }
  return last?.state ?? null;
}

/** True while a step runs or the proposal gate waits for a person. */
export function hasActiveStep(steps: StepStates): boolean {
  return MISSION_STEPS.some((name) => steps[name] === "running" || steps[name] === "waiting_approval");
}

/** The engine's terminal states: the only ones that close a mission stream. */
const TERMINAL_STATES: readonly MissionState[] = ["receipt", "stopped", "discarded"];

export function isTerminal(state: MissionState): boolean {
  return TERMINAL_STATES.includes(state);
}

/**
 * Move the board's mission state forward. The POST's mission state is the
 * floor and the engine's terminal states are final: an event, replayed or
 * arriving, may never relabel a stopped, discarded or received mission with a
 * state the mission already left behind.
 */
export function advanceMissionState(
  current: MissionState | null,
  incoming: MissionState,
): MissionState {
  if (current !== null && isTerminal(current)) {
    return current;
  }
  return incoming;
}

/**
 * Whether the event stream may close. Only a state the engine declares
 * terminal closes it: a gap between events where no step happens to run is
 * the board's own guess about step activity, never a reason to stop listening.
 */
export function shouldCloseStream(state: MissionState | null, steps: StepStates): boolean {
  if (state === null) {
    return false;
  }
  if (state === "stopped" || state === "discarded") {
    return true;
  }
  // A step's begin and finish events both carry the state the mission ENTERED,
  // so `state=receipt, step=receipt` is both "the receipt step started" and
  // "the receipt step finished", and the event alone cannot tell them apart.
  // Closing on the begin would leave the receipt step running on an accepted
  // mission forever, so the reduced step state decides.
  return state === "receipt" && (steps.receipt === "passed" || steps.receipt === "failed");
}

/**
 * The `vscode://file/` link for the "Abrir en editor" action. It never touches
 * the server: the URI is built from the absolute worktree path alone.
 */
export function editorUri(worktree: string): string | null {
  if (worktree === "") {
    return null;
  }
  // encodeURI leaves `#`, `?` and `:` alone, and a `#` in a path turns into a
  // URI fragment that truncates it, so every segment is encoded on its own. The
  // drive letter of a Windows path is the one segment that keeps its colon.
  const encoded = worktree
    .replace(/\\/g, "/")
    .split("/")
    .map((segment, index) =>
      index === 0 && /^[A-Za-z]:$/.test(segment) ? segment : encodeURIComponent(segment),
    )
    .join("/");
  return `vscode://file/${encoded}`;
}
