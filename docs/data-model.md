# Data model

[Architecture](architecture.md) · [Embeddings](embedding.md)

Start with the question you need to answer. PostgreSQL records which revision should be
indexed. Neo4j describes the code in a published revision. Qdrant finds definitions by
similarity. Object storage holds the bytes that the graph's source ranges address.

## PostgreSQL

```mermaid
erDiagram
    USER ||--o{ WORKSPACE : owns
    USER ||--o{ MEMBER : joins
    WORKSPACE ||--o{ MEMBER : includes
    USER ||--o{ PAT : creates
    WORKSPACE ||--o{ REPOSITORY : tracks
    REPOSITORY ||--o{ PROJECT : configures
    REPOSITORY ||--o{ INDEXING_JOB : indexes
```

| Record | Identity and meaning |
| --- | --- |
| [User](../backend/app/model/user.py) | Account with an optional linked GitHub installation. |
| [Workspace](../backend/app/model/workspace.py) and [member](../backend/app/model/member.py) | The workspace stores its owner. The member table associates users with workspaces using a composite key. |
| [PAT](../backend/app/model/pat.py) | User-owned token record with a prefix, hash, expiry, last use and revocation flag. The UI shows the raw token at creation. |
| [Repository](../backend/app/model/repository.py) | Unique within a workspace by Git URL and branch name. Also stores the known head SHA and auto-index preference. |
| [Project](../backend/app/model/project.py) | Unique by repository, directory path and language. Each project records its last successfully indexed SHA. |
| [Indexing job](../backend/app/model/indexing_job.py) | Unique by repository and commit SHA. Retrying or forcing the same revision reuses the row. |

For example, tracking `develop` and `master` of the same GitHub repository creates two
repository rows. On one branch, `server/` (Python) and `web/` (TypeScript) can be two
projects. A single indexing job covers both projects at one commit.

[Repository status](../backend/app/services/index_status.py) is derived from project SHAs and
job state. A successful job for an older commit does not mean the current head is indexed.

## Neo4j

The [graph models](../backend/app/engine/graph/model.py) separate file containment,
source references and HTTP operations. The diagram shows example relationships.
A project may have many files, each with many nested nodes.

```mermaid
flowchart LR
    Root[Project] -->|INCLUDES| File[File]
    File -->|DECLARE| Handler[Function users]
    File -->|DECLARE| Target[Function greeting]
    Handler -->|PARENT_OF| Ref[Call greeting]
    Ref -->|REFERENCE_TO| Target
    Root -->|EXPOSES_API| Route[API endpoint]
    Handler -->|HANDLES_API| Route
    Web[Web project] -->|HAS_API_CALL| Request[Outgoing HTTP call]
    Site[Call fetch] -->|MAKES_API_CALL| Request
```

A file's immediate children use `DECLARE`. Nested nodes use `PARENT_OF`. A reference
edge starts at a source occurrence. The containing function supplies the caller shown
by the tools. HTTP nodes can exist without a handler or call-site anchor.

### Which project ID belongs to which build?

There are three distinct identifiers to keep apart.

- **SQL project ID** identifies a configured directory and language across builds.
- **Graph root UID** identifies a graph at its current lifecycle stage. An active root uses
  the positive SQL project ID. Building, publishing, failed and retired roots use negative UIDs.
- **Node UID** identifies a particular occurrence or declaration in one graph. Resolve it
  again after re-indexing. Reusing a job row does not preserve the node IDs.

The [publication logic](../backend/app/indexing/publish.py) changes root UIDs. For example,
suppose project `7` has a published graph and a replacement under `-42`. The following
numbers are illustrative.

| Stage | Old graph UID | New graph UID | Old vector group | New vector group |
| --- | --- | --- | --- | --- |
| Build | 7 | -42 | 7 | -42 |
| Retire old vectors | 7 | -42 | -53 | -42 |
| Promote new vectors | 7 | -42 | -53 | 7 |
| Commit graph swap | -53 | 7 | -53 | 7 |

The two middle rows explain why a search can temporarily return fewer results.
The graph swap is one Neo4j transaction. The Qdrant changes and final SQL update are
separate operations.

## Source objects

[File persistence](../backend/app/engine/graph/save_node.py) uploads nonempty source bytes to
the configured S3 bucket under `source_code_file/sha256/<digest>`. Identical bytes share a key.
An empty file has a file node with no object key. A [StoredFile](../backend/app/engine/graph/files.py)
carries the project-relative path, file UID, source key and root UID. When the build reads
a source object it checks that the bytes still produce the same key.

This lets later stages slice the exact indexed text even when a working checkout has changed.
A source key can be shared by several graphs. Removing one graph does not establish that
the corresponding object is unused.

## Qdrant

The [vector store](../backend/app/infra/qdrant.py) uses cosine distance. Each point represents
a function or type definition. The point ID is derived from the node UID. Its payload includes

- `workspace_id`, `repo_id`, `project_id` and `indexing_job_id` for ownership and publication,
- `node_id`, `file_path`, `name`, `kind` and `node_type` for lookup,
- `signature`, `docstring`, `summary`, `identifiers` and `formatted_embed_text` for context.

Here `project_id` follows the graph root UID through publication. To return exact code,
the search service checks the node's active ownership in Neo4j and reads the source range
from object storage. The formatted embedding text can itself contain parts of the source.

## Redis

Source Context uses three logical databases on the same Redis instance.

| Database | Purpose | Stored data |
| --- | --- | --- |
| 0 | Application state | [OTP records and resend cooldowns](../backend/app/services/otp_store.py), [revoked access token IDs and valid refresh token IDs](../backend/app/services/token_store.py), and the [garbage collection lock](../backend/app/tasks/garbage_collecting.py). |
| 1 | [Celery broker and result backend](../backend/app/core/config.py) | Queued task messages and task results. |
| 2 | [Model caches](embedding.md#caching-batching-and-validation) | LLM summaries and embedding vectors. Cache hits renew the 30-day expiry. |

## Data lifecycle

When a new graph becomes active, the previous graph becomes `RETIRED`. A build that
fails before publication can leave a `FAILED` graph. Both use negative root UIDs.

The [daily collector](../backend/app/indexing/garbage_collection.py) verifies ownership
before deleting eligible graphs from Neo4j and their vectors from Qdrant. It leaves
source objects in RustFS because several graphs can share the same file content.
