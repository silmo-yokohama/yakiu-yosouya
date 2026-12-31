// 仕様: docs/development/quality.md#自動の検査
import astro from "eslint-plugin-astro";
import { defineConfig, globalIgnores } from "eslint/config";
import tseslint from "typescript-eslint";

export default defineConfig([
  ...tseslint.configs.strict,
  ...astro.configs.recommended,
  {
    rules: {
      // AI が書いた文も、外から来た文も、HTML として差し込まない（docs/design/architecture.md の ARC-guards）
      "astro/no-set-html-directive": "error",
    },
  },
  globalIgnores(["dist/**", ".astro/**", "batch/**"]),
]);
