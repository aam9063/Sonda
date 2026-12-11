import { useEffect, useRef, useState } from "react";
import type { JSX, KeyboardEvent as ReactKeyboardEvent, MouseEvent as ReactMouseEvent } from "react";

import { fetchTour } from "../../api/tour";
import type { TourStop } from "../../api/tour";
import { translate } from "../../i18n";
import type { Locale } from "../../i18n";

export interface TourProps {
  locale: Locale;
  onClose: () => void;
}

type State =
  | { readonly kind: "ready"; readonly stops: readonly TourStop[] }
  | { readonly kind: "error"; readonly message: string }
  | { readonly kind: "loading" };

function focusablesOf(container: HTMLDivElement): HTMLElement[] {
  return Array.from(
    container.querySelectorAll<HTMLElement>("button, a[href], [tabindex]:not([tabindex='-1'])"),
  );
}

/**
 * The first-day tour: the shell mounts it only while it is open, and it loads
 * the five stops of `GET /api/tour`, each backed only by confirmed evidence.
 * Escape closes it, Tab stays inside it, and closing returns the focus to
 * whoever had it.
 */
export function Tour({ locale, onClose }: TourProps): JSX.Element {
  const [state, setState] = useState<State>({ kind: "loading" });
  const [stopIndex, setStopIndex] = useState(0);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const previousFocus = useRef<HTMLElement | null>(null);

  useEffect(() => {
    previousFocus.current =
      document.activeElement instanceof HTMLElement ? document.activeElement : null;
    containerRef.current?.querySelector<HTMLElement>("button")?.focus();
    return () => {
      previousFocus.current?.focus();
      previousFocus.current = null;
    };
  }, []);

  useEffect(() => {
    let active = true;
    fetchTour().then(
      (stops) => {
        if (active) {
          setState({ kind: "ready", stops });
        }
      },
      (error: unknown) => {
        if (active) {
          setState({ kind: "error", message: String(error) });
        }
      },
    );
    return () => {
      active = false;
    };
  }, []);

  const stop = state.kind === "ready" ? (state.stops[stopIndex] ?? null) : null;

  function handleKeyDown(event: ReactKeyboardEvent<HTMLDivElement>): void {
    if (event.key === "Escape") {
      event.preventDefault();
      onClose();
      return;
    }
    if (event.key !== "Tab") {
      return;
    }
    const container = containerRef.current;
    if (container === null) {
      return;
    }
    const focusable = focusablesOf(container);
    if (focusable.length === 0) {
      return;
    }
    event.preventDefault();
    const activeElement = document.activeElement;
    const index =
      activeElement instanceof HTMLElement ? focusable.indexOf(activeElement) : -1;
    const next = event.shiftKey
      ? index <= 0
        ? focusable.length - 1
        : index - 1
      : index === -1
        ? 0
        : (index + 1) % focusable.length;
    focusable[next]?.focus();
  }

  function handleBackdropClick(event: ReactMouseEvent<HTMLDivElement>): void {
    if (event.target === event.currentTarget) {
      onClose();
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-sonda-bg/60 p-6"
      onClick={handleBackdropClick}
      onKeyDown={handleKeyDown}
    >
      <section
        aria-label={translate(locale, "tour.label")}
        aria-modal="true"
        className="w-full max-w-xl rounded-2xl border border-slate-200 bg-white p-5 shadow-xl dark:border-sonda-line dark:bg-sonda-surface"
        data-testid="tour"
        ref={containerRef}
        role="dialog"
      >
        <div className="flex items-center justify-between gap-4">
          <h2 className="text-sm font-semibold text-slate-700 dark:text-white">
            {translate(locale, "tour.label")}
          </h2>
          {state.kind === "ready" ? (
            <p
              aria-label={translate(locale, "tour.progress")}
              className="font-mono text-xs text-slate-500 dark:text-sonda-muted"
              data-testid="tour-progress"
            >
              {String(stopIndex + 1)} / {String(state.stops.length)}
            </p>
          ) : null}
          <button
            aria-label={translate(locale, "tour.close")}
            className="rounded border border-slate-300 px-2 py-1 text-xs text-slate-700 transition-colors hover:border-sonda-green-400 hover:text-sonda-green-700 dark:border-sonda-line dark:text-slate-100 dark:hover:text-sonda-green-300"
            data-testid="tour-close"
            onClick={onClose}
            type="button"
          >
            {translate(locale, "tour.close")}
          </button>
        </div>
        {state.kind === "loading" ? (
          <p className="mt-4 text-sm text-slate-600 dark:text-slate-100" data-testid="tour-loading">
            {translate(locale, "tour.loading")}
          </p>
        ) : null}
        {state.kind === "error" ? (
          <p className="mt-4 text-sm text-sonda-unrequested" data-testid="tour-error" role="alert">
            {translate(locale, "tour.error")}
          </p>
        ) : null}
        {state.kind === "ready" && stop !== null ? (
          <article
            className="mt-4 flex flex-col gap-3"
            data-testid={`tour-stop-${stop.id}`}
          >
            <h3 className="text-base font-semibold text-slate-900 dark:text-white">
              {stop.title}
            </h3>
            <p className="text-sm text-slate-600 dark:text-slate-100">{stop.text}</p>
            {stop.claims.length > 0 ? (
              <ul className="flex flex-col gap-2">
                {stop.claims.map((claim) => (
                  <li
                    className="rounded border border-slate-200 p-2 text-xs text-slate-700 dark:border-sonda-line dark:text-slate-100"
                    data-testid="tour-claim"
                    key={claim.id}
                  >
                    <p>{claim.statement}</p>
                    <p className="mt-1 flex gap-2 font-mono text-slate-500 dark:text-sonda-muted">
                      <span data-testid="tour-claim-tag">
                        {translate(locale, `evidence.tag.${claim.tag}`)}
                      </span>
                      <span data-testid="tour-claim-freshness">
                        {translate(locale, `evidence.freshness.${claim.freshness}`)}
                      </span>
                    </p>
                  </li>
                ))}
              </ul>
            ) : null}
            <div className="flex justify-between gap-3">
              <button
                className="rounded border border-slate-300 px-3 py-1 text-sm text-slate-700 transition-colors enabled:hover:border-sonda-green-400 enabled:hover:text-sonda-green-700 disabled:opacity-40 dark:border-sonda-line dark:text-slate-100 dark:enabled:hover:text-sonda-green-300"
                data-testid="tour-prev"
                disabled={stopIndex === 0}
                onClick={() => {
                  setStopIndex((index) => Math.max(0, index - 1));
                }}
                type="button"
              >
                {translate(locale, "tour.prev")}
              </button>
              <button
                className="rounded border border-slate-300 px-3 py-1 text-sm text-slate-700 transition-colors enabled:hover:border-sonda-green-400 enabled:hover:text-sonda-green-700 disabled:opacity-40 dark:border-sonda-line dark:text-slate-100 dark:enabled:hover:text-sonda-green-300"
                data-testid="tour-next"
                disabled={stopIndex >= state.stops.length - 1}
                onClick={() => {
                  setStopIndex((index) => index + 1);
                }}
                type="button"
              >
                {translate(locale, "tour.next")}
              </button>
            </div>
          </article>
        ) : null}
      </section>
    </div>
  );
}
