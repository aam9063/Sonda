/** Motion preference check kept pure so tests never need to stub the DOM. */

interface MediaQueryLike {
  matches: boolean;
}

interface MediaQuerier {
  matchMedia?(query: string): MediaQueryLike;
}

/** True only when the user asked the system to reduce motion. */
export function prefersReducedMotion(win: MediaQuerier): boolean {
  if (typeof win.matchMedia !== "function") {
    return false;
  }
  return win.matchMedia("(prefers-reduced-motion: reduce)").matches;
}
