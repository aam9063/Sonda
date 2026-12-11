/**
 * The command bar grammar: the exact words `radar` and `table` switch the
 * view, any other text starts a mission with that text as its intent.
 */

export type Command =
  | { readonly kind: "mission"; readonly intent: string }
  | { readonly kind: "view"; readonly view: "radar" | "table" };

/** Parse one palette entry, or null when it is empty. */
export function parseCommand(text: string): Command | null {
  const trimmed = text.trim();
  const lowered = trimmed.toLowerCase();
  if (lowered === "radar") {
    return { kind: "view", view: "radar" };
  }
  if (lowered === "table") {
    return { kind: "view", view: "table" };
  }
  if (trimmed === "") {
    return null;
  }
  return { kind: "mission", intent: trimmed };
}
