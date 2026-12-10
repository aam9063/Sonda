// Pure logic tests: the mission event stream reduced into step states, the
// terminal check and the editor link. No component rendering.
import { describe, expect, it } from "vitest";

import { applyEvent, editorUri, hasActiveStep, initialStepStates, isTerminal, latestMissionState } from "./model";
import type { MissionEvent, MissionState, MissionStepName } from "../../api/missions";

function fresh(): ReturnType<typeof initialStepStates> {
  return initialStepStates();
}

function event(
  seq: number,
  state: MissionState,
  step: MissionStepName,
): MissionEvent {
  return { missionId: "m1", seq, state, step, detail: "", at: "" };
}

const ALL_STEPS: readonly MissionStepName[] = [
  "locating",
  "impact",
  "net",
  "proposal",
  "behavior_diff",
  "receipt",
];

describe("applyEvent", () => {
  it("marks the step of a begin event running", () => {
    const current = applyEvent(fresh(), event(1, "locating", "locating"));
    expect(current["locating"]).toBe("running");
    expect(current["impact"]).toBe("pending");
  });

  it("marks the finished step passed when the mission moved on", () => {
    let current = applyEvent(fresh(), event(1, "locating", "locating"));
    current = applyEvent(current, event(2, "impact", "locating"));
    expect(current["locating"]).toBe("passed");
    expect(current["impact"]).toBe("pending");
  });

  it("marks the net passed on its own begin and finish pair", () => {
    let current = applyEvent(fresh(), event(1, "net", "net"));
    expect(current["net"]).toBe("running");
    current = applyEvent(current, event(2, "net", "net"));
    expect(current["net"]).toBe("passed");
  });

  it("marks the proposal waiting at the gate", () => {
    const current = applyEvent(fresh(), event(1, "net", "proposal"));
    expect(current["proposal"]).toBe("waiting_approval");
  });

  it("marks the proposal running again once the gate is crossed", () => {
    let current = applyEvent(fresh(), event(1, "net", "proposal"));
    current = applyEvent(current, event(2, "proposal", "proposal"));
    expect(current["proposal"]).toBe("running");
  });

  it("marks the step of a stop failed", () => {
    let current = applyEvent(fresh(), event(1, "net", "net"));
    current = applyEvent(current, event(2, "stopped", "net"));
    expect(current["net"]).toBe("failed");
    expect(current["receipt"]).toBe("pending");
  });

  it("resets the active step pending on a discard", () => {
    let current = applyEvent(fresh(), event(1, "net", "net"));
    current = applyEvent(current, event(2, "discarded", "net"));
    expect(current["net"]).toBe("pending");
  });

  it("does not rewind a passed step on a replayed begin event", () => {
    let current = applyEvent(fresh(), event(1, "locating", "locating"));
    current = applyEvent(current, event(2, "impact", "locating"));
    current = applyEvent(current, event(1, "locating", "locating"));
    expect(current["locating"]).toBe("passed");
  });
});

describe("reduce events", () => {
  it("reduces a full run to the six live states", () => {
    const run: readonly MissionEvent[] = [
      event(1, "locating", "locating"),
      event(2, "impact", "locating"),
      event(3, "impact", "impact"),
      event(4, "net", "impact"),
      event(5, "net", "net"),
      event(6, "net", "net"),
      event(7, "net", "proposal"),
    ];
    let current = fresh();
    for (const item of run) {
      current = applyEvent(current, item);
    }
    expect(current["locating"]).toBe("passed");
    expect(current["impact"]).toBe("passed");
    expect(current["net"]).toBe("passed");
    expect(current["proposal"]).toBe("waiting_approval");
    expect(current["behavior_diff"]).toBe("pending");
    expect(current["receipt"]).toBe("pending");
  });

  it("follows the mission state of the highest seq", () => {
    const run: readonly MissionEvent[] = [
      event(1, "locating", "locating"),
      event(2, "stopped", "net"),
      event(3, "stopped", "net"),
    ];
    expect(latestMissionState(run)).toBe("stopped");
    expect(latestMissionState([])).toBeNull();
  });
});

describe("hasActiveStep", () => {
  it("is false while every step is pending, passed or failed", () => {
    const current = applyEvent(fresh(), event(1, "stopped", "receipt"));
    expect(hasActiveStep(current)).toBe(false);
  });

  it("is true while a step runs", () => {
    const current = applyEvent(fresh(), event(1, "net", "net"));
    expect(hasActiveStep(current)).toBe(true);
  });

  it("is true while the gate waits", () => {
    const current = applyEvent(fresh(), event(1, "net", "proposal"));
    expect(hasActiveStep(current)).toBe(true);
  });
});

describe("isTerminal", () => {
  it("accepts the three terminal states only", () => {
    expect(isTerminal("receipt")).toBe(true);
    expect(isTerminal("stopped")).toBe(true);
    expect(isTerminal("discarded")).toBe(true);
    expect(isTerminal("net")).toBe(false);
    expect(isTerminal("locating")).toBe(false);
    expect(isTerminal("proposal")).toBe(false);
  });
});

describe("editorUri", () => {
  it("builds a vscode link from an absolute worktree path", () => {
    expect(editorUri("/home/dev/.sonda/worktrees/fix")).toBe(
      "vscode://file//home/dev/.sonda/worktrees/fix",
    );
  });

  it("encodes the characters that would truncate a file URI", () => {
    expect(editorUri("C:/repo/mi#1?v2")).toBe("vscode://file/C:/repo/mi%231%3Fv2");
    expect(editorUri("/home/dev/a?b")).toBe("vscode://file//home/dev/a%3Fb");
  });

  it("keeps the drive letter readable while escaping the rest", () => {
    expect(editorUri("D:\\repo\\a b#c")).toBe("vscode://file/D:/repo/a%20b%23c");
  });

  it("normalizes Windows backslashes and encodes spaces", () => {
    expect(editorUri("C:\\repo\\.sonda\\worktrees\\mi fix")).toBe(
      "vscode://file/C:/repo/.sonda/worktrees/mi%20fix",
    );
  });

  it("refuses an empty worktree", () => {
    expect(editorUri("")).toBeNull();
  });
});

describe("step names", () => {
  it("lists the six steps in pipeline order", () => {
    expect(ALL_STEPS.join(" ")).toBe(
      "locating impact net proposal behavior_diff receipt",
    );
  });
});
