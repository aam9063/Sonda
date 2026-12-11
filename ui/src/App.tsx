import { useEffect, useMemo, useRef, useState } from "react";
import type { JSX } from "react";

import { parseClaims } from "./api/claims";
import type { Claim, ClaimTag } from "./api/claims";
import { request } from "./api/client";
import { EvidencePanel, collectStaleNodeIds } from "./features/evidence";
import { ImpactPanel } from "./features/impact";
import { BehaviorDiff } from "./features/behavior-diff";
import { CommandBar } from "./features/command-bar";
import type { Command } from "./features/command-bar";
import { MissionBoard } from "./features/missions";
import type { MissionSeed } from "./features/missions";
import { FlightTrace } from "./features/trace";
import { parseRepositoryMap, Radar } from "./features/radar";
import type { RadarMap } from "./features/radar";
import { Tour } from "./features/tour";
import { TableView } from "./features/table-view";
import type { ViewName } from "./features/table-view";
import { locales, translate } from "./i18n";
import type { Locale, TranslationKey } from "./i18n";

const LANGUAGE_KEY: Record<Locale, TranslationKey> = {
  en: "language.en",
  es: "language.es",
};

const COUNTER_KEYS: Record<ClaimTag, TranslationKey> = {
  confirmed: "counters.confirmed",
  inferred: "counters.inferred",
  unverified: "counters.unverified",
};

const CARD_CLASSES =
  "rounded-2xl border border-slate-200 bg-white dark:border-sonda-line dark:bg-sonda-surface";

const HEADING_CLASSES =
  "text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-sonda-muted";

type Theme = "dark" | "light";

const THEME_STORAGE_KEY = "sonda-theme";

function readStoredTheme(): Theme {
  try {
    const stored = localStorage.getItem(THEME_STORAGE_KEY);
    return stored === "light" ? "light" : "dark";
  } catch {
    return "dark";
  }
}

function persistTheme(theme: Theme): void {
  try {
    localStorage.setItem(THEME_STORAGE_KEY, theme);
  } catch {
    // Without storage the theme still applies for this visit.
  }
}

function GlobeIcon(): JSX.Element {
  return (
    <svg
      aria-hidden="true"
      className="h-5 w-5"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      viewBox="0 0 24 24"
    >
      <circle cx="12" cy="12" r="9" />
      <path d="M3 12h18M12 3c2.5 2.5 2.5 15.5 0 18M12 3c-2.5 2.5-2.5 15.5 0 18" />
    </svg>
  );
}

function SunIcon(): JSX.Element {
  return (
    <svg
      aria-hidden="true"
      className="h-5 w-5"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      viewBox="0 0 24 24"
    >
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </svg>
  );
}

function MoonIcon(): JSX.Element {
  return (
    <svg
      aria-hidden="true"
      className="h-5 w-5"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      viewBox="0 0 24 24"
    >
      <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8Z" />
    </svg>
  );
}

export function App(): JSX.Element {
  const [locale, setLocale] = useState<Locale>("es");
  const [theme, setTheme] = useState<Theme>(readStoredTheme);
  const [view, setView] = useState<ViewName>("radar");
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [mapState, setMapState] = useState<RadarMap | null | "error">(null);
  const [claims, setClaims] = useState<readonly Claim[]>([]);
  const [claimsVersion, setClaimsVersion] = useState(0);
  const [panel, setPanel] = useState<"claim" | "impact" | "trace">("claim");
  const [commandOpen, setCommandOpen] = useState(false);
  const [tourOpen, setTourOpen] = useState(false);
  const [missionSeed, setMissionSeed] = useState<MissionSeed | null>(null);
  const seedCounter = useRef(0);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent): void {
      if (tourOpen) {
        return;
      }
      if ((event.metaKey || event.ctrlKey) && (event.key === "k" || event.key === "K")) {
        event.preventDefault();
        setCommandOpen((open) => !open);
        return;
      }
      if (event.metaKey || event.ctrlKey || event.altKey) {
        return;
      }
      const target = event.target;
      if (target instanceof HTMLElement && target.closest("input, textarea, select") !== null) {
        return;
      }
      if (event.shiftKey && (event.key === "t" || event.key === "T")) {
        event.preventDefault();
        setTourOpen(true);
      } else if (event.key === "i" || event.key === "I") {
        event.preventDefault();
        setPanel("impact");
      } else if (event.key === "t" || event.key === "T") {
        event.preventDefault();
        setPanel("trace");
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [tourOpen]);

  useEffect(() => {
    const root = document.documentElement;
    root.classList.toggle("dark", theme === "dark");
    persistTheme(theme);
  }, [theme]);

  useEffect(() => {
    let active = true;
    void request("/map", parseRepositoryMap).then(
      (payload) => {
        if (active) {
          setMapState(payload);
        }
      },
      () => {
        if (active) {
          setMapState("error");
        }
      },
    );
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    void request("/claims", parseClaims).then(
      (payload) => {
        if (active) {
          setClaims(payload);
        }
      },
      () => {
        if (active) {
          setClaims([]);
        }
      },
    );
    return () => {
      active = false;
    };
  }, [claimsVersion]);

  function handleCommand(command: Command): void {
    if (command.kind === "view") {
      setView(command.view);
    } else {
      seedCounter.current += 1;
      setMissionSeed({ intent: command.intent, token: seedCounter.current });
    }
    setCommandOpen(false);
  }

  function toggleLocale(): void {
    setLocale((current) => locales[(locales.indexOf(current) + 1) % locales.length] ?? current);
  }

  const staleNodeIds = useMemo(() => collectStaleNodeIds(claims), [claims]);

  const claimCounts = useMemo(() => {
    const counts: Record<ClaimTag, number> = { confirmed: 0, inferred: 0, unverified: 0 };
    for (const claim of claims) {
      counts[claim.tag] += 1;
    }
    return counts;
  }, [claims]);

  const selectedPath = useMemo(() => {
    if (selectedNodeId === null) {
      return null;
    }
    const map = mapState !== "error" ? mapState : null;
    const node = map?.nodes.find((candidate) => candidate.id === selectedNodeId);
    return node?.path ?? selectedNodeId;
  }, [mapState, selectedNodeId]);

  const navButton = (
    testId: string,
    active: boolean,
    label: string,
    onClick: () => void,
  ) => (
    <button
      aria-current={active ? "page" : undefined}
      className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${
        active
          ? "bg-sonda-accent font-medium text-white dark:text-sonda-on-accent"
          : "text-slate-600 hover:bg-sonda-green-50 hover:text-sonda-green-700 dark:text-slate-100 dark:hover:bg-sonda-surface dark:hover:text-sonda-green-300"
      }`}
      data-testid={testId}
      onClick={onClick}
      type="button"
    >
      {label}
    </button>
  );

  return (
    <div className="flex min-h-dvh bg-white text-slate-900 dark:bg-sonda-bg dark:text-white">
      <aside className="sticky top-0 flex h-dvh w-60 shrink-0 flex-col border-r border-slate-200 dark:border-sonda-line">
        <div className="flex items-center gap-2.5 px-5 py-5">
          <span
            aria-hidden="true"
            className="h-2.5 w-2.5 shrink-0 rounded-full bg-sonda-accent ring-4 ring-sonda-green-100 dark:ring-sonda-green-950"
          />
          <span className="text-lg font-semibold tracking-tight">{translate(locale, "app.title")}</span>
        </div>
        <nav
          aria-label={translate(locale, "panel.label")}
          className="flex flex-1 flex-col gap-1 overflow-y-auto px-3 py-2"
        >
          {navButton("view-radar", view === "radar", translate(locale, "radar.title"), () => {
            setView("radar");
          })}
          {navButton("view-table", view === "table", translate(locale, "table.title"), () => {
            setView("table");
          })}
          {navButton("view-evidence", panel === "claim", translate(locale, "evidence.title"), () => {
            setPanel("claim");
          })}
          {navButton("view-impact", panel === "impact", translate(locale, "impact.title"), () => {
            setPanel("impact");
          })}
          {navButton("view-trace", panel === "trace", translate(locale, "trace.title"), () => {
            setPanel("trace");
          })}
          {navButton("view-missions", false, translate(locale, "missions.title"), () => {
            document.getElementById("missions")?.scrollIntoView({ behavior: "smooth", block: "start" });
          })}
        </nav>
        <div className="flex items-center justify-between border-t border-slate-200 px-5 py-3 dark:border-sonda-line">
          <button
            aria-label={translate(locale, "language.label")}
            className="rounded-lg p-2 text-slate-500 transition-colors hover:bg-sonda-green-50 hover:text-sonda-green-700 dark:text-slate-100 dark:hover:bg-sonda-surface dark:hover:text-sonda-green-300"
            data-testid="locale-toggle"
            onClick={toggleLocale}
            title={translate(locale, LANGUAGE_KEY[locale])}
            type="button"
          >
            <GlobeIcon />
          </button>
          <button
            aria-label={translate(locale, "theme.label")}
            aria-pressed={theme === "dark"}
            className="rounded-lg p-2 text-slate-500 transition-colors hover:bg-sonda-green-50 hover:text-sonda-green-700 dark:text-slate-100 dark:hover:bg-sonda-surface dark:hover:text-sonda-green-300"
            data-testid="theme-toggle"
            onClick={() => {
              setTheme((current) => (current === "dark" ? "light" : "dark"));
            }}
            title={translate(locale, theme === "dark" ? "theme.dark" : "theme.light")}
            type="button"
          >
            {theme === "dark" ? <MoonIcon /> : <SunIcon />}
          </button>
        </div>
      </aside>
      <main className="min-w-0 flex-1">
        <div className="mx-auto flex max-w-6xl flex-col gap-5 px-4 py-6 sm:px-6">
          <header className="flex flex-col gap-3 border-b border-slate-200 pb-5 sm:flex-row sm:items-center sm:justify-between dark:border-sonda-line">
            <p className="max-w-md text-sm text-slate-500 dark:text-sonda-muted">
              {translate(locale, "app.tagline")}
            </p>
            <button
              aria-keyshortcuts="Shift+T"
              className="self-start rounded-full bg-sonda-accent px-4 py-1.5 text-sm font-medium text-white transition-colors hover:bg-sonda-green-600 dark:text-sonda-on-accent sm:self-auto"
              data-testid="tour-open"
              onClick={() => {
                setTourOpen(true);
              }}
              title={translate(locale, "tour.shortcut")}
              type="button"
            >
              {translate(locale, "tour.open")}
            </button>
          </header>
          <section
            aria-label={translate(locale, "counters.title")}
            className="grid grid-cols-2 gap-3 sm:grid-cols-3"
            data-testid="counters"
          >
            {(Object.keys(claimCounts) as ClaimTag[]).map((tag) => (
              <div className={`${CARD_CLASSES} px-4 py-3`} key={tag}>
                <p className="text-2xl font-semibold text-sonda-green-700 dark:text-sonda-green-300">
                  {claimCounts[tag]}
                </p>
                <p className="text-xs text-slate-500 dark:text-sonda-muted">
                  {translate(locale, COUNTER_KEYS[tag])}
                </p>
              </div>
            ))}
          </section>
          <div
            className={`grid items-start gap-5 ${
              view === "table" ? "grid-cols-1" : "lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]"
            }`}
          >
            <div className={`${CARD_CLASSES} p-4`}>
              <h2 className={HEADING_CLASSES}>
                {translate(locale, view === "radar" ? "radar.title" : "table.title")}
              </h2>
              {mapState === null ? (
                <p className="mt-2 text-sm text-slate-600 dark:text-slate-100" data-testid="map-loading">
                  {translate(locale, "app.loading")}
                </p>
              ) : null}
              {mapState === "error" ? (
                <p
                  className="mt-2 text-sm text-sonda-unrequested"
                  data-testid="map-error"
                  role="alert"
                >
                  {translate(locale, "radar.error")}
                </p>
              ) : null}
              {view === "radar" ? (
                <Radar
                  locale={locale}
                  map={mapState === "error" ? null : mapState}
                  onSelect={setSelectedNodeId}
                  staleNodeIds={staleNodeIds}
                />
              ) : (
                <TableView
                  locale={locale}
                  nodes={mapState !== null && mapState !== "error" ? mapState.nodes : []}
                  onSelect={setSelectedNodeId}
                  selectedNodeId={selectedNodeId}
                  staleNodeIds={staleNodeIds}
                />
              )}
            </div>
            <div
              className={`flex flex-col gap-5 ${
                view === "table" ? "lg:grid lg:grid-cols-2 lg:items-start" : ""
              }`}
            >
              {panel === "claim" ? (
                <EvidencePanel
                  locale={locale}
                  nodePath={selectedPath}
                  onVerified={() => {
                    setClaimsVersion((version) => version + 1);
                  }}
                />
              ) : null}
              {panel === "impact" ? <ImpactPanel locale={locale} target={selectedPath} /> : null}
              {panel === "trace" ? <FlightTrace entry={selectedPath} locale={locale} /> : null}
              <div id="missions">
                <MissionBoard
                  locale={locale}
                  renderDiff={(cases, casesRefusal) => (
                    <BehaviorDiff locale={locale} cases={cases} refusal={casesRefusal} />
                  )}
                  seed={missionSeed}
                />
              </div>
            </div>
          </div>
          {commandOpen ? (
            <CommandBar
              locale={locale}
              onClose={() => {
                setCommandOpen(false);
              }}
              onCommand={handleCommand}
            />
          ) : null}
          {tourOpen ? <Tour locale={locale} onClose={() => { setTourOpen(false); }} /> : null}
        </div>
      </main>
    </div>
  );
}
