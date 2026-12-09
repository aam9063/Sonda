import { useState } from "react";
import type { JSX } from "react";

import { Radar } from "./features/radar";
import { locales, translate } from "./i18n";
import type { Locale, TranslationKey } from "./i18n";

const LANGUAGE_KEY: Record<Locale, TranslationKey> = {
  en: "language.en",
  es: "language.es",
};

export function App(): JSX.Element {
  const [locale, setLocale] = useState<Locale>("es");

  return (
    <main className="flex min-h-dvh flex-col items-center justify-center gap-6 bg-slate-950 px-6 text-center text-slate-100">
      <h1 className="font-mono text-5xl tracking-tight text-cyan-300">
        {translate(locale, "app.title")}
      </h1>
      <p className="max-w-md text-balance text-slate-300">{translate(locale, "app.tagline")}</p>
      <p className="rounded-full border border-slate-800 px-4 py-1 font-mono text-xs text-slate-400">
        {translate(locale, "app.status")}
      </p>
      <div
        aria-label={translate(locale, "language.label")}
        className="flex gap-2"
        role="group"
      >
        {locales.map((option) => (
          <button
            key={option}
            aria-pressed={option === locale}
            className="rounded-md border border-slate-800 px-3 py-1 text-sm text-slate-300 transition-colors hover:border-cyan-400 hover:text-cyan-300 aria-pressed:border-cyan-400 aria-pressed:text-cyan-300"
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
      <div className="w-full max-w-2xl">
        <Radar locale={locale} />
      </div>
    </main>
  );
}
