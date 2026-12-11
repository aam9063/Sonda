import { useCallback, useEffect, useRef, useState } from "react";
import type { JSX, ReactNode, SyntheticEvent } from "react";

import { approveMission, discardMission, startMission, streamMissionEvents } from "../../api/missions";
import type {
  BehaviorCase,
  BehaviorDiffRefusal,
  Mission,
  MissionState,
  MissionStepName,
  MissionStepStatus,
} from "../../api/missions";
import { ApiError } from "../../api/client";
import { translate } from "../../i18n";
import type { Locale, TranslationKey } from "../../i18n";
import {
  advanceMissionState,
  applyEvent,
  editorUri,
  hasActiveStep,
  initialStepStates,
  isTerminal,
  MISSION_STEPS,
  shouldCloseStream,
} from "./model";
import type { StepStates } from "./model";

/** One command bar hand-off: an intent plus a token that makes it unique. */
export interface MissionSeed {
  readonly intent: string;
  readonly token: number;
}

export interface MissionBoardProps {
  locale: Locale;
  seed: MissionSeed | null;
  /**
   * Slot the shell fills with the behaviour diff section of S9: features never
   * import each other, so the board hands the data over and keeps the timing.
   * It is called when the diff can exist, with the cases of the mission payload
   * and the table's refusal when the engine refused it (null otherwise): a
   * refusal must reach the shell so the refused state renders instead of the
   * empty state or a table.
   */
  renderDiff?: (
    cases: readonly BehaviorCase[],
    casesRefusal: BehaviorDiffRefusal | null,
  ) => ReactNode;
}

const STEP_NAME_KEYS: Record<MissionStepName, TranslationKey> = {
  locating: "missions.step.locating",
  impact: "missions.step.impact",
  net: "missions.step.net",
  proposal: "missions.step.proposal",
  behavior_diff: "missions.step.behavior_diff",
  receipt: "missions.step.receipt",
};

const STEP_STATUS_KEYS: Record<MissionStepStatus, TranslationKey> = {
  pending: "missions.state.pending",
  running: "missions.state.running",
  passed: "missions.state.passed",
  failed: "missions.state.failed",
  waiting_approval: "missions.state.waiting",
};

/** Colour never alone: every state pairs an icon with its text label. */
const STEP_STATUS_ICONS: Record<MissionStepStatus, string> = {
  pending: "○",
  running: "◐",
  passed: "●",
  failed: "✗",
  waiting_approval: "◆",
};

const STEP_STATUS_CLASSES: Record<MissionStepStatus, string> = {
  pending: "text-slate-500 dark:text-sonda-muted",
  running: "text-sonda-green-700 dark:text-sonda-green-300",
  passed: "text-sonda-green-700 dark:text-sonda-green-300",
  failed: "text-rose-600 dark:text-rose-400",
  waiting_approval: "text-amber-600 dark:text-amber-400",
};

function missionErrorText(error: unknown): string {
  return error instanceof ApiError ? error.message : String(error);
}

export function MissionBoard({ locale, seed, renderDiff }: MissionBoardProps): JSX.Element {
  const [intent, setIntent] = useState("");
  const [mission, setMission] = useState<Mission | null>(null);
  const [steps, setSteps] = useState<StepStates>(initialStepStates);
  const [missionState, setMissionState] = useState<MissionState | null>(null);
  const [streamOpen, setStreamOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const closeStream = useRef<(() => void) | null>(null);
  const lastSeedToken = useRef<number | null>(null);
  const stepsRef = useRef<StepStates>(initialStepStates());

  const openStream = useCallback(
    (missionId: string): void => {
      closeStream.current?.();
      closeStream.current = streamMissionEvents(missionId, {
        onEvent: (event) => {
          const next = applyEvent(stepsRef.current, event);
          stepsRef.current = next;
          setSteps(next);
          // The POST's mission state is the floor: an event, replayed or
          // arriving, can move the state forward but never overwrite a
          // terminal one the engine already declared.
          setMissionState((current) => advanceMissionState(current, event.state));
          // The stream closes only when the engine has finished the mission:
          // a stopped or discarded state, or an accepted mission whose receipt
          // step already finished. Closing on the mere absence of a running
          // step would lose the rest of the replay between two events.
          if (shouldCloseStream(event.state, next)) {
            closeStream.current?.();
            closeStream.current = null;
            setStreamOpen(false);
          }
        },
        onError: () => {
          closeStream.current?.();
          closeStream.current = null;
          setStreamOpen(false);
          setError(translate(locale, "missions.stream-error"));
        },
      });
      setStreamOpen(true);
    },
    [locale],
  );

  const begin = useCallback(
    (value: string): void => {
      const text = value.trim();
      if (text === "") {
        setError(translate(locale, "missions.empty-intent"));
        return;
      }
      closeStream.current?.();
      closeStream.current = null;
      stepsRef.current = initialStepStates();
      setSteps(initialStepStates());
      setMissionState(null);
      setStreamOpen(false);
      setMission(null);
      setError(null);
      void startMission(text, "receipt").then(
        (started) => {
          setMission(started);
          setMissionState(started.state);
          openStream(started.id);
        },
        (failure: unknown) => {
          setError(missionErrorText(failure));
        },
      );
    },
    [locale, openStream],
  );

  useEffect(() => {
    if (seed === null || lastSeedToken.current === seed.token) {
      return;
    }
    lastSeedToken.current = seed.token;
    setIntent(seed.intent);
    begin(seed.intent);
  }, [seed, begin]);

  const active = hasActiveStep(steps);
  const terminal = missionState !== null && isTerminal(missionState);
  const running = streamOpen && active && !terminal;
  // The diff exists once the engine produced its cases: the step finished, or
  // the mission payload already arrived at the receipt carrying them.
  const showDiff =
    renderDiff !== undefined &&
    (missionState === "receipt" ||
      steps["behavior_diff"] === "passed" ||
      steps["behavior_diff"] === "failed");

  useEffect(
    () => () => {
      closeStream.current?.();
    },
    [],
  );

  function handleSubmit(event: SyntheticEvent<HTMLFormElement>): void {
    event.preventDefault();
    begin(intent);
  }

  function handleApprove(): void {
    if (mission === null) {
      return;
    }
    setError(null);
    void approveMission(mission.id).then(
      (updated) => {
        setMission(updated);
        setMissionState(updated.state);
      },
      (failure: unknown) => {
        setError(missionErrorText(failure));
      },
    );
  }

  function handleDiscard(): void {
    if (mission === null) {
      return;
    }
    setError(null);
    void discardMission(mission.id).then(
      (updated) => {
        setMission(updated);
        setMissionState(updated.state);
      },
      (failure: unknown) => {
        setError(missionErrorText(failure));
      },
    );
  }

  const editor = mission === null ? null : editorUri(mission.worktree);

  return (
    <section
      aria-label={translate(locale, "missions.title")}
      className="rounded-2xl border border-slate-200 bg-white p-4 dark:border-sonda-line dark:bg-sonda-surface"
      data-testid="mission-board"
    >
      <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-sonda-muted">
        {translate(locale, "missions.title")}
      </h2>
      {mission === null ? (
        <p className="mt-2 text-xs text-slate-500 dark:text-sonda-muted" data-testid="mission-empty">
          {translate(locale, "missions.empty")}
        </p>
      ) : null}
      <form className="mt-2 flex gap-2" onSubmit={handleSubmit}>
        <input
          aria-label={translate(locale, "missions.intent-label")}
          className="min-w-0 flex-1 rounded-md border border-slate-300 px-2 py-1 text-sm text-slate-700 dark:border-sonda-line dark:bg-sonda-surface dark:text-white"
          data-testid="mission-intent"
          onChange={(event) => {
            setIntent(event.target.value);
          }}
          placeholder={translate(locale, "missions.intent-placeholder")}
          value={intent}
        />
        <button
          className="rounded-md border border-slate-300 px-3 py-1 text-sm text-slate-700 transition-colors hover:border-sonda-green-400 hover:text-sonda-green-700 disabled:cursor-not-allowed disabled:opacity-50 dark:border-sonda-line dark:text-slate-100 dark:hover:text-sonda-green-300"
          data-testid="mission-start"
          disabled={intent.trim() === ""}
          type="submit"
        >
          {translate(locale, "missions.start")}
        </button>
      </form>
      {mission !== null ? (
        <div className="mt-3">
          <ol className="space-y-1">
            {MISSION_STEPS.map((name) => {
              const status = steps[name];
              return (
                <li
                  className="flex items-center justify-between gap-2 rounded border border-slate-200 px-2 py-1 text-xs dark:border-sonda-line"
                  data-state={status}
                  data-step-name={name}
                  data-testid="mission-step"
                  key={name}
                >
                  <span
                    className="font-mono text-slate-700 dark:text-white"
                    data-testid="mission-step-name"
                  >
                    {translate(locale, STEP_NAME_KEYS[name])}
                  </span>
                  <span
                    className={STEP_STATUS_CLASSES[status]}
                    data-testid="mission-step-state"
                  >
                    <span aria-hidden="true">{STEP_STATUS_ICONS[status]}</span>{" "}
                    {translate(locale, STEP_STATUS_KEYS[status])}
                  </span>
                </li>
              );
            })}
          </ol>
          {running ? (
            <p className="mt-2 text-xs text-sonda-green-700 dark:text-sonda-green-300" data-testid="mission-state">
              <span aria-hidden="true">◐</span> {translate(locale, "missions.running")}
            </p>
          ) : null}
          {terminal && missionState === "stopped" && mission.stopReason !== null ? (
            <p
              className="mt-2 text-xs text-rose-600 dark:text-rose-400"
              data-testid="mission-stop-reason"
            >
              <span aria-hidden="true">✗</span> {translate(locale, "missions.stop-reason")}:{" "}
              {mission.stopReason}
            </p>
          ) : null}
          {terminal && missionState === "discarded" ? (
            <p className="mt-2 text-xs text-amber-600 dark:text-amber-400" data-testid="mission-state">
              <span aria-hidden="true">○</span> {translate(locale, "missions.state.discarded")}
            </p>
          ) : null}
          {mission.receiptPath !== null ? (
            <p
              className="mt-2 text-xs text-sonda-green-700 dark:text-sonda-green-300"
              data-testid="mission-receipt"
            >
              <span aria-hidden="true">●</span> {translate(locale, "missions.receipt")}:{" "}
              {mission.receiptPath}
            </p>
          ) : null}
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <button
              className="rounded-md border border-slate-300 px-3 py-1 text-xs text-slate-700 transition-colors hover:border-sonda-green-400 hover:text-sonda-green-700 disabled:cursor-not-allowed disabled:opacity-50 dark:border-sonda-line dark:text-slate-100 dark:hover:text-sonda-green-300"
              data-testid="mission-approve"
              disabled={steps["proposal"] !== "waiting_approval"}
              onClick={handleApprove}
              type="button"
            >
              {translate(locale, "missions.approve")}
            </button>
            <button
              className="rounded-md border border-slate-300 px-3 py-1 text-xs text-slate-700 transition-colors hover:border-rose-400 hover:text-rose-700 disabled:cursor-not-allowed disabled:opacity-50 dark:border-sonda-line dark:text-slate-100 dark:hover:text-rose-300"
              data-testid="mission-discard"
              disabled={terminal}
              onClick={handleDiscard}
              type="button"
            >
              {translate(locale, "missions.discard")}
            </button>
            {editor !== null ? (
              <a
                className="text-xs text-sonda-green-700 underline dark:text-sonda-green-300"
                data-testid="mission-open-editor"
                href={editor}
              >
                {translate(locale, "missions.open-editor")}
              </a>
            ) : null}
          </div>
          {showDiff ? (
            <div className="mt-3" data-testid="mission-diff">
              {renderDiff(mission.cases, mission.casesRefusal)}
            </div>
          ) : null}
        </div>
      ) : null}
      {error !== null ? (
        <p
          className="mt-2 text-xs text-rose-600 dark:text-rose-400"
          data-testid="mission-error"
          role="alert"
        >
          {error}
        </p>
      ) : null}
    </section>
  );
}
