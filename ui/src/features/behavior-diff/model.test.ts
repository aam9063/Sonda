// Pure logic tests for the behaviour diff verdict (S9): the three colours,
// the case that only exists after the change and the empty list. No component
// rendering.
import { describe, expect, it } from "vitest";

import { caseVerdict, caseVerdicts, diffState } from "./model";
import type { BehaviorCase, BehaviorDiffRefusal } from "../../api/missions";

function caseOf(
  before: BehaviorCase["before"],
  after: BehaviorCase["after"],
  requested = false,
): BehaviorCase {
  return { test: "tests/test_shop.py::test_total", before, after, requested };
}

describe("caseVerdict", () => {
  it("is green when the case behaves the same before and after", () => {
    expect(caseVerdict(caseOf("passed", "passed"))).toBe("unchanged");
    expect(caseVerdict(caseOf("passed", "passed", true))).toBe("unchanged");
    expect(caseVerdict(caseOf("failed", "failed", true))).toBe("unchanged");
    expect(caseVerdict(caseOf("skipped", "skipped"))).toBe("unchanged");
  });

  it("is amber when the case changed and the change was requested", () => {
    expect(caseVerdict(caseOf("failed", "passed", true))).toBe("requested");
    expect(caseVerdict(caseOf("passed", "skipped", true))).toBe("requested");
    expect(caseVerdict(caseOf("skipped", "passed", true))).toBe("requested");
  });

  it("is red when the case changed and the change was not requested", () => {
    expect(caseVerdict(caseOf("failed", "passed"))).toBe("unrequested");
    expect(caseVerdict(caseOf("passed", "skipped"))).toBe("unrequested");
    expect(caseVerdict(caseOf("skipped", "failed"))).toBe("unrequested");
  });

  it("counts a case that only exists after the change as a change", () => {
    expect(caseVerdict(caseOf("missing", "passed"))).toBe("unrequested");
    expect(caseVerdict(caseOf("missing", "passed", true))).toBe("requested");
    expect(caseVerdict(caseOf("missing", "failed", false))).toBe("unrequested");
  });

  it("never reads the requested flag of an unchanged case", () => {
    expect(caseVerdict(caseOf("passed", "passed", true))).toBe("unchanged");
  });
});

describe("caseVerdicts", () => {
  it("maps the verdict of every case in order", () => {
    expect(
      caseVerdicts([
        caseOf("passed", "passed"),
        caseOf("failed", "passed", true),
        caseOf("missing", "passed"),
      ]),
    ).toEqual(["unchanged", "requested", "unrequested"]);
  });

  it("is empty for an empty list of cases", () => {
    expect(caseVerdicts([])).toEqual([]);
  });
});

describe("diffState", () => {
  const refusal: BehaviorDiffRefusal = {
    side: "after",
    reason: "outcome_mismatch",
    tests: ["tests/test_x.py::test_y"],
  };

  it("a refusal beats any cases: the table is refused, not shown", () => {
    expect(diffState([caseOf("passed", "passed")], refusal)).toBe("refused");
    expect(diffState([], refusal)).toBe("refused");
  });

  it("a refusal absent with empty cases is the honest empty state", () => {
    expect(diffState([], null)).toBe("empty");
  });

  it("a refusal absent with cases is the table", () => {
    expect(diffState([caseOf("passed", "passed")], null)).toBe("table");
  });
});
