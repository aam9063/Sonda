import { useEffect, useState } from "react";
import type { JSX } from "react";

import { parseClaims, verifyClaims } from "../../api/claims";
import type { Claim, ClaimFreshness, ClaimTag } from "../../api/claims";
import { request } from "../../api/client";
import { translate } from "../../i18n";
import type { Locale, TranslationKey } from "../../i18n";

const TAG_KEYS: Record<ClaimTag, TranslationKey> = {
  confirmed: "evidence.tag.confirmed",
  inferred: "evidence.tag.inferred",
  unverified: "evidence.tag.unverified",
};

/** Icon plus text for every tag: the colour never carries the state alone. */
const TAG_ICONS: Record<ClaimTag, string> = {
  confirmed: "✓",
  inferred: "≈",
  unverified: "?",
};

const TAG_CLASSES: Record<ClaimTag, string> = {
  confirmed: "text-sonda-green-700 dark:text-sonda-green-300",
  inferred: "text-amber-700 dark:text-amber-300",
  unverified: "text-slate-600 dark:text-slate-100",
};

const FRESHNESS_KEYS: Record<ClaimFreshness, TranslationKey> = {
  fresh: "evidence.freshness.fresh",
  stale: "evidence.freshness.stale",
  missing: "evidence.freshness.missing",
};

const FRESHNESS_ICONS: Record<ClaimFreshness, string> = {
  fresh: "●",
  stale: "△",
  missing: "✕",
};

const FRESHNESS_CLASSES: Record<ClaimFreshness, string> = {
  fresh: "text-slate-600 dark:text-slate-100",
  stale: "text-amber-700 dark:text-amber-300",
  missing: "text-sonda-unrequested",
};

type Outcome =
  | { readonly kind: "stale"; readonly count: number }
  | { readonly kind: "none" }
  | { readonly kind: "error" }
  | null;

function anchorText(claim: Claim): string {
  return claim.anchors
    .map((anchor) => `${anchor.path}:${String(anchor.startLine)}-${String(anchor.endLine)}`)
    .join(", ");
}

function outcomeText(locale: Locale, outcome: Outcome): string {
  if (outcome === null) {
    return "";
  }
  if (outcome.kind === "error") {
    return translate(locale, "evidence.verify-error");
  }
  if (outcome.kind === "none") {
    return translate(locale, "evidence.outcome.none");
  }
  return translate(locale, "evidence.outcome.stale").replace("{count}", String(outcome.count));
}

export interface EvidencePanelProps {
  locale: Locale;
  /** Repository-root-relative path of the selected node; null when nothing is selected. */
  nodePath: string | null;
  /** Called after a re-verify succeeded and the claims were refreshed. */
  onVerified?: () => void;
}

export function EvidencePanel({ locale, nodePath, onVerified }: EvidencePanelProps): JSX.Element {
  return (
    <section
      aria-label={translate(locale, "evidence.title")}
      className="flex w-full flex-col gap-4 rounded-2xl border border-slate-200 bg-white p-4 text-left dark:border-sonda-line dark:bg-sonda-surface"
      data-testid="evidence-panel"
    >
      <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-sonda-muted">
        {translate(locale, "evidence.title")}
      </h2>
      {nodePath === null ? (
        <p className="text-sm text-slate-600 dark:text-slate-100" data-testid="evidence-no-selection">
          {translate(locale, "evidence.no-selection")}
        </p>
      ) : (
        <NodeClaims key={nodePath} locale={locale} nodePath={nodePath} onVerified={onVerified} />
      )}
    </section>
  );
}

interface NodeClaimsProps {
  locale: Locale;
  nodePath: string;
  onVerified?: () => void;
}

/** Keyed by the node path, so switching nodes resets the fetch state. */
function NodeClaims({ locale, nodePath, onVerified }: NodeClaimsProps): JSX.Element {
  const [claims, setClaims] = useState<Claim[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [outcome, setOutcome] = useState<Outcome>(null);

  useEffect(() => {
    let active = true;
    void request(`/claims?node=${encodeURIComponent(nodePath)}`, parseClaims).then(
      (payload) => {
        if (active) {
          setClaims(payload);
        }
      },
      () => {
        if (active) {
          setFailed(true);
        }
      },
    );
    return () => {
      active = false;
    };
  }, [nodePath]);

  async function reverify(): Promise<void> {
    if (verifying) {
      return;
    }
    setVerifying(true);
    setOutcome(null);
    try {
      await verifyClaims();
      const refreshed = await request(`/claims?node=${encodeURIComponent(nodePath)}`, parseClaims);
      setClaims(refreshed);
      const staleCount = refreshed.filter((claim) => claim.freshness === "stale").length;
      setOutcome(staleCount > 0 ? { kind: "stale", count: staleCount } : { kind: "none" });
      onVerified?.();
    } catch {
      setOutcome({ kind: "error" });
    } finally {
      setVerifying(false);
    }
  }

  return (
    <>
      <button
        className="self-start rounded-md border border-slate-300 px-3 py-1 text-sm text-slate-700 transition-colors hover:border-sonda-green-400 hover:text-sonda-green-700 disabled:cursor-not-allowed disabled:opacity-50 dark:border-sonda-line dark:text-slate-100 dark:hover:text-sonda-green-300"
        data-testid="evidence-reverify"
        disabled={verifying}
        onClick={() => {
          void reverify();
        }}
        type="button"
      >
        {translate(locale, verifying ? "evidence.verifying" : "evidence.reverify")}
      </button>
      {claims === null && !failed ? (
        <p className="text-sm text-slate-600 dark:text-slate-100" data-testid="evidence-loading">
          {translate(locale, "evidence.loading")}
        </p>
      ) : null}
      {failed ? (
        <p className="text-sm text-sonda-unrequested" data-testid="evidence-error" role="alert">
          {translate(locale, "evidence.error")}
        </p>
      ) : null}
      {claims !== null && claims.length === 0 ? (
        <p className="text-sm text-slate-600 dark:text-slate-100" data-testid="evidence-empty">
          {translate(locale, "evidence.empty")}
        </p>
      ) : null}
      <ul className="flex flex-col gap-3">
        {(claims ?? []).map((claim) => (
          <li
            className="flex flex-col gap-1 border-b border-slate-200 pb-3 last:border-b-0 dark:border-sonda-line"
            data-testid="evidence-claim"
            key={claim.id}
          >
            <p className="text-sm">{claim.statement}</p>
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 font-mono text-xs">
              <span className={TAG_CLASSES[claim.tag]} data-testid="evidence-claim-tag">
                <span aria-hidden="true">{TAG_ICONS[claim.tag]}</span>{" "}
                {translate(locale, TAG_KEYS[claim.tag])}
              </span>
              <span
                className={FRESHNESS_CLASSES[claim.freshness]}
                data-testid="evidence-claim-freshness"
              >
                <span aria-hidden="true">{FRESHNESS_ICONS[claim.freshness]}</span>{" "}
                {translate(locale, FRESHNESS_KEYS[claim.freshness])}
              </span>
              <span
                className="text-slate-600 dark:text-sonda-muted"
                data-testid="evidence-claim-anchor"
              >
                {anchorText(claim)}
              </span>
            </div>
          </li>
        ))}
      </ul>
      <p
        aria-live="polite"
        className="min-h-5 text-xs text-slate-600 dark:text-slate-100"
        data-testid="evidence-outcome"
      >
        {outcomeText(locale, outcome)}
      </p>
    </>
  );
}
