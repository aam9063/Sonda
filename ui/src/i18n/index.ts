import en from "./en.json";
import es from "./es.json";

export const locales = ["en", "es"] as const;

export type Locale = (typeof locales)[number];

export type Dictionary = typeof en;

export type TranslationKey = keyof Dictionary;

const dictionaries: Record<Locale, Dictionary> = { en, es };

/** Look up one translated string. Keys exist in every locale by test. */
export function translate(locale: Locale, key: TranslationKey): string {
  return dictionaries[locale][key];
}
