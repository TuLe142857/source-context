# System architecture

[Project guide](../README.md) · [Data model](data-model.md)

Source Context answers questions about a **published Git commit**. A developer chooses a branch
and project directories in the web app. A worker builds an index for a specific commit. Later,
an agent can ask which functions call a symbol without cloning or parsing the repository again.

The distinction matters when debugging. The editor's working tree, the branch head known to the
server and the last published commit can all differ.

## Processes and connections

```mermaid
flowchart TB
    Browser[Browser] -->|Web API| API[FastAPI]
    Agent[Coding agent] <-->|stdio| MCP[Local MCP process]
    MCP -->|HTTP with PAT| API
    GitHub[GitHub] -->|Webhook| API
    API -->|Queue job ID| Redis[(Redis)]
    Beat[Celery Beat] -->|Schedule cleanup| Redis
    Redis --> Worker[Celery worker]
    Worker -->|Checkout| GitHub
    Worker -->|Docker socket| SCIP[SCIP sandbox]
    Worker -->|Documents and optional summaries| Models[Model providers]
    API -->|Query embedding| Models
    API --> SQL[(PostgreSQL)]
    Worker --> SQL
    API --> Graph[(Neo4j)]
    Worker --> Graph
    API --> Vectors[(Qdrant)]
    Worker --> Vectors
    API --> Objects[(S3 / RustFS)]
    Worker --> Objects
```

| Process | Entry point | Responsibility |
| --- | --- | --- |
| Web application | [Frontend guide](../frontend/README.md) | Manage accounts, access, projects, jobs and personal access tokens (PATs). |
| API | [FastAPI application](../backend/app/main.py) | Authenticate callers, check access, enqueue work and serve results. Startup checks PostgreSQL, Neo4j, the object bucket, Qdrant and Redis. |
| Worker | [Indexing task](../backend/app/tasks/indexing.py) | Open a database session for a Celery delivery, run the pipeline and release the worker's database connections. |
| Scheduler | [Celery configuration](../backend/app/worker.py) | Schedule graph and vector cleanup at midnight UTC. Run one Beat instance. |
| Sandbox | [SCIP runner](../backend/app/engine/scip/indexer/sandbox.py) | Mount the checkout volume read-only, run a language indexer, read the resulting index and remove the container. |
| MCP server | [Server factory](../mcp/src/source_context_mcp/server/app.py) | Register tools and prompts, hold the API client and format results for the agent. |

## Two ways into the backend

The browser calls [web routes](../backend/app/api/routes/) under `/api/v1`. Login uses
access and refresh cookies. The [token store](../backend/app/services/token_store.py)
tracks refresh tokens and invalidated access tokens in Redis. Local registration sends a
verification code to MailHog. The GitHub App installation is a separate connection used to
access GitHub repositories and receive events.

An agent starts `source-context-mcp run` locally. The agent speaks MCP over standard input
and output. The process sends authenticated HTTP requests to the backend's
[MCP routes](../backend/app/api/mcp/) under `/mcp/v1`. The user creates the PAT in the web
app. A GitHub token is not a Source Context PAT.

[Access checks](../backend/app/services/access_control.py) resolve workspace ownership or
membership and the corresponding repositories and projects. A node or file ID identifies a
record but grants no access by itself.

## From a click to a searchable commit

```mermaid
sequenceDiagram
    participant Web as Web application
    participant API as FastAPI
    participant SQL as PostgreSQL
    participant Queue as Redis
    participant Worker as Celery worker
    participant Stores as Index stores
    Web->>API: Request indexing for a repository
    API->>SQL: Check access and commit PROCESSING job
    API->>Queue: Dispatch job ID
    API-->>Web: Return job
    Queue->>Worker: Deliver job
    Worker->>SQL: Lock repository and verify job
    Worker->>Stores: Build and validate isolated project indexes
    Worker->>Stores: Publish vectors and graph roots
    Worker->>SQL: Record indexed commit and SUCCESS
    Web->>API: Read job status
    API-->>Web: Return persisted progress
```

The worker can take much longer than an HTTP request. Persisting the job before dispatch
gives the UI a status to poll.

## How the backend is organized

```mermaid
flowchart LR
    Routes[API routes and dependencies] --> Services[Application services]
    Services --> Auth[Access control]
    Services --> Queries[Graph and vector retrieval]
    Services --> Jobs[Indexing jobs]
    Jobs -->|Celery| Pipeline[Indexing pipeline]
    Pipeline --> Checkout[Repository manager]
    Pipeline --> Analysis[Parser, SCIP and API detectors]
    Pipeline --> Embedding[Code enrichment and embedding]
    Analysis --> Registry[Language registry]
    Embedding --> Providers[Provider clients]
    Queries --> Providers
```

The [backend directory map](../backend/README.md) links these responsibilities to code.
The pipeline coordinates writes. The analysis modules work on individual files and projects.
The retrieval layer uses the published IDs and source snapshots.

## Design choices and costs

| Choice | Benefit | Cost |
| --- | --- | --- |
| Precompute relationships per project | Repeated queries can follow stored references. | A new commit needs indexing. References outside that project can be missing. |
| Keep searchable text, source and relationships in separate stores | Semantic ranking, graph traversal and exact source reads use different representations. | Publishing spans several stores. A partially completed publication needs diagnosis. |
| Share a language registry | Parsers, indexers and detectors declare their capabilities together. | Each language still needs queries, adapters and framework-specific tests. |
| Run SCIP via the host Docker daemon | The worker can use different indexer runtimes. | The host needs matching images, the checkout volume and a trusted worker with Docker socket access. |
| Offer external and local models | Operators can choose where model inference runs. | The provider choice affects data exposure, latency and reproducibility. See [embedding inputs](embedding.md). |

Follow the two revisions of the [sample checkout](../backend/tests/baseline/sample.py)
through the [indexing pipeline](../backend/app/indexing/pipeline.py).
