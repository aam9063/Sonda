import { useEffect, useRef, useState } from "react";
import type { JSX, KeyboardEvent as ReactKeyboardEvent, MouseEvent as ReactMouseEvent } from "react";

import { translate } from "../../i18n";
import type { Locale } from "../../i18n";
import { parseCommand } from "./command";
import type { Command } from "./command";

export interface CommandBarProps {
  locale: Locale;
  onClose: () => void;
  onCommand: (command: Command) => void;
}

function focusablesOf(container: HTMLDivElement): HTMLElement[] {
  return Array.from(
    container.querySelectorAll<HTMLElement>("input, button, a[href], [tabindex]:not([tabindex='-1'])"),
  );
}

/**
 * The palette the shell mounts only while it is open. Escape closes it, Tab
 * stays inside it, and closing returns the focus to whoever had it.
 */
export function CommandBar({ locale, onClose, onCommand }: CommandBarProps): JSX.Element {
  const [value, setValue] = useState("");
  const containerRef = useRef<HTMLDivElement | null>(null);
  const previousFocus = useRef<HTMLElement | null>(null);

  useEffect(() => {
    previousFocus.current =
      document.activeElement instanceof HTMLElement ? document.activeElement : null;
    containerRef.current?.querySelector("input")?.focus();
    return () => {
      previousFocus.current?.focus();
      previousFocus.current = null;
    };
  }, []);

  function dispatch(): void {
    const command = parseCommand(value);
    if (command === null) {
      return;
    }
    onCommand(command);
    onClose();
  }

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
      className="fixed inset-0 z-50 flex items-start justify-center bg-sonda-bg/60 pt-24"
      onClick={handleBackdropClick}
      onKeyDown={handleKeyDown}
    >
      <section
        aria-label={translate(locale, "commandbar.label")}
        aria-modal="true"
        className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-2 shadow-xl dark:border-sonda-line dark:bg-sonda-surface"
        data-testid="command-bar"
        ref={containerRef}
        role="dialog"
      >
        <form
          onSubmit={(event) => {
            event.preventDefault();
            dispatch();
          }}
        >
          <input
            aria-label={translate(locale, "commandbar.label")}
            className="w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-700 dark:border-sonda-line dark:bg-sonda-bg dark:text-white"
            data-testid="command-bar-input"
            onChange={(event) => {
              setValue(event.target.value);
            }}
            placeholder={translate(locale, "commandbar.placeholder")}
            value={value}
          />
        </form>
        <ul className="mt-2 space-y-1 text-xs text-slate-500 dark:text-sonda-muted">
          <li>
            <button
              className="rounded px-1 font-mono underline hover:text-sonda-green-700 dark:hover:text-sonda-green-300"
              data-testid="command-bar-hint-radar"
              onClick={() => {
                setValue("radar");
              }}
              type="button"
            >
              radar
            </button>{" "}
            <button
              className="rounded px-1 font-mono underline hover:text-sonda-green-700 dark:hover:text-sonda-green-300"
              data-testid="command-bar-hint-table"
              onClick={() => {
                setValue("table");
              }}
              type="button"
            >
              table
            </button>{" "}
            {translate(locale, "commandbar.hint.views")}
          </li>
          <li>{translate(locale, "commandbar.hint.mission")}</li>
        </ul>
      </section>
    </div>
  );
}
