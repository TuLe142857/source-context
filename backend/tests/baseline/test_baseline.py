"""Run each baseline in a fresh process, independent of the developer's settings."""

import os
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from typing import Any

import docker
import pytest
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[3]


def _run(
    tmp_path: Path, port: int = 0, pg_port: int = 0, qdrant_port: int = 0, *, redis_port: int | None = None
) -> None:
    env = {
        key: value
        for key, value in dotenv_values(ROOT / ".env.example", interpolate=False).items()
        if key.startswith("SOURCE_CONTEXT_") and value
    }
    env.update(
        ENVIRONMENT="fixture",
        BASELINE_QDRANT_PORT=str(qdrant_port),
        BASELINE_MOVE_POINTS=os.environ.get("BASELINE_MOVE_POINTS", "0"),
        BASELINE_PADDING=os.environ.get("BASELINE_PADDING", "0"),
        SOURCE_CONTEXT_GITHUB_APP_ID="1",
        SOURCE_CONTEXT_GITHUB_APP_NAME="fixture",
        SOURCE_CONTEXT_POSTGRES_HOST="127.0.0.1",
        SOURCE_CONTEXT_POSTGRES_PORT=str(pg_port),
        SOURCE_CONTEXT_POSTGRES_DB="fixture",
        SOURCE_CONTEXT_POSTGRES_USER="fixture",
        SOURCE_CONTEXT_POSTGRES_PASSWORD="fixture-only",
        SOURCE_CONTEXT_NEO4J_HOST="127.0.0.1",
        SOURCE_CONTEXT_NEO4J_PORT=str(port),
        SOURCE_CONTEXT_NEO4J_USER="neo4j",
        SOURCE_CONTEXT_NEO4J_PASSWORD="fixture-only",
        SOURCE_CONTEXT_REPOSITORY_WORKSPACE_ROOT=str(tmp_path),
        PYTHONWARNINGS="ignore:The value of SOURCE_CONTEXT_:UserWarning",
    )
    module = "backend.tests.baseline.replay"
    if redis_port is not None:
        module = "backend.tests.baseline.garbage_collection"
        env.update(
            SOURCE_CONTEXT_REDIS_HOST="127.0.0.1",
            SOURCE_CONTEXT_REDIS_PORT=str(redis_port),
            SOURCE_CONTEXT_REDIS_USER="default",
            SOURCE_CONTEXT_REDIS_PASSWORD="fixture-only",
            SOURCE_CONTEXT_QDRANT_HOST="127.0.0.1",
            SOURCE_CONTEXT_QDRANT_PORT=str(qdrant_port),
            SOURCE_CONTEXT_QDRANT_API_KEY="",
            SOURCE_CONTEXT_QDRANT_COLLECTION_NAME="fixture_gc",
        )
    subprocess.run(
        [sys.executable, "-m", module, str(tmp_path), os.environ.get("BASELINE_SCALE", "1")],
        env=env,
        cwd=ROOT,
        check=True,
        timeout=240,
    )


def test_replay(tmp_path: Path) -> None:
    """Compare offline parser, graph, API and embedding outputs with both revisions."""
    _run(tmp_path)


def test_gc_schedule(tmp_path: Path) -> None:
    """Check the actual Beat entry and due times without connecting to a broker."""
    _run(tmp_path, redis_port=0)


def _integration(tmp_path: Path, *, gc: bool) -> None:
    with ExitStack() as stack:
        client = docker.from_env()  # type: ignore[attr-defined]
        stack.callback(client.close)

        def start(image: str, port: int, **kwargs: Any) -> tuple[Any, int]:
            address = f"{port}/tcp"
            container = client.containers.run(image, detach=True, ports={address: ("127.0.0.1", None)}, **kwargs)
            stack.callback(container.remove, force=True, v=True)
            container.reload()
            return container, int(container.ports[address][0]["HostPort"])

        neo4j, port = start(
            "neo4j:community",
            7687,
            environment={
                "NEO4J_AUTH": "neo4j/fixture-only",
                "NEO4J_server_memory_heap_max__size": "512m",
                "NEO4J_server_memory_pagecache_size": "128m",
            },
        )
        _, pg_port = start(
            "postgres:17", 5432, environment={"POSTGRES_USER": "fixture", "POSTGRES_PASSWORD": "fixture-only"}
        )
        qdrant_port = 0
        if gc or os.environ.get("BASELINE_QDRANT") == "1":
            _, qdrant_port = start("qdrant/qdrant:latest", 6333, environment={"QDRANT__TELEMETRY_DISABLED": "true"})
        redis_port = None
        if gc:
            _, redis_port = start("redis:8.6", 6379, command=["redis-server", "--requirepass", "fixture-only"])
        for _ in range(90):
            if b"Started." in neo4j.logs():
                break
            time.sleep(1)
        else:
            pytest.fail(str(neo4j.logs()[-1000:]))
        _run(tmp_path, port, pg_port, qdrant_port, redis_port=redis_port)


@pytest.mark.integration
@pytest.mark.skipif(os.getenv("BASELINE_DOCKER") != "1", reason="opt in to disposable Neo4j with BASELINE_DOCKER=1")
def test_pipeline(tmp_path: Path) -> None:
    """Exercise the job pipeline against an empty, disposable Neo4j."""
    _integration(tmp_path, gc=False)


@pytest.mark.integration
@pytest.mark.skipif(os.getenv("BASELINE_DOCKER") != "1", reason="opt in to disposable GC stores with BASELINE_DOCKER=1")
def test_garbage_collection(tmp_path: Path) -> None:
    """Exercise GC with an isolated Redis broker and three temporary databases."""
    _integration(tmp_path, gc=True)


@pytest.mark.xfail(
    strict=True, reason="LineIndex treats UTF-16 columns after an emoji as code points", raises=AssertionError
)
def test_utf16_call_span() -> None:
    """Locate load() using the actual TSX reference emitted by scip-typescript."""
    from app.engine.scip.proto import scip_pb2 as scip
    from app.engine.scip.reader.position import LineIndex

    from .sample import FILES

    index = scip.Index.FromString((Path(__file__).parent / "fixtures/web.scip").read_bytes())
    document = next(doc for doc in index.documents if doc.relative_path == "view.tsx")
    occurrence = next(o for o in document.occurrences if o.symbol.endswith("/load().") and o.range[0] == 5)
    source = FILES["web/view.tsx"].encode()
    start = source.index(b"load();")
    assert LineIndex(source).range_to_bytes(occurrence.range) == (start, start + 4)


def test_index_file_selection() -> None:
    """Filter ignored documents after path normalization and keep local symbols apart."""
    from app.engine.scip.proto import scip_pb2 as scip
    from app.engine.scip.reader.index_reader import read_index

    index = scip.Index()
    for path in ("./a.py", "lib\\b.py", "ignored.py"):
        document = index.documents.add(relative_path=path)
        document.occurrences.add(symbol="local 0", symbol_roles=scip.Definition, range=[0, 0, 1])
        document.occurrences.add(symbol="local 0", range=[1, 0, 1])
    table = read_index(index, paths={"a.py", "lib/b.py"})
    assert set(table.definitions) == {"local 0@a.py", "local 0@lib/b.py"}
    assert table.document_paths() == {"a.py", "lib/b.py"}
    for path, occurrences in table.occurrences_by_document.items():
        assert [occurrence.symbol for occurrence in occurrences] == [f"local 0@{path}"] * 2
