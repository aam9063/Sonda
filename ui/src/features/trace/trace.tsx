import { useEffect, useState } from "react";
import type { JSX } from "react";

import { fetchTrace } from "../../api/trace";
import type { TracePath } from "../../api/trace";
import { translate } from "../../i18n";
import type { Locale } from "../../i18n";

export interface FlightTraceProps {
  locale: Locale;
  entry: string | null;
}

type State =
  | { readonly kind: "ready"; readonly key: string; readonly path: TracePath }
  | { readonly kind: "error"; readonly key: string; readonly message: string }
  | { readonly kind: "idle" };

export function FlightTrace({ locale, entry }: FlightTraceProps): JSX.Element {
  const [state, setState] = useState<State>({ kind: "idle" });

  useEffect(() => {
    if (entry === null) {
      return undefined;
    }
    let active = true;
    fetchTrace(entry).then(
      (path) => {
        if (active) {
          setState({ kind: "ready", key: entry, path });
        }
      },
      (error: unknown) => {
        if (active) {
          setState({ kind: "error", key: entry, message: String(error) });
        }
      },
    );
    return () => {
      active = false;
    };
  }, [entry]);

  const current: State | { readonly kind: "loading" } =
    entry === null
      ? { kind: "idle" }
      : state.kind !== "idle" && state.key === entry
        ? state
        : { kind: "loading" };

  return (
    <section
      aria-label={translate(locale, "trace.title")}
      className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-sonda-line dark:bg-sonda-surface"
      data-testid="flight-trace"
    >
      <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-sonda-muted">
        {translate(locale, "trace.title")}
      </h2>
      {current.kind === "idle" && (
        <p className="text-xs text-slate-500 dark:text-sonda-muted" data-testid="trace-empty">
          {translate(locale, "trace.empty")}
        </p>
      )}
      {current.kind === "loading" && (
        <p className="text-xs text-slate-500 dark:text-sonda-muted">
          {translate(locale, "app.loading")}
        </p>
      )}
      {current.kind === "error" && (
        <p className="text-xs text-rose-600 dark:text-rose-400" data-testid="trace-error">
          {current.message}
        </p>
      )}
      {current.kind === "ready" && (
        <div className="space-y-2">
          <ol className="space-y-1">
            {current.path.hops.map((hop, index) => (
              <li
                className={
                  hop.confidence === "inferred"
                    ? "rounded border border-dashed border-amber-500 px-2 py-1 font-mono text-xs"
                    : "rounded border border-slate-200 px-2 py-1 font-mono text-xs dark:border-sonda-line"
                }
                data-confidence={hop.confidence}
                data-testid={hop.confidence === "inferred" ? "trace-hop-inferred" : "trace-hop"}
                key={`${String(index)}-${hop.node}`}
              >
                <span className="text-slate-700 dark:text-white">{hop.node}</span>
                <span className="ml-2 text-slate-500 dark:text-sonda-muted">
                  {hop.confidence === "inferred"
                    ? translate(locale, "trace.inferred")
                    : hop.edgeKind}
                </span>
              </li>
            ))}
          </ol>
          {current.path.reachesPersistence ? (
            <p className="text-xs text-emerald-600 dark:text-emerald-400" data-testid="trace-reaches">
              {translate(locale, "trace.reaches")}
            </p>
          ) : (
            <p className="text-xs text-amber-600 dark:text-amber-400">{current.path.reason}</p>
          )}
        </div>
      )}
    </section>
  );
}
