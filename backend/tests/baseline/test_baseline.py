"""Run each baseline in a fresh process, independent of the developer's settings."""

import os
import subprocess
import sys
import time
from pathlib import Path

import docker
import pytest
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[3]


def _run(tmp_path: Path, port: int = 0, pg_port: int = 0, qdrant_port: int = 0) -> None:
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
    subprocess.run(
        [sys.executable, "-m", "backend.tests.baseline.replay", str(tmp_path), os.environ.get("BASELINE_SCALE", "1")],
        env=env,
        cwd=ROOT,
        check=True,
        timeout=240,
    )


def test_replay(tmp_path: Path) -> None:
    """Compare offline parser, graph, API and embedding outputs with both revisions."""
    _run(tmp_path)


@pytest.mark.integration
@pytest.mark.skipif(os.getenv("BASELINE_DOCKER") != "1", reason="opt in to disposable Neo4j with BASELINE_DOCKER=1")
def test_pipeline(tmp_path: Path) -> None:
    """Exercise the job pipeline against an empty, disposable Neo4j."""
    client = docker.from_env()  # type: ignore[attr-defined]
    container = client.containers.run(
        "neo4j:community",
        detach=True,
        ports={"7687/tcp": ("127.0.0.1", None)},
        environment={
            "NEO4J_AUTH": "neo4j/fixture-only",
            "NEO4J_server_memory_heap_max__size": "512m",
            "NEO4J_server_memory_pagecache_size": "128m",
        },
    )
    try:
        for _ in range(90):
            if b"Started." in container.logs():
                break
            time.sleep(1)
        else:
            pytest.fail(str(container.logs()[-1000:]))
        container.reload()
        port = int(container.ports["7687/tcp"][0]["HostPort"])
        postgres = client.containers.run(
            "postgres:17",
            detach=True,
            ports={"5432/tcp": ("127.0.0.1", None)},
            environment={"POSTGRES_USER": "fixture", "POSTGRES_PASSWORD": "fixture-only"},
        )
        try:
            postgres.reload()
            pg_port = int(postgres.ports["5432/tcp"][0]["HostPort"])
            if os.environ.get("BASELINE_QDRANT") != "1":
                _run(tmp_path, port, pg_port)
                return
            qdrant = client.containers.run(
                "qdrant/qdrant:latest",
                detach=True,
                ports={"6333/tcp": ("127.0.0.1", None)},
                environment={"QDRANT__TELEMETRY_DISABLED": "true"},
            )
            try:
                qdrant.reload()
                _run(tmp_path, port, pg_port, int(qdrant.ports["6333/tcp"][0]["HostPort"]))
            finally:
                qdrant.remove(force=True, v=True)
        finally:
            postgres.remove(force=True, v=True)
    finally:
        container.remove(force=True, v=True)
        client.close()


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
