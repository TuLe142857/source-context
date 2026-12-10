# frontend/ — agent guide

Web app of source-context: Vite + React 19 + TypeScript, Tailwind CSS v4, shadcn/ui (Radix),
TanStack Query, axios, React Router 7. It is being **rewritten** (theme light/dark, i18n vi/en, new design).

## Read first, in this order

1. [`../plans/frontend_rewrite_requirements.md`](../plans/frontend_rewrite_requirements.md) — **what** to build (screens, behaviour, decisions). Wins over the plan when they disagree.
2. [`../plans/frontend_rewrite_plan.md`](../plans/frontend_rewrite_plan.md) — **how**: stack changes, folder structure, theme, i18n, phases, and the current status (§9).
3. [`DESIGN.md`](DESIGN.md) — design rules: tokens, type, layout, components. Mandatory for any UI change.
4. [`design/README.md`](design/README.md) — the design snapshot (`design/canvas/*.dc.html`) and which artboard maps to which route. Open the matching artboard before building a screen and copy its spacing, states and copy (both `vi` and `en` strings are in its `dict()`).
5. Backend contract: `../backend/openapi/openapi.json` (generate types from it; never guess fields).

Coding rules shared with the other agents of this repo:

- @../.agents/rules/02-typescript-coding-rule.md
- @../.agents/rules/03-mcp.md

## Commands

Run from `frontend/`:

```bash
npm run dev      # Vite dev server (needs VITE_API_BASE_URL, see .env.example)
npm run lint     # ESLint (incl. no literal JSX text) + scripts/check-locales.ts + scripts/check-design.ts
npm run build    # tsc -b (app, tests, config) && vite build
npm test         # Vitest once: unit, screen and axe tests against MSW; `npm run test:watch` to watch
npm run format   # Prettier + prettier-plugin-tailwindcss (`format:check` to verify only)
npm run gen:api  # regenerate src/api/schema.d.ts from ../backend/openapi/openapi.json
```

Before finishing any change: `npm run lint && npm run build && npm test` must pass.
`backend/openapi/openapi.json` is git-ignored and only a local download: refresh it from the running backend first
(`curl -o ../backend/openapi/openapi.json http://localhost:8000/openapi.json`), then run `npm run gen:api` and commit
`src/api/schema.d.ts`. Never edit `schema.d.ts` by hand.
Tests live next to the code (`*.test.ts(x)`); mock the API with MSW via `@/test/server` and mount routes with `@/test/renderApp`.

## Non-negotiable rules

- **Design:** use only the semantic tokens from `src/styles/tokens.css` / `DESIGN.md`; no raw hex, no Tailwind palette colours, no new shadows. Build on `components/ui` + `components/patterns`; pages hold layout only.
- **Font:** JetBrains Mono for everything; body 13px / 1.6.
- **i18n:** no hard-coded user-facing strings; every key exists in both `vi` and `en`; default `en` on first visit (no browser detection), fallback `en`; API errors are shown through `errors:<code>`.
- **Theme:** light / dark / system, default system, stored in `localStorage` (`sc-theme`); language stored in `localStorage` (`sc-lang`). Neither is saved on the server.
- **State:** no Redux. Server state lives in TanStack Query; the current user comes from `useCurrentUserQuery`.
- **Forms:** react-hook-form + zod; validation messages are i18n keys; field errors render under the field, not as toasts.
- **Missing backend data:** build the UI with mock data and show the tag `requires BE API: <field>` next to the value (see `DESIGN.md` §6). List it in the requirements file §10 if it is new. Do not invent API fields in typed code — keep mocks in one clearly named place.
- **Accessibility:** icon-only buttons have `aria-label`; status = dot + text; dialogs trap focus and close on Esc.
- **Terms:** Workspace, Repository (= one tracked branch), Project (folder + language), Token / Personal Access Token. Never "API token".

## When the design changes

The canvas (https://claude.ai/artifact/Jfa8ZtZrAe9P83UcwefH5i) is the visual source of truth.
After it changes: re-export the artboards into `design/canvas/`, update the snapshot date in `design/README.md`,
and update `DESIGN.md` and `/_ds` in the same change.
