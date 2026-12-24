# SCIP sandboxes

The worker runs a SCIP indexer in a Docker container for each project.

## Supported indexers

| Language | Indexer | Available runtimes |
| --- | --- | --- |
| Python | [scip-python](python.Dockerfile) | Python 3.10–3.14 (default 3.10) |
| JavaScript, TypeScript | [scip-typescript](node.Dockerfile) | Node.js 22 and 24 (default 24) |

See [Quick start](../../README.md#3-prepare-the-indexers) to pull prebuilt images from GitHub Container Registry (GHCR).

## Build locally

From the repository root, build the sandbox images with the tags the worker expects:

```shell
make build-sandbox
```

## Runtime environment

The worker uses the host Docker socket. Each indexer can read the entire shared `workspace_repo` volume.

- `/sandbox/projects/` — Read-only mount for the source repositories.
- `/sandbox/output/index.scip` — Generated SCIP index.
- `NODE_HEAP_MB` — Build argument for the Node.js old-space limit (default 8192 MB).
