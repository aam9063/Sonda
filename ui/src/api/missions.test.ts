// Contract tests for the mission API payloads: snake_case in, validated
// camelCase out, unknown extra fields ignored, wrong shapes refused.
import { describe, expect, it } from "vitest";

import { MissionPayloadError, parseMission, parseMissionEvent } from "./missions";

const MISSION = {
  id: "abc123",
  intent: "hacer el radar mas rapido",
  state: "net",
  branch: "sonda/hacer-el-radar-mas-rapido",
  worktree: "/repo/.sonda/worktrees/abc123",
  stop_reason: null,
  steps: [
    { name: "locating", state: "passed", detail: "target ui/src", run_ids: ["r1"] },
    { name: "impact", state: "pending", detail: "", run_ids: [] },
  ],
  receipt_path: null,
};

describe("parseMission", () => {
  it("converts the snake_case payload to camelCase", () => {
    const mission = parseMission(MISSION);
    expect(mission.id).toBe("abc123");
    expect(mission.state).toBe("net");
    expect(mission.stopReason).toBeNull();
    expect(mission.receiptPath).toBeNull();
    expect(mission.steps[0]?.runIds).toEqual(["r1"]);
  });

  it("ignores unknown extra fields the engine may add", () => {
    const mission = parseMission({ ...MISSION, cases: [], future_field: 7 });
    expect(mission.id).toBe("abc123");
  });

  it("keeps stop_reason and receipt_path when the engine sends them", () => {
    const mission = parseMission({
      ...MISSION,
      stop_reason: "red_net",
      receipt_path: ".sonda/missions/abc123/receipt.md",
    });
    expect(mission.stopReason).toBe("red_net");
    expect(mission.receiptPath).toBe(".sonda/missions/abc123/receipt.md");
  });

  it("refuses an unknown mission state", () => {
    expect(() => parseMission({ ...MISSION, state: "flying" })).toThrow();
  });

  it("refuses an unknown step status", () => {
    const bad = { ...MISSION, steps: [{ ...MISSION.steps[0], state: "succeeded" }] };
    expect(() => parseMission(bad)).toThrow();
  });

  it("refuses a payload that is not an object", () => {
    expect(() => parseMission(["abc123"])).toThrow();
  });
});

describe("parseMissionEvent", () => {
  const EVENT = {
    mission_id: "abc123",
    seq: 4,
    state: "net",
    step: "net",
    detail: "net started",
    at: "2026-02-01T00:00:00Z",
  };

  it("converts the snake_case event to camelCase", () => {
    const parsed = parseMissionEvent(EVENT);
    expect(parsed.missionId).toBe("abc123");
    expect(parsed.seq).toBe(4);
    expect(parsed.state).toBe("net");
    expect(parsed.step).toBe("net");
  });

  it("ignores unknown extra fields the engine may add", () => {
    const parsed = parseMissionEvent({ ...EVENT, cases: [] });
    expect(parsed.seq).toBe(4);
  });

  it("refuses a non numeric seq", () => {
    expect(() => parseMissionEvent({ ...EVENT, seq: "4" })).toThrow();
  });
});

describe("parseMission cases", () => {
  const WITH_CASES = {
    ...MISSION,
    cases: [
      { test: "tests/test_x.py::test_y", before: "skipped", after: "passed", requested: true },
      { test: "tests/test_x.py::test_z", before: "passed", after: "skipped", requested: false },
    ],
  };

  it("converts every case to camelCase and keeps the outcomes", () => {
    const mission = parseMission(WITH_CASES);
    expect(mission.cases).toEqual([
      { test: "tests/test_x.py::test_y", before: "skipped", after: "passed", requested: true },
      { test: "tests/test_x.py::test_z", before: "passed", after: "skipped", requested: false },
    ]);
  });

  it("treats a missing cases field as an empty list", () => {
    expect(parseMission(MISSION).cases).toEqual([]);
  });

  it("refuses a case with an outcome it does not know", () => {
    expect(() =>
      parseMission({
        ...MISSION,
        cases: [{ test: "t.py::t", before: "flaky", after: "passed", requested: true }],
      }),
    ).toThrow(MissionPayloadError);
  });

  it("refuses a case that is not an object", () => {
    expect(() => parseMission({ ...MISSION, cases: ["tests/test_x.py::test_y"] })).toThrow(
      MissionPayloadError,
    );
  });
});
