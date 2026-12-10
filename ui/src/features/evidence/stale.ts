import type { Claim } from "../../api/claims";

/**
 * Node ids with at least one stale claim anchored to them, for the radar's
 * dashed halo. The engine names nodes by path, so anchor paths match node ids.
 */
export function collectStaleNodeIds(claims: readonly Claim[]): ReadonlySet<string> {
  const stale = new Set<string>();
  for (const claim of claims) {
    if (claim.freshness !== "stale") {
      continue;
    }
    for (const anchor of claim.anchors) {
      stale.add(anchor.path);
    }
  }
  return stale;
}
