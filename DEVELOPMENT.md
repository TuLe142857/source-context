# Development Guide

# Tech Stack & Project Structure
## Tech Stack
Coming soon :)
## Project Structure
Coming soon :)


# Build & Run

## Backend, Frontend

```shell
git clone https://github.com/TuLe142857/source-context.git
cd source-context
cp .env.example .env.dev

alias dc="docker compose \
-f docker-compose.yml -f docker-compose.dev.yml \
--env-file .env.dev"

dc up -d --build
```

Using a local Ollama server (define the alias below instead, then run `dc up -d --build`):
```shell
# Without NVIDIA GPU
alias dc="docker compose \
-f docker-compose.yml -f docker-compose.dev.yml \
-f docker-compose.ollama.yml \
--env-file .env.dev"

# With NVIDIA GPU
# Requires the NVIDIA driver and nvidia-container-toolkit installed on the host machine
alias dc="docker compose \
-f docker-compose.yml -f docker-compose.dev.yml \
-f docker-compose.ollama.yml -f docker-compose.ollama.gpu.yml \
--env-file .env.dev"
```

Default service URLs and ports. All ports are bound to `127.0.0.1` on the host; to change one,
set its `SOURCE_CONTEXT_*_HOST_PORT` variable in `.env.dev` (see section 2 of `.env.example`).
- Backend API: http://localhost:8000
- Backend API docs:
  - Swagger UI: http://localhost:8000/docs
  - ReDoc: http://localhost:8000/redoc
- Frontend: http://localhost:5173. It calls the backend directly at `VITE_API_BASE_URL`
  (default `http://localhost:8000/api/v1`, no dev-server proxy); if you change the backend host port, set
  `VITE_API_BASE_URL` too. CORS only allows `SOURCE_CONTEXT_FRONTEND_URL`.
- PostgreSQL: `localhost:5432`
- Neo4j:
  - Bolt (driver): `bolt://localhost:7687`
  - Browser (web UI): http://localhost:7474
- Qdrant:
  - REST API: http://localhost:6333
  - Dashboard (web UI): http://localhost:6333/dashboard
- Redis:
  - Port: `localhost:6379`
  - RedisInsight (web UI for Redis): http://localhost:5540
- RustFS (S3-compatible object storage):
  - S3 API: http://localhost:9000
  - Console (web UI): http://localhost:9001
- MailHog (fake mail server for development):
  - SMTP: `localhost:1025`
  - Web UI: http://localhost:8025
- Ollama (only with `docker-compose.ollama.yml`): http://localhost:11434
- Observability (only with `docker-compose.observability.yml`):
  - Grafana: http://localhost:3000
  - Loki: http://localhost:3100
  - Alloy UI: http://localhost:12345

## MCP
Build and install locally (use `--editable` for hot reload during development):
```shell
cd mcp
uv build
uv tool install . --editable
```

Inspect the MCP server (opens a web UI):
```shell
npx -y @modelcontextprotocol/inspector uvx source-context-mcp run
```

Coding agent configurations:

**Antigravity:**
- Config path:
  - Global: `~/.gemini/config/mcp_config.json`
  - Workspace: `.agents/mcp_config.json`
- Config:
    ```json
    {
      "mcpServers": {
        "source-context": {
          "command": "uvx",
          "args": [
            "source-context-mcp"
          ]
        }
      }
    }
    ```

**Claude Code:**
Coming soon :)

**Codex:**
Coming soon :)

**Cursor:**
Coming soon :)

# Dependency Management

This project uses a `uv` workspace to manage dependencies. To add new libraries to a specific workspace member (`backend` or `mcp`), use the `--project` flag:

```shell
# Add a package to the backend
uv add <package_name> --project backend

# Add a package to the mcp
uv add <package_name> --project mcp
```

To add a development dependency (like a formatting or testing tool) for the entire workspace:
```shell
uv add <package_name> --dev
```

## Syncing with Docker
Because `pyproject.toml` and `uv.lock` are mounted directly into the `backend` container in development, you do **not** need to rebuild the Docker image after adding new packages locally.

Instead, simply run `uv sync` inside the running container to update its environment instantly (using the `dc` alias above):
```shell
dc exec -it backend uv sync
```
*(If the backend server doesn't hot-reload the new library automatically, restart it with `dc restart backend`.)*

# Coding Rules
## Pre-commit
This project uses [pre-commit](https://pre-commit.com/) to automatically run formatting, linting, and type-checking
on every commit. It runs the configured hooks (ruff, mypy, etc.) on the staged files before the commit is created,
and blocks the commit if any hook fails or modifies files — this keeps bad or unformatted code out of the
repository. Hooks are defined in `.pre-commit-config.yaml` at the repo root, so every contributor runs exactly the same
checks.

Install the pre-commit hooks after cloning this repo (only once):
```shell
cd source-context
uv run pre-commit install
```

Run all hooks (format, lint, type check) manually without committing:
```shell
uv run pre-commit run --all-files
```

Skip pre-commit hooks when necessary:
```shell
git commit --no-verify
```

## Ruff
Ruff is a tool to format and lint Python code.
Note: pre-commit is already configured to run `ruff format` and `ruff check`.

To ignore a linter rule, add `# noqa` or `# noqa: <rule_code>` at the end of the line.

Format code:
```shell
# Check
uv run ruff format --check

# Format
uv run ruff format
```

Lint:
```shell
# Check
uv run ruff check

# Check and show statistics (list of rules + count)
uv run ruff check --statistics

# Fix
uv run ruff check --fix
```

## mypy
Static type checker for Python.
Always use type hints when writing Python code.

```shell
uv run mypy .
```

To make mypy ignore a line, add `# type: ignore`:
```python
def say_hi(): # type: ignore
  return None
```

## ESLint
Linter for JavaScript/TypeScript.
Coming soon :)

## Prettier
Code formatter for JavaScript/TypeScript.
Coming soon :)
