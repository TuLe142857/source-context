# Source Context backend

[Run locally](../README.md#quick-start) · [Deploy](../README.md#deployment-guide) ·
[Architecture](../docs/architecture.md) · [Data model](../docs/data-model.md)

The API accepts workspace operations and code queries. A Celery worker checks out
GitHub commits and builds searchable project indexes. Run the stack from the repository
root so the API, worker and SCIP containers use the same services and checkout volume.

## Entry points

| Process | Entry point | How to inspect it |
| --- | --- | --- |
| FastAPI | [app/main.py](app/main.py) | [Health](http://localhost:8000/health), [Swagger UI](http://localhost:8000/docs) and [ReDoc](http://localhost:8000/redoc) |
| Celery worker | [app/worker.py](app/worker.py) and [tasks](app/tasks/) | Worker logs include repository, job, task and graph root IDs. |
| Celery Beat | [Schedule](app/worker.py) | The daily cleanup task is scheduled in UTC. Keep one scheduler per deployment. |

The web application calls [`/api/v1`](app/api/routes/__init__.py) with a user session.
The local [MCP server](../mcp/README.md) calls [`/mcp/v1`](app/api/mcp/__init__.py)
with a Source Context personal access token. Both use the same application and stores.

## Where to look

| If you are investigating… | Start here | Further reading |
| --- | --- | --- |
| Startup or a missing setting | [Configuration](app/core/config.py), [infrastructure clients](app/infra/) | [Environment template](../.env.example) |
| Login, token checks or workspace visibility | [Auth dependencies](app/api/deps/auth.py), [access control](app/services/access_control.py) | [Request paths](../docs/architecture.md#two-ways-into-the-backend) |
| Repository selection or a stale branch | [Repository manager](app/repository_manager/), [GitHub App events](app/services/github_app_service.py), [index status](app/services/index_status.py) | [SQL entities](../docs/data-model.md#postgresql) |
| Indexing progress | [Enqueue](app/services/indexing_service.py), [pipeline](app/indexing/pipeline.py), [publication](app/indexing/publish.py) | [Indexing flow](../docs/architecture.md#from-a-click-to-a-searchable-commit) |
| A missing language or file | [Registry](app/engine/languages/__init__.py), [parser](app/engine/parser/uast/) | [File selection](../docs/parser.md) |
| A missing caller | [SCIP reader](app/engine/scip/reader/), [reference builder](app/engine/graph/build.py) | [Graph model](../docs/data-model.md#neo4j) |
| A missing route | [API detectors](app/engine/api_map/) | [Supported frameworks](../README.md#supported-languages) |
| Model inputs or costs | [Embedding pipeline](app/embedding/), [provider clients](app/integrations/) | [Embeddings](../docs/embedding.md) |
| Unexpected search results | [Retriever](app/retrieval/retriever.py), [vector service](app/services/vector_service.py), [graph service](app/engine/graph/service.py) | [Vector storage](../docs/data-model.md#qdrant) |

## Tests

Use Git and uv with Python 3.13. Run from the repository root.

```shell
uv sync --all-packages
uv run pytest backend/tests -q
```

[The baseline suite](tests/baseline/test_baseline.py) includes a replay using saved SCIP
data and a known UTF-16 position case. Its [sample checkout](tests/baseline/sample.py)
contains the server and web projects used in the technical guides.

Docker integration tests are opt-in. They start temporary infrastructure and use controlled
inputs. They do not verify a live GitHub App, production model provider or agent session.

```shell
BASELINE_DOCKER=1 uv run pytest backend/tests/baseline -m integration -qs
```

When changing the web API, follow the [OpenAPI workflow](../README.md#api-contract-and-tests)
so the frontend schema and generated types stay aligned.
