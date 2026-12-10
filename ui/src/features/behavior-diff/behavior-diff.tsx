import type { JSX } from "react";

import type { BehaviorCase, CaseOutcome } from "../../api/missions";
import { translate } from "../../i18n";
import type { Locale, TranslationKey } from "../../i18n";
import { caseVerdict } from "./model";
import type { CaseVerdict } from "./model";

export interface BehaviorDiffProps {
  locale: Locale;
  cases: readonly BehaviorCase[];
}

const COLUMN_KEYS: TranslationKey[] = [
  "behavior_diff.column.test",
  "behavior_diff.column.before",
  "behavior_diff.column.after",
  "behavior_diff.column.verdict",
];

const VERDICT_KEYS: Record<CaseVerdict, TranslationKey> = {
  unchanged: "behavior_diff.verdict.unchanged",
  requested: "behavior_diff.verdict.requested",
  unrequested: "behavior_diff.verdict.unrequested",
};

const LEGEND_KEYS: Record<CaseVerdict, TranslationKey> = {
  unchanged: "behavior_diff.legend.unchanged",
  requested: "behavior_diff.legend.requested",
  unrequested: "behavior_diff.legend.unrequested",
};

const OUTCOME_KEYS: Record<CaseOutcome, TranslationKey> = {
  passed: "behavior_diff.outcome.passed",
  failed: "behavior_diff.outcome.failed",
  skipped: "behavior_diff.outcome.skipped",
  missing: "behavior_diff.outcome.missing",
};

const VERDICT_ORDER: readonly CaseVerdict[] = ["unchanged", "requested", "unrequested"];

/** Colour never alone: every verdict pairs an icon with its text label. */
const VERDICT_ICONS: Record<CaseVerdict, string> = {
  unchanged: "●",
  requested: "→",
  unrequested: "⚠",
};

const VERDICT_CLASSES: Record<CaseVerdict, string> = {
  unchanged: "text-emerald-700 dark:text-emerald-300",
  requested: "text-amber-600 dark:text-amber-400",
  unrequested: "text-rose-600 dark:text-rose-400",
};

/** The table of per-test cases of S9, with its legend and honest empty state. */
export function BehaviorDiff({ locale, cases }: BehaviorDiffProps): JSX.Element {
  const title = translate(locale, "behavior_diff.title");
  if (cases.length === 0) {
    return (
      <section aria-label={title} data-testid="behavior-diff">
        <h3 className="text-sm font-semibold text-slate-700 dark:text-slate-200">{title}</h3>
        <p
          className="mt-2 text-xs text-slate-500 dark:text-slate-400"
          data-testid="behavior-diff-empty"
        >
          {translate(locale, "behavior_diff.empty")}
        </p>
      </section>
    );
  }
  return (
    <section aria-label={title} data-testid="behavior-diff">
      <h3 className="text-sm font-semibold text-slate-700 dark:text-slate-200">{title}</h3>
      <div className="mt-2 w-full overflow-x-auto">
        <table className="w-full border-collapse text-xs">
          <caption className="sr-only">{title}</caption>
          <thead>
            <tr>
              {COLUMN_KEYS.map((key) => (
                <th
                  className="border-b border-slate-300 px-2 py-1 text-left font-mono text-slate-600 dark:border-slate-700 dark:text-slate-400"
                  key={key}
                  scope="col"
                >
                  {translate(locale, key)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {cases.map((behaviorCase) => {
              const verdict = caseVerdict(behaviorCase);
              return (
                <tr data-testid="behavior-diff-row" data-verdict={verdict} key={behaviorCase.test}>
                  <td
                    className="px-2 py-1 font-mono text-slate-700 dark:text-slate-200"
                    data-testid="behavior-diff-test"
                  >
                    {behaviorCase.test}
                  </td>
                  <td className="px-2 py-1" data-testid="behavior-diff-before">
                    {translate(locale, OUTCOME_KEYS[behaviorCase.before])}
                  </td>
                  <td className="px-2 py-1" data-testid="behavior-diff-after">
                    {translate(locale, OUTCOME_KEYS[behaviorCase.after])}
                  </td>
                  <td
                    className={`whitespace-nowrap px-2 py-1 ${VERDICT_CLASSES[verdict]}`}
                    data-testid="behavior-diff-verdict"
                  >
                    <span aria-hidden="true">{VERDICT_ICONS[verdict]}</span>{" "}
                    {translate(locale, VERDICT_KEYS[verdict])}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <ul className="mt-2 space-y-0.5" data-testid="behavior-diff-legend">
        {VERDICT_ORDER.map((verdict) => (
          <li className={`text-xs ${VERDICT_CLASSES[verdict]}`} key={verdict}>
            <span aria-hidden="true">{VERDICT_ICONS[verdict]}</span>{" "}
            {translate(locale, LEGEND_KEYS[verdict])}
          </li>
        ))}
        <li className="text-xs text-slate-500 dark:text-slate-400">
          {translate(locale, "behavior_diff.legend.heuristic")}
        </li>
      </ul>
    </section>
  );
}
