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
import { TableView, ViewToggle } from "./features/table-view";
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

  const panelButton = (name: "claim" | "impact" | "trace", label: string, testId: string) => (
    <button
      aria-pressed={panel === name}
      className="rounded-full px-3 py-1 text-sm transition-colors aria-pressed:bg-sonda-accent aria-pressed:font-medium aria-pressed:text-white dark:aria-pressed:text-sonda-on-accent hover:text-sonda-green-700 dark:hover:text-sonda-green-300"
      data-testid={testId}
      onClick={() => {
        setPanel(name);
      }}
      type="button"
    >
      {label}
    </button>
  );

  return (
    <div className="min-h-dvh bg-white text-slate-900 dark:bg-sonda-bg dark:text-white">
      <div className="mx-auto flex max-w-6xl flex-col gap-5 px-4 py-6 sm:px-6">
        <header className="flex flex-col gap-4 border-b border-slate-200 pb-5 sm:flex-row sm:items-center sm:justify-between dark:border-sonda-line">
          <div className="flex items-center gap-3">
            <span
              aria-hidden="true"
              className="h-2.5 w-2.5 shrink-0 rounded-full bg-sonda-accent ring-4 ring-sonda-green-100 dark:ring-sonda-green-950"
            />
            <div>
              <h1 className="text-xl font-semibold tracking-tight">{translate(locale, "app.title")}</h1>
              <p className="text-sm text-slate-500 dark:text-sonda-muted">
                {translate(locale, "app.tagline")}
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div
              aria-label={translate(locale, "language.label")}
              className="flex gap-1"
              role="group"
            >
              {locales.map((option) => (
                <button
                  key={option}
                  aria-pressed={option === locale}
                  className="rounded-full border border-slate-300 px-3 py-1.5 text-sm text-slate-700 transition-colors hover:border-sonda-accent hover:text-sonda-green-700 aria-pressed:border-sonda-accent aria-pressed:text-sonda-green-700 dark:border-sonda-line dark:text-slate-100 dark:hover:text-sonda-green-300 dark:aria-pressed:text-sonda-green-300"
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
              className="rounded-full bg-sonda-accent px-4 py-1.5 text-sm font-medium text-white transition-colors hover:bg-sonda-green-600 dark:text-sonda-on-accent"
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
              className="rounded-full border border-slate-300 px-3 py-1.5 text-sm text-slate-700 transition-colors hover:border-sonda-accent hover:text-sonda-green-700 dark:border-sonda-line dark:text-slate-100 dark:hover:text-sonda-green-300"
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
        <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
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
          <div className="flex flex-col gap-5">
            <div
              aria-label={translate(locale, "panel.label")}
              className="flex gap-1 self-start rounded-full border border-slate-200 bg-white p-1 dark:border-sonda-line dark:bg-sonda-surface"
              role="group"
            >
              {panelButton("claim", translate(locale, "evidence.title"), "view-evidence")}
              {panelButton("impact", translate(locale, "impact.title"), "view-impact")}
              {panelButton("trace", translate(locale, "trace.title"), "view-trace")}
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
            <MissionBoard
              locale={locale}
              renderDiff={(cases, casesRefusal) => (
                <BehaviorDiff locale={locale} cases={cases} refusal={casesRefusal} />
              )}
              seed={missionSeed}
            />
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
    </div>
  );
}
