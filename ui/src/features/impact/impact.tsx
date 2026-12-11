import { useEffect, useState } from "react";
import type { JSX } from "react";

import { fetchImpact } from "../../api/impact";
import type { ImpactReport } from "../../api/impact";
import { translate } from "../../i18n";
import type { Locale } from "../../i18n";

export interface ImpactPanelProps {
  locale: Locale;
  target: string | null;
}

type State =
  | { readonly kind: "ready"; readonly key: string; readonly report: ImpactReport }
  | { readonly kind: "error"; readonly key: string; readonly message: string }
  | { readonly kind: "idle" };

export function ImpactPanel({ locale, target }: ImpactPanelProps): JSX.Element {
  const [state, setState] = useState<State>({ kind: "idle" });

  useEffect(() => {
    if (target === null) {
      return undefined;
    }
    let active = true;
    fetchImpact(target).then(
      (report) => {
        if (active) {
          setState({ kind: "ready", key: target, report });
        }
      },
      (error: unknown) => {
        if (active) {
          setState({ kind: "error", key: target, message: String(error) });
        }
      },
    );
    return () => {
      active = false;
    };
  }, [target]);

  const current: State | { readonly kind: "loading" } =
    target === null
      ? { kind: "idle" }
      : state.kind !== "idle" && state.key === target
        ? state
        : { kind: "loading" };

  return (
    <section
      aria-label={translate(locale, "impact.title")}
      className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-sonda-line dark:bg-sonda-surface"
      data-testid="impact-wave"
    >
      <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-sonda-muted">
        {translate(locale, "impact.title")}
      </h2>
      {current.kind === "idle" && (
        <p className="text-xs text-slate-500 dark:text-sonda-muted" data-testid="impact-empty">
          {translate(locale, "impact.empty")}
        </p>
      )}
      {current.kind === "loading" && (
        <p className="text-xs text-slate-500 dark:text-sonda-muted">
          {translate(locale, "app.loading")}
        </p>
      )}
      {current.kind === "error" && (
        <p className="text-xs text-rose-600 dark:text-rose-400" data-testid="impact-error">
          {current.message}
        </p>
      )}
      {current.kind === "ready" && (
        <div className="space-y-2">
          {current.report.reason !== "" ? (
            <p className="text-xs text-slate-500 dark:text-sonda-muted">{current.report.reason}</p>
          ) : (
            <>
              <p className="text-xs text-slate-600 dark:text-slate-100" data-testid="impact-counts">
                {String(current.report.ringCounts["direct"] ?? 0)} {translate(locale, "impact.direct")}
                {" · "}
                {String(current.report.ringCounts["indirect"] ?? 0)}{" "}
                {translate(locale, "impact.indirect")}
              </p>
              <ul className="space-y-1">
                {[...current.report.direct, ...current.report.indirect].map((node) => (
                  <li
                    className="rounded border border-slate-200 px-2 py-1 font-mono text-xs dark:border-sonda-line"
                    data-node-id={node.id}
                    data-testid="impact-row"
                    key={node.id}
                  >
                    <span className="text-slate-700 dark:text-white">{node.id}</span>
                    <span className="ml-2 text-slate-500 dark:text-sonda-muted">
                      {node.coveringTests.length > 0
                        ? node.coveringTests.join(", ")
                        : translate(locale, "impact.uncovered")}
                    </span>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}
    </section>
  );
}
