# source-context — agent guide

The rule file for every coding agent and developer working in this repository
(Claude Code reads it through `CLAUDE.md`; Codex, Cursor, Copilot and others read it directly).
Folders with their own `AGENTS.md` add rules for that folder: read both.

## What the project is

source-context indexes the source code of GitHub repositories (call graph, symbols, embeddings) and serves it to
coding agents through an MCP server, so they can answer questions about a codebase without reading every file.
Users manage it from a small web app: workspaces, repositories (one tracked branch each), indexing, tokens.

| Folder | What it holds | Rules |
| --- | --- | --- |
| `backend/` | FastAPI app (`app/`): REST API `/api/v1`, MCP API `/mcp/v1`, indexing engine, Celery workers | Python rules below |
| `mcp/` | `source-context-mcp`: the MCP server / CLI the coding agents run (`uvx source-context-mcp run`) | Python rules below |
| `frontend/` | Web app (Vite + React + TypeScript) | [`frontend/AGENTS.md`](frontend/AGENTS.md), [`frontend/DESIGN.md`](frontend/DESIGN.md) |
| `evaluation/` | Benchmarks of agents with and without the MCP server | Python rules below |
| `docker/`, `docker-compose*.yml` | Local and production stacks, sandbox images | — |

The root README covers [local setup](README.md#quick-start), [development](README.md#development-guide)
and [deployment](README.md#deployment-guide).
`make help` lists the Makefile targets.

## Rules

- **Python** (`backend/`, `mcp/`, `evaluation/`): [`.agents/rules/01-python-coding-rule.md`](.agents/rules/01-python-coding-rule.md).
  `uv` only; before finishing run `uv run ruff format .`, `uv run ruff check --fix .` and `uv run mypy .`.
- **Frontend:** [`frontend/AGENTS.md`](frontend/AGENTS.md). npm only; before finishing run
  `npm run lint && npm run build && npm test` in `frontend/`.

## Code Exploration

Prefer `source-context-mcp` for exploring indexed codebases.
Follow its server instructions and tool descriptions.
Use native tools when MCP is unavailable, insufficient, or outdated.

## The API contract between backend and frontend

`frontend/openapi.json` is the committed OpenAPI spec of the backend; the frontend types
(`frontend/src/api/schema.d.ts`) are generated from it. A change that adds, removes or changes a REST endpoint or
schema updates both in the same change:

```bash
make dev-up                          # the backend must be running (dev stack reloads on code changes)
make openapi                         # download its spec (OPENAPI_URL, default http://localhost:8000/openapi.json)
cd frontend && npm run gen:api       # regenerate src/api/schema.d.ts, then fix what no longer type-checks
```

## Git

- Branch from `develop` as `<type>/<short-description>` (`feat/…`, `fix/…`, `refactor/…`) and open the pull request into `develop`;
  `develop` is merged into `master` by pull request. Pushes to `master` build the backend image and deploy the frontend to Vercel (`.github/workflows/`).
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/): `type(scope): summary`,
  for example `feat(frontend): …`, `fix(mcp): …`, `refactor(api): …`.
- Never commit secrets: `.env.*` files are git-ignored except `.env.example`.
