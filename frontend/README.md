# source-context · web app

The web app of source-context: sign in, group GitHub repositories into workspaces, track branches,
index them, and create the tokens that coding agents use through the MCP server.

Vite + React 19 + TypeScript · Tailwind CSS v4 · shadcn/ui (Radix) · TanStack Query · axios ·
React Router 7 · i18next (vi / en) · react-hook-form + zod · Vitest + Testing Library + MSW.

## Run it

```bash
cp .env.example .env.local   # set VITE_API_BASE_URL to your backend, e.g. http://localhost:8000/api/v1
npm install
npm run dev                  # http://localhost:5173
```

The backend must allow the dev origin in CORS with credentials: auth uses HttpOnly cookies.

## Commands

| Command                           | What it does                                                            |
| --------------------------------- | ----------------------------------------------------------------------- |
| `npm run dev`                     | Dev server                                                              |
| `npm run build`                   | Type-check (app, tests, config) and build to `dist/`                    |
| `npm run lint`                    | ESLint (incl. no literal JSX text), `check-locales`, `check-design`     |
| `npm test` / `npm run test:watch` | Vitest: unit, screen and accessibility (axe) tests against MSW          |
| `npm run format` / `format:check` | Prettier with Tailwind class sorting                                    |
| `npm run gen:api`                 | Regenerate `src/api/schema.d.ts` from `../backend/openapi/openapi.json` |

Before finishing a change: `npm run lint && npm run build && npm test`.

## Layout

```
src/
├── app/            providers, route table, layouts (app, auth, settings), route error page
├── api/            axios client (envelope, refresh, errors), *.api.ts, types aliased from schema.d.ts
├── components/
│   ├── ui/         primitives (shadcn, restyled with the tokens)
│   └── patterns/   shared blocks: PageHeader, FormField, TabNav, EmptyState, BeApiTag …
├── features/       auth, workspaces, repositories, indexing, tokens, github, settings
├── i18n/           i18next setup, vi/en locales (common, errors, validation bundled; the rest lazy)
├── theme/          ThemeProvider (light / dark / system) and toggle
├── styles/         tokens.css (the design tokens), theme.css (Tailwind mapping), base.css
├── mocks/beApi.ts  the only place for values the backend does not return yet
├── lib/            formatting, errors, notify (toasts), small hooks
├── dev/            /_ds living style guide (dev builds only)
└── test/           MSW server, render helpers, jsdom stubs
```

## Rules in one place

- **Design:** [`DESIGN.md`](DESIGN.md); visual source of truth is the snapshot in [`design/`](design/README.md),
  and `/_ds` shows every token and component in both themes. Only semantic tokens, no raw colours.
- **Code:** [`CLAUDE.md`](CLAUDE.md) and [`../.agents/rules/02-typescript-coding-rule.md`](../.agents/rules/02-typescript-coding-rule.md).
- **What to build:** [`../plans/frontend_rewrite_requirements.md`](../plans/frontend_rewrite_requirements.md).
- **Text:** every string is an i18n key in both `vi` and `en`; API errors show `errors:<code>`, never backend text.
- **Missing backend data:** mock it in `src/mocks/beApi.ts` and show `requires BE API: <field>` next to it
  (requirements §10 lists them). Remove both when the API ships.
- **API types:** never hand-write a backend type; run `npm run gen:api` after the OpenAPI spec changes.

## Deploy

`npm run build` outputs a static SPA in `dist/`. Serve `index.html` for every path (see `vercel.json`)
and set `VITE_API_BASE_URL` at build time. The `Dockerfile` runs the dev server for local stacks.
