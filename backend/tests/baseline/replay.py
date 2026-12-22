"""Replay the indexing stages on a private checkout with recorded SCIP data."""

import asyncio
import json
import os
import resource
import sys
import time
import weakref
from pathlib import Path
from types import SimpleNamespace
from typing import Any, BinaryIO
from unittest.mock import AsyncMock, Mock, patch
from uuid import UUID

from neomodel import db
from qdrant_client import QdrantClient

from app.domain.source_file import SourceLanguage
from app.embedding.code_enricher import StaticCodeEnricher
from app.embedding.graph_nodes import graph_candidates
from app.engine.api_map import ApiMapContext, detect_apis
from app.engine.graph import build, save_node
from app.engine.graph import files as graph_files
from app.engine.graph.files import FileNodes, StoredFile
from app.engine.graph.model import ApiEndpointNodeModel, FileNodeModel, UASTNodeModel, get_model_cls_for_uast_node
from app.engine.parser.uast import ContainerNode, UASTNode
from app.engine.registry import ParserSpec
from app.engine.scip.indexer.sandbox import SCIPSandbox
from app.engine.scip.proto import scip_pb2 as scip
from app.engine.scip.reader.index_reader import read_index
from app.enums import IndexingJobStatus
from app.indexing import pipeline, stages
from app.indexing.publish import Publication
from app.infra.neo4j import neo4j_driver
from app.infra.postgres import database
from app.infra.qdrant import QdrantVectorStore
from app.model import IndexingJob, Project, Repository, User, Workspace
from app.model.base import init_db

from .roots import check_staged, verify_scope
from .sample import checkout

FIXTURES = Path(__file__).parent / "fixtures"
PROJECTS = [
    SimpleNamespace(id=1, path="server", language="python"),
    SimpleNamespace(id=2, path="web", language="typescript"),
]


def _measure(stage: str, start: float) -> None:
    print(stage, round(time.perf_counter() - start, 4), "s", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, "KiB")


def _index(folder: str, changed: bool, scale: int) -> scip.Index:
    name = "changed" if changed and folder == "server" else folder
    index = scip.Index.FromString((FIXTURES / f"{name}.scip").read_bytes())
    original = list(index.documents)
    for i in range(1, scale):
        for document in original:
            copy = index.documents.add()
            copy.CopyFrom(document)
            copy.relative_path = f"copy{i}/{document.relative_path}"
            for occurrence in copy.occurrences:
                occurrence.symbol = f"copy{i} {occurrence.symbol}"
    return index


def _key(path: str, node: Any) -> str:
    return f"{path}:{node.start_byte}-{node.end_byte}:{node.node_type}:{node.name}"


def _snapshot(files: dict[str, StoredFile], index: scip.Index) -> dict[str, Any]:
    table = read_index(index)
    ctx = ApiMapContext(1, files, table)
    definitions: dict[str, str] = {}
    references: list[tuple[str, str]] = []
    symbols: dict[str, str] = {}
    nodes = []
    candidates = []
    enricher = StaticCodeEnricher()
    for path, file in files.items():
        graph = file.read_nodes()
        for model in graph.nodes:
            symbols[model.uid] = _key(path, model)
            parent = graph.parents.get(model.uid)
            parent_key = _key(path, parent) if parent else f"{path}:0-{len(file.source())}:container:{path}"
            nodes.append([symbols[model.uid], parent_key, model.signature])
        references.extend(build.file_references(file, table.occurrences_by_document[path], definitions))
    for item in graph_candidates(files.values(), 1, 1):
        enricher.enrich_node(item)
        candidates.append([symbols[item.node_id], item.signature, item.summary, item.formatted_embed_text])
    edges = [
        [symbols[uid], symbols[definitions[symbol]]]
        for uid, symbol in references
        if symbol in definitions and uid != definitions[symbol]
    ]
    detections = detect_apis(ctx)
    assert detections is not None
    apis = [
        [
            "endpoint" if isinstance(api, ApiEndpointNodeModel) else "call",
            api.signature,
            api.raw,
            list(anchor) if anchor else None,
        ]
        for api, anchor in detections
    ]
    return dict(
        files=sorted(files),
        nodes=sorted(nodes),
        edges=sorted(edges),
        apis=sorted(apis, key=str),
        candidates=sorted(candidates),
    )


async def _offline(root: Path) -> None:
    from .streaming import check_capture, check_detection_identity, check_embedding, check_storage

    check_storage()
    check_detection_identity()
    check_embedding()
    live: weakref.WeakValueDictionary[str, UASTNode] = weakref.WeakValueDictionary()
    graphs: dict[str, FileNodes] = {}
    sources: dict[str, bytes] = {}

    def save(tree: UASTNode, project_id: int, source: bytes) -> FileNodeModel:
        assert not live, "UAST retained across files"
        assert isinstance(tree, ContainerNode)
        live[tree.id] = tree
        models: dict[str, UASTNodeModel] = {}
        parents: dict[str, UASTNodeModel] = {}
        for node, parent in save_node.iter_nodes(tree):
            live[node.id] = node
            model = get_model_cls_for_uast_node(node).from_uast(node)
            model.file_node_uid = tree.id
            model.metadata = json.loads(json.dumps(model.metadata))
            models[node.id] = model
            if parent != tree.id:
                parents[node.id] = models[parent]
        graphs[tree.id] = FileNodes(list(models.values()), parents)
        sources[tree.id] = source
        return FileNodeModel(uid=tree.id, relative_path=tree.path)

    with (
        patch.object(stages, "save_file_node", save),
        patch.object(StoredFile, "read_nodes", lambda file: graphs[file.uid]),
        patch.object(StoredFile, "source", lambda file: sources[file.uid]),
    ):
        for changed in (False, True):
            checkout(root, changed)
            for project in PROJECTS:
                if changed and project.path == "web":
                    continue
                files = await stages.parse_tree_sitter_ast_stage(-project.id, project.path, root)
                assert not live
                with patch.object(ParserSpec, "parser", side_effect=AssertionError("Reparse after file save")):
                    snapshot = _snapshot(files, _index(project.path, changed, 1))
                name = "changed" if changed else project.path
                expected = FIXTURES / f"{name}.json"
                assert snapshot == json.loads(expected.read_text()), snapshot

        await check_capture(root)
        assert not live


def _timed(stage: Any) -> Any:
    async def run(*args: Any, **kwargs: Any) -> Any:
        start = time.perf_counter()
        result = await stage(*args, **kwargs)
        _measure(stage.__name__, start)
        return result

    return run


def _counts(store: QdrantVectorStore) -> list[int]:
    result = []
    for pattern in [
        "(f:File)",
        "(n:Node)",
        "(:Node)-[:REFERENCE_TO]->()",
        "(a:Api)",
        "()-[:HANDLES_API|MAKES_API_CALL]->()",
        "()-[:RESOLVES_TO]->()",
    ]:
        result.append(db.cypher_query(f"MATCH {pattern} RETURN count(*)")[0][0][0])
    return [*result, store.client.count(store.collection_name).count]


async def _verify_clean(store: QdrantVectorStore) -> None:
    from source_context_mcp.core.api_client import ApiResponse
    from source_context_mcp.server.tools.api_map import register_tools

    from app.api.mcp import api_map
    from app.api.mcp.api_map import ApiCallResponse, ApiEndpointResponse
    from app.engine.graph.service import GraphService

    graph = GraphService(graph_files.get_s3_client())
    with patch.object(api_map, "assert_project_access", new_callable=AsyncMock):
        endpoint_response = await api_map.get_project_endpoints(1, graph, Mock(), Mock())
        call_response = await api_map.get_project_calls(2, graph, Mock(), Mock())
    endpoint_rows = json.loads(bytes(endpoint_response.body))["data"]
    call_rows = json.loads(bytes(call_response.body))["data"]
    endpoints = [ApiEndpointResponse.model_validate(row) for row in endpoint_rows]
    assert [endpoint.signature for endpoint in endpoints] == ["GET /api/old", "GET /api/users"]
    assert all(endpoint.handler_node_id for endpoint in endpoints)
    calls = [ApiCallResponse.model_validate(row) for row in call_rows]
    assert [(call.file_path, call.start_line) for call in calls] == [("view.tsx", 2), ("view.tsx", 3)]
    assert len({call.id for call in calls}) == len({call.call_node_id for call in calls}) == 2
    assert all(call.signature == "GET /api/users" for call in calls)
    assert all("caller_count" not in row for row in endpoint_rows)
    assert all("targets" not in row for row in call_rows)

    tools = Mock()
    registered: dict[str, Any] = {}

    def register(handler: Any) -> Any:
        registered[handler.__name__] = handler
        return handler

    tools.tool.return_value = register
    register_tools(tools)
    for name, project_id, route, rows in (
        ("list_api_endpoints_in_project", "1", "endpoints", endpoint_rows),
        ("list_api_calls_in_project", "2", "calls", call_rows),
    ):
        client = Mock(get=AsyncMock(return_value=ApiResponse.ok(rows)))
        assert json.loads(await registered[name](client, project_id)) == rows
        client.get.assert_awaited_once_with(f"/api-map/projects/{project_id}/{route}")

    handler_id = endpoints[1].handler_node_id
    assert handler_id is not None
    handler = graph.get_uast_node(handler_id)
    _, callees = graph.get_direct_callees(handler, None, project_ids=[1], include_target_code=False)
    assert [(row["name"], row["callee_count"]) for row in callees] == [("greeting", 0)]
    assert "def greeting(" in callees[0]["raw_code"]
    greeting = graph.get_uast_node(callees[0]["node_id"])
    _, callers = graph.get_direct_callers(greeting, None, project_ids=[1], include_target_code=False)
    assert [(row["name"], row["caller_count"], row["api_endpoints"]) for row in callers] == [
        ("users", 0, ["GET /api/users"])
    ]
    assert "def users(" in callers[0]["raw_code"]

    snapshots = [json.loads((FIXTURES / f"{project.path}.json").read_text()) for project in PROJECTS]
    rows, _ = db.cypher_query("""
        MATCH (f:File)-[:DECLARE|PARENT_OF*1..]->(n:Node)-[r:HANDLES_API|MAKES_API_CALL]->(a:Api)
        RETURN type(r),a.signature,a.raw,f.relative_path,n.start_byte,n.end_byte
    """)
    anchors = [
        ["call" if rel == "MAKES_API_CALL" else "endpoint", signature, raw, [path, start, end]]
        for rel, signature, raw, path, start, end in rows
    ]
    assert sorted(anchors, key=str) == sorted([api for view in snapshots for api in view["apis"]], key=str)
    rows, _ = db.cypher_query("""
        MATCH (f:File)-[:DECLARE|PARENT_OF*1..]->(n:Node) WHERE n.summary IS NOT NULL
        RETURN n.uid,f.relative_path,n.start_byte,n.end_byte,n.node_type,n.name,n.signature,n.summary
    """)
    points, _ = store.client.scroll(store.collection_name)
    texts = {point.payload["node_id"]: point.payload["formatted_embed_text"] for point in points if point.payload}
    candidates = [
        [f"{path}:{start}-{end}:{kind}:{name}", signature, summary, texts[uid]]
        for uid, path, start, end, kind, name, signature, summary in rows
    ]
    assert sorted(candidates) == sorted([item for view in snapshots for item in view["candidates"]])


def _observed_begin(store: QdrantVectorStore, job: IndexingJob, case: str) -> Any:
    begin = Publication.begin

    def observe(plan: Publication, barrier: str) -> None:
        roots = {c.project: stages.ProjectNodeModel.nodes.get(uid=c.incoming.uid) for c in plan.changes if c.incoming}
        check_staged(store, roots, job, case)
        begin(plan, barrier)

    return observe


async def _pipeline(root: Path, scale: int) -> None:
    from app.services import indexing_service

    sha = checkout(root, False, scale, padding=int(os.environ.get("BASELINE_PADDING", "0")))
    assert stages.settings.postgres.host == "127.0.0.1" and stages.settings.postgres.db == "fixture"
    await init_db(database.engine)
    session = database.async_session_factory()
    owner = User(username="test", email="test@example.org", hashed_password="fixture")
    workspace = Workspace(owner=owner, workspace_name="fixture")
    repo = Repository(
        workspace=workspace,
        name="fixture",
        git_url="https://github.com/test/repo",
        branch_name="main",
        head_commit_sha=sha,
    )
    projects = [Project(repository=repo, path=p.path, language=SourceLanguage(p.language)) for p in PROJECTS]
    job = IndexingJob(id=101, repository=repo, commit_sha=sha)
    session.add(job)
    await session.commit()
    assert [p.id for p in projects] == [1, 2]
    enqueue = AsyncMock(return_value=SimpleNamespace(id=103, commit_sha="next"))
    real_enqueue = indexing_service.enqueue_repository_index
    indexing_service.enqueue_repository_index = enqueue
    counters = {"reads": 0, "queries": 0, "uploads": 0, "downloads": 0, "batches": 0}

    def counted(name: str, function: Any) -> Any:
        def call(*args: Any, **kwargs: Any) -> Any:
            counters[name] += 1
            return function(*args, **kwargs)

        return call

    db.cypher_query = counted("queries", db.cypher_query)  # type: ignore[method-assign]
    objects = root / ".fixture-s3"
    objects.mkdir()

    def upload(Fileobj: BinaryIO, Key: str, **kwargs: Any) -> None:
        (objects / Path(Key).name).write_bytes(Fileobj.read())

    def download(Key: str, **kwargs: Any) -> dict[str, BinaryIO]:
        return {"Body": (objects / Path(Key).name).open("rb")}

    s3 = SimpleNamespace(upload_fileobj=counted("uploads", upload), get_object=counted("downloads", download))
    save_node.get_s3_client = graph_files.get_s3_client = Mock(return_value=s3)
    port = int(os.environ.get("BASELINE_QDRANT_PORT", "0"))
    client = QdrantClient(host="127.0.0.1", port=port) if port else QdrantClient(":memory:")
    store = QdrantVectorStore(client=client, collection_name="fixture")
    store.upsert_batch = counted("batches", store.upsert_batch)  # type: ignore[method-assign]
    pipeline.QdrantVectorStore = Mock(return_value=store)  # type: ignore[misc]
    import logging

    import app.indexing.publish as publish

    logging.basicConfig(level=logging.WARNING)
    publish.logger.setLevel(logging.INFO)
    pipeline.logger.setLevel(logging.INFO)

    publish.QdrantVectorStore = Mock(return_value=store)  # type: ignore[misc]
    stages.get_code_enricher = Mock(return_value=StaticCodeEnricher())
    stages.get_vector_cache = Mock(return_value=None)
    stages.get_embeder = Mock(
        return_value=SimpleNamespace(
            provider="fixture", model="fixed", dimensions=2, embed_documents=lambda texts: [[1.0, 0.0] for _ in texts]
        )
    )
    stages.read_index = counted("reads", stages.read_index)
    index = Mock()
    SCIPSandbox.index = index  # type: ignore[method-assign]
    for name in ("parse_tree_sitter_ast_stage", "run_scip_and_build_graph_stage", "build_vector_embeddings_stage"):
        setattr(stages, name, _timed(getattr(stages, name)))
    previous_api_ids: set[str] = set()
    for case in ["clean", "force", "partial", "changed"] if scale == 1 else ["clean", "force"]:
        changed = case == "changed"
        if changed:
            job = IndexingJob(id=102, repository=repo, commit_sha=checkout(root, True))
            session.add(job)
        job.status = IndexingJobStatus.PROCESSING
        job.progress_pct = 0
        job.error_message = None
        repo.auto_index = not changed
        repo.head_commit_sha = "next" if case in ("force", "changed") else job.commit_sha
        enqueue.reset_mock()
        await session.commit()
        stages.download_repository_source_stage = AsyncMock(return_value=(root, job.commit_sha))
        index.side_effect = [_index(project.path, changed, scale).SerializeToString() for project in PROJECTS]
        if case == "partial":
            index.side_effect = [
                _index("server", False, scale).SerializeToString(),
                RuntimeError("fixture scip failure"),
            ]
        for key in counters:
            counters[key] = 0
        start = time.perf_counter()
        with patch.object(Publication, "begin", _observed_begin(store, job, case)):
            await pipeline.execute_repository_indexing_pipeline(job.id, session, task_id=case)
        _measure(case, start)
        await session.refresh(job)
        if case == "force":
            enqueue.assert_awaited_once_with(session, repo)
        else:
            enqueue.assert_not_awaited()
        assert job.status == ("FAILED" if case == "partial" else "SUCCESS"), job.error_message
        if case == "partial":
            assert str(job.error_message) == "fixture scip failure"
            assert db.cypher_query("""
                MATCH (p:Project {indexing_job_id: 101, status: 'FAILED'})
                WHERE p.uid < 0 AND p.failed_at IS NOT NULL
                RETURN count(p)
            """)[0] == [[2]]
            assert db.cypher_query("""
                MATCH (p:Project {indexing_job_id: 101, status: 'ACTIVE'}) RETURN count(p)
            """)[0] == [[2]]
            assert job.progress_pct == 65
        else:
            assert job.progress_pct == 100
            for project in projects:
                await session.refresh(project)
                assert project.indexed_commit_sha == job.commit_sha
        await session.commit()
        assert counters["reads"] == (1 if case == "partial" else len(PROJECTS))
        print(case, counters)
        counts = _counts(store)
        print(case, counts)
        assert counts[5] == 0
        api_rows, _ = db.cypher_query("MATCH (a:Api) RETURN a.uid")
        ids = {uid for (uid,) in api_rows}
        assert len(ids) == counts[3]
        assert all(UUID(uid).version == 4 for uid in ids)
        assert previous_api_ids < ids
        previous_api_ids = ids
        if case == "clean":
            assert counts[0] == 5 * scale and counts[-1] == 5 * scale
            assert counts[1] == 40 * scale
            if scale == 1:
                assert counts == [5, 40, 1, 6, 6, 0, 5]
                await _verify_clean(store)
                rows, _ = db.cypher_query("""
                    MATCH (f:File)-[:DECLARE|PARENT_OF*1..]->(n:Node)-[:REFERENCE_TO]->(target)
                    RETURN f.relative_path,n.name,n.start_byte,target.name,target.start_byte
                """)
                assert rows == [["routes.py", "greeting", 159, "greeting", 53]], rows
        if case == "force":
            assert counts[-1] == 10 * scale and counts[0] == 10 * scale
        if scale == 1:
            # Only the caller and definition in the very same routes.py (or handlers.py) may link.
            assert counts[2] == {"clean": 1, "force": 2, "partial": 3, "changed": 4}[case]
            assert db.cypher_query("""
                MATCH (a:Node)-[:REFERENCE_TO]->(b:Node)
                WHERE a.file_node_uid <> b.file_node_uid RETURN count(a)
            """)[0] == [[0]]
            assert counts[0] == {"clean": 5, "force": 10, "partial": 15, "changed": 20}[case]
            assert counts[-1] == {"clean": 5, "force": 10, "partial": 13, "changed": 17}[case]
            assert counts[3:5] == [{"clean": 6, "force": 12, "partial": 14, "changed": 19}[case]] * 2
            assert counts[1] == {"clean": 40, "force": 80, "partial": 120, "changed": 159}[case]
            if changed:
                rows, _ = db.cypher_query("""
                    MATCH (f:File) WHERE f.relative_path IN ['routes.py','handlers.py']
                    RETURN f.relative_path,count(*) ORDER BY f.relative_path
                """)
                assert rows == [["handlers.py", 1], ["routes.py", 3]]
                assert db.cypher_query(
                    "MATCH (:Project {status:'ACTIVE'})-[:EXPOSES_API]->(a:Api {signature:'GET /api/old'}) "
                    "RETURN count(a)"
                )[0] == [[0]]
    if scale == 1:
        _verify_reference_writes()
        await verify_scope(store)
        await _verify_large_file(root, store)
        await _verify_api_storage(root, store)
    if port:
        from qdrant_client.models import PayloadSchemaType

        schema = client.get_collection(store.collection_name).payload_schema
        assert schema["project_id"].data_type == PayloadSchemaType.INTEGER
    indexing_service.enqueue_repository_index = real_enqueue
    if scale == 1:
        from .publication import check_publication

        await check_publication(root, store, owner, job.commit_sha, index)
    if port and (count := int(os.environ.get("BASELINE_MOVE_POINTS", "0"))) > 0:
        from .publication import measure_moves

        measure_moves(store, count)
    await session.close()
    await database.engine.dispose()
    store.client.close()


def _verify_reference_writes() -> None:
    """Check graph isolation and catch plans that enumerate every pair of project files."""
    file_count = 64
    with neo4j_driver.session() as session, session.begin_transaction() as tx:
        tx.run(
            """
            CREATE (p:Project {uid: -101, status: 'BUILDING'}),
                   (:Project {uid: -102, status: 'BUILDING'})-[:INCLUDES]->(:File {uid: 'other'}),
                   (:Node {uid: 'foreign', file_node_uid: 'other'}),
                   (:Node {uid: 'caller', file_node_uid: 'f1'}),
                   (:Node {uid: 'local', file_node_uid: 'f1'}),
                   (:Node {uid: 'remote', file_node_uid: 'f2'})
            WITH p UNWIND range(1, $count) AS i
            CREATE (p)-[:INCLUDES]->(:File {uid: 'f' + toString(i)})
            """,
            count=file_count,
        ).consume()
        edges = [["caller", "local"], ["caller", "remote"]]
        result = tx.run("PROFILE " + build._MERGE_REFERENCES, root_uid=-101, edges=edges)
        assert result.values() == [[2]]
        summary = result.consume()
        assert summary.counters.relationships_created == 2
        assert summary.profile is not None
        operators = [summary.profile]
        while operators:
            operator = operators.pop()
            assert operator["rows"] < file_count**2, (operator["operatorType"], operator["rows"])
            operators.extend(operator.get("children", []))

        retry = tx.run(build._MERGE_REFERENCES, root_uid=-101, edges=edges)
        assert retry.values() == [[2]]
        assert retry.consume().counters.relationships_created == 0
        invalid = [["foreign", "local"], ["caller", "foreign"], ["caller", "missing"]]
        assert tx.run(build._MERGE_REFERENCES, root_uid=-101, edges=invalid).values() == [[0]]
        for status in ("ACTIVE", "FAILED", "RETIRED"):
            tx.run("MATCH (p:Project {uid: -101}) SET p.status = $status", status=status).consume()
            assert tx.run(build._MERGE_REFERENCES, root_uid=-101, edges=edges).values() == [[0]]
        tx.run("MATCH (p:Project {uid: -101}) SET p.uid = 101, p.status = 'BUILDING'").consume()
        assert tx.run(build._MERGE_REFERENCES, root_uid=101, edges=edges).values() == [[0]]
        tx.rollback()


async def _verify_large_file(root: Path, store: QdrantVectorStore) -> None:
    """Cross a write batch boundary inside one function and verify declaration order."""
    directory = root / "large"
    directory.mkdir()
    content = "def run():\n" + "".join(f"    value{i} = {i}\n" for i in range(515))
    (directory / "large.py").write_text(content)
    build_root = stages.start_build(103, "large", "large", store)
    files = await stages.parse_tree_sitter_ast_stage(build_root.uid, "large", root)
    graph = files["large.py"].read_nodes()
    assert [node.name for node in graph.nodes] == ["run", *(f"value{i}" for i in range(515))]
    assert len(graph.parents) == 515
    assert all(parent.uid == graph.nodes[0].uid for parent in graph.parents.values())


async def _verify_api_storage(root: Path, store: QdrantVectorStore) -> None:
    """Exercise retries, empty maps and failure through the saved-file API pipeline."""
    import pytest

    from app.engine.api_map.persist import save_detections
    from app.engine.languages.python.api_map.rest_api import PythonRestApiHandler

    directory = root / "api"
    directory.mkdir()
    build_root = stages.start_build(104, "api", "api", store)
    file = directory / "local.py"
    file.write_text("import httpx\nhttpx.get('/items')\n")
    files = await stages.parse_tree_sitter_ast_stage(build_root.uid, "api", root)
    ctx = ApiMapContext(4, files)
    detections = detect_apis(ctx)
    assert detections and len(detections) == 1
    assert save_detections(ctx, detections, build_root.uid) == 0
    uid = detections[0][0].uid
    assert save_detections(ctx, detections, build_root.uid) == 0
    query = f"MATCH (:Project {{uid: {build_root.uid}}})-[:HAS_API_CALL]->(a:Api) RETURN a.uid"
    with pytest.raises(ValueError, match="Not a writable root"):
        save_detections(ApiMapContext(1, {}), [], 1)
    assert db.cypher_query("""
        MATCH (:Project {uid: 1})-[:EXPOSES_API]->(a:Api) RETURN a.signature
    """)[0] == [["GET /api/users"]]
    wrong_root = stages.start_build(104, "api", "api", store)
    with pytest.raises(ValueError, match="target graph"):
        save_detections(ctx, [], wrong_root.uid)
    with pytest.raises(ValueError, match="outside build"):
        StoredFile("local.py", files["local.py"].uid, None, wrong_root.uid).read_nodes()
    with pytest.raises(ValueError, match="negative graph UID"):
        await stages.parse_tree_sitter_ast_stage(1, "api", root)
    assert db.cypher_query(query)[0] == [[uid]]

    with patch.object(PythonRestApiHandler, "detect_api", side_effect=OSError("fixture source unavailable")):
        with pytest.raises(OSError, match="fixture source unavailable"):
            await stages.run_scip_and_build_graph_stage(4, "api", "unsupported", root, files, build_root.uid)
    assert db.cypher_query(query)[0] == [[uid]]

    result = await stages.run_scip_and_build_graph_stage(4, "api", "unsupported", root, {}, build_root.uid)
    assert result["api_map"] is None
    assert db.cypher_query(query)[0] == [[uid]]

    file.write_text("value = 1\n")
    files = await stages.parse_tree_sitter_ast_stage(build_root.uid, "api", root)
    # The harness has no sandbox output for this project. Local detection still runs.
    result = await stages.run_scip_and_build_graph_stage(4, "api", "unsupported", root, files, build_root.uid)
    assert result["api_map"] == {"detections": 0, "anchored": 0, "unanchored": 0}
    assert db.cypher_query(query)[0] == []


if __name__ == "__main__":
    if os.getenv("ENVIRONMENT") != "fixture" or stages.settings.neo4j.host != "127.0.0.1":
        raise SystemExit("Run via pytest with the isolated fixture environment")
    root_path = Path(sys.argv[1])
    if stages.settings.neo4j.port:
        asyncio.run(_pipeline(root_path, int(sys.argv[2])))
    else:
        asyncio.run(_offline(root_path))
