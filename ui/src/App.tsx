import { useEffect, useMemo, useRef, useState } from "react";
import type { JSX } from "react";

import { parseClaims } from "./api/claims";
import type { Claim } from "./api/claims";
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
import { TableView, ViewToggle } from "./features/table-view";
import type { ViewName } from "./features/table-view";
import { locales, translate } from "./i18n";
import type { Locale, TranslationKey } from "./i18n";

const LANGUAGE_KEY: Record<Locale, TranslationKey> = {
  en: "language.en",
  es: "language.es",
};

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

  const staleNodeIds = useMemo(() => collectStaleNodeIds(claims), [claims]);

  const selectedPath = useMemo(() => {
    if (selectedNodeId === null) {
      return null;
    }
    const map = mapState !== "error" ? mapState : null;
    const node = map?.nodes.find((candidate) => candidate.id === selectedNodeId);
    return node?.path ?? selectedNodeId;
  }, [mapState, selectedNodeId]);

  return (
    <main className="min-h-dvh bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      <div className="mx-auto flex max-w-6xl flex-col gap-6 px-6 py-8">
        <header className="flex flex-col items-center gap-4 text-center">
          <h1 className="font-mono text-5xl tracking-tight text-cyan-700 dark:text-cyan-300">
            {translate(locale, "app.title")}
          </h1>
          <p className="max-w-md text-balance text-slate-600 dark:text-slate-300">
            {translate(locale, "app.tagline")}
          </p>
          <p className="rounded-full border border-slate-300 px-4 py-1 font-mono text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">
            {translate(locale, "app.status")}
          </p>
          <div className="flex flex-wrap items-center justify-center gap-3">
            <div
              aria-label={translate(locale, "language.label")}
              className="flex gap-2"
              role="group"
            >
              {locales.map((option) => (
                <button
                  key={option}
                  aria-pressed={option === locale}
                  className="rounded-md border border-slate-300 px-3 py-1 text-sm text-slate-700 transition-colors hover:border-cyan-400 hover:text-cyan-700 aria-pressed:border-cyan-400 aria-pressed:text-cyan-700 dark:border-slate-700 dark:text-slate-300 dark:hover:text-cyan-300 dark:aria-pressed:text-cyan-300"
                  data-testid={`locale-${option}`}
                  onClick={() => {
                    setLocale(option);
                  }}
                  type="button"
                >
                  {translate(locale, LANGUAGE_KEY[option])}
                </button>
              ))}
            </div>
            <ViewToggle locale={locale} onChange={setView} value={view} />
            <button
              aria-keyshortcuts="Shift+T"
              className="rounded-md border border-slate-300 px-3 py-1 text-sm text-slate-700 transition-colors hover:border-cyan-400 hover:text-cyan-700 dark:border-slate-700 dark:text-slate-300 dark:hover:text-cyan-300"
              data-testid="tour-open"
              onClick={() => {
                setTourOpen(true);
              }}
              title={translate(locale, "tour.shortcut")}
              type="button"
            >
              {translate(locale, "tour.open")}
            </button>
            <button
              aria-label={translate(locale, "theme.label")}
              aria-pressed={theme === "dark"}
              className="rounded-md border border-slate-300 px-3 py-1 text-sm text-slate-700 transition-colors hover:border-cyan-400 hover:text-cyan-700 dark:border-slate-700 dark:text-slate-300 dark:hover:text-cyan-300"
              data-testid="theme-toggle"
              onClick={() => {
                setTheme((current) => (current === "dark" ? "light" : "dark"));
              }}
              type="button"
            >
              <span aria-hidden="true">{theme === "dark" ? "☾" : "☀"}</span>{" "}
              {translate(locale, theme === "dark" ? "theme.dark" : "theme.light")}
            </button>
          </div>
        </header>
        <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
          <div className="flex flex-col items-center gap-4">
            {mapState === null ? (
              <p className="text-sm text-slate-600 dark:text-slate-300" data-testid="map-loading">
                {translate(locale, "app.loading")}
              </p>
            ) : null}
            {mapState === "error" ? (
              <p
                className="text-sm text-sonda-unrequested"
                data-testid="map-error"
                role="alert"
              >
                {translate(locale, "radar.error")}
              </p>
            ) : null}
            {view === "radar" ? (
              <div className="w-full max-w-2xl">
                <Radar
                  locale={locale}
                  map={mapState === "error" ? null : mapState}
                  onSelect={setSelectedNodeId}
                  staleNodeIds={staleNodeIds}
                />
              </div>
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
          <div className="flex flex-col gap-3">
            <div className="flex gap-2" role="group" aria-label={translate(locale, "impact.title")}>
              <button
                aria-pressed={panel === "claim"}
                className="rounded border border-slate-300 px-2 py-1 text-xs text-slate-700 aria-pressed:border-cyan-600 dark:border-slate-700 dark:text-slate-200"
                data-testid="view-evidence"
                onClick={() => {
                  setPanel("claim");
                }}
                type="button"
              >
                {translate(locale, "evidence.title")}
              </button>
              <button
                aria-pressed={panel === "impact"}
                className="rounded border border-slate-300 px-2 py-1 text-xs text-slate-700 aria-pressed:border-cyan-600 dark:border-slate-700 dark:text-slate-200"
                data-testid="view-impact"
                onClick={() => {
                  setPanel("impact");
                }}
                type="button"
              >
                {translate(locale, "impact.title")}
              </button>
              <button
                aria-pressed={panel === "trace"}
                className="rounded border border-slate-300 px-2 py-1 text-xs text-slate-700 aria-pressed:border-cyan-600 dark:border-slate-700 dark:text-slate-200"
                data-testid="view-trace"
                onClick={() => {
                  setPanel("trace");
                }}
                type="button"
              >
                {translate(locale, "trace.title")}
              </button>
            </div>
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
          </div>
        </div>
        <MissionBoard
          locale={locale}
          renderDiff={(cases, casesRefusal) => (
            <BehaviorDiff locale={locale} cases={cases} refusal={casesRefusal} />
          )}
          seed={missionSeed}
        />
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
  );
}
