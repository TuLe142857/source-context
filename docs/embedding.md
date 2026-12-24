# Code embeddings

[Storage layout](data-model.md) · [Semantic search implementation](../backend/app/services/vector_service.py)

Semantic search indexes one vector per function or type definition. A search for
“where is a greeting built from a name?” can find `greeting` even when the query does
not reproduce its signature. The ranking depends on both the text supplied to the
embedding model and the model itself.

## From a graph node to a point

```mermaid
flowchart TD
    Nodes[Persisted definitions] --> Select[Read source span and identifiers]
    Select --> Mode{Summary provider configured?}
    Mode -->|No| Static[Assemble metadata and code excerpt]
    Mode -->|Yes| LLM[Generate or reuse summary]
    LLM --> Text[Signature and summary]
    Text --> Cache[Look up vectors by text]
    Static --> Cache
    Cache -->|Miss| Embed[Embed distinct missing texts]
    Embed --> Check[Verify graph ownership]
    Cache -->|Hit| Check
    Check --> Graph[Write summaries to Neo4j]
    Graph --> Points[Upsert vectors in Qdrant]
```

[Candidate selection](../backend/app/embedding/graph_nodes.py) reads one stored file at a
time. It considers `FunctionNodeModel` and `TypeDefinitionNodeModel`, including methods
represented as functions. Imports, calls and individual variables do not get their own
vectors. A missing signature or invalid source range fails candidate construction.

For each candidate, the worker extracts the exact source span, enclosing named type,
signature, docstring and identifiers. Identifier collection walks the subtree, considers
names, declared types, return types and bases, splits snake case and camel case, and
filters noise. This metadata is distinct from the final text sent for embedding.

## What the providers receive

The [enricher factory](../backend/app/embedding/code_enricher/factory.py) selects one
of two paths using `SOURCE_CONTEXT_LLM_PROVIDER`. Both require an embedding provider.

### Static enrichment

With an empty LLM provider, the [static enricher](../backend/app/embedding/code_enricher/static_code_enricher.py)
takes a sufficiently long first docstring line as the stored summary, otherwise a scoped
or plain signature. It builds embedding text separately using the path, optional scope,
signature, keywords, optional docstring and up to 1,500 source characters by default.

For `users` the [recorded fixture](../backend/tests/baseline/fixtures/server.json)
contains this embedding input.

```text
File: routes.py
Symbol: function def users()
Keywords: users
Code:
def users():
    return greeting("Tú")
```

The stored summary for this example is `def users()`. Turning off the LLM still allows
source excerpts to reach the embedding provider.

### LLM enrichment

With Ollama or OpenAI selected, the [LLM enricher](../backend/app/embedding/code_enricher/llm_code_enricher.py)
includes the name, kind, signature, optional docstring and source in the summary prompt.
The embedding input is the signature, a blank line and the returned summary.
An empty response leaves just the signature as useful text. A provider exception can
fail the build. Selecting static mode in advance avoids the summary request.

The [embedding provider](../backend/app/integrations/embedding/factory.py) can be Voyage AI
or Ollama independently of the summary provider. Query text is also sent to the configured
embedder at search time. For a local-only model setup, check **both** provider settings
and their URLs before indexing private code.

## Caching, batching and validation

| Mechanism | Behavior |
| --- | --- |
| Summary cache | Redis database 2. The key depends on the model and prompts. Empty summaries are not cached. |
| [Vector cache](../backend/app/embedding/cache/vector_cache.py) | Redis database 2. The key includes model, dimension count and a digest of the exact input text. A batch embeds each distinct missing text once and restores input order. |
| Expiration | Both caches refresh their 30-day expiry on a hit. Cache access failures can cause repeat provider calls. |
| [Batch limits](../backend/app/embedding/embedding_pipeline.py) | Up to 50 candidates or approximately 2 MiB of counted UTF-8 fields by default. One oversized item goes alone. These are application batch limits, not provider token limits. |

After enrichment the pipeline clears the separate source field. Static formatted text can
still contain code. The worker verifies that every node belongs to the expected negative
`BUILDING` root and job, updates graph summaries and writes the batch to Qdrant.
A mismatched stored count fails the build. A project with no candidates can validly
produce zero points.

## Changing models

Use the same embedding model and dimensions for workers and queries. A change in model
can make old vectors incomparable even when the vector length is unchanged. The
[collection setup](../backend/app/infra/qdrant.py) creates a missing collection with
cosine distance. It does not re-embed existing projects.

For a reproducible experiment, record the model, dimensions, summary mode and indexed
SHA. Use an isolated stack with fresh stores for a different vector space. Changing a
collection name alone can leave the publication checks expecting points from the prior
index. Rebuild the projects and verify semantic queries before comparing results.
