import js from '@eslint/js';
import globals from 'globals';
import reactHooks from 'eslint-plugin-react-hooks';
import reactRefresh from 'eslint-plugin-react-refresh';
import tseslint from 'typescript-eslint';
import i18next from 'eslint-plugin-i18next';
import { defineConfig, globalIgnores } from 'eslint/config';

export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      js.configs.recommended,
      tseslint.configs.recommended,
      reactHooks.configs.flat.recommended,
      reactRefresh.configs.vite,
    ],
    languageOptions: {
      globals: globals.browser,
    },
    rules: {
      // `_`-prefixed params are the convention for intentionally-unused args
      // (e.g. template stub API functions matching a future real signature).
      '@typescript-eslint/no-unused-vars': [
        'error',
        { argsIgnorePattern: '^_', varsIgnorePattern: '^_' },
      ],
    },
  },
  {
    // No hard-coded user-facing text in JSX: every string goes through t() (DESIGN.md §7).
    // Tests and the dev-only style guide (/_ds, English like its canvas artboard) are exempt.
    files: ['src/**/*.tsx'],
    ignores: ['src/**/*.test.tsx', 'src/test/**', 'src/dev/**'],
    plugins: { i18next },
    rules: {
      'i18next/no-literal-string': [
        'error',
        {
          mode: 'jsx-text-only',
          // Punctuation, ALL-CAPS codes, product names and the "sc" logo mark: never translated.
          words: {
            exclude: [
              '[0-9!-/:-@[-`{-~·…—–→←]+',
              '[A-Z_-]+',
              'Claude Code',
              'Antigravity',
              'Codex',
              'sc',
            ],
          },
        },
      ],
    },
  },
  {
    // shadcn/ui primitives intentionally co-export variant helpers (e.g.
    // buttonVariants) alongside the component — upstream convention, not
    // something to restructure.
    files: ['src/components/ui/**/*.{ts,tsx}'],
    rules: {
      'react-refresh/only-export-components': 'off',
    },
  },
]);
