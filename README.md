# Source Context

**Explore GitHub repositories from a coding agent using symbol references, call graphs and semantic search.**

Source Context is a graduation thesis project at the Posts and Telecommunications Institute
of Technology (PTIT). We studied how giving an AI coding agent a searchable index of a
codebase changes the way it answers questions about unfamiliar software.

> [!NOTE]
> Active development has concluded. This repository preserves the implementation and
> experiments for study and self-hosting. The instructions assume you run your own backend.

## Table of contents

- [What can an agent find?](#what-can-an-agent-find)
- [Supported languages](#supported-languages)
- [System architecture](#system-architecture)
- [Quick start](#quick-start)
  - [Get the project](#1-get-the-project)
  - [Configure the local stack](#2-configure-the-local-stack)
  - [Prepare the indexers](#3-prepare-the-indexers)
  - [Start the services](#4-start-the-services)
  - [Index a repository](#5-index-a-repository)
  - [Connect an agent](#connect-an-agent)
- [Development guide](#development-guide)
  - [Project structure](#project-structure)
  - [Daily workflow](#daily-workflow)
  - [Ollama](#ollama)
  - [Local MCP build](#local-mcp-build)
  - [API contract and tests](#api-contract-and-tests)
  - [Troubleshooting](#troubleshooting)
- [Deployment guide](#deployment-guide)
  - [GitHub App setup](#github-app-setup)
  - [Backend deployment](#backend-deployment)
  - [Frontend deployment](#frontend-deployment)
  - [Monitoring, backups and upgrades](#monitoring-backups-and-upgrades)
  - [CI and releases](#ci-and-releases)
- [Evaluation](#evaluation)
- [Technical documentation](#technical-documentation)
- [Known limitations](#known-limitations)

## What can an agent find?

Suppose you want to change a helper called `greeting`. Which HTTP endpoint could that affect?
In the [sample application](backend/tests/baseline/sample.py), the router lives in a different
file from the code that mounts it. The index connects the call site to its definition and
records the route prefix.

```mermaid
flowchart LR
    Route["GET /api/users"] -->|handled by| Users["users()"]
    Users -->|calls| Helper["greeting(name)"]
```

An agent can call `get_callers` for `greeting` to find `users` and the route it handles.
The [recorded fixture](backend/tests/baseline/fixtures/server.json) shows the source ranges,
reference and endpoint behind this example.

| Question | Tools |
| --- | --- |
| What does this file define? | `get_file_structure`, `get_file_content` |
| Who calls a function, and what does it call? | `get_callers`, `get_callees`, `get_call_hierarchy` |
| Where does the application verify a login code? | `search_in_repository`, `search_in_workspace` |
| Which HTTP endpoints and outgoing calls appear in this project? | `list_api_endpoints_in_project`, `list_api_calls_in_project` |

The web app manages shared workspaces, GitHub connections, tracked branches, background
indexing jobs and personal access tokens. Each **repository** tracks one branch. Each
**project** selects a directory and a primary language within that branch.

## Supported languages

All three languages use Tree-sitter for syntax, SCIP for symbol resolution and embeddings
for semantic search.

| Language | File extensions | SCIP indexer | Supported frameworks and libraries for API detection |
| --- | --- | --- | --- |
| Python | `.py`, `.pyi` | scip-python | **Endpoints** - FastAPI, Starlette (partial), Flask†, Django†, Sanic†, Litestar†<br>**HTTP clients** - Requests, HTTPX, aiohttp, `urllib.request.urlopen`, urllib3† |
| JavaScript | `.js`, `.jsx`, `.mjs`, `.cjs` | scip-typescript | **Endpoints** - Express, NestJS, Fastify†, Koa (`koa`, `@koa/router`)†, Hono†<br>**HTTP clients** - Fetch API, Axios, node-fetch, cross-fetch, Angular `HttpClient`, Got†, Ky†, SuperAgent† |
| TypeScript | `.ts`, `.tsx`, `.mts`, `.cts` | scip-typescript | **Endpoints** - Express, NestJS, Fastify†, Koa (`koa`, `@koa/router`)†, Hono†<br>**HTTP clients** - Fetch API, Axios, node-fetch, cross-fetch, Angular `HttpClient`, Got†, Ky†, SuperAgent† |

† The [API Map detector](backend/app/engine/api_map/build.py) recognizes these through pattern matching only.
All other entries have dedicated handlers.

## System architecture

```mermaid
flowchart LR
    Web[React web app] <-->|/api/v1| API[FastAPI]
    Agent[Coding agent] <-->|stdio| MCP[Local MCP server]
    MCP <-->|/mcp/v1| API
    API -->|Job ID| Queue[(Redis)]
    Queue --> Worker[Celery worker]
    Worker --> Git[GitHub checkout]
    Worker --> Sandbox[Docker SCIP indexer]
    Worker --> Stores[(Index and source stores)]
    API --> Stores
```

| Layer | Technologies and responsibilities |
| --- | --- |
| Clients | React, TypeScript and Vite for the browser. A Python [MCP server](mcp/README.md) for coding agents. |
| Backend | FastAPI and SQLAlchemy for access and job state. Celery and Redis for background processing. |
| Storage | PostgreSQL for accounts and projects, Neo4j for relationships, Qdrant for vectors, RustFS for source objects. |
| Models | Voyage AI or Ollama for embeddings. Optional Ollama or OpenAI summaries. |

[See the full architecture](docs/architecture.md) or [follow a commit through indexing](docs/architecture.md#from-a-click-to-a-searchable-commit).

## Quick start

This walkthrough uses Docker Compose, Voyage AI embeddings and static code summaries.
For local model inference, use [Ollama](#ollama) instead. The embedding provider can receive
source excerpts and search queries. Choose a repository and model provider appropriate for
your code. See [what each provider receives](docs/embedding.md#what-the-providers-receive).

### 1. Get the project

Install Git, Docker with Compose, Make and uv. The containers supply the backend and frontend
runtimes. The MCP command runs locally through uv. You will also need GitHub App settings
and a Voyage AI key for this walkthrough.

```shell
git clone https://github.com/TuLe142857/source-context.git
cd source-context
cp .env.example .env.dev
```

Run subsequent commands from the repository root unless a step says otherwise.

### 2. Configure the local stack

Edit `.env.dev` using [.env.example](.env.example) as a reference. The template leaves
the GitHub App ID and name blank. Compose requires them even for a public repository.

| Setting | Local configuration |
| --- | --- |
| `SOURCE_CONTEXT_GITHUB_APP_ID` | Numeric ID of your GitHub App. |
| `SOURCE_CONTEXT_GITHUB_APP_NAME` | App slug from its GitHub installation URL. |
| `SOURCE_CONTEXT_GITHUB_APP_PRIVATE_KEY_BASE64` | App private key in PEM format encoded as one line of Base64. |
| `SOURCE_CONTEXT_GITHUB_WEBHOOK_SECRET` | The same secret configured for webhook delivery. See [GitHub App setup](#github-app-setup). |
| `SOURCE_CONTEXT_NEO4J_USER` | Use `neo4j` with the bundled image on a fresh volume. |
| `SOURCE_CONTEXT_EMBEDDING_API_KEY` | Your Voyage AI key. Keep `voyage-code-3` and the template's 1,024 dimensions for this example. |
| `SOURCE_CONTEXT_LLM_PROVIDER` | Leave the value empty (`SOURCE_CONTEXT_LLM_PROVIDER=`) to build summaries without an LLM. |

Keep credentials in the ignored environment files. Generate your own application secret
and replace placeholder passwords. Keep the Compose service names as container hostnames.

### 3. Prepare the indexers

Pull the image for each language family you want to index **on the worker's Docker host**.
The worker checks for the exact local tag before starting a sandbox.

```shell
# Python
docker pull ghcr.io/tule142857/source-context/sandbox/python310:latest

# JavaScript and TypeScript
docker pull ghcr.io/tule142857/source-context/sandbox/node24:latest
```

If the images are unavailable, [build them locally](docker/sandboxes/README.md#build-locally).

### 4. Start the services

```shell
make dev-build
curl -fsS http://localhost:8000/health
```

Compose waits for the databases and the API health check before starting the worker.
The health response should contain `"status":"ok"`. If startup fails, inspect the
containers with `docker compose -f docker-compose.yml -f docker-compose.dev.yml --env-file .env.dev logs -f`.

### 5. Index a repository

1. [Register an account](http://localhost:5173/register). Open [MailHog](http://localhost:8025)
   to read the verification code sent by the local stack.
2. Create a workspace. For a private repository, connect the GitHub App under
   **Settings → GitHub** and give the installation access to the repository.
3. Add a GitHub repository and choose its branch. Start with a small repository you know.
4. Add at least one project. Use an empty path for the repository root or a relative
   directory such as `backend/`. Choose the primary language for that directory.
5. Start indexing and watch the **Indexing** tab. Wait for success before querying.

For a concrete example, track this repository's `develop` branch and add `backend/` as a
Python project. The examples below use the function `validate_build` in that project.

### Connect an agent

Create a **Source Context personal access token** in [Settings → Tokens](http://localhost:5173/settings/tokens).
Copy it when displayed and enter it at the hidden prompt. The browser API uses `/api/v1`.
The MCP client needs `/mcp/v1`.

```shell
uvx source-context-mcp config set server-url http://localhost:8000/mcp/v1
uvx source-context-mcp config set token
uvx source-context-mcp config show
```

Configure an MCP-capable agent to launch `uvx source-context-mcp run` over stdio.
See the [MCP guide](mcp/README.md) for configuration examples. If the published package
differs from this checkout, use the [local MCP build](#local-mcp-build).

For a first query, ask the agent the following question.

> Use Source Context to find this repository's develop branch. Which function calls
> validate_build in the backend, and what does it check before publishing the index?

The agent should resolve the branch with `list_resources`. In this revision,
`get_callers` for `validate_build` in `app/indexing/validation.py` returns one direct
caller, `_run` in [app/indexing/pipeline.py](backend/app/indexing/pipeline.py).
It checks source integrity, graph relationships, API detections and vector counts
before preparing each project for publication. For a different repository, substitute
one of its symbols. The index reflects the published commit, so local edits stay outside it.

## Development guide

### Project structure

| Directory | Start here |
| --- | --- |
| [backend/](backend/README.md) | Python API, worker, indexing engine and retrieval services |
| [frontend/](frontend/README.md) | Web app, screens, API types and tests |
| [mcp/](mcp/README.md) | Local MCP server, agent setup and CLI |
| [docker/sandboxes/](docker/sandboxes/README.md) | Docker images used by SCIP indexers |
| [evaluation/](evaluation/) | Agent runner, judge and recorded experiments |
| [docs/](#technical-documentation) | Technical guides and worked examples |

### Daily workflow

Use Python 3.13 and uv for the Python workspace, Node.js 24 and npm for the frontend.
The dev stack mounts application files and watches for changes. Run `make help` for targets.

| Command | Purpose |
| --- | --- |
| `make dev-up` / `make dev-down` | Start or stop the standard local stack while keeping named volumes. |
| `make dev-build` | Rebuild and start containers after dependency or image changes. |
| `docker compose -f docker-compose.yml -f docker-compose.dev.yml --env-file .env.dev logs -f` | Follow container logs (replace `logs -f` with `ps` to check status). |
| `make openapi` | Download the running backend's OpenAPI schema to `frontend/openapi.json`. |
| `uv sync --all-packages` | Install the workspace packages and development tools. |
| `uv add --project backend PACKAGE` / `uv add --project mcp PACKAGE` | Add a dependency to a workspace member. |
| `uv add --dev PACKAGE` | Add a shared development tool. |

<details>
<summary>Service URLs, ports and browser configuration</summary>

Default host bindings use loopback. Change host ports in section 2 of [.env.example](.env.example)
via your `.env.dev`. Keep internal service ports unchanged.

| Service | Host endpoint |
| --- | --- |
| Web application | [localhost:5173](http://localhost:5173) |
| API | [Health](http://localhost:8000/health) · [Swagger UI](http://localhost:8000/docs) · [ReDoc](http://localhost:8000/redoc) |
| PostgreSQL | `5432` |
| Neo4j | Bolt `7687` · [Browser](http://localhost:7474) |
| Qdrant | REST `6333` · [Dashboard](http://localhost:6333/dashboard) |
| Redis | `6379` · [RedisInsight](http://localhost:5540) |
| RustFS | S3 `9000` · [Console](http://localhost:9001) |
| MailHog | SMTP `1025` · [Inbox](http://localhost:8025) |
| Optional monitoring | [Grafana](http://localhost:3000) |

If the backend port changes, update `VITE_API_BASE_URL` including `/api/v1` and the MCP
server URL including `/mcp/v1`. Update `SOURCE_CONTEXT_FRONTEND_URL` when changing the
frontend origin. To run Vite separately, free port 5173 and follow the
[frontend setup](frontend/README.md).

</details>

### Ollama

Choose summaries, embeddings or both. For summaries, set `SOURCE_CONTEXT_LLM_PROVIDER=ollama`
and pull `qwen2.5-coder:1.5b`. For embeddings, use `SOURCE_CONTEXT_EMBEDDING_PROVIDER=ollama`
and `SOURCE_CONTEXT_EMBEDDING_BASE_URL=http://ollama:11434`. Set the embedding model name
and dimension count to match the model you select. Compose requires a nonempty embedding
API key even for a server without authentication. A value such as `local` works as a placeholder
for an unauthenticated local instance.

Because `make dev-build` only loads `docker-compose.yml` and `docker-compose.dev.yml`, run
`docker compose` directly with `-f docker-compose.ollama.yml` appended. For an NVIDIA GPU,
install the NVIDIA driver and NVIDIA Container Toolkit and also append `-f docker-compose.ollama.gpu.yml`.

```shell
# Start the development stack with Ollama
docker compose -f docker-compose.yml -f docker-compose.dev.yml -f docker-compose.ollama.yml \
  --env-file .env.dev up -d --build

# Pull the template's summary model into the Ollama volume (first run only)
docker compose -f docker-compose.yml -f docker-compose.dev.yml -f docker-compose.ollama.yml \
  --env-file .env.dev exec ollama ollama pull qwen2.5-coder:1.5b
```

For local embeddings, pull your embedding model the same way (`... exec ollama ollama pull MODEL`).
To stop the stack including Ollama, run the same `docker compose -f ... --env-file .env.dev down` command.
Read [changing models](docs/embedding.md#changing-models) before switching an existing index.

### Local MCP build

```shell
uv tool install --editable ./mcp
source-context-mcp --version
npx -y @modelcontextprotocol/inspector source-context-mcp run
```

Use the installed `source-context-mcp` executable with argument `run` in the agent when
testing local edits. Use `source-context-mcp config show` to verify its backend URL.

### API contract and tests

The frontend generates its TypeScript types from the committed OpenAPI schema.
After a REST schema change, run the development backend and regenerate both files together.

```shell
make dev-up
make openapi
(cd frontend && npm run gen:api)
```

For local checks, install dependencies and run

```shell
uv sync --all-packages
uv run ruff format --check .
uv run ruff check .
uv run mypy .
uv run pytest
(cd frontend && npm ci && npm run lint && npm run build && npm test)
```

Use `uv run pre-commit install` for local hooks. See [backend tests](backend/README.md#tests)
for the distinction between recorded fixtures and Docker integration tests.

### Troubleshooting

| Symptom | First check |
| --- | --- |
| Compose rejects an empty variable | Fill both GitHub App fields and the required keys in the environment file used by this stack. |
| No verification email | Local mail goes to MailHog. Production needs a real SMTP account. |
| GitHub branch or private repository missing | Check the installation account, repository grant and tracked branch. |
| SCIP image not found | Verify the exact GHCR tag on the Docker daemon used by the worker. |
| Job appears stuck | Inspect worker logs and [progress checkpoints](backend/app/indexing/pipeline.py). |
| Embedding request fails | Check the provider URL from inside the containers, model availability, credentials and dimensions. |
| MCP reports unauthorized or empty results | Verify the PAT, `/mcp/v1` URL, workspace membership, branch and successful indexing job. |

## Deployment guide

The reference deployment uses a Docker host behind Cloudflare Tunnel and a separately built
Vercel frontend. It requires a domain, a Cloudflare account, a Docker host and SMTP delivery.
The worker has access to the host Docker socket. Use a dedicated host you control and
review the [sandbox runtime environment](docker/sandboxes/README.md#runtime-environment) before accepting
repositories from other users.

### GitHub App setup

Create a GitHub App with read access to the repository contents needed for indexing.
Copy its ID, slug, webhook secret and Base64-encoded private key into the backend environment.
The web app reads the installation details from `GET /api/v1/github/installation`.
Use your actual API origin in place of `https://api.example.com`.

| GitHub setting | Target |
| --- | --- |
| Setup URL after installation | `https://api.example.com/api/v1/webhooks/setup` |
| Installation callback, when enabled | `https://api.example.com/api/v1/webhooks/callback` |
| Webhook URL for events including pushes | `https://api.example.com/api/v1/webhooks/github` |

For local installation redirects, use the corresponding local backend URL. GitHub needs
a reachable webhook URL for push events. Manual indexing can be used independently of push delivery.

### Backend deployment

1. Clone the repository on the server, enter the repository directory and run
   `cp .env.example .env.prod`. Use a fresh installation or review schema compatibility
   before reusing existing volumes.
2. Set `SOURCE_CONTEXT_ENVIRONMENT=prod`, `SOURCE_CONTEXT_DEBUG=false` and
   `SOURCE_CONTEXT_FRONTEND_URL=https://app.example.com`. Configure secure cookies for
   HTTPS and choose frontend and API hostnames under the same site.
3. Generate a new `SOURCE_CONTEXT_SECRET_KEY`. Replace placeholder credentials for
   databases, Redis, object storage, models, GitHub and SMTP. Set the bundled Neo4j user
   to `neo4j`. MailHog and Ollama are absent from the standard production stack.
   Configure reachable providers or leave `SOURCE_CONTEXT_LLM_PROVIDER=` for static summaries.
4. Create a Cloudflare Tunnel, set `TUNNEL_TOKEN` and route `api.example.com` to
   `http://backend:8000`. Set `SOURCE_CONTEXT_GF_SECURITY_ADMIN_USER` and
   `SOURCE_CONTEXT_GF_SECURITY_ADMIN_PASSWORD` in `.env.prod` for Grafana (`make prod-*`
   includes `docker-compose.observability.yml` by default). [Prepare the indexers](#3-prepare-the-indexers)
   on the worker host.
5. Pull the images and start the production stack with Make:

```shell
make prod-pull
make prod-up
```

To inspect container state and logs on the host, run `docker compose` directly with the
corresponding Compose files:

```shell
docker compose -f docker-compose.yml -f docker-compose.prod.yml -f docker-compose.observability.yml \
  --env-file .env.prod ps
docker compose -f docker-compose.yml -f docker-compose.prod.yml -f docker-compose.observability.yml \
  --env-file .env.prod logs --tail=100 backend celery-worker
```

### Frontend deployment

Set `VITE_API_BASE_URL=https://api.example.com/api/v1` in the Vercel production environment
before building. The [deployment workflow](.github/workflows/deploy-fe.yml) runs from
`frontend/` and uses `VERCEL_ORG_ID`, `VERCEL_PROJECT_ID` and `VERCEL_TOKEN`.

<details>
<summary>Manual deployment with the Vercel CLI</summary>

With the frontend project linked and credentials configured, run

```shell
cd frontend
vercel pull --yes --environment=production
vercel build --prod
vercel deploy --prod --prebuilt
```

</details>

Verify the public `/health` endpoint, registration, one indexing job and a query through
`https://api.example.com/mcp/v1`. A healthy HTTP endpoint alone does not exercise the worker.

### Monitoring, backups and upgrades

`make prod-pull`, `make prod-up` and `make prod-down` include `docker-compose.observability.yml`
(Grafana, Loki and Alloy) by default. Grafana binds to `127.0.0.1:3000` on the host; use SSH
port forwarding (`ssh -L 3000:127.0.0.1:3000 <user>@<host>`) to access it remotely. Use the
worker's repository, job and root IDs to correlate indexing logs.

For custom combinations—such as deploying production without observability or adding
observability to local development—invoke `docker compose` with the explicit `-f` files:

```shell
# Production without observability
docker compose -f docker-compose.yml -f docker-compose.prod.yml --env-file .env.prod up -d

# Local development with observability
docker compose -f docker-compose.yml -f docker-compose.dev.yml -f docker-compose.observability.yml \
  --env-file .env.dev up -d
```

Before upgrading, pause new jobs and let running publications finish. Back up PostgreSQL,
Neo4j, Qdrant and the source bucket together with the deployment configuration. Test a
restore on an isolated stack and verify a graph query and a semantic query against the
same revision. [Schema initialization](backend/app/model/base.py) creates missing tables.
Existing table definitions need a separate migration plan.

### CI and releases

| Workflow | Result |
| --- | --- |
| [Backend](.github/workflows/deploy-be.yml) | Publishes an image to GHCR. Pull and recreate the services on the Docker host to deploy it. |
| [Sandboxes](.github/workflows/build-sandboxes.yml) | Publishes indexer images. Pull the required tags on the worker host separately. |
| [Frontend](.github/workflows/deploy-fe.yml) | Builds and deploys the frontend to Vercel for matching changes on `master`. |
| [MCP](.github/workflows/publish-mcp.yml) | Builds and publishes the Python package for changes under `mcp/` on `master`, matching `v*.*.*` tags or manual runs. |

Check the [package version](mcp/pyproject.toml) before triggering a release. Build locally
with `uv build mcp`. For a manual TestPyPI upload, pass only the new wheel and source archive
to `uv publish --publish-url https://test.pypi.org/legacy/`.

## Evaluation

The [recorded r9 experiment](evaluation/eval_results/r9/benchmark_report.md) compared an
agent using native file tools with the same agent using Source Context. It covered six
tasks in one repository. The figures describe that run and have not been rerun for this revision.

| Metric | Native tools | With MCP |
| --- | ---: | ---: |
| LLM judge score | 85.8% | 89.2% |
| Atomic facts passed | 24/25 | 23/25 |
| Mean tool calls | 6.67 | 6.33 |
| Mean elapsed time | 47.77 s | 44.05 s |
| Mean tokens | 31,596 | 34,478 |

In this run the MCP agent completed caller tracing in 2 tool calls versus 8. It also
used more tokens overall, about 9.1% more per task on average. The sample is too small
to extrapolate to other agents, repositories or indexing workloads.

## Technical documentation

| Guide | Question it answers |
| --- | --- |
| [Architecture](docs/architecture.md) | Which services handle a request or an indexing job? |
| [Data model](docs/data-model.md) | How do SQL, graph, vector and source records refer to one another? |
| [Parser](docs/parser.md) | How does source become a unified syntax tree? |
| [Embeddings](docs/embedding.md) | What reaches a model, a cache and the vector store? |

## Known limitations

- Indexing rebuilds configured projects. Large repositories can require substantial time,
  memory and model requests. The evaluation above measures agent queries, not indexing cost.
- Static analysis can miss dynamic calls, external targets and some Unicode ranges.
  Review source before treating a symbol as unused.
- HTTP endpoints and outgoing calls are detected separately. The index does not verify
  which deployed service handles a request.
- Publishing spans several databases. If the worker stops mid-publication, the job
  status can fall out of sync with the index.
