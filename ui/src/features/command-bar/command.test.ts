// Pure logic tests for the command bar grammar.
import { describe, expect, it } from "vitest";

import { parseCommand } from "./command";

describe("parseCommand", () => {
  it("treats free text as a mission intent", () => {
    expect(parseCommand("hacer la prueba de login mas rapida")).toEqual({
      kind: "mission",
      intent: "hacer la prueba de login mas rapida",
    });
  });

  it("trims the intent", () => {
    expect(parseCommand("  arreglar el radar  ")).toEqual({
      kind: "mission",
      intent: "arreglar el radar",
    });
  });

  it("switches to the radar on the exact word", () => {
    expect(parseCommand("radar")).toEqual({ kind: "view", view: "radar" });
    expect(parseCommand("  RADAR ")).toEqual({ kind: "view", view: "radar" });
  });

  it("switches to the table on the exact word", () => {
    expect(parseCommand("table")).toEqual({ kind: "view", view: "table" });
  });

  it("is null for empty input", () => {
    expect(parseCommand("")).toBeNull();
    expect(parseCommand("   ")).toBeNull();
  });
});
