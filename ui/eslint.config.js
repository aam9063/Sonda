import { readdirSync } from "node:fs";

import js from "@eslint/js";
import importX from "eslint-plugin-import-x";
import react from "eslint-plugin-react";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

const FEATURE_ZONE_MESSAGE =
  "Features never import each other; compose them in the shell or extract shared code.";

const nodeResolver = importX.createNodeResolver({
  extensions: [".ts", ".tsx", ".js", ".jsx"],
});

function featureDirectories() {
  const directory = new URL("./src/features", import.meta.url);
  let entries;
  try {
    entries = readdirSync(directory, { withFileTypes: true });
  } catch {
    return [];
  }
  return entries.filter((entry) => entry.isDirectory()).map((entry) => entry.name);
}

function featureIsolationZones() {
  const names = featureDirectories();
  if (names.length < 2) {
    return [];
  }
  return names.map((name) => ({
    target: `./src/features/${name}`,
    from: names.filter((other) => other !== name).map((other) => `./src/features/${other}`),
    message: FEATURE_ZONE_MESSAGE,
  }));
}

const LAYER_ZONES = [
  {
    target: "./src/api",
    from: "./src/features",
    message: "The API layer must not depend on UI features.",
  },
  {
    target: "./src/i18n",
    from: "./src/features",
    message: "Translations must not depend on UI features.",
  },
];

export default tseslint.config(
  {
    ignores: ["dist/**", "node_modules/**", "coverage/**", "e2e/artifacts/**"],
  },
  {
    files: ["**/*.js"],
    ...js.configs.recommended,
    languageOptions: { globals: { ...globals.node } },
  },
  {
    files: ["**/*.{ts,tsx}"],
    extends: [...tseslint.configs.strictTypeChecked],
    languageOptions: {
      globals: { ...globals.browser },
      parserOptions: {
        projectService: true,
        tsconfigRootDir: import.meta.dirname,
      },
    },
    plugins: {
      "import-x": importX,
      react,
      "react-hooks": reactHooks,
    },
    settings: {
      react: { version: "detect" },
      "import-x/resolver-next": [nodeResolver],
    },
    rules: {
      ...react.configs.recommended.rules,
      ...reactHooks.configs.recommended.rules,
      "no-undef": "off",
      "react/react-in-jsx-scope": "off",
      "react/no-danger": "error",
      "@typescript-eslint/no-explicit-any": "error",
      "@typescript-eslint/ban-ts-comment": "error",
      "@typescript-eslint/no-non-null-assertion": "error",
      "no-restricted-globals": [
        "error",
        {
          name: "fetch",
          message: "Call the engine through src/api/client.ts, never with a raw fetch.",
        },
      ],
      "import-x/no-restricted-paths": [
        "error",
        { zones: [...LAYER_ZONES, ...featureIsolationZones()] },
      ],
    },
  },
  {
    files: ["src/api/**/*.ts"],
    rules: { "no-restricted-globals": "off" },
  },
);
