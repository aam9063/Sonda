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
      className="rounded-lg border border-slate-200 p-4 dark:border-slate-800"
      data-testid="flight-trace"
    >
      <h2 className="text-sm font-semibold text-slate-700 dark:text-slate-200">
        {translate(locale, "trace.title")}
      </h2>
      {current.kind === "idle" && (
        <p className="text-xs text-slate-500 dark:text-slate-400" data-testid="trace-empty">
          {translate(locale, "trace.empty")}
        </p>
      )}
      {current.kind === "loading" && (
        <p className="text-xs text-slate-500 dark:text-slate-400">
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
                    : "rounded border border-slate-200 px-2 py-1 font-mono text-xs dark:border-slate-800"
                }
                data-confidence={hop.confidence}
                data-testid={hop.confidence === "inferred" ? "trace-hop-inferred" : "trace-hop"}
                key={`${String(index)}-${hop.node}`}
              >
                <span className="text-slate-700 dark:text-slate-200">{hop.node}</span>
                <span className="ml-2 text-slate-500 dark:text-slate-400">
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
