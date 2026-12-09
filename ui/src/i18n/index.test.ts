import { describe, expect, it } from "vitest";

import en from "./en.json";
import es from "./es.json";
import { locales, translate } from "./index";

describe("i18n", () => {
  it("keeps the same keys in every locale", () => {
    expect(Object.keys(es).sort()).toEqual(Object.keys(en).sort());
  });

  it("translates every key in every locale without an empty string", () => {
    for (const locale of locales) {
      for (const key of Object.keys(en) as (keyof typeof en)[]) {
        expect(translate(locale, key).trim()).not.toBe("");
      }
    }
  });

  it("returns the Spanish string for the Spanish locale", () => {
    expect(translate("es", "language.label")).toBe("Idioma");
    expect(translate("en", "language.label")).toBe("Language");
  });
});
