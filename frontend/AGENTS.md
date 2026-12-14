# frontend/ — agent guide

The one rule file for every coding agent and developer working in `frontend/`
(Claude Code reads it through `CLAUDE.md`; Codex, Cursor, Copilot and others read it directly).
Keep it the single source: change the rules here, not in a copy.

Web app of source-context: Vite + React 19 + TypeScript 6, Tailwind CSS v4, shadcn/ui (Radix),
TanStack Query, axios, React Router 7, i18next (vi / en), react-hook-form + zod, Vitest + MSW.
The frontend is not the focus of the project: keep it simple, good-looking and a thin client of the backend API.

## Read first

1. The repository-wide rules in [`../AGENTS.md`](../AGENTS.md).
2. [`DESIGN.md`](DESIGN.md) — **the** design standard: tokens, type, layout, components. Mandatory for any UI change.
   `/_ds` (dev only) shows every token and component in both themes.
3. [`README.md`](README.md) — how the app works, the screens, the workflow, and what the backend does not return yet (§9).
4. Backend contract: [`openapi.json`](openapi.json), turned into `src/api/schema.d.ts` by `npm run gen:api`. Never guess fields.
5. Optional reference: [`design/`](design/README.md) holds a read-only snapshot of the original design canvas
   (markup, spacing and `vi`/`en` copy per screen). Useful for screens that still show mock data; it is not a standard
   and is not kept in sync.

## Commands

Run from `frontend/`. Package manager: **npm only** (`package-lock.json`).

```bash
npm run dev           # Vite dev server on :5173 (needs VITE_API_BASE_URL, see "Environment")
npm run lint          # ESLint (incl. no literal JSX text) + scripts/check-locales.ts + scripts/check-design.ts
npm run build         # tsc -b (app, tests, config) && vite build
npm test              # Vitest once: unit, screen and axe tests against MSW (`npm run test:watch` to watch)
npm run format        # Prettier + prettier-plugin-tailwindcss (`npm run format:check` to verify only)
npm run gen:api       # regenerate src/api/schema.d.ts from openapi.json
```

Before finishing any change: `npm run lint && npm run build && npm test` must pass.
Format with Prettier; never hand-sort Tailwind classes.

## Environment

The only variable is `VITE_API_BASE_URL`: the absolute API URL including `/api/v1`, baked in at build time.
The MCP URL on the Tokens page is derived from it (`/api/v1` → `/mcp/v1`).

- Local `npm run dev`: `cp .env.example .env.local` (git-ignored).
- Docker dev stack: set by `../docker-compose.dev.yml`.
- Production (Vercel): set in the Vercel project's environment variables; `../.github/workflows/deploy-fe.yml` pulls them.

Auth uses HttpOnly cookies, so the backend must allow the frontend origin in CORS with credentials.

## Layout

```
src/
├── app/            providers, route table (routes.tsx), layouts (app, auth, settings), route error page
├── api/            http.ts (axios client: envelope, refresh, errors), <resource>.api.ts,
│                   types/<resource>.ts (aliases of schema.d.ts), schema.d.ts (generated)
├── components/
│   ├── ui/         primitives (shadcn, restyled with the tokens)
│   └── patterns/   shared blocks: PageHeader, FormField, TabNav, EmptyState, BeApiTag …
├── features/<f>/   auth, workspaces, repositories, indexing, tokens, github, settings
├── i18n/           i18next setup, locales/{en,vi}/<namespace>.json
├── theme/          ThemeProvider (light / dark / system) and toggle
├── styles/         tokens.css (design tokens), theme.css (Tailwind mapping), base.css
├── mocks/beApi.ts  the only place for values the backend does not return yet
├── lib/            formatting, errors, notify (toasts), session wiring, small hooks
├── dev/            /_ds living style guide (dev builds only)
└── test/           MSW server, render helpers, jsdom stubs
```

A feature folder holds, as needed:

- `useXxx.ts` — TanStack Query hooks (queries + mutations) for that feature, with its query keys;
- `schemas.ts` — zod form schemas;
- `components/` — components used only by that feature;
- route components: `pages/XxxPage.tsx`, or `XxxPage.tsx` / `XxxTab.tsx` / `XxxLayout.tsx` at the feature root.

## Non-negotiable rules

- **Design:** only the semantic tokens of `src/styles/tokens.css` / `DESIGN.md` (`bg-surface`, `text-muted`, `border-border` …);
  no raw hex/rgb/hsl, no Tailwind palette colours, no arbitrary colours or font sizes, no new shadows
  (`check-design` fails the lint). Build on `components/ui` + `components/patterns`; route components hold layout only.
- **Font:** JetBrains Mono for everything; body 13px / 1.6.
- **i18n:** no hard-coded user-facing strings; every key exists in both `vi` and `en`; default `en` on first visit
  (no browser detection), fallback `en`; API errors are shown through `errors:<code>`, never backend text.
- **Theme:** light / dark / system, default system, stored in `localStorage` (`sc-theme`); language in `localStorage` (`sc-lang`). Neither is saved on the server.
- **State:** no Redux. Server state lives in TanStack Query; the current user comes from `useCurrentUserQuery`.
- **Forms:** react-hook-form + zod; validation messages are i18n keys; field errors render under the field, not as toasts.
- **Missing backend data:** mock it in `src/mocks/beApi.ts` and show `<BeApiTag field="…">` (`requires BE API: <field>`)
  next to the value; add it to the "backend gaps" table in `README.md` §9. Never add a field the API does not
  return to typed API code.
  Remove the mock and the tag as soon as the API ships.
- **Accessibility:** icon-only buttons have `aria-label`; status = dot + text; dialogs trap focus and close on Esc.
- **Terms:** Workspace, Repository (= one tracked branch), Project (folder + language), Token / Personal Access Token. Never "API token".

## TypeScript

- `strict` (the TypeScript 6 default; do not turn it off); no `any` (use `unknown` and narrow).
  No `@ts-ignore`; `@ts-expect-error` only with a reason.
- Prefer `type` aliases and union string literals over `enum` (`erasableSyntaxOnly` is on).
- `import type` for type-only imports (`verbatimModuleSyntax` is on). Use the `@/` alias for imports from `src/`.
- Unused parameters and variables are prefixed with `_`.

## API layer

- **Types:** `src/api/types/<resource>.ts` aliases the generated schema (`type WorkspaceResponse = Schemas['WorkspaceResponse']`).
  Never hand-write a type that duplicates a backend schema; never edit `schema.d.ts` by hand.
- **Calls:** `src/api/<resource>.api.ts` has one plain function per endpoint, named `<verb><Thing>Api`
  (`listWorkspacesApi`, `createWorkspaceApi`), calling the shared `http` client and returning `res.data`.
- Only `src/api/` uses `http` / axios (plus the session and language wiring in `src/lib/`);
  features and components call the `*Api` functions through their hooks.
- **Sync with the backend:** `openapi.json` (committed) is the contract. With the backend running, run `make openapi`
  from the repository root (it downloads `http://localhost:8000/openapi.json`; for another URL:
  `make openapi OPENAPI_URL=…`), then `npm run gen:api` here, fix the type errors, and commit `openapi.json` and
  `src/api/schema.d.ts` together. Never edit either file by hand.

## React

- Function components and hooks only. One exported component per file, file name = component name
  (`RepositoryCard.tsx`); hooks in `useXxx.ts`. Exception: `components/ui/*` follow shadcn and export the
  parts of one primitive together with its variants (`buttonVariants`).
- **Server state:** TanStack Query only; no copying query data into `useState`.
  Query keys are defined once, at the top of the feature's `useXxx.ts` (`const WORKSPACES_KEY = ['workspaces'] as const`,
  `workspaceKey(id)`); export one only when another feature must invalidate it (e.g. `ME_QUERY_KEY`).
  Mutations invalidate the keys they affect.
- **Client state:** local `useState` / `useReducer`; context only for app-wide concerns (theme, i18n, current user).
- **Routing:** React Router 7, route table in `src/app/routes.tsx`; one route per workspace tab
  (`/workspaces/:id/{overview,repositories,members,indexing}`) and per settings page (`/settings/{account,tokens,github}`).
  Signed-in routes render under `ProtectedRoute`, only once the current user is loaded.
- Effects are for synchronising with external systems only; derive values during render instead of syncing them with `useEffect`.

## Styling

- Tailwind CSS v4 utilities mapped to the tokens. No inline `style` except for dynamic values (a progress width).
- Variants with `class-variance-authority`; merge classes with `cn()` from `@/lib/utils`.
- Radix primitives (via `components/ui`) for dialogs, alert dialogs, menus, selects, tabs and switches; do not
  re-implement focus management. Tooltips are the native `title` (`IconButton` sets it from `aria-label`).

## i18n

- Every user-facing string goes through `t()`; keys look like `namespace:area.element` and exist in both `vi` and `en`
  (`check-locales` fails the lint otherwise). No string concatenation: use interpolation and plurals.
- `common`, `errors` and `validation` are bundled; the other namespaces load lazily.
- Dates and numbers via `src/lib/format.ts` (`Intl`, active language).

## Testing

- Vitest + Testing Library + MSW. Tests live next to the code (`*.test.ts(x)`); mock the API with MSW via
  `@/test/server` and mount routes with `@/test/renderApp`.
- Test behaviour, not implementation: query by role / label text.
- Must stay covered: the axios refresh-token interceptor, ThemeProvider, language switching, each form's validation,
  and an axe check for every screen (`src/app/a11y.test.tsx`).

## Product decisions

Settled behaviour that the code alone does not explain. Keep it unless the product owner changes it.

- **Language:** `en` on the first visit (no browser detection), fallback `en`; the `Accept-Language` header follows the UI.
  Theme and language are never saved on the server.
- **Workspace:** name and description cannot be edited (no backend endpoint; the Overview tab says so).
  Only the owner sees the danger zone; deleting asks to type the workspace name. The owner cannot be removed from members.
- **Repository** = one tracked branch of a GitHub repository (one repo with several branches = several repositories).
  "Index outdated" only starts repositories that are UNINDEXED, OUTDATED or FAILED and toasts "started N, skipped M".
- **Indexing history** refreshes every 5 s while a job is running.
- **Tokens:** revoke only (the backend cannot delete); the raw token is shown once after creation; expiry is 1–3650
  days or empty for never. Called "Token" in menus and "Personal Access Token" as the page title, never "API token".
- **Validation the backend does not do yet:** password ≥ 8 characters, token expiry range. Keep them in the zod schemas.
- **GitHub App:** install through `installation_url`; there is no field to type an installation id. Coming back from
  GitHub shows a banner and strips the query (`github_connected`, `pending_installation_id`); a pending installation is
  linked only when the user clicks **Link**, never automatically.
- **MCP guide** (Tokens page): agents Claude Code / Antigravity / Codex × scopes global / project shared / project
  private; every command runs the server with `uvx source-context-mcp run`.
- **Feedback:** loading skeletons appear only after 300 ms and never for background refetches; toasts: at most 3,
  success and info hide after 4 s, errors stay until closed; form errors go under the field, not in a toast.

## Changing the design

`DESIGN.md`, `src/styles/tokens.css` and `/_ds` are the standard, whatever tool the design was drawn in.
To change the look: update `DESIGN.md` (and `tokens.css` for a token) first, then the components and `/_ds`, in the
same change. The snapshot in `design/` is never updated and never wins over these files.
